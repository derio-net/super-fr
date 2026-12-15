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

/** The paths an `edit` `input` text names, in whichever of its three text modes it is. */
function inputTextPaths(text: string): string[] {
  const out: string[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\r$/, "");
    const sloppy = SLOPPY_OPEN.exec(line);
    if (sloppy) {
      out.push(sloppy[1].trim());
      continue;
    }
    const section = HASHLINE_SECTION.exec(line);
    if (section) {
      out.push(section[1].trim());
      continue;
    }
    const prefix = PATCH_PREFIXES.find((p) => line.startsWith(p));
    if (prefix) out.push(line.slice(prefix.length).trim());
  }
  return out.filter(Boolean);
}

function writePaths(input: Record<string, unknown>): string[] {
  return isPath(input.path) ? [input.path] : [];
}

function editPaths(input: Record<string, unknown>): string[] {
  const text = typeof input.input === "string" ? inputTextPaths(input.input) : [];
  return [...namedPaths(input), ...text];
}

function astEditPaths(input: Record<string, unknown>): string[] {
  return namedPaths(input);
}

const WRITERS: Record<string, (input: Record<string, unknown>) => string[]> = {
  write: writePaths,
  edit: editPaths,
  ast_edit: astEditPaths,
};

/** Path-named keys anywhere in an unknown tool's input; an absolute one-line string too. */
function scanned(value: unknown, key: string | undefined, out: Set<string>): void {
  if (typeof value === "string") {
    if (isPath(value) && ((key !== undefined && PATH_KEYS.has(key)) || isAbsolute(value))) out.add(value);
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
    const paths = args ? [...new Set(extract(args))] : [];
    return paths.length > 0 ? { kind: "paths", paths } : { kind: "unreadable" };
  }
  const found = new Set<string>();
  scanned(args, undefined, found);
  return found.size > 0 ? { kind: "paths", paths: [...found] } : { kind: "skip" };
}
