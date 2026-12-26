// The approval guard — the TypeScript port of plugins/super-fr/hooks/fr-approval-guard.sh and its
// matcher, plugins/super-fr/hooks/lib/fr-approval-command.sh (spec
// 2026-12-batch-only-operator-approves R9).
//
// (Its parity marker is on the adapters that run it: the OpenCode plugin's and the omp
// extension's index.ts.)
//
// A session that works on an fr run may not merge a PR, mark one ready, add `approved-fr`,
// `preapproved-fr` or a gate's pass label, or remove a gate's label through `gh`. A session works
// on a run while it, or the session that started it, is bound to a workspace that still exists or
// holds a pipeline sentinel. Any other session may run these commands, so an orchestrator merges
// when the operator asks. State that cannot be read allows: the guard is for a session fr knows
// is on a run.
//
// The matcher judges a `gh` (also by its full path) that stands where a command starts. It is a
// small shell lexer, the same one as the bash library's awk program, rule for rule:
// tests/fixtures/approval-commands.json holds the commands both must answer alike, and
// test/approval.test.ts runs every one through both. A rule changed in one alone fails it.
//
// A guard against habit, not a boundary: a script file, another program or an alias can still
// call the forge.
//
// Never throws.
import { existsSync, statSync } from "node:fs";
import { join } from "node:path";
import { boundWorktree } from "./binding";
import { frHome, readRepoRoot, readWorkspaces, sentinelPath } from "./sentinel";

const SHELLS = new Set(["sh", "bash", "zsh", "dash", "ksh"]);
const RESERVED = new Set(["if", "then", "elif", "else", "do", "while", "until", "!", "{"]);
/** Words that run the command after them, with the options of each that take a value. */
const WRAPPERS: Record<string, Set<string>> = {
  env: new Set(["-u", "-C", "-S", "-P"]),
  command: new Set(),
  builtin: new Set(),
  exec: new Set(["-a"]),
  nohup: new Set(),
  time: new Set(),
  xargs: new Set(["-I", "-L", "-n", "-P", "-s", "-d", "-E", "-a", "-J", "-R", "-S"]),
  sudo: new Set(["-u", "-g", "-h", "-p", "-C", "-D", "-U", "-r", "-t"]),
  doas: new Set(["-u", "-C"]),
  nice: new Set(["-n"]),
  timeout: new Set(["-s", "-k", "--signal", "--kill-after"]),
  stdbuf: new Set(["-i", "-o", "-e"]),
  caffeinate: new Set(["-t", "-w"]),
};
const UV_RUN_VALUES = new Set(["--with", "--project", "--directory", "--python", "--package", "--extra", "--group", "--env-file", "-p"]);
const API_VALUES = new Set(["-H", "--header", "-q", "--jq", "-t", "--template", "--hostname", "--cache", "-p", "--preview"]);
const API_FIELDS = new Set(["-f", "-F", "--field", "--raw-field"]);
const ALWAYS_MUTATIONS = [
  "mergePullRequest",
  "enqueuePullRequest",
  "enablePullRequestAutoMerge",
  "markPullRequestReadyForReview",
  "addLabelsToLabelable",
  "removeLabelsFromLabelable",
  "clearLabelsFromLabelable",
];
const LABEL_MUTATIONS = ["updatePullRequest", "updateIssue"];
const APPROVAL_LABELS = new Set(["approved-fr", "preapproved-fr", "fr-queue:release"]);
const MAX_DEPTH = 4;

/** A label whose adding is an approval or a gate's pass. */
export function addProtected(label: string): boolean {
  return APPROVAL_LABELS.has(label) || (label.startsWith("gate:") && label.endsWith("-passed"));
}

/** A label whose removal opens a gate: a `gate:` hold, not a pass. */
export function removeProtected(label: string): boolean {
  return label.startsWith("gate:") && !label.endsWith("-passed");
}

function defProtected(label: string): boolean {
  return APPROVAL_LABELS.has(label) || label.startsWith("gate:");
}

/** Whether `text` (lower case) names a label whose adding is protected. */
function namesProtected(text: string): boolean {
  return text.includes("approved-fr") || text.includes("fr-queue:release") || /gate:[a-z0-9@._-]*-passed/.test(text);
}

type Cmd = { words: string[]; sep: string; bodies: string[] };

/** `s` split into simple commands: words after quote removal, the separator that ends each, and
 * the heredoc bodies each reads. Redirection targets are dropped; a comment ends at its line. */
export function lex(s: string): Cmd[] {
  const cmds: Cmd[] = [{ words: [], sep: "", bodies: [] }];
  const pending: { cmd: number; delim: string; strip: boolean }[] = [];
  let w = "";
  let inWord = false;
  let redirect = false;
  let heredoc = 0; // 1: the next word is a heredoc's delimiter; 2: the same, with tabs stripped
  const n = s.length;

  const endWord = (): void => {
    if (inWord) {
      if (heredoc) pending.push({ cmd: cmds.length - 1, delim: w, strip: heredoc === 2 });
      else if (!redirect) cmds[cmds.length - 1].words.push(w);
      heredoc = 0;
      redirect = false;
    }
    w = "";
    inWord = false;
  };
  const endCmd = (sep: string): void => {
    endWord();
    cmds[cmds.length - 1].sep = sep;
    cmds.push({ words: [], sep: "", bodies: [] });
  };

  let i = 0;
  while (i < n) {
    const c = s[i];
    if (c === " " || c === "\t") {
      endWord();
      i += 1;
    } else if (c === "\n") {
      endCmd("\n");
      i += 1;
      for (const doc of pending.splice(0)) {
        let body = "";
        while (i < n) {
          let end = s.indexOf("\n", i);
          if (end < 0) end = n;
          let line = s.slice(i, end);
          i = end + 1;
          if (doc.strip) line = line.replace(/^\t+/, "");
          if (line === doc.delim) break;
          body += `${line}\n`;
        }
        cmds[doc.cmd].bodies.push(body);
      }
    } else if (c === "\\") {
      if (s[i + 1] === "\n") {
        i += 2;
      } else {
        if (i + 1 < n) w += s[i + 1];
        inWord = true;
        i += 2;
      }
    } else if (c === "'") {
      let end = s.indexOf("'", i + 1);
      if (end < 0) end = n;
      w += s.slice(i + 1, end);
      inWord = true;
      i = end + 1;
    } else if (c === '"') {
      i += 1;
      while (i < n && s[i] !== '"') {
        if (s[i] === "\\" && i + 1 < n && '$`"\\\n'.includes(s[i + 1])) {
          if (s[i + 1] !== "\n") w += s[i + 1];
          i += 2;
        } else {
          w += s[i];
          i += 1;
        }
      }
      inWord = true;
      i += 1;
    } else if (c === "$" && s[i + 1] === "'") {
      i += 2;
      while (i < n && s[i] !== "'") {
        if (s[i] === "\\" && i + 1 < n) {
          w += s[i + 1];
          i += 2;
        } else {
          w += s[i];
          i += 1;
        }
      }
      inWord = true;
      i += 1;
    } else if (c === "$" && s[i + 1] === "(") {
      endCmd("$(");
      i += 2;
    } else if (c === "#" && !inWord) {
      while (i < n && s[i] !== "\n") i += 1;
    } else if (c === ";") {
      endCmd(";");
      i += s[i + 1] === ";" || s[i + 1] === "&" ? 2 : 1;
    } else if (c === "&") {
      if (s[i + 1] === "&") {
        endCmd("&&");
        i += 2;
      } else if (s[i + 1] === ">") {
        endWord();
        redirect = true;
        i += 2;
        if (s[i] === ">") i += 1;
      } else {
        endCmd("&");
        i += 1;
      }
    } else if (c === "|") {
      if (s[i + 1] === "|") {
        endCmd("||");
        i += 2;
      } else {
        endCmd("|");
        i += s[i + 1] === "&" ? 2 : 1;
      }
    } else if (c === "(" || c === ")" || c === "`") {
      endCmd(c);
      i += 1;
    } else if (c === "<" || c === ">") {
      if (inWord && /^[0-9]+$/.test(w)) {
        w = "";
        inWord = false;
      } else {
        endWord();
      }
      if (s[i + 1] === "(") {
        endCmd("(");
        i += 2;
      } else if (s.startsWith("<<<", i)) {
        redirect = true;
        i += 3;
      } else if (s.startsWith("<<-", i)) {
        heredoc = 2;
        i += 3;
      } else if (s.startsWith("<<", i)) {
        heredoc = 1;
        i += 2;
      } else {
        i += 1;
        while (i < n && "<>&|".includes(s[i])) i += 1;
        redirect = true;
      }
    } else {
      w += c;
      inWord = true;
      i += 1;
    }
  }
  endCmd("");
  return cmds;
}

function basename(word: string): string {
  return word.slice(word.lastIndexOf("/") + 1);
}

const ASSIGNMENT = /^[A-Za-z_][A-Za-z0-9_]*\+?=/;

/** The index of the command word of `words` from `from`: past assignments, reserved words,
 * wrappers and `uv run`; -1 when there is none, or the command only looks one up
 * (`command -v`). */
function head(words: readonly string[], from: number): number {
  let i = from;
  const n = words.length;
  for (;;) {
    while (i < n && (ASSIGNMENT.test(words[i]) || RESERVED.has(words[i]))) i += 1;
    if (i >= n) return -1;
    const b = basename(words[i]);
    if (Object.hasOwn(WRAPPERS, b)) {
      if (b === "command" && i + 1 < n && /^-[vV]/.test(words[i + 1])) return -1;
      const values = WRAPPERS[b];
      i += 1;
      while (i < n && words[i].startsWith("-") && words[i] !== "-") {
        if (words[i] === "--") {
          i += 1;
          break;
        }
        i += values.has(words[i]) ? 2 : 1;
      }
      if (b === "timeout" && i < n && /^[0-9.]+[smhd]?$/.test(words[i])) i += 1;
      continue;
    }
    if (b === "uv" && words[i + 1] === "run") {
      i += 2;
      while (i < n && words[i].startsWith("-")) i += UV_RUN_VALUES.has(words[i]) ? 2 : 1;
      continue;
    }
    return i;
  }
}

/** Whether the command of `words` is a shell that reads its commands from stdin. */
function shellReader(words: readonly string[]): boolean {
  const i = head(words, 0);
  if (i < 0 || !SHELLS.has(basename(words[i]))) return false;
  return words.slice(i + 1).every((x) => x.startsWith("-") && !/^-[A-Za-z]*c[A-Za-z]*$/.test(x));
}

function flagValues(args: readonly string[], names: readonly string[]): string[] {
  const out: string[] = [];
  for (let j = 0; j < args.length; j += 1) {
    for (const name of names) {
      if (args[j] === name && j + 1 < args.length) out.push(args[j + 1]);
      else if (args[j].startsWith(`${name}=`)) out.push(args[j].slice(name.length + 1));
    }
  }
  return out;
}

function labelsOf(values: readonly string[]): string[] {
  return values.flatMap((v) => v.split(",")).map((l) => l.trim().toLowerCase());
}

function judgeApi(args: readonly string[]): string | undefined {
  let method = "";
  let route = "";
  let input = false;
  const fields: string[] = [];
  for (let j = 0; j < args.length; ) {
    const a = args[j];
    if (a === "-X" || a === "--method") {
      method = args[j + 1] ?? "";
      j += 2;
    } else if (a.startsWith("--method=")) {
      method = a.slice(9);
      j += 1;
    } else if (a.startsWith("-X")) {
      method = a.slice(2);
      j += 1;
    } else if (API_FIELDS.has(a)) {
      fields.push(args[j + 1] ?? "");
      j += 2;
    } else if (a.startsWith("--field=") || a.startsWith("--raw-field=")) {
      fields.push(a.slice(a.indexOf("=") + 1));
      j += 1;
    } else if (/^-[fF]./.test(a)) {
      fields.push(a.slice(2));
      j += 1;
    } else if (a === "--input") {
      input = true;
      j += 2;
    } else if (API_VALUES.has(a)) {
      j += 2;
    } else {
      if (!a.startsWith("-") && route === "") route = a;
      j += 1;
    }
  }
  method = method.toUpperCase() || (fields.length > 0 || input ? "POST" : "GET");
  route = route.replace(/^[a-z]+:\/\/[^/]*/i, "").replace(/^\/+/, "").replace(/\?.*$/, "").toLowerCase().replace(/%3a/g, ":");
  if (route === "graphql") {
    const text = args.join(" ");
    const hit =
      ALWAYS_MUTATIONS.find((m) => text.includes(m)) ?? (text.includes("labelIds") ? LABEL_MUTATIONS.find((m) => text.includes(m)) : undefined);
    return hit ? `gh api graphql ${hit}` : undefined;
  }
  if (method === "GET" || method === "HEAD") return undefined;
  const matched = `gh api ${method} ${route}`;
  if (/(^|\/)pulls\/[^/]+\/merge$/.test(route)) return matched;
  const issueLabels = /(^|\/)issues\/[^/]+\/labels(\/(.*))?$/.exec(route);
  if (issueLabels) {
    const name = issueLabels[3];
    if (name) return method === "DELETE" && removeProtected(name) ? matched : undefined;
    if (method === "PUT" || method === "DELETE") return matched;
    return fields.some((f) => namesProtected(f.toLowerCase())) ? matched : undefined;
  }
  const definition = /(^|\/)repos\/[^/]+\/[^/]+\/labels\/(.+)$/.exec(route);
  if (definition) return (method === "PATCH" || method === "DELETE") && defProtected(definition[2]) ? matched : undefined;
  if (/(^|\/)(issues|pulls)\/[^/]+$/.test(route) && fields.some((f) => f.startsWith("labels"))) return matched;
  return undefined;
}

function judgeGh(args: readonly string[]): string | undefined {
  if (args.includes("--help") || args.includes("-h")) return undefined;
  const pos: string[] = [];
  for (let j = 0; j < args.length && pos.length < 2; ) {
    if (args[j] === "-R" || args[j] === "--repo") j += 2;
    else {
      if (!args[j].startsWith("-")) pos.push(args[j]);
      j += 1;
    }
  }
  const [sub, verb] = pos;
  if (sub === "pr" && verb === "merge") return "gh pr merge";
  if (sub === "pr" && verb === "ready") return args.some((a) => a === "--undo" || a.startsWith("--undo=")) ? undefined : "gh pr ready";
  if ((sub === "pr" || sub === "issue") && verb === "edit") {
    const added = labelsOf(flagValues(args, ["--add-label"])).find(addProtected);
    if (added !== undefined) return `gh ${sub} edit --add-label ${added}`;
    const removed = labelsOf(flagValues(args, ["--remove-label"])).find(removeProtected);
    if (removed !== undefined) return `gh ${sub} edit --remove-label ${removed}`;
    return undefined;
  }
  if ((sub === "pr" || sub === "issue") && verb === "create") {
    const added = labelsOf(flagValues(args, ["--label", "-l"])).find(addProtected);
    return added === undefined ? undefined : `gh ${sub} create --label ${added}`;
  }
  if (sub === "label" && (verb === "delete" || verb === "edit")) {
    const at = args.indexOf(verb);
    const named = args
      .slice(at + 1)
      .map((a) => a.toLowerCase())
      .find(defProtected);
    return named === undefined ? undefined : `gh label ${verb} ${named}`;
  }
  if (sub === "api") return judgeApi(args.slice(args.indexOf("api") + 1));
  return undefined;
}

function judgeWords(words: readonly string[], from: number, depth: number): string | undefined {
  const i = head(words, from);
  if (i < 0) return undefined;
  const b = basename(words[i]);
  if (b === "gh") return judgeGh(words.slice(i + 1));
  if (SHELLS.has(b)) {
    for (let j = i + 1; j < words.length && words[j].startsWith("-") && words[j] !== "--"; j += 1) {
      if (/^-[A-Za-z]*c[A-Za-z]*$/.test(words[j])) return j + 1 < words.length ? judge(words[j + 1], depth + 1) : undefined;
    }
    return undefined;
  }
  if (b === "fr" && words[i + 1] === "isolation" && words[i + 2] === "exec") {
    const k = words.indexOf("--", i + 3);
    if (k < 0) return undefined;
    return words.length - k - 1 === 1 ? judge(words[k + 1], depth + 1) : judgeWords(words, k + 1, depth);
  }
  const k = words.indexOf("--", i + 1);
  return k < 0 ? undefined : judgeWords(words, k + 1, depth);
}

function judge(s: string, depth: number): string | undefined {
  if (depth > MAX_DEPTH) return undefined;
  const cmds = lex(s);
  // Each command's pipeline: the commands joined to it by `|`.
  const pipeline: number[] = [];
  let id = 0;
  cmds.forEach((cmd, k) => {
    pipeline[k] = id;
    if (cmd.sep !== "|") id += 1;
  });
  for (let k = 0; k < cmds.length; k += 1) {
    const matched = judgeWords(cmds[k].words, 0, depth);
    if (matched) return matched;
    if (cmds[k].bodies.length === 0) continue;
    if (!cmds.some((other, m) => pipeline[m] === pipeline[k] && shellReader(other.words))) continue;
    for (const body of cmds[k].bodies) {
      const inBody = judge(body, depth + 1);
      if (inBody) return inBody;
    }
  }
  return undefined;
}

/** What `command` runs that R9 refuses, named (`gh pr merge`, `gh pr edit --add-label
 * approved-fr`, `gh api PUT repos/o/r/pulls/5/merge`, …), or undefined. Never throws. */
export function matchApprovalCommand(command: string): string | undefined {
  try {
    if (!command.includes("gh") || !/merge|ready|label|enqueue|approved|passed|fr-queue/i.test(command)) return undefined;
    return judge(command, 0);
  } catch {
    return undefined;
  }
}

function isDir(path: string): boolean {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
}

/** Where the first of `sessionIDs` that works on a run works: the workspace it is bound to, else
 * the first existing workspace its pipeline sentinel lists, else that pipeline's repo. Undefined
 * when none of them is bound to a workspace that exists or holds a readable sentinel. */
export function runWorkspace(sessionIDs: readonly string[]): string | undefined {
  try {
    for (const id of sessionIDs) {
      const bound = boundWorktree(id);
      if (bound) return `workspace ${bound}`;
    }
    for (const id of sessionIDs) {
      if (!id || id.includes("/")) continue;
      const sentinel = sentinelPath(id);
      if (!existsSync(sentinel)) continue;
      const repoRoot = readRepoRoot(sentinel);
      if (!repoRoot) continue;
      const ws = readWorkspaces(sentinel)
        .map((entry) => join(frHome(), ".cache", "fr", entry))
        .find(isDir);
      return ws ? `workspace ${ws}` : `its fr pipeline in ${repoRoot}`;
    }
  } catch {
    // unreadable state allows
  }
  return undefined;
}

/** The refusal for `matched` in a session working at `where`; the bash hooks write the same. */
export function approvalRefusal(matched: string, where: string): string {
  return (
    `fr-approval-guard: this session works on an fr run (${where}), so it may not run \`${matched}\`. ` +
    "Merging a PR, marking one ready, adding approved-fr, preapproved-fr or a gate's pass label, and " +
    "removing a gate's label are the operator's, or a session's outside the run: ask the operator."
  );
}

/** The refusal for `command` run by the session whose own id and ancestors' ids (nearest first)
 * are `sessionIDs()`, or undefined to allow. The ids are asked only for a matched command. */
export async function decideApproval(
  command: string,
  sessionIDs: () => Promise<readonly string[]> | readonly string[]
): Promise<string | undefined> {
  try {
    const matched = matchApprovalCommand(command);
    if (!matched) return undefined;
    const where = runWorkspace(await sessionIDs());
    return where ? approvalRefusal(matched, where) : undefined;
  } catch {
    return undefined;
  }
}
