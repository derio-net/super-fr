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
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { expandHome } from "@derio-net/fr-harness-core/src/edit";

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
  "rename", // where a `patch` edit moves its file (d-r16)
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
    if (key === "rename" && value === null) return true; // an optional field left out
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
 * three text shapes it is; undefined when a line looks like a header but is not a strict one.
 * A hashline section also names where an `MV <path>` line moves its file (d-r8). omp reads that
 * line as a move wherever it stands, and only in capitals: it takes a content line without its
 * `+` too, so a script's `mv a b` is content (d-r15). */
function textPaths(text: string): string[] | undefined {
  const out: string[] = [];
  let hashline = false;
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\r$/, "");
    // omp always takes one pair of quotes off the destination: never judge it with them on (d-r13)
    const moved = hashline ? /^\s*MV\s+(?:"(.+)"|'(.+)'|(.*\S))\s*$/.exec(line) : null;
    if (moved) {
      out.push(moved[1] ?? moved[2] ?? moved[3]);
      continue;
    }
    for (const shape of TEXT_SHAPES) {
      const path = shape.path(line);
      if (path !== undefined) {
        hashline = shape.name === "hashline";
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

/** One rewrite each that omp makes of a path before it opens it (read in omp 19.8.14: its path
 * resolver, the `write` header unwrap, the `ast_edit` list and the edit engine's quotes). */
const REWRITES: ReadonlyArray<(path: string) => string> = [
  (path) => path.trim(),
  (path) => path.replace(/^(["'])(.*)\1$/, "$2"),
  (path) => path.replace(/^\[(.+)#[0-9A-Fa-f]{4}\]$/, "$1"),
  (path) => path.replace(/^\[([^#]+)\]$/, "$1"),
  (path) => path.replace(/^:(?=[/\\~]|\.\.?[/\\])/, ""),
  (path) => path.replace(/^@(?=\/|~\/|~$)/, ""),
  (path) => path.replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " "),
  (path) => (path.startsWith("~\\") ? (process.env.HOME || homedir()) + path.slice(1) : path.replace(/^~(?=[^/])/, "~/")),
  (path) => {
    if (!/^file:\/\//i.test(path)) return path;
    try {
      return fileURLToPath(path);
    } catch {
      return path; // omp keeps an address it cannot convert as it is
    }
  },
];

/** Every path to judge for the paths an input names: each as written, and whatever omp's rewrites
 * make of it, in any order and as often as they apply. As written, most of these spellings look
 * relative, so a path outside a workspace would be judged inside it (d-r4). A rewrite omp would
 * not make only adds a path to judge, so it can refuse more, never less. */
function everyReading(paths: Iterable<string>): string[] {
  const out = new Set(paths);
  for (const path of out) {
    for (const rewrite of REWRITES) out.add(rewrite(path));
  }
  out.delete("");
  return [...out];
}

/** Whether something is at `path` (for a glob, at its fixed part; a trailing `:<lines>` is left
 * out), relative to `base`. A relative path with no known base counts as there. */
function isThere(path: string, base: string | undefined): boolean {
  return everyReading([path]).some((reading) =>
    [reading, reading.replace(/(?<=.):[^/]*$/, "")].some((name) => {
      const segments = name.split("/");
      const glob = segments.findIndex((segment) => /[*?[{]/.test(segment));
      const fixed = expandHome(glob < 0 ? name : segments.slice(0, glob).join("/") || (name.startsWith("/") ? "/" : "."));
      return isAbsolute(fixed) ? existsSync(fixed) : base === undefined || existsSync(resolve(base, fixed));
    })
  );
}

/** A list or a list entry as omp takes it: trimmed, then one pair of double quotes off. */
const bare = (text: string) => text.trim().replace(/^"(.*)"$/, "$1");

/** The entries omp makes of one `ast_edit` path (d-r5), by its own rule: none when the whole is
 * there (a glob never is); else split on `;`; else on `,` when some part is there; else on
 * spaces, or on both, when every part is. So a name with a space or a comma stays one path
 * (d-r10). Entries come out as omp uses them, never with a space or quotes around (d-r14). */
function listEntries(list: string, base: string | undefined): string[] {
  const path = bare(list);
  if (!/[;,\s]/.test(path) || (!/[*?[{]/.test(path) && isThere(path, base))) return [];
  const cut = (separator: string | RegExp) => path.split(separator).map(bare).filter(Boolean);
  const there = (entry: string) => isThere(entry, base);
  if (path.includes(";")) return cut(";");
  if (path.includes(",") && cut(",").some(there)) return cut(",");
  return [cut(/\s+/), cut(/[,\s]+/)].find((entries) => entries.every(there)) ?? [];
}

/** What the gate must judge for one `tool_call`. `base` is the directory its relative paths
 * mean, when that is known. */
export function writeTargets(toolName: unknown, input: unknown, base?: string): Targets {
  if (typeof toolName !== "string" || NOT_WRITERS.has(toolName)) return { kind: "skip" };
  const args = input && typeof input === "object" && !Array.isArray(input) ? (input as Record<string, unknown>) : undefined;
  const extract = WRITERS[toolName];
  if (extract) {
    const found = args ? extract(args) : undefined;
    if (found === "no-file") return { kind: "skip" };
    if (!found?.length) return { kind: "unreadable" };
    // omp splits only what `paths` holds: a `// a; b` in an op's pattern is code (d-r17)
    const lists = toolName === "ast_edit" ? [args?.paths].flat().filter(isPath) : [];
    return { kind: "paths", paths: everyReading([...found, ...lists.flatMap((list) => listEntries(list, base))]) };
  }
  const found = new Set<string>();
  scanned(args, undefined, found);
  return found.size > 0 ? { kind: "paths", paths: everyReading(found) } : { kind: "skip" };
}
