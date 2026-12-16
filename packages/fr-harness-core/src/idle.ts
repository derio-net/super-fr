// The idle guard's decision half — spec 2026-09-20-unit-record-unification §4.G, the artifact
// half of gh#518 (spec 2026-12-15-omp-harness R4): an fr run that is ADVANCEABLE WITH NOBODY
// WORKING ON IT should not just sit there because a turn ended on a report.
//
// WHETHER a run is idle is `fr run check --idle`'s verdict (`fr.run.liveness.is_idle`,
// Python) and nobody else's. This module asks it, reads the answer, keeps the once-per-position
// memory and words the nudge; it holds no opinion about a run, and a test greps it to keep it
// that way. When a turn ended, and how the nudge reaches the session (a prompt, a refused
// stop), are each adapter's.
//
//   - SILENT on anything but a clean, parsed "idle": exit code 3 AND a JSON
//     object with `idle === true` AND string `position` + `next_command`.
//     fr missing, erroring, refusing (exit 2: the migration refusal, or an fr
//     too old to know `--idle`), hanging, or printing garbage — all silence.
//   - AT MOST ONCE PER RUN POSITION per session — the loop breaker. If
//     `advance` keeps failing, or the model keeps stopping, a nudge that
//     repeats is a trap. Remembered BEFORE sending, so a broken endpoint cannot
//     become a retry loop either. The check-and-set has no `await` between them,
//     so two copies racing on the same turn end cannot both pass it.
import { runFr } from "./fr";

export type FrAnswer = { code: number | null; stdout: string };

/** `fr run check --idle --format json` in `cwd`. */
export type IdleCheck = (cwd: string) => Promise<FrAnswer>;

export const DEFAULT_IDLE_TIMEOUT_MS = 20_000;

/** The default check: the trusted `fr`, bounded. */
export function idleCheck(timeoutMs: number = DEFAULT_IDLE_TIMEOUT_MS): IdleCheck {
  return async (cwd) => {
    const { code, stdout } = await runFr(["run", "check", "--idle", "--format", "json"], { cwd, timeoutMs });
    return { code, stdout };
  };
}

export type IdleVerdict = { position: string; nextCommand: string; run: string; detail: string };

/** fr's answer, only when it is a clean "idle"; undefined otherwise. */
export function parseIdleVerdict(answer: FrAnswer): IdleVerdict | undefined {
  if (answer.code !== 3) return undefined;
  let body: unknown;
  try {
    body = JSON.parse(answer.stdout);
  } catch {
    return undefined;
  }
  if (typeof body !== "object" || body === null || Array.isArray(body)) return undefined;
  const fields = body as Record<string, unknown>;
  if (fields.idle !== true) return undefined;
  const { position, next_command: nextCommand } = fields;
  if (typeof position !== "string" || position === "") return undefined;
  if (typeof nextCommand !== "string" || nextCommand === "") return undefined;
  return {
    position,
    nextCommand,
    run: typeof fields.run === "string" ? fields.run : "this run",
    detail: typeof fields.detail === "string" ? fields.detail : "",
  };
}

/** The once-per-position rule: true, and remembered at once, the first time `sessionID` is
 * seen at `position`; false while the position has not moved. */
export function firstAtPosition(actedOn: Map<string, string>, sessionID: string, position: string): boolean {
  if (actedOn.get(sessionID) === position) return false;
  actedOn.set(sessionID, position);
  return true;
}

/** The nudge a session is sent for an idle run. `where` names the directory to run the next
 * command in, for an adapter whose session sits elsewhere (omp's sits in the base clone, as
 * the Claude Code hook's orchestrator does; super-fr#2041). */
export function idleNudge(verdict: IdleVerdict, where?: string): string {
  const place = where ? `, in ${where},` : "";
  return (
    `fr run ${verdict.run} is idle — ${verdict.detail} (gh#518). Nothing is ` +
    `blocking it: run \`${verdict.nextCommand}\` now${place} and act on what it prints — ` +
    "a dispatch brief means dispatch that unit, then report. If you stopped on " +
    "purpose (the operator asked, or you are waiting on something fr cannot " +
    "see), say so and stop: this nudge is sent once per run position."
  );
}

/** One turn end in `cwd`: the nudge to send, or undefined (not idle, or already nudged at
 * this position). Asks fr exactly once. With `nameDirectory`, the nudge says to run the next
 * command in `cwd`. */
export async function idleNudgeFor(
  check: IdleCheck,
  cwd: string,
  actedOn: Map<string, string>,
  sessionID: string,
  nameDirectory = false
): Promise<string | undefined> {
  const verdict = parseIdleVerdict(await check(cwd));
  if (!verdict || !firstAtPosition(actedOn, sessionID, verdict.position)) return undefined;
  return idleNudge(verdict, nameDirectory ? cwd : undefined);
}
