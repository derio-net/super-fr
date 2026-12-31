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
// holds a live pipeline sentinel, or while its own directory is a valid fr workspace. Any other
// session may run these commands, so an orchestrator merges when the operator asks. State that
// cannot be read allows: the guard is for a session fr knows is on a run.
//
// The matcher takes three steps. `script` drops the body of each here-document, unless a shell reads
// it. `scan` walks the quotes once and cuts the text into simple commands: white space inside quotes
// is hidden, so quoted text stays one word, and `$(` and a backtick open a command of their own, also
// inside double quotes. `judge` finds the command word past assignments and wrappers, queues the
// argument of `sh -c`, `eval`, `fr isolation exec` and `fr hosts run` as a text of its own, and gives
// a `gh`'s words to a short list of patterns. It is the bash library's awk program, function for function:
// tests/fixtures/approval-commands.json holds the commands both must answer alike, and
// test/approval.test.ts runs every one through both.
//
// A guard against habit, not a boundary: a script file, another program or an alias can still
// call the forge.
//
// Never throws.
import { statSync } from "node:fs";
import { join } from "node:path";
import { boundWorktree } from "./binding";
import { markerValid, toplevelOf } from "./guard";
import { frHome, readRepoRoot, readWorkspaces, sentinelPath } from "./sentinel";

const ADDED = "((pre)?approved-fr|fr-queue:release|gate:[^ ,]*-passed)";
const MUTATION =
  /(merge|enqueue)PullRequest|enablePullRequestAutoMerge|markPullRequestReadyForReview|(add|remove|clear)Labels(To|From)Labelable/;
const STDIN = /(^|[ /;&|(])(sh|bash|zsh)( +-[^ ]+| +pipefail)*( +-s .*)? *<</;
const PIPED = /[|] *([^ ]*\/)?(sh|bash|zsh)( +-[^ ]+)* *($|[;&|)])/;
const HIDDEN: Record<string, string> = { " ": "\x01", "\t": "\x02" };
const hide = (c: string): string => HIDDEN[c] ?? c;
const show = (w: string): string => w.replaceAll("\x01", " ").replaceAll("\x02", "\t");

/** `s` without the documents no shell reads. */
function script(s: string): string {
  const lines = s.split("\n");
  let out = "";
  for (let i = 0; i < lines.length; i += 1) {
    out += `${lines[i]}\n`;
    const doc = /<<-? *["'\\]?([A-Za-z_][A-Za-z0-9_-]*)/.exec(lines[i]);
    if (!doc || STDIN.test(lines[i]) || PIPED.test(lines[i].slice(doc.index))) continue;
    const end = lines.findIndex((line, j) => j > i && line.replace(/^\t+/, "") === doc[1]);
    if (end > 0) i = end;
  }
  return out.replaceAll("\\\n", "");
}

/** The simple commands of `s`; each one a substitution holds comes before the one around it. */
function scan(s: string): string[] {
  const commands: string[] = [];
  const open = [{ text: "", quote: "", by: "" }]; // the command open at each depth of $( and `
  let before = "";
  for (let i = 0; i < s.length; i += 1) {
    let c = s[i];
    const at = open[open.length - 1];
    if (at.quote === "'") c === "'" ? (at.quote = "") : (at.text += hide(c));
    else if (c === "\\") {
      i += 1;
      at.text += hide(s[i] ?? "");
      c = "";
    } else if (c === "`" ? at.by !== "`" : c === "(" && (at.quote === "" || before === "$")) open.push({ text: "", quote: "", by: c });
    else if (at.quote === '"') c === '"' ? (at.quote = "") : (at.text += hide(c));
    else if (open.length > 1 && c === (at.by === "(" ? ")" : "`")) {
      commands.push(at.text);
      open.pop();
      open[open.length - 1].text += "\x01";
    } else if (c === '"' || c === "'") at.quote = c;
    else if (c === "#" && /(^|[ \t])$/.test(at.text)) while (i + 1 < s.length && s[i + 1] !== "\n") i += 1;
    else if (/[\n;&|)]/.test(c)) {
      commands.push(at.text);
      at.text = "";
    } else at.text += c;
    before = c;
  }
  return commands.concat(open.reverse().map((at) => at.text));
}

/** What the simple command `cmd` runs that R9 refuses. A text it hands to a shell goes to `queue`. */
function judge(cmd: string, queue: string[]): string | undefined {
  const words = cmd.split(/[ \t]+/).filter(Boolean);
  let [word, wrapped, alone, i] = ["", false, false, 0];
  for (; i < words.length; i += 1) {
    const w = words[i];
    word = w.replace(/^.*\//, "");
    if (/^[A-Za-z_][A-Za-z0-9_]*=/.test(w) || /^(if|then|elif|else|do|while|until|!|[{])$/.test(word)) continue;
    if (/^(env|command|exec|nohup|time|timeout|sudo|xargs)$/.test(word)) wrapped = true;
    else if (word === "uv" && words[i + 1] === "run") [wrapped, i] = [true, i + 1];
    else if (word === "fr" && ((words[i + 1] === "isolation" && words[i + 2] === "exec") || (words[i + 1] === "hosts" && words[i + 2] === "run")))
      [wrapped, alone, i] = [true, true, i + 2];
    else if (wrapped && /^(-[Iu]|--project|--repo|--branch|--cpus|--wait)$/.test(w)) i += 1;
    else if (!wrapped || !/^(-|[0-9.]+[smh]?$)/.test(w)) break;
  }
  const rest = words.slice(i + 1);
  if (alone && /[\x01\x02]/.test(words[i] ?? "")) queue.push(show(words[i]));
  else if (word === "eval") queue.push(rest.map(show).join(" "));
  else if (/^(sh|bash|zsh)$/.test(word)) {
    const c = rest.findIndex((w) => /^-[a-z]*c[a-z]*$/.test(w));
    if (c >= 0 && c < rest.findIndex((w) => !/^([-+]|pipefail$)/.test(w))) queue.push(show(rest[c + 1]));
  } else if (word === "gh") {
    const t = ` ${rest.join(" ")} `.replace(/[\x01\x02]/g, "").replace(/ (-R|--repo)[ =][^ ]+/g, "");
    if (!/ (--help|-h) /.test(t)) return gh(t.toLowerCase(), queue[0]);
  }
  return undefined;
}

/** What `gh` runs that R9 refuses, given its words `t` and the whole command `all`. */
function gh(t: string, all: string): string | undefined {
  const [sub, verb] = t.trim().split(" ");
  const label = (what: string, re: string, text = t): string | undefined => {
    const word = new RegExp(re).exec(text)?.[0].slice(0, -1).replace(/.*[ =,]/, "").replace(/^-l/, "");
    return word && `gh ${sub} ${what} ${word}`;
  };
  if (/^ pr merge /.test(t) && !t.includes(" --disable-auto ")) return "gh pr merge";
  if (/^ pr ready /.test(t) && !t.includes(" --undo ")) return "gh pr ready";
  if (/^ (pr|issue) edit /.test(t)) {
    const passless = t.replace(/gate:[^ ,]*-passed/g, "");
    return (
      label("edit --add-label", ` --add-label[ =]([^ ]*,)?${ADDED}[ ,]`) ??
      label("edit --remove-label", " --remove-label[ =]([^ ]*,)?gate:[^ ,]+[ ,]", passless)
    );
  }
  if (/^ (pr|issue) (create|new) /.test(t)) return label("create --label", ` (--label[ =]|-l[ =]?)([^ ]*,)?${ADDED}[ ,]`);
  if (/^ label (delete|edit) /.test(t) || (/^ label create /.test(t) && / (--force|-f) /.test(t))) return label(verb, ` (${ADDED}|gate:[^ ]+) `);
  if (sub !== "api") return undefined;
  if (/ \/?graphql /.test(t)) {
    const mutation = MUTATION.exec(all) ?? (all.includes("labelIds") ? /update(PullRequest|Issue)/.exec(all) : null);
    return mutation ? `gh api graphql ${mutation[0]}` : undefined;
  }
  const method = / (-x ?|--method[ =])([a-z]+) /.exec(t)?.[2] ?? (/ (-f|--field|--raw-field|--input)/.test(t) ? "post" : "get");
  if (method === "get") return undefined;
  const route = t.replaceAll("%3a", ":");
  const labels = / [^ =]*\/issues\/[^ /]*\/labels(\/[^ ]*)? /.exec(route);
  const name = labels?.[1]?.slice(1);
  const refused = name
    ? method === "delete" && name.startsWith("gate:") && !name.endsWith("-passed")
    : method !== "post" || new RegExp(ADDED).test(all.toLowerCase());
  const hit = / [^ =]*\/pulls\/[^ /]*\/merge /.exec(route) ?? (refused ? labels : null);
  return hit ? `gh api ${method.toUpperCase()}${hit[0].slice(0, -1)}` : undefined;
}

/** What `command` runs that R9 refuses, named (`gh pr merge`, `gh pr edit --add-label
 * approved-fr`, `gh api PUT repos/o/r/pulls/5/merge`, …), or undefined. Never throws. */
export function matchApprovalCommand(command: string): string | undefined {
  try {
    if (!command.includes("gh")) return undefined;
    const queue = [command];
    for (let next = 0; next < queue.length; next += 1) {
      for (const cmd of scan(script(queue[next]))) {
        const matched = judge(cmd, queue);
        if (matched) return matched;
      }
    }
  } catch {
    // a matcher that fails allows
  }
  return undefined;
}

function isDir(path: string): boolean {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
}

/** That the session's pipeline is live and what ends it, naming the first workspace its sentinel
 * lists that exists, or its repo when it lists none; undefined when it has none live. */
function livePipeline(id: string): string | undefined {
  if (!id || id.includes("/")) return undefined;
  const sentinel = sentinelPath(id);
  const repoRoot = readRepoRoot(sentinel);
  const listed = readWorkspaces(sentinel);
  if (!repoRoot) return undefined;
  if (listed.length === 0) return `its fr pipeline is live in ${repoRoot} and lists no workspace; a new session works on no run`;
  const ws = listed.map((entry) => join(frHome(), ".cache", "fr", entry)).find(isDir);
  return ws && `its fr pipeline is live in ${ws}; a new session works on no run, and \`fr isolation down --branch <branch>\` only for a workspace that is this session's own and whose work is over`;
}

/** What makes the session work on a run, or undefined: a binding of one of `sessionIDs` to a
 * workspace that exists, else a live pipeline sentinel of one, else a valid fr workspace at
 * `directory`, where the session sits. A sentinel that lists workspaces is live while one of them
 * exists; one that lists none is armed. */
export function runWorkspace(sessionIDs: readonly string[], directory: string): string | undefined {
  for (const id of sessionIDs) {
    const bound = boundWorktree(id);
    if (bound) return `bound to workspace ${bound}; once that work is over, \`fr isolation detach --session ${id}\` unbinds it`;
  }
  for (const id of sessionIDs) {
    const live = livePipeline(id);
    if (live) return live;
  }
  return markerValid(directory) ? `it sits in workspace ${toplevelOf(directory)}` : undefined;
}

/** The refusal for `matched` in a session on a run because of `why`; the bash hooks write the same. */
export function approvalRefusal(matched: string, why: string): string {
  return (
    `fr-approval-guard: this session works on an fr run (${why}), so it may not run \`${matched}\`. ` +
    "Merging a PR, marking one ready, adding approved-fr, preapproved-fr or a gate's pass label, and " +
    "removing a gate's label are the operator's, or a session's outside the run: ask the operator."
  );
}

/** The refusal for `command` run by a session that sits in `directory` and whose own id and
 * ancestors' ids (nearest first) are `sessionIDs()`, or undefined to allow. The ids are asked only
 * for a matched command. */
export async function decideApproval(
  command: string,
  directory: string,
  sessionIDs: () => Promise<readonly string[]> | readonly string[]
): Promise<string | undefined> {
  try {
    const matched = matchApprovalCommand(command);
    const why = matched && runWorkspace(await sessionIDs(), directory);
    return matched && why ? approvalRefusal(matched, why) : undefined;
  } catch {
    return undefined;
  }
}
