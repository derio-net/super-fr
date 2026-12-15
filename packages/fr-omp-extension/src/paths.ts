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

/** `path` and `paths`, as the event names them (write, replace, patch, hashline, ast_edit). */
function namedPaths(input: Record<string, unknown>): string[] {
  const out: string[] = [];
  if (isPath(input.path)) out.push(input.path);
  if (Array.isArray(input.paths)) for (const p of input.paths) if (isPath(p)) out.push(p);
  return out;
}

const SLOPPY_OPEN = /^@@:open (.+)$/;
const HASHLINE_SECTION = /^\[(.+)#[^\]#]*\]$/;
const PATCH_PREFIXES = ["*** Add File:", "*** Update File:", "*** Delete File:", "*** Move to:"];
const PATCH_FRAMES = new Set(["*** Begin Patch", "*** End Patch", "*** End of File"]);

// What a header looks like to a reader more lenient than the strict forms above: leading
// whitespace, another case, spaces around the colon, a variant verb. A line that LOOKS like a
// section header but is not one of the strict forms may be read differently by fr and by omp's
// own parser, so the whole input is unreadable and the gate fails closed (review
// finding sec-1): a smuggled second header never rides along with an allowed path.
const LOOSE_PATCH = /^\s*\*\*\*/;
const LOOSE_SLOPPY = /^\s*@@\s*:\s*open\b/i;
const LOOSE_HASHLINE = /^\s*\[[^\]]*#[^\]]*\]\s*$/;

/** The paths an `edit` text (its `input`, or a patch item's `diff`) names, in whichever of the
 * three text modes it is; undefined when a line looks like a header but is not a strict one. */
function textPaths(text: string): string[] | undefined {
  const out: string[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\r$/, "");
    const sloppy = SLOPPY_OPEN.exec(line);
    if (sloppy) {
      out.push(sloppy[1].trim());
      continue;
    }
    if (LOOSE_SLOPPY.test(line)) return undefined;
    const section = HASHLINE_SECTION.exec(line);
    if (section) {
      out.push(section[1].trim());
      continue;
    }
    if (LOOSE_HASHLINE.test(line)) return undefined;
    if (PATCH_FRAMES.has(line)) continue;
    const prefix = PATCH_PREFIXES.find((p) => line.startsWith(p));
    if (prefix) {
      const path = line.slice(prefix.length).trim();
      if (!path) return undefined;
      out.push(path);
      continue;
    }
    if (LOOSE_PATCH.test(line)) return undefined;
  }
  return out.filter(Boolean);
}

function writePaths(input: Record<string, unknown>): string[] | undefined {
  return isPath(input.path) ? [input.path] : [];
}

/** Every mode: the named path/paths, the paths its `input` text names, each patch item's
 * `diff` headers, and any other path-named key (a rename target) the input carries. */
function editPaths(input: Record<string, unknown>): string[] | undefined {
  const out = namedPaths(input);
  const texts: unknown[] = [input.input];
  if (Array.isArray(input.edits)) for (const item of input.edits) texts.push((item as { diff?: unknown } | null)?.diff);
  for (const text of texts) {
    if (typeof text !== "string") continue;
    const found = textPaths(text);
    if (found === undefined) return undefined;
    out.push(...found);
  }
  const rest = new Set<string>();
  const { input: _text, old_string: _old, new_string: _new, ...others } = input;
  scanned(others, undefined, rest);
  return [...out, ...rest];
}

function astEditPaths(input: Record<string, unknown>): string[] | undefined {
  return namedPaths(input);
}

const WRITERS: Record<string, (input: Record<string, unknown>) => string[] | undefined> = {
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

/** What the gate must judge for one `tool_call`. */
export function writeTargets(toolName: unknown, input: unknown): Targets {
  if (typeof toolName !== "string" || NOT_WRITERS.has(toolName)) return { kind: "skip" };
  const args = input && typeof input === "object" && !Array.isArray(input) ? (input as Record<string, unknown>) : undefined;
  const extract = WRITERS[toolName];
  if (extract) {
    const found = args ? extract(args) : undefined;
    const paths = [...new Set(found ?? [])];
    return found !== undefined && paths.length > 0 ? { kind: "paths", paths } : { kind: "unreadable" };
  }
  const found = new Set<string>();
  scanned(args, undefined, found);
  return found.size > 0 ? { kind: "paths", paths: [...found] } : { kind: "skip" };
}
