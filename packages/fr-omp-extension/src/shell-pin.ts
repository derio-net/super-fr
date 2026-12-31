// How the pin reaches an omp `bash` call (super-fr#2390, spec
// 2026-12-batch-omp-command-visibility R1-R5): through omp's shell environment, which leaves the
// command as the model wrote it, so the approval card shows it and `bash.patterns` judge it; or,
// when that cannot be told to hold, through the fixed prefix (core pin.ts `pinPrefix`).
//
// session_start writes `pinEnv` into process.env, and omp builds every later shell's environment
// from it. A call goes out unchanged only when all of these hold for it:
//   1. omp's shell config (`getShellConfig().env`, what the shell gets) holds now exactly what
//      the extension wrote. A missing member, a throw or another value is "no": an older omp, a
//      project `.env` that names the variable (omp drops it), a session_start not yet ended.
//   2. No `.envrc` or `.env` that direnv could load names a pin variable: direnv changes the
//      shell after omp's environment is set. Read from the session's directory up, and from the
//      target of a leading literal `cd <dir> &&` up. Only regular files count (links followed).
//   3. The session is not marked, and no other naming call is open (`PinMarks`, below).
//
// This module knows no omp event type: index.ts reads the events and tells it what happened.
import { statSync, readFileSync } from "node:fs";
import { dirname, isAbsolute, join, resolve } from "node:path";

import { namesPin } from "@derio-net/fr-harness-core/src/pin";

/** A direnv file larger than this is not read, and counts as naming a variable. */
export const MAX_DIRENV_BYTES = 256 * 1024;

/** Whether `env`, omp's shell environment as read now, holds exactly `written`. `read` may
 * throw or answer anything; nothing written yet (session_start has not ended) is "no". */
export function shellHolds(read: () => unknown, written: Readonly<Record<string, string>> | undefined): boolean {
  if (!written) return false;
  let env: unknown;
  try {
    env = read();
  } catch {
    return false;
  }
  if (!env || typeof env !== "object") return false;
  return Object.entries(written).every(([key, value]) => (env as Record<string, unknown>)[key] === value);
}

/** A leading `cd <dir> &&` (or `;`) whose word is literal: plain characters, or one quoted
 * string that expands nothing. `~` and `~/…` mean HOME, as the shell reads them. */
const LEADING_CD = /^[ \t]*cd[ \t]+(?:'([^'\n]*)'|"([^"$`\\\n]*)"|([^\s'"$`\\;&|<>()]+))[ \t]*(?:&&|;)/;

function leadingCd(command: string, cwd: string): string | undefined {
  const match = LEADING_CD.exec(command);
  let dir = match?.[1] ?? match?.[2] ?? match?.[3];
  if (!dir) return undefined;
  const home = process.env.HOME ?? "";
  if (match?.[3] !== undefined && home && (dir === "~" || dir.startsWith("~/"))) dir = home + dir.slice(1);
  return isAbsolute(dir) ? dir : resolve(cwd, dir);
}

/** Whether the file at `path` names a pin variable, as direnv could load it. A missing file,
 * or one that is not a regular file (a `.env` directory), does not; one too large or unreadable
 * does. */
function fileNamesPin(path: string): boolean {
  let size: number;
  try {
    const stat = statSync(path);
    if (!stat.isFile()) return false;
    size = stat.size;
  } catch (error) {
    const code = (error as { code?: unknown }).code;
    return code !== "ENOENT" && code !== "ENOTDIR";
  }
  if (size > MAX_DIRENV_BYTES) return true;
  try {
    return namesPin(readFileSync(path, "utf8"));
  } catch {
    return true;
  }
}

/** Whether a direnv file that could load for `command` run in `cwd` names a pin variable. */
export function direnvNamesPin(command: string, cwd: string): boolean {
  const seen = new Set<string>();
  const cd = leadingCd(command, cwd);
  for (const start of cd ? [cwd, cd] : [cwd]) {
    for (let dir = resolve(start); !seen.has(dir); dir = dirname(dir)) {
      seen.add(dir);
      if (fileNamesPin(join(dir, ".envrc")) || fileNamesPin(join(dir, ".env"))) return true;
    }
  }
  return false;
}

// The mark (R4). A command that names FR_HARNESS or FR_HARNESS_FR may change the pin in omp's
// kept shell, so after it the session's calls carry the prefix until one of them, started after
// every naming call ended, has run to its end: that call restored both values in the kept shell.
// omp reports a call that ran with a `tool_result` and then `tool_execution_end`, a denied one
// with `tool_execution_end` alone, and a call it moved to the background with a `tool_result`
// whose details carry no integer `trace.status` and no end after it (measured, omp 19.9.1).

type Session = {
  marked: boolean;
  /** The order number of the last naming call that ran. */
  lastNamed: number;
  /** Naming calls that may still run, or are running. */
  open: Set<Call>;
};

/** One bash call that is not omp's own command, from its tool_call to its tool_execution_end. */
export type Call = { session: Session; order: number; naming: boolean; restoring: boolean; ran: boolean };

/** At most this many calls are followed at once; the oldest is dropped first. A dropped naming
 * call stays open, which only keeps the prefix. */
export const MAX_CALLS = 256;

/** Whether `details` say the call ran to its end: an integer `trace.status`, whatever it is. */
function endedRun(details: unknown): boolean {
  const trace = details && typeof details === "object" ? (details as { trace?: unknown }).trace : undefined;
  const status = trace && typeof trace === "object" ? (trace as { status?: unknown }).status : undefined;
  return Number.isInteger(status);
}

/** The mark of each session, keyed by session id ("" for calls with no readable id). */
export class PinMarks {
  #order = 0;
  #sessions = new Map<string, Session>();
  #calls = new Map<string, Call>();

  #session(key: string): Session {
    let session = this.#sessions.get(key);
    if (!session) {
      session = { marked: false, lastNamed: 0, open: new Set() };
      this.#sessions.set(key, session);
    }
    return session;
  }

  /** A bash call's tool_call, before any await: a naming call joins its session's open naming
   * calls at once, so a call that omp checks beside it is prefixed. `command` is the text
   * after a copied prefix is off. A call with no id stays open: nothing can end it. */
  begin(key: string, id: string | undefined, command: string): Call {
    const call: Call = { session: this.#session(key), order: ++this.#order, naming: namesPin(command), restoring: false, ran: false };
    if (call.naming) call.session.open.add(call);
    if (id !== undefined) {
      this.#calls.set(id, call);
      if (this.#calls.size > MAX_CALLS) this.#calls.delete(this.#calls.keys().next().value as string);
    }
    return call;
  }

  /** Whether the allowed `call` goes out prefixed. `fallback` says the shell environment cannot
   * be told to hold the pin (items 1 and 2). The call is judged without its own entry. */
  prefixed(call: Call, fallback: boolean): boolean {
    const others = [...call.session.open].some((open) => open !== call);
    const prefixed = fallback || call.session.marked || others;
    // Started while no naming call is open: its end restores the pin, if it still counts then.
    call.restoring = prefixed && !call.naming && !others;
    return prefixed;
  }

  /** A call the gates blocked: it never runs. */
  blocked(call: Call, id: string | undefined): void {
    call.session.open.delete(call);
    if (id !== undefined) this.#calls.delete(id);
  }

  /** A bash call's tool_result. */
  result(id: string, details: unknown): void {
    const call = this.#calls.get(id);
    if (!call) return;
    call.ran = true;
    const { session } = call;
    if (call.naming) {
      session.marked = true;
      session.lastNamed = Math.max(session.lastNamed, call.order);
      if (endedRun(details)) session.open.delete(call);
    } else if (call.restoring && endedRun(details) && call.order > session.lastNamed && session.open.size === 0) {
      session.marked = false;
    }
  }

  /** A bash call's tool_execution_end: a naming call that had no tool_result never ran. */
  end(id: string): void {
    const call = this.#calls.get(id);
    if (!call) return;
    this.#calls.delete(id);
    if (!call.ran) call.session.open.delete(call);
  }

  /** An allowed `!` command of the operator. omp reports no end for it, so one that names a
   * variable counts as ended at once, after every call seen so far. */
  userRan(key: string, command: string): void {
    if (!namesPin(command)) return;
    const session = this.#session(key);
    session.marked = true;
    session.lastNamed = ++this.#order;
  }
}
