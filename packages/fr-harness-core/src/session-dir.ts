// What the handlers read off a session's info — shared, so nag, bind, claim and
// idle all ask the same question the same way (consumer-delivery R4-R7). Moved out of
// the OpenCode plugin's session.ts into the core (spec 2026-12-15-omp-harness R4): the
// lookups that produce these values stay with each harness's adapter.

export type SessionInfo = { id?: unknown; parentID?: unknown; location?: { directory?: unknown } | null };

/** Where fr is asked: the session's own `location.directory` (gh#1371 — a
 * session can live in another checkout than the plugin), else `fallback`. */
export function sessionDirectory(info: SessionInfo, fallback: string): string {
  const directory = info.location?.directory;
  return typeof directory === "string" && directory !== "" ? directory : fallback;
}

/** Why a walk stopped short of a root: a lookup that failed, timed out or
 * answered wrongly; a parent link seen twice; or the hop cap. */
export type WalkStop = "lookup" | "cycle" | "cap";

/** A walk's result. `stopped` is set exactly when `complete` is false. */
export type Ancestry = { ancestors: string[]; complete: boolean; stopped?: WalkStop };
