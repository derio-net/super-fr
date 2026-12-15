// The shipped rules' decision half (consumer-delivery R2; spec 2026-12-15-omp-harness R4):
// the rule texts, loaded from a delivered `rules/` directory, and the duplicate test that
// decides which of them a system prompt still lacks. Each adapter appends what this returns
// in its own harness's shape (OpenCode: a `{type: "text"}` part on the `context` hook; omp: a
// string in `before_agent_start`'s system prompt).
//
// A rule counts as present when a part already CONTAINS its text, or names the same rule
// file in an `Instructions from: <path>/<file>` header (opencode.json's loader writes one), so
// a checkout whose mirror differs from the installed copy still gets one copy. The header
// format is OpenCode's own, read from the opencode v2.3.0 binary (2026-11-18): its
// instruction renderer is `Instructions from: ${path}\n${content}`, several files joined by
// "\n\n" in ONE part, so the header is matched anywhere in a part, the path absolute.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

/** One shipped rule: its text, the trimmed text a system part is searched for, and the
 * `Instructions from: <path>/<file>` header that names the same file. */
export type Rule = { text: string; compare: string; header: RegExp };

function escapeRe(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** A load's rules, and whether every file was read (a failed read is retried). */
export type Loaded = { rules: Rule[]; complete: boolean };

function errCode(err: unknown): unknown {
  return (err as { code?: unknown } | null | undefined)?.code;
}

function errText(err: unknown): string {
  const code = errCode(err);
  if (typeof code === "string") return code;
  return err instanceof Error ? err.message : String(err);
}

/** The `*.md` rules in `dir`, in name order. A missing dir is no rules and complete; a dir
 * that cannot be listed, or a file that cannot be read, warns once and is incomplete. */
export function loadRules(
  dir: string,
  readdir: (dir: string) => string[],
  readFile: (path: string) => string,
  warn: (line: string) => void
): Loaded {
  let names: string[];
  try {
    names = readdir(dir).filter((n) => n.endsWith(".md")).sort();
  } catch (err) {
    // No rules dir: the in-tree plugin's designed state, silent and final.
    if (errCode(err) === "ENOENT") return { rules: [], complete: true };
    warn(`super-fr: cannot list the rules dir ${dir} (${errText(err)}); no shipped rule is injected.`);
    return { rules: [], complete: false };
  }
  const rules: Rule[] = [];
  let complete = true;
  for (const name of names) {
    const path = join(dir, name);
    try {
      const text = readFile(path);
      const header = new RegExp(`Instructions from: \\S*[/\\\\]${escapeRe(name)}(?:\\s|$)`);
      if (text.trim() !== "") rules.push({ text, compare: text.trim(), header });
    } catch (err) {
      // An unreadable file is skipped; the rest still load.
      complete = false;
      warn(`super-fr: cannot read the rule file ${path} (${errText(err)}); that rule is not injected.`);
    }
  }
  return { rules, complete };
}

export function partText(part: unknown): string | undefined {
  if (typeof part === "string") return part;
  const text = (part as { text?: unknown } | null | undefined)?.text;
  return typeof text === "string" ? text : undefined;
}

/** The rules `system` does not hold yet, in load order. A part is a string or carries a
 * string `text`; anything else holds nothing. */
export function missingRules(rules: readonly Rule[], system: readonly unknown[]): Rule[] {
  return rules.filter(
    (rule) =>
      !system.some((part) => {
        const t = partText(part);
        return t !== undefined && (t.includes(rule.compare) || rule.header.test(t));
      })
  );
}
