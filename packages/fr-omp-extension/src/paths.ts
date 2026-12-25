// Which paths an omp tool call writes (spec 2026-12-15-omp-harness R6, §D), read from the
// input shapes phase 1 captured on omp 19.6.1 (plan journal omp-h1; tests/fixtures/omp/tool_call/):
//
//   write     {path, content}
//   edit      sloppy      {input: "@@:open <path>\n…"}
//             hashline    {input: "[<path>#<tag>]\n…", path, paths}   (the only mode that
//                         carries the derived path/paths fields)
//             apply_patch {input: "*** Add|Update|Delete File: <path>\n*** Move to: <path>…"}
//             replace     {path, old_string, new_string}
//             patch       {path, edits: [{op, diff}]}
//   ast_edit  {ops, paths}   (also re-emitted as a nested tool_call when run inside bash)
//
// One extractor per shape. A known writer whose input yields no path is UNREADABLE, and the
// gate fails closed on it. Any other tool that is not known to be read-only is scanned for
// path-named keys, as the OpenCode gate scans every tool, so a new path-carrying tool is judged
// rather than waved through. bash/user_bash (the shell gate), eval/user_python (the code gate)
// and task (the subagent guard) are judged elsewhere.
import { isAbsolute } from "node:path";
import { fileURLToPath } from "node:url";

export type Targets = { kind: "skip" } | { kind: "paths"; paths: string[] } | { kind: "unreadable" };

/** Tools that cannot write a path, or that another gate judges. */
const NOT_WRITERS = new Set([
  "read",
  "grep",
  "glob",
  "find",
  "ast_grep",
  "wait",
  "todo",
  "ask",
  "web_search",
  "bash",
  "user_bash",
  "eval",
  "user_python",
  "task",
  // omp's finalize and plan tools (also run inside bash): they write nothing themselves, and
  // what `resolve` applies was judged when its preview was staged. Their reason or title is text,
  // never a target, or a reason that names a path would leave the preview unfinalizable (#2041).
  // They are skipped by tool NAME, because omp's resolve and reject take {action, reason} and
  // propose takes {title}: none names a path. A future tool with one of these names that does
  // take a path would need a shape check here instead of this name match.
  "resolve",
  "reject",
  "propose",
]);

const PATH_KEYS = new Set([
  "path",
  "paths",
  "file",
  "files",
  "filePath",
  "file_path",
  "filename",
  "target",
  "target_path",
  "destination",
  "destination_path",
  "source",
  "source_path",
  "oldPath",
  "newPath",
  "old_path",
  "new_path",
]);

const MAX_PATH_BYTES = 4096;

/** A path is one line that fits in PATH_MAX; anything else is content. */
function isPath(value: unknown): value is string {
  return typeof value === "string" && value !== "" && !value.includes("\n") && value.length <= MAX_PATH_BYTES;
}

/** Content keys of the known writers: file text, never a target, so never read for paths. */
const CONTENT_KEYS = new Set(["input", "content", "old_string", "new_string"]);

/** Every path a known writer's input names under a path-named key (any depth), plus any
 * absolute or `~/` one-line string elsewhere. Undefined when ANY value under a path-named key
 * is not a usable path — not a string, empty, multi-line, longer than a path can be, or an
 * array holding one such value — so the gate judges the whole call or refuses it, never just
 * its usable siblings (review finding sec-4). */
function keyedPaths(input: Record<string, unknown>): string[] | undefined {
  const out: string[] = [];
  const visit = (value: unknown, key: string | undefined): boolean => {
    if (key !== undefined && PATH_KEYS.has(key)) {
      const values = Array.isArray(value) ? value : [value];
      for (const item of values) {
        if (!isPath(item)) return false;
        out.push(item);
      }
      return true;
    }
    if (typeof value === "string") {
      if (isPath(value) && (isAbsolute(value) || value === "~" || value.startsWith("~/"))) out.push(value);
      return true;
    }
    if (Array.isArray(value)) return value.every((item) => visit(item, key));
    if (value && typeof value === "object") {
      return Object.entries(value).every(([k, v]) => (key === undefined && CONTENT_KEYS.has(k)) || visit(v, k));
    }
    return true;
  };
  return visit(input, undefined) ? out : undefined;
}

/** One `edit` text shape's section header: `path` reads a strict header line (its path, or
 * "" for a header that names none), and `loose` recognises what a more lenient reader would
 * still take for one of its headers (leading whitespace, another case, a variant verb). */
type TextShape = { name: string; path: (line: string) => string | undefined; loose: RegExp };

const PATCH_PREFIXES = ["*** Add File:", "*** Update File:", "*** Delete File:", "*** Move to:"];
const PATCH_FRAMES = new Set(["*** Begin Patch", "*** End Patch", "*** End of File"]);

const TEXT_SHAPES: readonly TextShape[] = [
  // sloppy: `@@:open <path>` opens the file the following directives edit.
  { name: "sloppy", path: (line) => /^@@:open (.+)$/.exec(line)?.[1].trim(), loose: /^\s*@@\s*:\s*open\b/i },
  // hashline: a `[<path>#<tag>]` line starts the file's section.
  { name: "hashline", path: (line) => /^\[(.+)#[^\]#]*\]$/.exec(line)?.[1].trim(), loose: /^\s*\[[^\]]*#[^\]]*\]\s*$/ },
  // apply_patch: `*** Add|Update|Delete File: <path>` and `*** Move to: <path>`; the frame
  // lines name no file ("" here, so they are no stray header either).
  {
    name: "apply_patch",
    path: (line) => {
      if (PATCH_FRAMES.has(line)) return "";
      const prefix = PATCH_PREFIXES.find((p) => line.startsWith(p));
      if (!prefix) return undefined;
      return line.slice(prefix.length).trim() || undefined;
    },
    loose: /^\s*\*\*\*/,
  },
];

// A line that LOOKS like a section header to a lenient reader but is not one of the strict
// forms may be read differently by fr and by omp's own parser, so the whole input is
// unreadable and the gate fails closed (review finding sec-1): a smuggled second header never
// rides along with an allowed path.

/** The paths an `edit` text (its `input`, or a patch item's `diff`) names, in whichever of the
 * three text shapes it is; undefined when a line looks like a header but is not a strict one. */
function textPaths(text: string): string[] | undefined {
  const out: string[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\r$/, "");
    for (const shape of TEXT_SHAPES) {
      const path = shape.path(line);
      if (path !== undefined) {
        if (path) out.push(path);
        break;
      }
      if (shape.loose.test(line)) return undefined;
    }
  }
  return out;
}

/** The omp addresses a `write` may name that are no file (#2231), a closed list:
 *
 *   agent://<id>              a message to a running agent (`/model` and `/effort` set its session's)
 *   proc://<id>/kill, /mode   stops a job or service, or sets whether it persists
 *
 * Every other scheme is judged as a path, so refused in a base clone: `local://` and `vault://`
 * are files, `conflict://` rewrites files of the repo, `cfg://` can save a settings file, `ssh://`
 * writes a remote file (this host included), `mcp://` does what its server does, and a bare
 * `proc://<id>` types into a service, perhaps a shell the shell gate never sees. No segment may
 * be `.` or `..`. */
const SEGMENT = String.raw`(?!\.{1,2}(?:[/?]|$))[\w.-]+`;
const NO_FILE = new RegExp(String.raw`^(?:agent://${SEGMENT}(?:/${SEGMENT})*(?:\?[\w=&-]+)?|proc://${SEGMENT}/(?:kill|mode))$`);

/** The paths a `write` names, or "no-file" when every target is an address in `NO_FILE`. A call
 * that names a path beside such an address is judged whole. */
function writePaths(input: Record<string, unknown>): string[] | "no-file" | undefined {
  const found = keyedPaths(input);
  return found?.length && found.every((target) => NO_FILE.test(target)) ? "no-file" : found;
}

/** Every mode: the path-named keys (path, paths, a rename target), the paths its `input` text
 * names, and each patch item's `diff` headers. */
function editPaths(input: Record<string, unknown>): string[] | undefined {
  const out = keyedPaths(input);
  if (out === undefined) return undefined;
  const texts: unknown[] = [input.input];
  if (Array.isArray(input.edits)) for (const item of input.edits) texts.push((item as { diff?: unknown } | null)?.diff);
  for (const text of texts) {
    if (typeof text !== "string") continue;
    const found = textPaths(text);
    if (found === undefined) return undefined;
    out.push(...found);
  }
  return out;
}

function astEditPaths(input: Record<string, unknown>): string[] | undefined {
  return keyedPaths(input);
}

const WRITERS: Record<string, (input: Record<string, unknown>) => string[] | "no-file" | undefined> = {
  write: writePaths,
  edit: editPaths,
  ast_edit: astEditPaths,
};

/** Path-named keys anywhere in an input; an absolute or `~/` one-line string too (sec-2: the
 * edit decision expands `~`). */
function scanned(value: unknown, key: string | undefined, out: Set<string>): void {
  if (typeof value === "string") {
    const pathLike = isAbsolute(value) || value === "~" || value.startsWith("~/");
    if (isPath(value) && ((key !== undefined && PATH_KEYS.has(key)) || pathLike)) out.add(value);
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value) scanned(item, key, out);
    return;
  }
  if (value && typeof value === "object") {
    for (const [k, v] of Object.entries(value)) scanned(v, k, out);
  }
}

/** `target` as omp's own path resolver reads it (`unwrapHashlineHeaderPath` then `expandPath`,
 * read in omp 19.8.14): a copied `[path#TAG]` wrapper, a `:` or an `@` before a path, and a
 * `file://` address come off, Unicode spaces become plain ones, and `~name` is `~/name`. As
 * written, each of these but `file://` looks relative, so a path outside a workspace would be
 * judged inside it (d-r4). */
function ompReading(target: string): string {
  const wrapped = /^\[(?:([^]+)#[0-9A-Fa-f]{4}|([^#]+))\]$/.exec(target.trimEnd());
  const path = (wrapped?.[1] ?? wrapped?.[2] ?? target)
    .replace(/^:(?=[/\\~]|\.\.?[/\\])/, "")
    .replace(/^@(?=\/|~\/|~$)/, "")
    .replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " ");
  if (/^file:\/\//i.test(path)) {
    try {
      return fileURLToPath(path);
    } catch {
      return path; // omp keeps an address it cannot convert as it is
    }
  }
  return path.replace(/^~(?=[^/])/, "~/");
}

/** Every path to judge for the paths an input names: each as written and as omp reads it. */
function bothReadings(paths: Iterable<string>): string[] {
  return [...new Set([...paths].flatMap((path) => [path, ompReading(path)]))];
}

/** What the gate must judge for one `tool_call`. */
export function writeTargets(toolName: unknown, input: unknown): Targets {
  if (typeof toolName !== "string" || NOT_WRITERS.has(toolName)) return { kind: "skip" };
  const args = input && typeof input === "object" && !Array.isArray(input) ? (input as Record<string, unknown>) : undefined;
  const extract = WRITERS[toolName];
  if (extract) {
    const found = args ? extract(args) : undefined;
    if (found === "no-file") return { kind: "skip" };
    return found?.length ? { kind: "paths", paths: bothReadings(found) } : { kind: "unreadable" };
  }
  const found = new Set<string>();
  scanned(args, undefined, found);
  return found.size > 0 ? { kind: "paths", paths: bothReadings(found) } : { kind: "skip" };
}
