// Where a nested tool call's relative paths mean something, and how far an `ast_edit` path
// reaches (spec 2026-12-15-omp-harness R6, §D; review finding p3-r2).
//
// A tool run inside `bash` reaches the extension as its own `tool_call`, naming its parent by
// `parentToolCallId` (plan journal omp-h1). Its relative paths mean the parent shell's
// directory: where omp started the parent (the session's directory, `ctx.cwd`: omp's bash takes
// no `cwd` input and starts every call there, a `cd` in an earlier call not carrying over,
// measured in omp 19.6.1's bash tool, l-security-r1/r6 in index.ts), or wherever a `cd` in the
// parent's own command moved it. So the extension remembers each bash call's directory until its `tool_result`, and a
// nested call whose parent is unknown, or whose parent's command changes directory, cannot be
// placed: its input is unreadable, and the write gate blocks it. "Changes directory" is read
// through an allowlist (sec-7, sec-8, below).
//
// An `ast_edit` path that is a directory or a glob rewrites every matching file under it, so the
// edit decision for one path (which judges the path's parent directory) does not cover it. It is
// acceptable only when (1) the directory it names lies inside a valid isolation workspace or
// inside a git repo that is not fr-enabled, (2) the glob is one the allowlist in `mayClimb`
// names (sec-5, sec-9), and (3) a bounded walk of that directory finds no nested git repository that is fr-enabled outside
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

// When a bash call's directory is known (review findings sec-7, sec-8, sec-10). Two ALLOWLISTS,
// not a list of the ways a shell can move, because option checks can never be complete (bundled
// short options such as `-xC`, abbreviated long ones such as `--chd`, and wrapper programs such
// as env, sudo, make, xargs or chroot all get past them). The parent's directory (the session's)
// counts only when its whole command is one simple command, or
// simple commands joined by `&&` or `;`, such that:
//   - every word is made only of [A-Za-z0-9_./=:@%+,*?-] (sec-8): no quote, `$`, backtick,
//     backslash, brace, bracket, redirection, pipe, parenthesis or newline, so no word can
//     spell another one;
//   - every simple command's FIRST word is a program in `PLACED_PROGRAMS` (sec-10): omp's own
//     in-bash tool commands as phase 1 measured them (plan journal omp-h1: ast_edit, debug,
//     lsp), or a program that cannot start another program or change a directory. Arguments
//     are judged only by the character allowlist: none of these programs can move anything
//     with them, and a glob argument expands to file names, never to a program;
//   - no word is an option (sec-11): a word starting with `-` is refused unless it is in
//     `PLACED_OPTIONS`, which may hold only options phase 1's fixtures or `omp <tool> --help`
//     show do not change the directory. None has been established, so it is empty: a tool
//     command could take a `--cwd` or `-C` of its own. The `-C`/`--chdir`/`--directory`/`--cwd`
//     prefixes are refused even if one were ever listed, as a second guard;
//   - no word lets bash expand a glob into an option (sec-11): no word starts with `*` or `?`,
//     and no `=` is followed directly by one. A glob passes only after a literal path character
//     (`src/**/*.ts`, `./*.ts`, `a*`);
//   - no word is a directory-moving builtin or a shell (cd, pushd, popd, eval, exec, source,
//     `.`, sh, bash, …), kept as a second guard.
// Any other command leaves a nested call's input unreadable, so blocked: a refused shape stays
// blocked until the live walk shows a legitimate omp use for it. A wrapped tool command
// (`env -C x ast_edit …`) is refused, because its first word is `env`.
const PLAIN_WORD = /^[A-Za-z0-9_./=:@%+,*?-]+$/;
export const PLACED_PROGRAMS = new Set([
  // omp's in-bash tool commands (omp-h1)
  "ast_edit",
  "debug",
  "lsp",
  // programs that cannot start another program or change a directory
  "echo",
  "printf",
  "true",
  "false",
  "test",
  "ls",
  "cat",
  "pwd",
  "head",
  "tail",
  "wc",
]);
/** Options a placed program may take (sec-11): none is established yet, so none. */
export const PLACED_OPTIONS: ReadonlySet<string> = new Set<string>();
const MOVING_OPTION = /^(-C|--chdir|--directory|--cwd)/;
/** A word bash may expand into an option: one that starts with a glob, or a glob after `=`. */
const EXPANDS_TO_OPTION = /^[*?]|=[*?]/;
const MOVING_WORDS = new Set(["cd", "pushd", "popd", "chdir", "eval", "exec", "source", ".", "sh", "bash", "zsh", "dash", "ksh", "fish", "csh", "tcsh"]);

/** Whether `command` may run anywhere but its own directory: true unless the allowlists above
 * name its shape. */
export function changesDir(command: string): boolean {
  for (const piece of command.split(/&&|;/)) {
    const words = piece.split(/[ \t]+/).filter(Boolean);
    if (words.length === 0 || !PLACED_PROGRAMS.has(words[0])) return true;
    for (const word of words) {
      if (!PLAIN_WORD.test(word) || MOVING_WORDS.has(word) || EXPANDS_TO_OPTION.test(word)) return true;
      if (word.startsWith("-") && (!PLACED_OPTIONS.has(word) || MOVING_OPTION.test(word))) return true;
    }
  }
  return false;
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

/** Whether a glob's part after its literal prefix may reach past what it names (sec-5, sec-9).
 * An ALLOWLIST: each segment may hold only [A-Za-z0-9_-], `*`, `?` and a `.` that is neither
 * the segment's first character nor next to another `.`. So any brace, bracket, backslash, `!`
 * or leading-dot segment is refused, and a refused shape stays blocked until the live walk shows
 * a legitimate omp use for it. */
function mayClimb(rest: string): boolean {
  return !rest.split("/").every((segment) => /^[A-Za-z0-9_*?-]*(\.[A-Za-z0-9_*?-]+)*\.?$/.test(segment) && !segment.startsWith("."));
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
    // a negation, an extglob group or an escape changes what the whole pattern means, prefix
    // included
    if (/[!()\\]/.test(target)) return refusal("its glob negates, groups or escapes");
    // The static prefix is everything before the first `*`, `?`, `{`, `[`, `!` or `\`; the walk
    // starts at the last whole directory of it (the segments before the first one holding such a
    // character), which is the prefix's own directory, never a partial name.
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
