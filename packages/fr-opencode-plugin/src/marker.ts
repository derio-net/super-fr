// Shared marker-resolution logic: given a file path, walk up to the nearest
// existing ancestor directory, resolve the git toplevel, decide whether the
// repo is "fr-enabled", and check for a valid .fr-isolation marker or
// .fr/isolation-allow escape (`.fr-isolation-allow` is its fallback before fr 9.2, S1 R8,
// R13; spec 2026-11-28-s1-followups R7).
// Extracted so both the deny path and any future
// caller (e.g. a status/debug tool) share one source of truth — mirrors
// fr-isolation-required.sh's own separation between marker lookup and the
// PreToolUse deny decision.
//
// Every probe here is BOUNDED and resolved, never a bare spawn on the edit
// path (gh#1221): git comes from ./git (one explicit binary, SIGKILL on
// timeout), and the directory/name checks are Node syscalls rather than `pwd`/
// `bash` subprocesses that could stall the server for the whole session.
//
// FAIL-OPEN, DELIBERATELY. When git cannot be resolved or times out, this
// resolution has no verdict — `toplevel` is null and the caller allows the
// edit. That is exactly what the bash guard does when git is unreachable (its
// `_fr_toplevel_of` returns non-zero and the edit decision allows), so the two
// engines agree. It is a recorded choice, not the accident it was: an edit gate
// that guessed "deny" on unknown filesystem state would block work in repos it
// knows nothing about, and it is a discipline backstop, not a security
// boundary. `setup` warns once at load when git is missing, so the fail-open
// state is visible rather than silent.
import { existsSync, readFileSync, readdirSync, realpathSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { resolveFr } from "./fr";
import { git } from "./git";
import { runSync } from "./spawn";

export interface MarkerResolution {
  /** Absolute, symlink-resolved git toplevel of the target file's repo. */
  toplevel: string | null;
  /** Whether the repo has a devcontainer profile or a plans dir (fr-enabled). */
  frEnabled: boolean;
  /** True if a valid isolation marker allows edits at this toplevel. */
  hasValidMarker: boolean;
  /**
   * True when the toplevel is where the placement itself keeps artifacts: the repo's own
   * quiet `fr` worktree, or a stealth tracking clone (review pr1431-r6). Allowed.
   */
  placementTarget?: boolean;
  /**
   * Set when a worktree-mode marker records a branch and HEAD is a different
   * branch (gh#553) — the marker is then invalid, and the deny names both.
   */
  drift?: BranchDrift;
}

export interface BranchDrift {
  marker: string;
  head: string;
}

function realpath(path: string): string {
  try {
    return realpathSync(path);
  } catch {
    return path;
  }
}

function nearestExistingAncestor(path: string): string | null {
  let dir = dirname(path);
  while (!existsSync(dir) && dir !== "/" && dir !== ".") {
    dir = dirname(dir);
  }
  return existsSync(dir) ? dir : null;
}

function gitToplevel(dir: string): string | null {
  const out = git(dir, "rev-parse", "--show-toplevel");
  return out ? realpath(out) : null;
}

/** Bound for the one `fr settings paths --json --no-create` per toplevel. */
const FR_PATHS_TIMEOUT_MS = 5_000;

/** The keys of `fr settings paths --json` this plugin reads (spec 2026-11-04
 * repo-feature-settings R1: one resolver names every artifact directory). */
export interface FrPaths {
  placement?: string;
  plansDir?: string;
  acceptanceDir?: string;
}

const pathsCache = new Map<string, FrPaths | null>();

/** Test seam: forget what `fr` answered. */
export function resetFrPaths(): void {
  pathsCache.clear();
  announcedMissingFr = false;
}

function stringKey(doc: Record<string, unknown>, key: string): string | undefined {
  const value = doc[key];
  return typeof value === "string" && value !== "" ? value : undefined;
}

/**
 * What `fr settings paths --json --no-create` says about this toplevel, cached per
 * toplevel (a failure is cached too: a hung or missing `fr` must not cost every edit its
 * timeout). `--no-create` keeps it read-only: a hook never creates the quiet `fr` branch
 * or worktree (review p6-r4). It runs with FR_REPO_ROOT set to *toplevel*, never an
 * inherited one naming another repo (review p6-r9). `null` when `fr` is absent, fails,
 * or answers something that is not a JSON object: the caller then falls back to the
 * direct checks, never to "no".
 */
export function frPaths(toplevel: string): FrPaths | null {
  if (pathsCache.has(toplevel)) return pathsCache.get(toplevel) ?? null;
  let result: FrPaths | null = null;
  const fr = resolveFr();
  const out =
    fr === null
      ? { code: null, stdout: "" }
      : runSync(fr, ["settings", "paths", "--json", "--no-create"], {
          cwd: toplevel,
          timeoutMs: FR_PATHS_TIMEOUT_MS,
          env: { ...process.env, FR_REPO_ROOT: toplevel },
        });
  if (out.code === 0) {
    try {
      const doc = JSON.parse(out.stdout) as unknown;
      if (doc !== null && typeof doc === "object" && !Array.isArray(doc)) {
        const d = doc as Record<string, unknown>;
        result = {
          placement: stringKey(d, "FR_PLACEMENT"),
          plansDir: stringKey(d, "FR_PLANS_DIR"),
          acceptanceDir: stringKey(d, "FR_ACCEPTANCE_DIR"),
        };
      }
    } catch {
      result = null;
    }
  }
  pathsCache.set(toplevel, result);
  return result;
}

let announcedMissingFr = false;

/**
 * Say once, at load, that `fr` does not resolve: the artifact directories then come
 * from the checkout's own layout (the plans test) plus the direct quiet/stealth
 * detection, so the edit gate is not weakened, but a placement `fr` could name that
 * the direct checks cannot see is not consulted. Returns whether it warned.
 */
export function warnIfFrUnresolved(): boolean {
  if (announcedMissingFr) return false;
  if (resolveFr() !== null) return false;
  announcedMissingFr = true;
  // Also the one signal that bind, claim, idle, pin and nag stopped (review l-errors-r4):
  // each gets `runFr`'s no-fr answer and stays silent by design.
  console.error(
    "super-fr: no `fr` found on PATH (an fr reached only through a relative or empty PATH " +
      "entry is never run, super-fr#1429); fr-enabled detection falls back to the plans dir, a " +
      "devcontainer profile, the quiet switch on origin/fr and the workspace marker's placement, " +
      "and session binding, phase claims, the idle nudge, the fr pin and the acceptance nag are off. " +
      "Put fr's directory on PATH as an absolute path."
  );
  return true;
}

function isDir(path: string): boolean {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
}

/** A regular file (through a symlink, as the shell's `[ -f ]`). */
function isFile(path: string): boolean {
  try {
    return statSync(path).isFile();
  } catch {
    return false;
  }
}

/** The repository's common git dir, read from the filesystem (no subprocess): `.git` as
 * a dir, or a `gitdir:` file (a linked worktree), then its `commondir`. */
function commonDirOf(toplevel: string): string | null {
  const dot = join(toplevel, ".git");
  let gitDir: string;
  try {
    if (statSync(dot).isDirectory()) {
      gitDir = dot;
    } else {
      const line = readFileSync(dot, "utf-8").split("\n")[0] ?? "";
      if (!line.startsWith("gitdir: ")) return null;
      gitDir = resolve(toplevel, line.slice("gitdir: ".length).trim());
    }
  } catch {
    return null;
  }
  try {
    return resolve(gitDir, readFileSync(join(gitDir, "commondir"), "utf-8").split("\n")[0]?.trim() ?? "");
  } catch {
    return gitDir;
  }
}

/**
 * S1's transition ends at fr 9.2 (spec 2026-11-28-s1-followups R7-R9): from then on (every
 * 9.2 pre-release included) the old forms are no longer read — the old allowlist
 * `.fr-isolation-allow`, a placement from the old switch `origin/fr:settings.yaml`, the
 * note about two differing switches. The same line as `fr.config.transition.REFUSE_FROM`
 * and the shell library's `FR_REFUSE_FROM` (tests/unit/test_transition_gate.py keeps the
 * three equal).
 */
export const REFUSE_FROM = [9, 2] as const; // fr-refuse-from

const PACKAGE_NAME = "@derio-net/fr-opencode-plugin";
const MODULE_DIR = dirname(fileURLToPath(import.meta.url));
let versionDir = MODULE_DIR;

/** Where the release is read from: this module's directory, or *dir* (tests pin a side). */
export function setVersionDir(dir: string | undefined): void {
  versionDir = dir ?? MODULE_DIR;
}

function majorMinor(version: unknown): [number, number] | undefined {
  const m = typeof version === "string" ? /^\s*(\d+)\.(\d+)/.exec(version) : null;
  return m ? [Number(m[1]), Number(m[2])] : undefined;
}

/**
 * This plugin's release line: `VERSION` beside the module, which
 * scripts/deliver-opencode-plugin.sh writes into the delivered plugin; else, in the source
 * tree, this package's own package.json one directory up (never another package's).
 */
function releaseLine(dir: string): [number, number] | undefined {
  try {
    const line = majorMinor(readFileSync(join(dir, "VERSION"), "utf-8"));
    if (line) return line;
  } catch {
    // no VERSION: the source tree
  }
  try {
    const pkg = JSON.parse(readFileSync(join(dir, "..", "package.json"), "utf-8"));
    return pkg?.name === PACKAGE_NAME ? majorMinor(pkg.version) : undefined;
  } catch {
    return undefined;
  }
}

/** Whether S1's transition has ended: `FR_OLD_PATHS=refuse`, else this plugin's release is
 * at or above `REFUSE_FROM`; a release that cannot be read counts as ended. Bash:
 * `_fr_transition_ended`. */
export function transitionEnded(): boolean {
  if (process.env.FR_OLD_PATHS === "refuse") return true;
  const line = releaseLine(versionDir);
  if (!line) return true;
  return line[0] > REFUSE_FROM[0] || (line[0] === REFUSE_FROM[0] && line[1] >= REFUSE_FROM[1]);
}

/**
 * The quiet switch's locations, newest first (spec 2026-11-19-event-driven-a-la-carte S1
 * R5, R13): `.fr/settings.yaml` on `fr-config`, then the old root `settings.yaml` on `fr`.
 * The shell library's `FR_SWITCH_NEW` / `FR_SWITCH_OLD` are the same two, and
 * tests/unit/test_isolation_decision_core.py keeps them from drifting.
 */
export const SWITCH_LOCATIONS = [
  "refs/remotes/origin/fr-config:.fr/settings.yaml", // fr-switch-location
  "refs/remotes/origin/fr:settings.yaml", // fr-switch-location
] as const;

/** What a switch reads as when the two files differ: fr-enabled, never canonical quiet. */
const DIFFERING_SWITCHES = "placement: two switches that differ";

/** What an old-only switch that would be fr-enabled reads as past the end (R8): fr-enabled,
 * never canonical quiet. */
const OLD_SWITCH_ONLY = "placement: only the old switch";

/**
 * The switch's text: the file at `SWITCH_LOCATIONS[0]`, else (before fr 9.2 only) the one
 * at `[1]` (R13);
 * `undefined` when neither can be read. Two files that are both there and differ (by
 * blob, so byte for byte, as fr compares them, R6) read as a text `switchEnabled` calls
 * fr-enabled and `switchIsQuiet` never calls quiet (fail closed). Bash: `_fr_read_switch`.
 */
/** The sentence a deny appends when the two quiet switches differ (R6). Bash:
 * `FR_SWITCH_DIFFER_NOTE`, the same text. */
export const SWITCH_DIFFER_NOTE =
  "The two quiet switches (origin/fr-config:.fr/settings.yaml and origin/fr:settings.yaml) differ, " +
  "so this repo is gated: preview the move with `fr settings sync` (first), then bring the old copy " +
  "in step with `fr settings sync --yes --expect <tip>`, or, if neither matches, make the two " +
  "identical by hand.";

/** `SWITCH_DIFFER_NOTE` (with a leading space) when *toplevel*'s two switches differ, else "". */
export function switchDifferNote(toplevel: string): string {
  if (transitionEnded() || !switchRefMaybe(toplevel)) return ""; // no old copy past fr 9.2
  return readSwitch(toplevel) === DIFFERING_SWITCHES ? ` ${SWITCH_DIFFER_NOTE}` : "";
}

export function readSwitch(toplevel: string): string | undefined {
  const [fresh, old] = SWITCH_LOCATIONS.map((at) => git(toplevel, "rev-parse", "--verify", "--quiet", at));
  if (transitionEnded()) {
    // Past the end only the new switch decides the placement (R7). An old one alone keeps
    // the repo fr-enabled when it would be (it names quiet, or fails closed), but is never
    // quiet, so its worktrees are no write targets (R8); one naming no quiet is plain.
    if (fresh === undefined) {
      if (old === undefined) return undefined;
      const text = git(toplevel, "cat-file", "-p", old);
      return text !== undefined && switchEnabled(text) ? OLD_SWITCH_ONLY : text;
    }
    return git(toplevel, "cat-file", "-p", fresh);
  }
  if (fresh !== undefined && old !== undefined && fresh !== old) return DIFFERING_SWITCHES;
  const blob = fresh ?? old;
  return blob === undefined ? undefined : git(toplevel, "cat-file", "-p", blob);
}

/**
 * Whether `refs/remotes/origin/fr-config` or `refs/remotes/origin/fr` MAY exist, read from the filesystem with no
 * subprocess (review p6-r8): a loose ref, a `packed-refs` line, a reftable store (not
 * readable without git, so "maybe"), or a git dir that cannot be read. False only when
 * the filesystem says positively that it does not. The precondition that keeps a plain
 * repo's edit decision and nag from spawning git for the switch or `fr` at all (review
 * p6-r1); it never decides fr-enabled by itself. Bash: `fr_switch_ref_maybe`.
 */
export function switchRefMaybe(toplevel: string): boolean {
  const common = commonDirOf(toplevel);
  if (common === null || !isDir(common)) return true;
  if (existsSync(join(common, "refs", "remotes", "origin", "fr"))) return true;
  if (existsSync(join(common, "refs", "remotes", "origin", "fr-config"))) return true;
  if (isDir(join(common, "reftable"))) return true;
  try {
    return readFileSync(join(common, "packed-refs"), "utf-8")
      .split("\n")
      .map((line) => line.replace(/\r$/, ""))
      .some((line) => line.endsWith(" refs/remotes/origin/fr") || line.endsWith(" refs/remotes/origin/fr-config"));
  } catch {
    return false;
  }
}

/**
 * Whether a switch's `settings.yaml` makes the repo fr-enabled (review p6-r3): fr
 * accepts one spelling of `placement` only (`fr.placement.quiet.switch_spelling_problem`),
 * the line `placement: <value>` at column 0, unquoted, no comment, the only live line
 * naming placement. That line saying `quiet` is quiet; it saying `repo`, or no live
 * line naming placement (the default), is repo; ANYTHING else fails closed, as
 * fr-enabled. Bash: `_fr_switch_enabled`, line for line.
 */
export function switchEnabled(text: string): boolean {
  let live = 0;
  let canonical = "";
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\r$/, "");
    if (!line.includes("placement")) continue;
    if (line.replace(/^\s+/, "").startsWith("#")) continue;
    live += 1;
    if (line === "placement: quiet" || line === "placement: repo") canonical = line;
  }
  if (live === 0) return false;
  return !(live === 1 && canonical === "placement: repo");
}

/**
 * Whether the repo is on the quiet or stealth placement, found WITHOUT `fr`: the
 * marker records `placement` quiet or stealth, or the last fetched
 * switch (`readSwitch`: `fr-config`'s `.fr/settings.yaml`, else `fr`'s `settings.yaml`),
 * with an origin remote (R23), cannot be read
 * positively as `repo` (`switchEnabled`), read only when `switchRefMaybe` says the ref
 * may exist, so a plain repo spawns no git for it. The shell library's
 * `_fr_placement_enabled`, line for line.
 */
export function placementEnabled(toplevel: string): boolean {
  const marker = readMarker(toplevel);
  if (marker && (marker.placement === "quiet" || marker.placement === "stealth")) return true;
  // The filesystem answers first (review pr1431-n6): no `refs/remotes/origin/fr`, no git.
  if (!switchRefMaybe(toplevel)) return false;
  if (git(toplevel, "config", "--get", "remote.origin.url") === undefined) return false;
  const text = readSwitch(toplevel);
  return text !== undefined && switchEnabled(text);
}

/**
 * The one "is this repo fr-enabled" (bash `_fr_is_enabled`, R26): the DIRECT checks, a
 * devcontainer profile, a plans dir in the checkout (run whether or not `fr` resolves,
 * plan-journal decision p6-plans-test-always), or a quiet/stealth placement found
 * directly (the switch read only past `switchRefMaybe`, review pr1431-n6). Only then, and
 * only when `refs/remotes/origin/fr` may exist (a plain repo
 * spawns no `fr`, review p6-r1), `fr settings paths --json --no-create` naming a
 * quiet/stealth placement or an existing plans dir. A missing, failing, slow or garbled
 * `fr` can only fail to ADD a yes.
 */
export function frEnabled(toplevel: string): boolean {
  // The same question the bash guard asks by globbing
  // `.devcontainer/*/devcontainer.json`, without a subprocess on the edit path.
  try {
    for (const entry of readdirSync(`${toplevel}/.devcontainer`)) {
      if (existsSync(`${toplevel}/.devcontainer/${entry}/devcontainer.json`)) return true;
    }
  } catch {
    // no profiles
  }
  // Either artifact root, for good (spec 2026-12-09-quiet-cutover R48).
  if (isDir(`${toplevel}/docs/fr/plans`)) return true; // fr-paths-fallback
  if (isDir(`${toplevel}/docs/fr/implemented/plans`)) return true; // fr-paths-fallback
  if (isDir(`${toplevel}/docs/fr/archived-plans`)) return true; // fr-paths-fallback
  if (isDir(`${toplevel}/docs/superpowers/plans`)) return true; // fr-paths-fallback
  if (isDir(`${toplevel}/docs/superpowers/implemented/plans`)) return true; // fr-paths-fallback
  if (isDir(`${toplevel}/docs/superpowers/archived-plans`)) return true; // fr-paths-fallback
  if (placementEnabled(toplevel)) return true;
  if (!switchRefMaybe(toplevel)) return false;
  const paths = frPaths(toplevel);
  if (paths === null) return false;
  if (paths.placement === "quiet" || paths.placement === "stealth") return true;
  return paths.plansDir !== undefined && isAbsolute(paths.plansDir) && isDir(paths.plansDir);
}

function gitDirsDiffer(toplevel: string): boolean {
  // A linked worktree has a distinct --git-dir from its --git-common-dir;
  // the primary working tree's git-dir IS its common-dir.
  const common = git(toplevel, "rev-parse", "--git-common-dir");
  const gitdir = git(toplevel, "rev-parse", "--git-dir");
  if (common === undefined || gitdir === undefined) return false;
  const rcommon = realpath(isAbsolute(common) ? common : `${toplevel}/${common}`);
  const rgitdir = realpath(isAbsolute(gitdir) ? gitdir : `${toplevel}/${gitdir}`);
  return rcommon !== rgitdir;
}

function hasContainerEvidence(): boolean {
  // external mode is a preparer's claim over its own checkout: require live
  // container evidence so a marker forged on a bare host never validates.
  // Mirrors the shell hook's `[ -f /.dockerenv ] || [ -f /run/.containerenv ]
  // || [ -n "$KUBERNETES_SERVICE_HOST" ]`.
  return (
    existsSync("/.dockerenv") ||
    existsSync("/run/.containerenv") ||
    !!process.env.KUBERNETES_SERVICE_HOST
  );
}

/**
 * The marker's `branch` vs. the branch HEAD has checked out (gh#553). fr's
 * state is keyed on the marker's branch, so a `git checkout -b` inside the
 * workspace silently decouples the two. A detached HEAD (mid-rebase, bisect)
 * is not another branch, and a marker with no `branch` has nothing to compare:
 * neither is drift. Mirrors the shell hook's `_fr_branch_drift`.
 */
function branchDrift(toplevel: string, markerBranch: string | undefined): BranchDrift | undefined {
  if (!markerBranch) return undefined;
  const head = git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD");
  // A detached HEAD (mid-rebase, bisect) has no symbolic ref — not drift.
  if (head === undefined) return undefined;
  return head !== markerBranch ? { marker: markerBranch, head } : undefined;
}

function readMarker(
  toplevel: string
): { toplevel?: string; mode?: string; branch?: string; placement?: string } | null {
  try {
    return JSON.parse(readFileSync(`${toplevel}/.fr-isolation`, "utf-8"));
  } catch {
    return null;
  }
}

function hasValidIsolationMarker(toplevel: string): boolean {
  const markerPath = `${toplevel}/.fr-isolation`;
  if (!existsSync(markerPath)) return false;
  try {
    const marker = JSON.parse(readFileSync(markerPath, "utf-8")) as {
      toplevel?: string;
      mode?: string;
    };
    const mode = marker.mode ?? "worktree";
    // Both modes require the recorded toplevel to match (defeats a marker
    // copied elsewhere); then the mode branch decides.
    const recorded = marker.toplevel ? realpath(marker.toplevel) : "";
    if (recorded !== toplevel) return false;
    switch (mode) {
      case "worktree":
        // The toplevel must be a LINKED worktree (defeats a stale marker copied
        // into the primary tree), on the branch the marker records.
        return gitDirsDiffer(toplevel) && !branchDrift(toplevel, (marker as { branch?: string }).branch);
      case "external":
        return hasContainerEvidence();
      default:
        // Any other mode fails CLOSED.
        return false;
    }
  } catch {
    return false;
  }
}

/** Simple glob match: `*` spans path segments, mirroring the shell hook's `[[ == ]]`. */
function globMatch(pattern: string, value: string): boolean {
  const escaped = pattern.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*");
  return new RegExp(`^${escaped}$`).test(value);
}

const PROTECTED_FILES = [".fr/isolation-allow", ".fr-isolation-allow", ".fr-isolation"] as const;

/** Whether *a* and *b* both exist and are one file (dev+inode, through symlinks). */
function sameFile(a: string, b: string): boolean {
  try {
    const sa = statSync(a);
    const sb = statSync(b);
    return sa.dev === sb.dev && sa.ino === sb.ino;
  } catch {
    return false;
  }
}

/**
 * Whether no allowlist may exempt the edit of *file* (*rel* below *toplevel*; review
 * p2-r5): the isolation marker `.fr-isolation` and either allowlist file are never
 * exempted, since a `*` or `.fr/**` line would otherwise let an edit tool rewrite the
 * gate's own inputs. Fail closed on every way a filesystem can name the same file:
 * an empty, `.` or `..` segment; the ASCII case-folded name; file identity (dev+inode)
 * with a protected file that exists at the toplevel; and a non-ASCII name whose parent
 * is the toplevel or its `.fr`, by name or identity. Bash: `_fr_allowlist_protected`;
 * tests/fixtures/isolation-decision-cases.json drives both.
 */
export function allowlistProtected(toplevel: string, file: string, rel: string): boolean {
  const lc = rel.replace(/[A-Z]/g, (c) => c.toLowerCase());
  if (/\/\/|\/\.\.?\//.test(`/${lc}/`)) return true;
  if ((PROTECTED_FILES as readonly string[]).includes(lc)) return true;
  if (existsSync(file) && PROTECTED_FILES.some((p) => sameFile(file, join(toplevel, p)))) return true;
  const name = lc.slice(lc.lastIndexOf("/") + 1);
  if (!/[^\x20-\x7e]/.test(name)) return false;
  const segments = lc.split("/");
  if (segments.length === 1 || (segments.length === 2 && segments[0] === ".fr")) return true;
  const parent = dirname(file);
  return sameFile(parent, toplevel) || sameFile(parent, join(toplevel, ".fr"));
}

function matchesAllowlist(toplevel: string, file: string): boolean {
  // `.fr/isolation-allow` in the working tree (S1 R8), never read from a ref; the old
  // `.fr-isolation-allow` only while it is absent (R13), before fr 9.2 only
  // (spec 2026-11-28-s1-followups R7). Bash: the same lookup.
  const fresh = `${toplevel}/.fr/isolation-allow`;
  const allowPath = isFile(fresh) || transitionEnded() ? fresh : `${toplevel}/.fr-isolation-allow`;
  if (!isFile(allowPath)) return false;
  // Symlink-robust: resolve the file's existing-ancestor dir the same way
  // `toplevel` was resolved, so a macOS /tmp -> /private/tmp mismatch doesn't
  // make `relative()` walk outside toplevel and silently drop the escape
  // (mirrors the shell hook's `rdir=$(cd "$dir" && pwd -P)` step).
  const dir = nearestExistingAncestor(file);
  const rdir = dir ? realpath(dir) : dirname(file);
  const tail = dir ? file.slice(dir.length) : "";
  const rfile = `${rdir}${tail}`;
  const rel = relative(toplevel, rfile);
  if (rel.startsWith("..")) return false;
  if (allowlistProtected(toplevel, rfile, rel)) return false;
  const lines = readFileSync(allowPath, "utf-8").split("\n");
  for (const raw of lines) {
    const pattern = raw.trim();
    if (!pattern || pattern.startsWith("#")) continue;
    if (globMatch(pattern, rel)) return true;
  }
  return false;
}

// The placement's own write targets (review pr1431-r6). Under quiet fr keeps a feature's
// artifacts in the repo's `fr` worktree, and under stealth in the tracking clone (spec
// 2026-11-04 R1, R23, R24). Neither carries a marker, and both can be fr-enabled, so the
// gate allows them by STRUCTURE, never by name alone, once the context is otherwise
// blocked. The shell library's `_fr_placement_write_target`, case for case.

function resolvedDir(path: string): string | null {
  return isDir(path) ? realpath(path) : null;
}

/** `fr.placement.quiet.worktree_path`: `$HOME/.cache/fr/worktrees/<main checkout>/fr`.
 * Only a common dir named `.git` names its main checkout; a bare or separate git dir names
 * whichever checkout asked (`repo_cache_name`), which the gate cannot know: no answer. */
function quietWorktreePath(common: string): string | null {
  if (basename(common) !== ".git") return null;
  const home = process.env.HOME || homedir();
  if (!home) return null;
  return join(home, ".cache", "fr", "worktrees", basename(dirname(common)), "fr");
}

/** The repo's own quiet `fr` worktree, or its `fr-config` worktree beside it (S1 R5): a
 * LINKED worktree at exactly that path, HEAD on that path's branch (`refs/heads/fr`,
 * `refs/heads/fr-config`), the switch (`readSwitch`) reading canonically `placement: quiet`. */
/**
 * Whether every path of a configuration checkout's tree lies below `.fr/` (depth 0:
 * quiet's `fr-config`) or below `<one segment>/.fr/` (depth 1: a stealth
 * `<branch>-config`). Spec §B: an orphan branch whose tree is `.fr/`; a checkout holding
 * anything else is no write target (review p2-r2). Bash: `_fr_config_tree_ok`.
 */
export function configTreeOk(depth: 0 | 1, names: readonly string[]): boolean {
  return names
    .filter((n) => n !== "")
    .every((n) => {
      if (depth === 0) return n.startsWith(".fr/") && n.length > 4;
      const at = n.indexOf("/.fr/");
      return at > 0 && !n.slice(0, at).includes("/") && n.length > at + 5;
    });
}

/** The checkout's HEAD tree passes `configTreeOk`; an unreadable or empty tree does not. */
function configCheckoutOk(toplevel: string, depth: 0 | 1): boolean {
  const tree = git(toplevel, "ls-tree", "-r", "--name-only", "HEAD");
  return tree !== undefined && configTreeOk(depth, tree.split("\n"));
}

function isQuietFrWorktree(toplevel: string): boolean {
  try {
    if (!statSync(join(toplevel, ".git")).isFile()) return false; // never a primary checkout
  } catch {
    return false;
  }
  const rawCommon = commonDirOf(toplevel);
  const common = rawCommon === null ? null : resolvedDir(rawCommon);
  if (common === null) return false;
  const rawWant = quietWorktreePath(common);
  if (rawWant === null) return false;
  const branch = ["fr", "fr-config"].find((name) => resolvedDir(join(dirname(rawWant), name)) === toplevel);
  if (branch === undefined) return false;
  if (git(toplevel, "symbolic-ref", "--quiet", "HEAD") !== `refs/heads/${branch}`) return false;
  if (branch === "fr-config" && !configCheckoutOk(toplevel, 0)) return false;
  if (git(toplevel, "config", "--get", "remote.origin.url") === undefined) return false;
  const text = readSwitch(toplevel);
  return text !== undefined && switchIsQuiet(text);
}

/** The switch says canonically `placement: quiet` and nothing else (`switchEnabled`'s
 * scan, strict: a spelling it fails closed on is not quiet here). */
export function switchIsQuiet(text: string): boolean {
  const live = text
    .split("\n")
    .map((raw) => raw.replace(/\r$/, ""))
    .filter((line) => line.includes("placement") && !line.replace(/^\s+/, "").startsWith("#"));
  return live.length === 1 && live[0] === "placement: quiet";
}

/** `fr.placement.stealth.is_local`. */
function localRepo(repo: string): boolean {
  if (/^(\/|\.\/|\.\.\/|~|file:\/\/)/.test(repo)) return true;
  return !repo.includes(":");
}

function repoDir(repo: string): string | null {
  let p = repo.startsWith("file://") ? repo.slice("file://".length) : repo;
  if (p.startsWith("~/")) p = join(process.env.HOME || homedir(), p.slice(2));
  return isAbsolute(p) ? resolvedDir(p) : null;
}

/** `fr.placement.stealth._same_repo`; a relative path cannot be resolved from a hook. */
function sameRepo(a: string, b: string): boolean {
  if (localRepo(a) && localRepo(b)) {
    const ra = repoDir(a);
    return ra !== null && ra === repoDir(b);
  }
  return a.replace(/\/$/, "") === b.replace(/\/$/, "");
}

/** A stealth tracking clone: a CLONE named `stealth--*` beside a workspace whose marker is
 * valid, records `placement: stealth`, and names this clone's origin and HEAD branch as
 * its `tracking.ref` (`fr.placement.stealth.ensure_worktree`'s own check); or the
 * configuration clone, named `stealth--*-config`, on that branch plus `-config`. */
/** The tracking clone (`stealth--*` on the marker's *branch*) or the configuration clone
 * (`stealth--*-config` on `<branch>-config`, S1 R5, `fr.placement.stealth.config_ref`).
 * Bash: `_fr_stealth_head_ok`; tests/fixtures/isolation-decision-cases.json. */
export function stealthHeadMatches(name: string, branch: string, head: string): boolean {
  if (!/^stealth--./.test(name)) return false;
  if (branch === head) return true;
  return head === `${branch}-config` && /^stealth--.+-config$/.test(name);
}

function isStealthClone(toplevel: string): boolean {
  if (!isDir(join(toplevel, ".git"))) return false; // a clone, never a worktree
  if (!/^stealth--./.test(basename(toplevel))) return false;
  const url = git(toplevel, "config", "--get", "remote.origin.url");
  const head = git(toplevel, "symbolic-ref", "--quiet", "--short", "HEAD");
  if (url === undefined || head === undefined) return false;
  const parent = dirname(toplevel);
  let entries: string[];
  try {
    entries = readdirSync(parent);
  } catch {
    return false;
  }
  for (const entry of entries.sort()) {
    const ws = join(parent, entry);
    if (!existsSync(join(ws, ".fr-isolation"))) continue;
    const marker = readMarker(ws) as { placement?: unknown; tracking?: { ref?: unknown } } | null;
    if (!marker || marker.placement !== "stealth") continue;
    const ref = marker.tracking?.ref;
    if (typeof ref !== "string") continue;
    const at = ref.lastIndexOf("@");
    if (at <= 0 || at === ref.length - 1) continue;
    const branch = ref.slice(at + 1);
    if (branch.includes(":") || branch.startsWith("-")) continue;
    if (!stealthHeadMatches(basename(toplevel), branch, head)) continue;
    if (branch !== head && !configCheckoutOk(toplevel, 1)) continue;
    if (!sameRepo(ref.slice(0, at), url)) continue;
    const wsTop = resolvedDir(ws);
    if (wsTop !== null && hasValidIsolationMarker(wsTop)) return true;
  }
  return false;
}

/** Whether *toplevel* is one of the placement's own write targets (review pr1431-r6). */
export function placementWriteTarget(toplevel: string): boolean {
  return isQuietFrWorktree(toplevel) || isStealthClone(toplevel);
}

/**
 * Resolve whether `file` may be edited: false only means "no verdict" (not
 * our concern — no toplevel, not fr-enabled). Callers combine this with
 * FR_BASE_OK and the allowlist to reach a final decision.
 */
export function resolveMarker(file: string): MarkerResolution {
  const dir = nearestExistingAncestor(file);
  if (!dir) return { toplevel: null, frEnabled: false, hasValidMarker: false };

  const toplevel = gitToplevel(dir);
  if (!toplevel) return { toplevel: null, frEnabled: false, hasValidMarker: false };

  const enabled = frEnabled(toplevel);
  if (!enabled) return { toplevel, frEnabled: false, hasValidMarker: false };

  const hasValidMarker = hasValidIsolationMarker(toplevel);
  if (hasValidMarker) return { toplevel, frEnabled: true, hasValidMarker };
  if (placementWriteTarget(toplevel)) return { toplevel, frEnabled: true, hasValidMarker, placementTarget: true };
  const marker = existsSync(`${toplevel}/.fr-isolation`) ? readMarker(toplevel) : null;
  const drift =
    marker && (marker.mode ?? "worktree") === "worktree" ? branchDrift(toplevel, marker.branch) : undefined;
  return { toplevel, frEnabled: true, hasValidMarker, drift };
}

export { matchesAllowlist };
