// Where a nested tool call's relative paths mean something, and how far an `ast_edit` path
// reaches (spec 2026-12-15-omp-harness R6, §D; review finding p3-r2).
//
// A tool run inside `bash` reaches the extension as its own `tool_call`, naming its parent by
// `parentToolCallId` (plan journal omp-h1). Its relative paths mean the parent shell's
// directory, not the session's: the parent's own `cwd` input, or wherever a `cd` in its command
// moved it. So the extension remembers each bash call's directory until its `tool_result`, and a
// nested call whose parent is unknown, or whose parent's command changes directory, cannot be
// placed: its input is unreadable, and the write gate blocks it. "Changes directory" is read
// broadly (review finding sec-7): any word or form that can move a shell or start another one.
//
// An `ast_edit` path that is a directory or a glob rewrites every matching file under it, so the
// edit decision for one path (which judges the path's parent directory) does not cover it. It is
// acceptable only when (1) the directory it names lies inside a valid isolation workspace or
// inside a git repo that is not fr-enabled, (2) a glob's part after its literal prefix cannot
// spell `..` (sec-5: no `..` anywhere, and no brace or class that holds a `.` or negates), and
// (3) a bounded walk of that directory finds no nested git repository that is fr-enabled outside
// a workspace (or has no readable toplevel) and no link leaving the directory (sec-6). A walk
// that cannot finish within its entry cap or the call's budget refuses. Anything else (no
// toplevel at all, e.g. `/`, or an ancestor of a base clone) is blocked.
import { normalizeTarget } from "@derio-net/fr-harness-core/src/edit";
import type { MarkerResolution } from "@derio-net/fr-harness-core/src/marker";
import { lstatSync, readdirSync, realpathSync, statSync } from "node:fs";
import { join, relative, isAbsolute } from "node:path";

/** A bash call's place, remembered until its tool_result. */
export type ShellPlace = { cwd: string; changesDir: boolean };

/** At most this many bash calls are remembered at once; the oldest is dropped first. */
export const MAX_SHELLS = 256;

// What can move a shell's directory, or run a command whose directory fr cannot read (sec-7).
// Deliberately broad: a false match only blocks a nested call, never allows one.
//   - checked on the raw command: a backslash (`c\d`); and, outside single quotes (where the
//     shell expands nothing), a command substitution (`$(…)`, a backtick) and a variable at a
//     command position (`$GO /x`);
//   - checked with every quote removed (so `"cd"` and `c'd'` read as `cd`): the words cd, pushd,
//     popd, chdir, eval, exec, source, a `.` command, a shell (sh, bash, zsh, dash, ksh, fish),
//     each also after a `.` (`os.chdir`, and, harmlessly, `run.sh`),
//     a short option holding `C` (`git -C`, `env -C`, `make -C`), and --chdir, --directory, --cwd.
const EXPANDS = [/\$\(/, /`/, /(^|[;&|(){}!\n]\s*)\$/];
const WORD_MOVES = [
  /(^|[^\w-])(cd|pushd|popd|chdir|eval|exec|source|sh|bash|zsh|dash|ksh|fish)(?![\w-])/,
  /(^|[;&|(){}!\n]\s*)\.(\s|$)/,
  /(^|\s)-[A-Za-z]*C/,
  /--(chdir|directory|cwd)\b/,
];

export function changesDir(command: string): boolean {
  if (command.includes("\\")) return true;
  const expandable = command.replace(/'[^']*'/g, "''");
  if (EXPANDS.some((pattern) => pattern.test(expandable))) return true;
  const unquoted = command.replace(/["']/g, "");
  return WORD_MOVES.some((pattern) => pattern.test(unquoted));
}

/** The bash calls in flight, by toolCallId. */
export class Shells {
  private readonly places = new Map<string, ShellPlace>();

  remember(id: string, place: ShellPlace): void {
    this.places.delete(id);
    this.places.set(id, place);
    while (this.places.size > MAX_SHELLS) {
      const oldest = this.places.keys().next().value;
      if (oldest === undefined) break;
      this.places.delete(oldest);
    }
  }

  forget(id: string): void {
    this.places.delete(id);
  }

  /** The directory a nested call's relative paths mean, or undefined when it cannot be told. */
  directoryFor(parentId: string): string | undefined {
    const place = this.places.get(parentId);
    return place && !place.changesDir ? place.cwd : undefined;
  }

  get size(): number {
    return this.places.size;
  }
}

const GLOB = /[*?[{]/;

/** At most this many directory entries are walked for one `ast_edit` scope (sec-6). */
export const MAX_WALK_ENTRIES = 20_000;

export type Resolve = (file: string) => MarkerResolution;

export type Scope = { verdict: "path" } | { verdict: "allow" } | { verdict: "block"; reason: string };

/** Whether a glob's part after its literal prefix may spell `..` (sec-5): a `..` anywhere, an
 * unclosed brace or class, or a brace or class that holds a `.` or a negation. */
function mayClimb(rest: string): boolean {
  if (rest.includes("..")) return true;
  const stripped = rest.replace(/\{[^{}]*\}|\[[^\]]*\]/g, (group) => (/[.!^]/.test(group.slice(1, -1)) ? "\u0000" : ""));
  if (stripped.includes("\u0000")) return true;
  // a brace nested in a brace, or one left open, is not proved free of `..`
  return /[{}[\]]/.test(stripped);
}

function inside(root: string, path: string): boolean {
  const rel = relative(root, path);
  return rel === "" || (!rel.startsWith("..") && !isAbsolute(rel));
}

/** Why the directory `root` (inside `toplevel`) reaches something an ast_edit may not, or
 * undefined when it does not (sec-6). Walks without following links; stops on the cap or the
 * budget, which refuses. */
function walkRefusal(root: string, toplevel: string, resolve: Resolve, left: () => number): string | undefined {
  const own = join(toplevel, ".git");
  const stack = [root];
  let seen = 0;
  while (stack.length > 0) {
    const dir = stack.pop() as string;
    let names: string[];
    try {
      names = readdirSync(dir);
    } catch {
      return `\`${dir}\` cannot be listed`;
    }
    for (const name of names) {
      seen += 1;
      if (seen > MAX_WALK_ENTRIES) return `\`${root}\` holds more than ${MAX_WALK_ENTRIES} entries`;
      if (left() <= 0) return "the walk of its directory ran out of the call's budget";
      const path = join(dir, name);
      let stat: ReturnType<typeof lstatSync>;
      try {
        stat = lstatSync(path);
      } catch {
        return `\`${path}\` cannot be inspected`;
      }
      if (name === ".git") {
        if (path === own) continue;
        const nested = resolve(join(dir, ".fr-ast-edit-scope"));
        if (!nested.toplevel || (nested.frEnabled && !nested.hasValidMarker)) {
          return `\`${dir}\` is a nested git repository that is fr-enabled outside an fr-isolation workspace`;
        }
        continue;
      }
      if (stat.isSymbolicLink()) {
        let real: string;
        try {
          real = realpathSync(path);
        } catch {
          continue; // a dangling link reaches nothing
        }
        if (!inside(root, real)) return `\`${path}\` links outside it`;
        continue;
      }
      if (stat.isDirectory()) stack.push(path);
    }
  }
  return undefined;
}

/** How far one `ast_edit` path reaches: `path` when it is neither a directory nor a glob (the
 * ordinary edit decision judges it), `allow` when it passes the three conditions above, else
 * `block` with the reason. `left` is what is left of the call's budget. */
export function astEditScope(base: string, target: string, resolve: Resolve, left: () => number = () => Infinity): Scope {
  const refusal = (why: string) => ({
    verdict: "block" as const,
    reason:
      `fr-isolation: ast_edit over \`${target}\` blocked — ${why}, so it may reach files fr cannot ` +
      "judge; a directory or glob is allowed only inside an fr-isolation workspace or a git repo " +
      "that is not fr-enabled, with no fr-enabled repo nested under it. Narrow it, or set FR_BASE_OK=1 for a deliberate write.",
  });
  let directory = target;
  const glob = GLOB.test(target);
  if (glob) {
    const segments = target.split("/");
    const first = segments.findIndex((segment) => GLOB.test(segment));
    if (mayClimb(segments.slice(first).join("/"))) return refusal("its glob may spell `..`");
    const prefix = segments.slice(0, first).join("/");
    directory = prefix !== "" ? prefix : target.startsWith("/") ? "/" : ".";
  }
  let resolved: string;
  try {
    resolved = normalizeTarget(base, directory);
  } catch (error) {
    return { verdict: "block", reason: error instanceof Error ? error.message : String(error) };
  }
  let isDir = false;
  try {
    isDir = statSync(resolved).isDirectory();
  } catch {
    isDir = false;
  }
  if (!glob && !isDir) return { verdict: "path" };
  const resolution = resolve(join(resolved, ".fr-ast-edit-scope"));
  if (!resolution.toplevel) return refusal(`\`${resolved}\` is inside no git repository`);
  if (resolution.frEnabled && !resolution.hasValidMarker) {
    return refusal(`\`${resolved}\` is inside an fr-enabled repo outside an fr-isolation workspace`);
  }
  if (!isDir) return { verdict: "allow" }; // a glob under a directory that does not exist matches nothing
  const walked = walkRefusal(resolved, resolution.toplevel, resolve, left);
  return walked ? refusal(walked) : { verdict: "allow" };
}
