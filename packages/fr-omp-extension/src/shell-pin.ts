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
//      target of a leading literal `cd <dir> &&` up, both by their real path, as omp does. Only
//      regular files count (links followed).
//   3. The session is not marked, and no other naming call is open (`PinMarks`, below).
//
// This module knows no omp event type: index.ts reads the events and tells it what happened.
import { readFileSync, realpathSync, statSync } from "node:fs";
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

/** The word after a leading `cd`, read as omp 19.9.1 reads it (measured in its bundle): quoted
 * parts and escapes join into one word, and a word the shell would expand (`$`, a backtick, an
 * unquoted glob or brace) is none, because omp then runs the call in the session's directory. */
function cdWord(command: string): string | undefined {
  const start = /^\s*cd[ \t]+/.exec(command);
  if (!start) return undefined;
  let word = "";
  let quote = "";
  for (let i = start[0].length; i < command.length; i += 1) {
    const char = command[i] as string;
    if (quote === "'") {
      if (char === "'") quote = "";
      else word += char;
    } else if (char === "\\") {
      const next = command[i + 1];
      if (next === undefined || next === "\n" || next === "\r") return undefined;
      if (quote && !'"\\$`'.includes(next)) word += char;
      word += next;
      i += 1;
    } else if (char === "$" || char === "`") {
      return undefined;
    } else if (char === '"') {
      quote = quote ? "" : '"';
    } else if (quote) {
      word += char;
    } else if (char === "'") {
      quote = char;
    } else if ("()*?[]{}".includes(char)) {
      return undefined;
    } else if (/[\s;&|<>]/.test(char)) {
      return /^[ \t]*(?:&&|;)/.test(command.slice(i)) ? word || undefined : undefined;
    } else {
      word += char;
    }
  }
  return undefined;
}

function leadingCd(command: string, cwd: string): string | undefined {
  let dir = cdWord(command);
  if (dir === undefined) return undefined;
  const home = process.env.HOME ?? "";
  if (home && (dir === "~" || dir.startsWith("~/"))) dir = home + dir.slice(1);
  return isAbsolute(dir) ? dir : resolve(cwd, dir);
}

/** The real path of `dir`; undefined when it does not exist (no call runs there); null when it
 * cannot be told. */
function realDir(dir: string): string | undefined | null {
  try {
    return realpathSync(dir);
  } catch (error) {
    return missing(error) ? undefined : null;
  }
}

function missing(error: unknown): boolean {
  const code = (error as { code?: unknown }).code;
  return code === "ENOENT" || code === "ENOTDIR";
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
    return !missing(error);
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
    const real = realDir(start);
    if (real === null) return true;
    if (real === undefined) continue;
    for (let dir = real; !seen.has(dir); dir = dirname(dir)) {
      seen.add(dir);
      if (fileNamesPin(join(dir, ".envrc")) || fileNamesPin(join(dir, ".env"))) return true;
    }
  }
  return false;
}

// The mark (R4). A command that names FR_HARNESS or FR_HARNESS_FR may change the pin in omp's
// kept shell, so after it the session's calls carry the prefix until one of them, started after
// every naming call ended, has run to its end: that call restored both values in the kept shell.
// What omp 19.9.1 reports (measured):
//   - a call that ran: `tool_result`, then `tool_execution_end`; a denied one: the latter alone;
//   - `details` of a finished call: `wallTimeMs`, `exitCode` when it is not 0, and `trace.status`
//     only while its shell visualization is on; none of them for an aborted call;
//   - `details.async.state` "running" for a call moved to the background, also shortly before a
//     time limit; an `async-result` message names its job once it ended, and what it exported
//     stays in the kept shell even when it timed out;
//   - `details.service` for a call with a `name`: a process of its own, as a PTY call is;
//   - the note `[shell busy; state not kept]` for a call whose changes were dropped.

type Session = {
  marked: boolean;
  /** The order number of the last naming call that ran. */
  lastNamed: number;
  /** Naming calls that may still run, or are running. */
  open: Set<Call>;
};

/** One bash call that is not omp's own command, from its tool_call to its tool_execution_end. */
export type Call = {
  session: Session;
  order: number;
  naming: boolean;
  /** Its end restores the pin in the kept shell. */
  restoring: boolean;
  ran: boolean;
  /** The background job it became. */
  job?: string;
};

/** What a bash `tool_result` says, as omp sends it; every field is read defensively. */
export type BashResult = { details?: unknown; content?: unknown; isError?: unknown };

/** At most this many calls are followed at once; the oldest is dropped first. A dropped naming
 * call stays open, which only keeps the prefix. */
export const MAX_CALLS = 256;

type Details = { async?: unknown; service?: unknown; timedOut?: unknown; wallTimeMs?: unknown; exitCode?: unknown; trace?: unknown };

function fields(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

/** Whether the call ran to its end in the session's own shell, and its changes were kept. Not
 * told: no. */
function keptItsChanges({ details, content, isError }: BashResult): boolean {
  const { async: job, service, timedOut, wallTimeMs, exitCode, trace }: Details = fields(details);
  if (job || service || timedOut) return false;
  if (JSON.stringify(content ?? "").includes("state not kept")) return false;
  return Number.isInteger(fields(trace).status) || Number.isInteger(exitCode) || (isError === false && typeof wallTimeMs === "number");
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
   * be told to hold the pin (items 1 and 2). The call is judged without its own entry. A call in
   * a process of its own (a PTY) is prefixed like any other, but restores nothing. */
  prefixed(call: Call, fallback: boolean, ownProcess = false): boolean {
    const others = [...call.session.open].some((open) => open !== call);
    const prefixed = fallback || call.session.marked || others;
    // Started while no naming call is open: its end restores the pin, if it still counts then.
    call.restoring = prefixed && !call.naming && !others && !ownProcess;
    return prefixed;
  }

  /** A call the gates blocked: it never runs. */
  blocked(call: Call, id: string | undefined): void {
    call.session.open.delete(call);
    if (id !== undefined) this.#calls.delete(id);
  }

  /** A bash call's tool_result. */
  result(id: string, result: BashResult): void {
    const call = this.#calls.get(id);
    if (!call) return;
    const { session } = call;
    const details = fields(result.details);
    // A service works on a copy of the shell's state: one that names a variable changes nothing.
    if (call.naming && !details.service) {
      call.ran = true;
      session.marked = true;
      session.lastNamed = Math.max(session.lastNamed, call.order);
      const job = fields(details.async);
      if (job.state !== "running") session.open.delete(call);
      else if (typeof job.jobId === "string") call.job = job.jobId;
    } else if (call.restoring && keptItsChanges(result) && call.order > session.lastNamed && session.open.size === 0) {
      session.marked = false;
    }
  }

  /** Background jobs of the session `key` ended: a naming call that became one has ended. */
  jobsEnded(key: string, jobs: readonly unknown[]): void {
    const session = this.#sessions.get(key);
    if (!session) return;
    for (const call of session.open) {
      if (call.job !== undefined && jobs.includes(call.job)) session.open.delete(call);
    }
  }

  /** A bash call's tool_execution_end: a naming call that had no tool_result never ran
   * (a service's is forgotten the same way). */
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
