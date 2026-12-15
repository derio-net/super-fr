// Session bind/unbind's decision half (spec 2026-10-20-opencode-2-support R11; spec
// 2026-12-15-omp-harness R4): which completed shell command binds, and the `fr` argv for a
// bind and an unbind. The bash hooks are plugins/super-fr/hooks/fr-session-bind.sh and
// fr-session-unbind.sh, whose argv a test compares this with.
//
// A shell command whose first line is `fr isolation up|exec` or `fr run start` (after an
// optional leading `cd <dir> &&|;`, env assignments and `uv run`) binds the session through
// `fr isolation attach`; a session that ends detaches. Which events those are, the child
// rule and running the argv are each adapter's.
import { realpathSync, statSync } from "node:fs";
import { isAbsolute, resolve } from "node:path";

import type { RunAnswer } from "./spawn";
import { commandFirstLine, stripCommandPrefix, type ShellOptions } from "./guard";
import { runFr } from "./fr";

export const DEFAULT_BIND_TIMEOUT_MS = 20_000;

const S = "[ \\t\\n\\v\\f\\r]";
const CD = new RegExp(`^${S}*cd${S}+("([^"]+)"|'([^']+)'|([^ \\t\\n\\v\\f\\r;&|]+))${S}*(&&|;)${S}*(.*)$`);
const ISOLATION_VERB = new RegExp(`^${S}*fr${S}+isolation${S}+(up|exec)(${S}|$)`);
const RUN_START = new RegExp(`^${S}*fr${S}+run${S}+start(${S}|$)`);
// Greedy `.*` first, as sed's is: the LAST `--branch` on the line wins.
const BRANCH = new RegExp(`.*--branch(=|${S}+)("([^"]+)"|'([^']+)'|([^ \\t\\n\\v\\f\\r]+))`);

/** `fr <args>` in `cwd`. */
export type FrRunner = (args: string[], cwd: string) => Promise<RunAnswer>;

/** The default runner: the trusted `fr`, bounded. Never rejects. */
export function bindRunner(timeoutMs: number = DEFAULT_BIND_TIMEOUT_MS): FrRunner {
  return (args, cwd) => runFr(args, { cwd, timeoutMs });
}

function realDir(path: string): string | undefined {
  try {
    return statSync(path).isDirectory() ? realpathSync(path) : undefined;
  } catch {
    return undefined;
  }
}

/** Whether a shell command's first line could bind at all: pure command text
 * (an optional leading `cd`, then `fr isolation up|exec` / `fr run start`),
 * no filesystem and no session. The cheap check before any session lookup. */
export function canBind(command: string, options: ShellOptions = {}): boolean {
  let first = commandFirstLine(command, options);
  const cd = CD.exec(first);
  if (cd) first = cd[6] ?? "";
  first = stripCommandPrefix(first);
  return ISOLATION_VERB.test(first) || RUN_START.test(first);
}

/** The argv `fr` gets for one completed shell command, or undefined. Pure. */
export function bindArgs(
  command: string,
  cwd: string,
  sessionID: string,
  harness: string,
  home = process.env.HOME ?? "",
  options: ShellOptions = {}
): string[] | undefined {
  let first = commandFirstLine(command, options);
  let repo = cwd;
  const cd = CD.exec(first);
  if (cd) {
    let target = (cd[2] ?? "") + (cd[3] ?? "") + (cd[4] ?? "");
    if (target.startsWith("~")) target = home + target.slice(1);
    const landed = realDir(isAbsolute(target) ? target : resolve(cwd, target));
    if (!landed || realDir(cwd) === undefined) return undefined;
    repo = landed;
    first = cd[6] ?? "";
  }
  first = stripCommandPrefix(first);
  let verb = ISOLATION_VERB.exec(first)?.[1];
  if (!verb && RUN_START.test(first)) verb = "up";
  if (!verb) return undefined;
  const b = BRANCH.exec(first);
  const branch = b ? (b[3] ?? "") + (b[4] ?? "") + (b[5] ?? "") : "";
  return [
    "isolation",
    "attach",
    "--session",
    sessionID,
    "--repo",
    repo,
    ...(branch ? ["--branch", branch] : []),
    "--harness",
    harness,
  ];
}

/** The argv that detaches `sessionID` wherever it is bound (isolation_cmd.py detach). */
export function unbindArgs(sessionID: string): string[] {
  return ["isolation", "detach", "--session", sessionID];
}
