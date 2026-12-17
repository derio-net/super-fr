// Which workspace a session is bound to, read from the session index fr writes
// (`fr.isolation.sessions`, gh#500): `${FR_SESSIONS_DIR:-$HOME/.cache/fr/sessions}/<session-id>.json`.
// It is read the way plugins/super-fr/hooks/fr-run-idle-guard.sh reads it: keyed on `worktree`
// ALONE (the file's `harness` vocabulary is not this module's to settle), and only when that
// worktree is a directory that still exists.
//
// Why an adapter needs it (super-fr#2041): a session's own directory is not where its work is
// when the harness keeps the session in the base clone. omp's `bash` never moves the session
// directory, and fr's shell gate forbids working in the base clone, so on omp the session's cwd
// is the base clone on the default branch, where no run lives. The binding names the workspace.
//
// Never throws: a missing, unreadable or malformed index is no binding.
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";

/** The session index directory, or undefined when neither FR_SESSIONS_DIR nor HOME is set. */
export function sessionsDir(env: NodeJS.ProcessEnv = process.env): string | undefined {
  const override = env.FR_SESSIONS_DIR;
  if (typeof override === "string" && override !== "") return override;
  const home = env.HOME;
  return typeof home === "string" && home !== "" ? join(home, ".cache", "fr", "sessions") : undefined;
}

/** A session id that names one file of the index: never empty, a path, `.` or `..`
 * (`fr.isolation.sessions.session_index_path`'s own rule). */
export function indexableSession(sessionID: string): boolean {
  return sessionID !== "" && !sessionID.includes("/") && sessionID !== "." && sessionID !== "..";
}

/** The worktree `sessionID` is bound to, or undefined: no index, an index that does not parse
 * to an object with a non-empty string `worktree`, or a worktree that is not a directory. */
export function boundWorktree(sessionID: string, env: NodeJS.ProcessEnv = process.env): string | undefined {
  try {
    if (!indexableSession(sessionID)) return undefined;
    const dir = sessionsDir(env);
    if (!dir) return undefined;
    const index: unknown = JSON.parse(readFileSync(join(dir, `${sessionID}.json`), "utf8"));
    if (typeof index !== "object" || index === null || Array.isArray(index)) return undefined;
    const worktree = (index as Record<string, unknown>).worktree;
    if (typeof worktree !== "string" || worktree === "") return undefined;
    return statSync(worktree).isDirectory() ? worktree : undefined;
  } catch {
    return undefined;
  }
}
