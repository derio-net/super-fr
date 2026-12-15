// The pipeline sentinel: "an fr pipeline is active for this session in this
// repo" — the OpenCode 2 port of plugins/super-fr/hooks/fr-pipeline-sentinel.sh
// (spec 2026-10-20-opencode-2-support R10), plus the lock every sentinel writer
// shares (lib/fr-isolation-decision.sh `fr_sentinel_lock`; in Python
// `fr.isolation.types._sentinel_lock`).
//
// (Its parity marker is on the adapter that runs it: the OpenCode plugin's index.ts.)
//
// The FILE is a contract with three other readers — the bash guard, `fr
// isolation attach` (stamp_sentinel_workspace) and `fr isolation down`
// (clear_*_sentinels) — so it is written in exactly the bash writer's shape:
// `{repo_root, skill, started_at}` plus `workspaces` only when a live entry is
// carried. tests/unit/test_sentinel_lifecycle.py asserts the key set against
// the Python reader so the two cannot drift.
//
// Keyed by the ROOT session when a child completes a pipeline skill and the
// ancestor walk reached a root (spec 2026-12-01-opencode-child-guard R7, R7a:
// only a root is ever bound, so only a root-keyed file is stamped by `fr isolation
// up`/`attach` and cleared by `down`); an incomplete walk keys the child itself.
// R7b: a child in another repo's base clone re-points the root's sentinel.
//
// NEVER THROWS. This runs after a skill call completed; an exception out of it
// would be this plugin breaking the session it protects.
import { existsSync, mkdirSync, opendirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { git } from "./git";
import type { Ancestry, WalkStop } from "./session-dir";

const PIPELINE_SKILLS = new Set(["fr-goal", "fr-brainstorming", "fr-execute"]);
const GC_AGE_MS = 48 * 3600 * 1000;
/** A lock with no readable owner is abandoned only once clearly stale. */
const OWNERLESS_LOCK_AGE_MS = 60 * 1000;

export function frHome(): string {
  return process.env.HOME || homedir();
}

export function sentinelDir(): string {
  return process.env.FR_SENTINEL_DIR || join(frHome(), ".cache", "fr", "sentinels");
}

export function sentinelPath(sessionID: string): string {
  return join(sentinelDir(), `${sessionID}.json`);
}

function isFile(path: string): boolean {
  try {
    return statSync(path).isFile();
  } catch {
    return false;
  }
}

/** The session whose sentinel judges a call of `id`: its own when that is a
 * file, else the nearest ancestor's (R1, R3); `undefined` when none holds one. */
export function armedSession(id: string, ancestors: readonly string[]): string | undefined {
  if (isFile(sentinelPath(id))) return id;
  return ancestors.find((ancestor) => isFile(sentinelPath(ancestor)));
}

/** True when the sentinel directory holds a `*.json` file; false on any error (R6). */
export function anySentinel(): boolean {
  let dir: ReturnType<typeof opendirSync> | undefined;
  try {
    dir = opendirSync(sentinelDir());
    // Stop at the first match: the shell hot path pays one entry, not the listing (p1-r2).
    for (let entry = dir.readSync(); entry !== null; entry = dir.readSync()) {
      if (entry.name.endsWith(".json")) return true;
    }
    return false;
  } catch {
    return false;
  } finally {
    try {
      dir?.closeSync();
    } catch {
      // already closed
    }
  }
}

/** The id the shell gate and the push guard judge a call of `id` with: its own
 * when armed; else, only while some sentinel exists, the nearest armed ancestor
 * (walked lazily through `ancestry`); else its own (they then allow). Never throws. */
export async function gatingSession(
  id: string,
  ancestry: (id: string) => Promise<Ancestry>
): Promise<string> {
  try {
    if (isFile(sentinelPath(id)) || !anySentinel()) return id;
    const walked = await ancestry(id);
    const armed = armedSession(id, walked.ancestors);
    if (armed) return armed;
    // Only here does a failed walk change a decision: say so (l-errors-r1).
    if (!walked.complete) {
      announceWalkStop(id, walked.stopped ?? "lookup", "its shell and push calls are judged without an ancestor's pipeline sentinel");
    }
    return id;
  } catch {
    return id;
  }
}

/** `globalThis` key for the once-per-session memory of announced walk stops. */
export const SHARED_ANNOUNCED = Symbol.for("super-fr.fr-opencode-plugin.sentinel.announced");

export function sharedAnnounced(): Set<string> {
  const slot = globalThis as Record<symbol, Set<string> | undefined>;
  return (slot[SHARED_ANNOUNCED] ??= new Set<string>());
}

const STOP_TEXT: Record<WalkStop, string> = {
  lookup: "a session lookup failed, timed out or answered about another session",
  cycle: "its parent links form a cycle",
  cap: "its parent chain is longer than 16 sessions",
};

/** One line on stderr per session and consequence: the walk fell short, so the
 * guards FAIL OPEN for it. An unannounced fail-open reads as a verified allow
 * (gh#1221's rule, warnIfGitUnresolved in index.ts). Never throws. */
export function announceWalkStop(id: string, stopped: WalkStop, consequence: string): void {
  try {
    const key = `${id}\u0000${consequence}`;
    const announced = sharedAnnounced();
    if (announced.has(key)) return;
    announced.add(key);
    console.error(
      `super-fr: could not read the parent chain of OpenCode session ${id} (${stopped}: ${STOP_TEXT[stopped]}); ` +
        `${consequence} — the guards FAIL OPEN for it. See spec 2026-12-01-opencode-child-guard.`
    );
  } catch {
    // never throws
  }
}

/** The cache-relative workspace entries a sentinel records — strings only. */
export function readWorkspaces(sentinel: string): string[] {
  try {
    const data = JSON.parse(readFileSync(sentinel, "utf-8")) as { workspaces?: unknown };
    if (!Array.isArray(data.workspaces)) return [];
    return data.workspaces.filter((w): w is string => typeof w === "string" && w !== "");
  } catch {
    return [];
  }
}

export function readRepoRoot(sentinel: string): string {
  try {
    const data = JSON.parse(readFileSync(sentinel, "utf-8")) as { repo_root?: unknown };
    return typeof data.repo_root === "string" ? data.repo_root : "";
  } catch {
    return "";
  }
}

// --- the shared lock -------------------------------------------------------
//
// `<sentinel>.lock/` (mkdir is atomic) holding `owner` = the holder's PID.
// Broken only when the holder is dead, or ownerless and older than 60s. A live
// holder is never broken. Release is owner-checked.
//
// The owner here is the OpenCode server's PID, shared by every handler in this
// process. That is sound only because every lock/act/unlock below is
// SYNCHRONOUS — no `await` between take and release — so two handlers in this
// process can never interleave inside one.

function sleepSync(ms: number): void {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

function pidAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    return (error as NodeJS.ErrnoException).code === "EPERM";
  }
}

function lockAbandoned(lock: string): boolean {
  let owner = "";
  try {
    owner = readFileSync(join(lock, "owner"), "utf-8").trim();
  } catch {
    owner = "";
  }
  if (/^[0-9]+$/.test(owner)) return !pidAlive(Number(owner));
  try {
    return Date.now() - statSync(lock).mtimeMs > OWNERLESS_LOCK_AGE_MS;
  } catch {
    return false;
  }
}

/** Take the lock; `maxAttempts` steps of 50ms. True when held. */
export function sentinelLock(sentinel: string, maxAttempts: number): boolean {
  const lock = `${sentinel}.lock`;
  for (let tries = 0; ; ) {
    try {
      mkdirSync(lock);
      try {
        writeFileSync(join(lock, "owner"), `${process.pid}\n`);
      } catch {
        // an ownerless lock ages out after 60s, as in the bash protocol
      }
      return true;
    } catch {
      // fall through
    }
    if (!existsSync(lock)) return false; // mkdir failed, and not because it exists
    if (lockAbandoned(lock)) {
      rmSync(join(lock, "owner"), { force: true });
      try {
        rmSync(lock, { recursive: false, force: true });
      } catch {
        // someone else broke it first
      }
      continue;
    }
    tries += 1;
    if (tries >= maxAttempts) return false;
    sleepSync(50);
  }
}

export function sentinelOwns(sentinel: string): boolean {
  try {
    return readFileSync(join(`${sentinel}.lock`, "owner"), "utf-8").trim() === String(process.pid);
  } catch {
    return false;
  }
}

export function sentinelUnlock(sentinel: string): void {
  if (!sentinelOwns(sentinel)) return;
  try {
    rmSync(join(`${sentinel}.lock`, "owner"), { force: true });
    rmSync(`${sentinel}.lock`, { recursive: true, force: true });
  } catch {
    // released enough: an ownerless lock ages out
  }
}

// --- the writer ------------------------------------------------------------

export type SkillCallEvent = {
  tool?: unknown;
  sessionID?: unknown;
  status?: unknown;
  input?: unknown;
};

/** The skill a V2 `skill` call names. Measured on OpenCode 2.0.32: the input is
 * `{id: "fr-goal"}`; the other spellings are kept as the bash hook keeps its. */
function skillName(input: unknown): string {
  if (!input || typeof input !== "object") return "";
  const args = input as Record<string, unknown>;
  for (const key of ["id", "name", "skill", "skill_name"]) {
    if (typeof args[key] === "string") return args[key] as string;
  }
  return "";
}

/** True for a completed `skill` call naming a pipeline skill — the only call the
 * writer acts on, so the only one worth an ancestry walk (p1-r1). */
export function isPipelineSkillCall(event: SkillCallEvent | null | undefined): boolean {
  return !!event && event.tool === "skill" && event.status === "completed" && isPipelineSkill(skillName(event.input));
}

function isPipelineSkill(skill: string): boolean {
  const bare = skill.includes(":") ? skill.slice(skill.lastIndexOf(":") + 1) : skill;
  return PIPELINE_SKILLS.has(bare);
}

function isDir(path: string): boolean {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
}

function gc(dir: string): void {
  const now = Date.now();
  let names: string[] = [];
  try {
    names = readdirSync(dir);
  } catch {
    return;
  }
  for (const name of names) {
    const path = join(dir, name);
    let stat: ReturnType<typeof statSync>;
    try {
      stat = statSync(path);
    } catch {
      continue;
    }
    if (now - stat.mtimeMs <= GC_AGE_MS) continue;
    if (name.endsWith(".json") && stat.isFile()) {
      // A parked pipeline (a workspace it lists still exists) is kept.
      const keep = readWorkspaces(path).some((ws) => isDir(join(frHome(), ".cache", "fr", ws)));
      if (!keep) rmSync(path, { force: true });
    } else if (name.endsWith(".json.lock") && stat.isDirectory()) {
      rmSync(path, { recursive: true, force: true });
    }
  }
}

/** `execute.after` for a completed `skill` call in `cwd`. `key` names the
 * sentinel file (default: the event's session). Never throws. */
export function writePipelineSentinel(event: SkillCallEvent | null | undefined, cwd: string, key?: string): void {
  try {
    if (!event || event.tool !== "skill" || event.status !== "completed") return;
    const skill = skillName(event.input);
    if (!isPipelineSkill(skill)) return;
    const sessionID = event.sessionID;
    if (typeof sessionID !== "string" || sessionID === "" || !cwd) return;

    // Pipeline skills only matter inside a repo; a non-git cwd is a no-op.
    const repoRoot = git(cwd, "rev-parse", "--show-toplevel") ?? "";
    if (!repoRoot) return;
    // A linked worktree (.git is a file) IS the isolation workspace: only the
    // base repo gets a sentinel.
    if (!isDir(join(repoRoot, ".git"))) return;

    const dir = sentinelDir();
    mkdirSync(dir, { recursive: true });
    gc(dir);

    // The file is named by `key` (a child's ROOT session, R7) or the event's own id.
    const sentinel = join(dir, `${key || sessionID}.json`);
    // The bash writer waits up to ~60s and then writes anyway; this one runs in
    // the OpenCode server and waits ~1s — the outcome (arm the pipeline) is the
    // same, without stalling every session the server holds.
    sentinelLock(sentinel, 20);
    try {
      // Carry the LIVE stamp across a reload (fr-goal → fr-brainstorming): same
      // repo_root, and the entry's directory still exists.
      const carried =
        existsSync(sentinel) && readRepoRoot(sentinel) === repoRoot
          ? readWorkspaces(sentinel).filter((ws) => isDir(join(frHome(), ".cache", "fr", ws)))
          : [];
      const body: Record<string, unknown> = {
        repo_root: repoRoot,
        skill,
        started_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
      };
      if (carried.length > 0) body.workspaces = carried;
      // tmp + rename: the guard reads this on every shell call, and a
      // half-written sentinel parses as no repo_root — an unguarded command.
      const tmp = `${sentinel}.tmp.${process.pid}`;
      try {
        writeFileSync(tmp, `${JSON.stringify(body)}\n`);
        renameSync(tmp, sentinel);
      } catch {
        rmSync(tmp, { force: true });
      }
    } finally {
      sentinelUnlock(sentinel);
    }
  } catch {
    // Fail open, always. See the header.
  }
}
