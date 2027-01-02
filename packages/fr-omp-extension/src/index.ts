// The omp extension: fr's gates and session surfaces over packages/fr-harness-core (spec
// 2026-12-15-omp-harness R5-R12, §D). omp loads it from the installed super-fr plugin's
// `hooks/pre/fr-omp.js` (scripts/build-ts.sh omp bundles this file there) as
// `export default function (pi: ExtensionAPI)`.
//
// omp turns an uncaught error or a timeout in a handler into a BLOCK of the tool (its default
// handler budget is 30 s), so every handler here catches its own errors and returns its
// surface's own verdict: block for the write gate, the shell gate and the code gate (fail
// closed), allow everywhere else. The spawned `fr`/`gh` calls and the git calls inside one
// `tool_call` share one 20 s budget (`budgetMs`), below omp's 30 s. The core's git calls are
// synchronous (each bounded by its own timeout), so the write gate resolves the marker once per
// directory and checks the budget between calls, blocking once it is spent.
//
// The `super-fr-parity:` markers sit on the lines that register each ported hook;
// `fr harness parity --check` reads them (fr.harness.observe, spec R3).
//
// Sessions: one extension instance serves the main session and every `task` subagent in the
// process (measured, plan journal omp-h4). `ctx.agent.parentId` names the parent AGENT, so the
// instance learns each agent's session id from the events it sees and walks a subagent up to
// its root: a subagent is gated with its root's sentinel, and a pipeline skill it loads arms
// its root, as on Claude Code and OpenCode.
import { decideApproval } from "@derio-net/fr-harness-core/src/approval";
import { bindArgs, bindRunner, unbindArgs, type FrRunner } from "@derio-net/fr-harness-core/src/bind";
import { boundWorktree } from "@derio-net/fr-harness-core/src/binding";
import { decideEditPath } from "@derio-net/fr-harness-core/src/edit";
import { resolveFr } from "@derio-net/fr-harness-core/src/fr";
import { decideShell, markerValid } from "@derio-net/fr-harness-core/src/guard";
import { idleCheck as defaultIdleCheck, idleNudgeFor, type IdleCheck } from "@derio-net/fr-harness-core/src/idle";
import { firstServe, nagFor, nagRunner, type NagRunner } from "@derio-net/fr-harness-core/src/nag";
import { createIdentityOnce, frIdentify, pinPrefix, stripPinPrefix, type Identify } from "@derio-net/fr-harness-core/src/pin";
import { decidePush, type PrStateReader } from "@derio-net/fr-harness-core/src/push";
import { loadRules, missingRules, type Rule } from "@derio-net/fr-harness-core/src/rules";
import { resolveMarker, type MarkerResolution } from "@derio-net/fr-harness-core/src/marker";
import { readSegment } from "@derio-net/fr-harness-core/src/segment";
import { announceWalkStop, anySentinel, gatingSession, isPipelineSkill, writePipelineSentinel } from "@derio-net/fr-harness-core/src/sentinel";
import type { Ancestry } from "@derio-net/fr-harness-core/src/session-dir";
import { spawn } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, isAbsolute, resolve } from "node:path";

// Also a side effect: names this extension's release to the core's S1 transition gate.
import { readRelease, releaseIn } from "./release";
import type { ExtensionAPI, OmpContext, ToolCallAnswer } from "./omp";
import { writeTargets } from "./paths";
import { BUNDLE_DIR, pluginFiles } from "./plugin";
import { isOmpOwnCommand } from "./own-commands";
import { astEditScope, changesDir, Shells } from "./scope";
import { ShellPrefix } from "./shell-prefix";
import { bareAgent, dispatchModelRunner, spawnModelFor, type DispatchModel } from "./spawn-model";

export const HARNESS = "omp";
export const DEFAULT_BUDGET_MS = 20_000;
export const STATUS_KEY = "super-fr";

const PLUGIN = pluginFiles(BUNDLE_DIR);

/** The release this module was loaded from, read once as it loads (spec 2027-01-omp-plugin-recovery
 * R7): the guards and rules in force are this release's until the extension is reloaded. */
const LOADED_RELEASE = readRelease(BUNDLE_DIR);

/** What the operator types to load the installed release into a running session: omp 19.9.2
 * runs the new module and factory on it and keeps the session (plan journal, P1.T1). */
export const RELOAD_COMMAND = "/reload keep";

/** The status line's notice when the installed release is not the one loaded, else "". Only the
 * two releases reach it, never other text from hooks/VERSION. */
export function staleNotice(loaded: string | undefined, installed: string | undefined): string {
  if (!loaded || !installed || loaded === installed) return "";
  return `fr ${installed} installed, guards from ${loaded}: ${RELOAD_COMMAND} when convenient`;
}

export type ExtensionOptions = {
  /** `fr --identity` (test seam). */
  identify?: Identify;
  /** `gh pr view --json state` in a directory (test seam). */
  prState?: PrStateReader;
  /** The budget the spawned calls of one handler share (test seam). */
  budgetMs?: number;
  /** `fr run check --idle` (test seam). */
  idleCheck?: IdleCheck;
  /** `fr acceptance status --brief` (test seam). */
  nagRunner?: NagRunner;
  /** `fr isolation attach …` (test seam). */
  bindRunner?: FrRunner;
  /** `fr isolation detach …`, started and never awaited (test seam). */
  spawnDetached?: (args: string[], cwd: string) => void;
  /** The shipped rules' directory (default: the installed plugin's `rules/`). */
  rulesDir?: string;
  /** The release the extension was loaded from (test seam; default: read as the module loads). */
  loadedRelease?: string;
  /** The installed release's file (test seam; default: the plugin's `hooks/VERSION`). */
  versionFile?: string;
  /** The status text for a directory (test seam; default: fr-statusline-segment.sh). */
  readStatus?: (cwd: string) => Promise<string>;
  /** `fr run dispatch-model --agent <name> --json` (test seam). */
  dispatchModel?: DispatchModel;
  /** The core's shell decision (test seam; default `decideShell`). Every call passes
   * `failClosed` (l-security-r5). */
  shellDecision?: typeof decideShell;
};

/** `fr <args>` started detached, its output dropped: it outlives omp's 2 s shutdown budget. */
function frDetached(args: string[], cwd: string): void {
  const fr = resolveFr();
  if (fr === null) return;
  const child = spawn(fr, args, { cwd, detached: true, stdio: "ignore" });
  child.on("error", () => {});
  child.unref();
}

/** A user-run command omp is told failed instead of running it (`user_bash`, `user_python`:
 * a `{block}` answer is ignored there, measured, plan journal omp-h21). */
type UserRunAnswer = { result: { output: string; exitCode: number; cancelled: boolean; truncated: boolean } } | undefined;

/** The session's working directory, or undefined when omp gives none. The write, shell and code
 * gates refuse then (review finding p3-r3): process.cwd() is the extension's directory, not the
 * session's. */
function cwdOf(ctx: OmpContext): string | undefined {
  const cwd = ctx.cwd;
  return typeof cwd === "string" && cwd !== "" ? cwd : undefined;
}

/** The session's working directory where no gate depends on it (status, bind, the nag). */
function cwdOr(ctx: OmpContext): string {
  return cwdOf(ctx) ?? process.cwd();
}

/** Why the write, shell and code gates refuse a call with no readable cwd (p3-r3). */
const NO_CWD =
  "fr-isolation: omp gave this call no readable working directory, so the gate cannot tell " +
  "where it runs; the call is refused (fail closed). See plugins/super-fr/rules/fr-isolation-required.md.";

/** The session id omp gives this call, `ctx.sessionManager.getSessionId()`; undefined when it is
 * not a non-empty string. Never `PI_SESSION_ID` from the environment: the extension process
 * does not see its own (plan journal omp-h2), so a value there is another session's (p3-r3). */
function sessionOf(ctx: OmpContext): string | undefined {
  try {
    const id = ctx.sessionManager?.getSessionId?.();
    if (typeof id === "string" && id !== "") return id;
  } catch {
    // unreadable
  }
  return undefined;
}

/** The status line and stderr text when a pipeline skill loads with no readable session id. */
export const NOT_ARMED_STATUS = "pipeline not armed: session id unreadable";

/** Why the gated surfaces refuse for the rest of a session whose pipeline could not be armed
 * (p3-r3): its sentinel is keyed by a session id omp did not give, so no gate could find it. */
const NOT_ARMED =
  `fr-isolation: ${NOT_ARMED_STATUS} — a pipeline skill was loaded in this omp session, but omp ` +
  "gave no readable session id, so fr could not arm its pipeline sentinel. Shell and code calls " +
  "are refused for the rest of this session (fail closed). Restart omp and load the skill again. " +
  "See plugins/super-fr/rules/fr-isolation-required.md.";

/** Why a gated call is refused when it has no readable session id while some pipeline is armed
 * (review finding sec-3): the gates key the sentinel by session, so an unreadable id would
 * read as "no pipeline", which is fail-open. */
const NO_SESSION =
  "fr-isolation: omp gave this call no readable session id while an fr pipeline sentinel is " +
  "armed on this host, so the gate cannot tell whether this session's pipeline applies; the " +
  "call is refused (fail closed). Run it from the isolation worktree, or end the pipeline " +
  "(`fr isolation down`). See plugins/super-fr/rules/fr-isolation-required.md.";

function isSub(ctx: OmpContext): boolean {
  return ctx.agent?.kind === "sub";
}

function setStatus(ctx: OmpContext, text: string): void {
  try {
    ctx.ui?.setStatus?.(STATUS_KEY, text || undefined);
  } catch {
    // a status line never breaks the session
  }
}

function block(reason: string): ToolCallAnswer {
  return { block: true, reason };
}

function refusedRun(reason: string): UserRunAnswer {
  return { result: { output: reason, exitCode: 1, cancelled: false, truncated: false } };
}

/** `promise`, or `fallback` once `ms` have passed. Never rejects. */
function bounded<T>(promise: Promise<T>, ms: number, fallback: T): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const late = new Promise<T>((done) => {
    timer = setTimeout(() => done(fallback), Math.max(0, ms));
  });
  return Promise.race([promise.catch(() => fallback), late]).finally(() => clearTimeout(timer));
}

/** One handler's budget: how much of it is left. */
function deadline(ms: number): () => number {
  const end = Date.now() + ms;
  return () => end - Date.now();
}

/** Why a known writer whose targets cannot all be read is blocked (spec R6, review finding
 * p3-r1): wherever it runs, because the cwd says nothing about where the unread targets are. */
export const UNREADABLE_WRITE =
  "fr-isolation: edit with an unresolvable patch target blocked — fr cannot read every path this " +
  "omp write names, so it is refused wherever it runs (fail closed). Name each target plainly " +
  "(one strict header or path field per file), or set FR_BASE_OK=1 for a deliberate write. " +
  "See plugins/super-fr/rules/fr-isolation-required.md.";

/** Why a write is blocked once its call's budget is spent (spec §D, review finding p3-r4): the
 * core's git calls are synchronous, so the gate checks the budget between them and fails closed
 * rather than let omp's own 30 s handler timeout decide. */
const BUDGET_SPENT =
  "fr-isolation: the write gate spent its budget for this call before every target was judged " +
  "(git is slow or the call names many directories), so the call is blocked (fail closed). " +
  "Retry it, or split it into fewer targets.";

/** `resolveMarker`, cached per directory for one call: its answer depends only on the target's
 * directory (marker.ts: the nearest existing ancestor of `dirname(file)`), so a call naming many
 * paths costs git calls per distinct directory, not per path. */
function cachedResolve(): (file: string) => MarkerResolution {
  const cache = new Map<string, MarkerResolution>();
  return (file: string) => {
    const key = dirname(file);
    let hit = cache.get(key);
    if (!hit) {
      hit = resolveMarker(file);
      cache.set(key, hit);
    }
    return hit;
  };
}

/** The write gate: undefined to allow, else the block. Throws nothing it can help. `base` is the
 * directory the call's relative paths mean (the session's, or a nested call's parent shell's);
 * undefined when it cannot be told (p3-r2). Then an absolute target is still judged, since it
 * names the same file wherever the parent runs (#2041), and any other target (relative, or `~/`,
 * which the parent line may have moved with its own HOME) makes the input unreadable. `left` is
 * what is left of the call's budget. */
function writeGate(toolName: unknown, input: unknown, base: string | undefined, left: () => number): ToolCallAnswer {
  if (process.env.FR_BASE_OK === "1") return undefined; // the documented escape hatch
  const targets = writeTargets(toolName, input, base);
  if (targets.kind === "skip") return undefined;
  if (targets.kind === "unreadable") return block(UNREADABLE_WRITE);
  if (base === undefined && !targets.paths.every((target) => isAbsolute(target))) return block(UNREADABLE_WRITE);
  // Every target is absolute here when base is unknown, so the directory they resolve against
  // never shows; "/" only satisfies the signatures.
  const where = base ?? "/";
  const resolve = cachedResolve();
  for (const target of targets.paths) {
    if (left() <= 0) return block(BUDGET_SPENT);
    let refusal: string | undefined;
    let judged = false;
    if (toolName === "ast_edit") {
      const scope = astEditScope(where, target, resolve, left);
      if (scope.verdict === "block") refusal = scope.reason;
      judged = scope.verdict !== "path";
    }
    if (!judged) refusal = decideEditPath(where, target, resolve);
    if (left() <= 0) return block(BUDGET_SPENT);
    if (refusal) return block(refusal);
  }
  return undefined;
}

/** How every omp shell and code decision is asked: the command as written (pin prefix taken
 * off), and an internal failure of the decision REFUSES (l-security-r5): omp blocks what fr
 * cannot judge, where the bash hook (and OpenCode, which keeps its parity) lets it through. */
const SHELL_OPTIONS = { pinPrefixed: true, failClosed: true } as const;

/** The code gate (spec R7, finding omp-f1): code whose writes cannot be read from its input is
 * judged by the shell gate's rule, as one command that is no fr allowance. */
function codeRefusal(tool: string, cwd: string, gateID: string, decide: typeof decideShell): string | undefined {
  const refusal = decide(tool, cwd, gateID, SHELL_OPTIONS);
  if (!refusal) return undefined;
  if (tool === "eval" && refusal.startsWith("fr pipeline active")) {
    // Replace only the ordinary shell advice: neither a leading cd nor exec can move eval.
    return (
      "fr pipeline active — `eval` is refused in the base checkout. fr cannot verify its writes, " +
      "even with `commit.draft(repo=…)`. For a selective commit, find the existing worktree with " +
      "`fr isolation status --branch <branch>`. Keep it and start a new omp session there " +
      "(`omp --cwd <worktree>`, not `--resume`, which can restore the base directory). " +
      "Review prior edits and select only the intended changes. Keep recorded decisions; " +
      "settle open operator gates in their original session before switching. See fr-isolation."
    );
  }
  return (
    `fr-isolation: an omp \`${tool}\` cell runs code whose writes fr cannot read from its input, ` +
    `so while this pipeline is armed it is judged as a base-repo shell command and refused. ${refusal}`
  );
}

/** Where a USER-run command runs (`user_bash`, `user_python`): the event's own `cwd`, resolved
 * against the session's. Never used for the model's `bash` tool (l-security-r1, below). */
function shellCwd(cwd: string, input: unknown): string {
  return typeof input === "string" && input !== "" ? (isAbsolute(input) ? input : resolve(cwd, input)) : cwd;
}

const SKILL_URL = /^skill:\/\/([^/?#]+)/;

/** The subagent guard's reasons (the bash hook fr-phase-executor-guard.sh's, on omp's terms). */
function isolatedTaskRefusal(agent: string): string {
  if (agent === "fr-spec-reviewer") {
    return (
      "fr-spec-reviewer must be dispatched WITHOUT `isolated: true` — it reviews the spec in fr's " +
      "isolation worktree, where the feature branch's spec and spec journal live. Isolated, it wakes " +
      "in a separate worktree where that spec is invisible: there is nothing for it to review. " +
      "Re-dispatch the same task with no `isolated` field. (See super-fr#420.)"
    );
  }
  return (
    "fr-phase-executor must be dispatched WITHOUT `isolated: true` — fr's isolation worktree already " +
    "IS this agent's working copy, so the two mechanisms are mutually exclusive, not composable. " +
    "Isolated, the agent wakes in a separate worktree where the spec and plan of the feature branch " +
    "are invisible and every write is denied by the isolation gates. Re-dispatch the same task " +
    "with no `isolated` field. (See super-fr#420.)"
  );
}

/** The first `task` item that asks an isolated workspace for one of fr's two agents. */
function isolatedTask(input: Record<string, unknown>): string | undefined {
  const tasks = Array.isArray(input.tasks) ? input.tasks : [];
  for (const item of tasks) {
    const fields = (item && typeof item === "object" ? item : {}) as Record<string, unknown>;
    const agent = bareAgent(fields.agent);
    if (fields.isolated === true && (agent === "fr-phase-executor" || agent === "fr-spec-reviewer")) return agent;
  }
  return undefined;
}
const SLASH_SKILL = /^\[IMPORTANT: User invoked the "([^"]+)" skill/;

/** The shipped rules in `dir`, read now and shared by every session of the process: the main
 * session and each subagent, whose factory omp runs again (spec 2027-01-omp-plugin-recovery R6).
 * A read is kept only when it is complete and holds a rule. A missing or empty directory (omp
 * replacing the plugin's directory at that moment) or a file that could not be read is read
 * again at the next turn, and until then that turn gets what was read. Once kept, the rules
 * change only when the extension is reloaded, like the guards. */
function sharedRules(dir: string): () => Rule[] {
  let kept: Rule[] | undefined;
  const rules = (): Rule[] => {
    if (kept) return kept;
    const loaded = loadRules(dir, (d) => readdirSync(d), (p) => readFileSync(p, "utf8"), (line) => console.error(line));
    if (loaded.complete && loaded.rules.length > 0) kept = loaded.rules;
    return loaded.rules;
  };
  rules();
  return rules;
}

export function createExtension(options: ExtensionOptions = {}) {
  const budgetMs = options.budgetMs ?? DEFAULT_BUDGET_MS;
  const rules = sharedRules(options.rulesDir ?? PLUGIN.rules);
  const readStatus = options.readStatus ?? ((cwd: string) => readSegment(cwd, PLUGIN.statusScript));
  const loadedRelease = "loadedRelease" in options ? options.loadedRelease : LOADED_RELEASE;
  const versionFile = options.versionFile ?? PLUGIN.version;
  const bind = options.bindRunner ?? bindRunner();
  const detached = options.spawnDetached ?? frDetached;
  const checkIdle = options.idleCheck ?? defaultIdleCheck();
  const askNag = options.nagRunner ?? nagRunner();
  const askModel = options.dispatchModel ?? dispatchModelRunner();
  const decide = options.shellDecision ?? decideShell;

  return function frOmp(pi: ExtensionAPI): void {
    const identity = createIdentityOnce(options.identify ?? frIdentify());
    try {
      void identity(); // asked at load, so session_start waits for less of it
    } catch {
      // asked again by session_start
    }
    const shellPrefix = new ShellPrefix(() => pi.pi?.settings?.getShellConfig?.());
    const served = new Set<string>(); // the nag, once per session
    const actedOn = new Map<string, string>(); // the idle guard, once per run position
    const shells = new Shells(); // each bash call's directory, until its tool_result (p3-r2)
    let unarmed = false; // a pipeline skill loaded with no readable session id (p3-r3)
    let segment = ""; // fr's status segment, as last read
    let notice = ""; // the stale-guard notice, or ""
    let shown: string | undefined; // the status text last set

    // agent id -> its session id, and session id -> its parent agent id (omp-h4).
    const agentSessions = new Map<string, string>();
    const sessionParents = new Map<string, string | undefined>();
    const note = (ctx: OmpContext): string | undefined => {
      const sid = sessionOf(ctx);
      const agent = ctx.agent;
      if (sid && agent && typeof agent.id === "string") {
        agentSessions.set(agent.id, sid);
        sessionParents.set(sid, typeof agent.parentId === "string" ? agent.parentId : undefined);
      }
      return sid;
    };
    /** `sid`'s ancestors, nearest first, up to the main session. */
    const ancestry = async (sid: string): Promise<Ancestry> => {
      const ancestors: string[] = [];
      let current = sid;
      for (let hops = 0; hops < 16; hops += 1) {
        if (!sessionParents.has(current)) return { ancestors, complete: false, stopped: "lookup" };
        const parentAgent = sessionParents.get(current);
        if (parentAgent === undefined) return { ancestors, complete: true };
        const parent = agentSessions.get(parentAgent);
        if (!parent) return { ancestors, complete: false, stopped: "lookup" };
        if (parent === sid || ancestors.includes(parent)) return { ancestors, complete: false, stopped: "cycle" };
        ancestors.push(parent);
        current = parent;
      }
      return { ancestors, complete: false, stopped: "cap" };
    };
    /** The session a gated call is judged as: its own (or its nearest armed ancestor's); a
     * refusal when it has no readable id and some pipeline is armed (sec-3); "" (nothing armed
     * anywhere, so no pipeline applies) when it has none and none is. */
    const gateFor = async (sid: string | undefined): Promise<{ id: string } | { refusal: string }> => {
      if (unarmed) return { refusal: NOT_ARMED };
      if (sid) return { id: await gatingSession(sid, ancestry, HARNESS) };
      return anySentinel() ? { refusal: NO_SESSION } : { id: "" };
    };
    /** Arm the pipeline for `skill` loaded by `sid` in `cwd`: a subagent arms its root. With no
     * readable id it cannot: the operator is told on stderr and the status line, and the gated
     * surfaces refuse for the rest of the session (p3-r3). */
    const armFor = async (ctx: OmpContext, sid: string | undefined, skill: string, cwd: string): Promise<void> => {
      if (!isPipelineSkill(skill)) return;
      if (!sid) {
        unarmed = true;
        console.error(`super-fr: ${NOT_ARMED_STATUS} — ${skill} was loaded, but omp gave no session id; shell and code calls are refused for the rest of this session.`);
        showStatus(ctx);
        return;
      }
      const walked = await ancestry(sid);
      const root = walked.complete && walked.ancestors.length > 0 ? walked.ancestors[walked.ancestors.length - 1] : undefined;
      if (!walked.complete && sessionParents.get(sid) !== undefined) {
        announceWalkStop(HARNESS, sid, walked.stopped ?? "lookup", "a pipeline skill it loads arms only itself, not its top-level session");
      }
      writePipelineSentinel(sid, skill, cwd, root);
    };
    /** The workspace a spawn from `sid` is dispatched for: `sid`'s binding, else its nearest
     * bound ancestor's (a child dispatches for its top-level session's run). Reads binding files
     * only, never git, so the handler stays inside its budget. */
    const spawnWorkspace = async (sid: string): Promise<string | undefined> => {
      const own = boundWorktree(sid);
      if (own) return own;
      for (const ancestor of (await ancestry(sid)).ancestors) {
        const bound = boundWorktree(ancestor);
        if (bound) return bound;
      }
      return undefined;
    };
    /** The status line, composed in this one place: fr's segment, then the stale-guard notice; or
     * the not-armed warning alone, for the rest of the session: the notice asks for a reload,
     * which starts a new instance without that refusal (l-security-r3). Set only when the text
     * changes. */
    const showStatus = (ctx: OmpContext): void => {
      const text = unarmed ? `fr: ${NOT_ARMED_STATUS}` : [segment, notice].filter((part) => part !== "").join(" · ");
      if (text === shown) return;
      shown = text;
      setStatus(ctx, text);
    };
    const refreshStatus = (ctx: OmpContext, cwd: string): void => {
      void bounded(readStatus(cwd), budgetMs, "").then((text) => {
        segment = text;
        showStatus(ctx);
      });
    };
    /** The main session's check after an upgrade (R7): the installed release against the loaded
     * one, one small file read; the status changes only when the answer does. */
    const checkRelease = (ctx: OmpContext): void => {
      const next = staleNotice(loadedRelease, releaseIn(versionFile));
      if (next === notice) return;
      notice = next;
      showStatus(ctx);
    };

    // super-fr-parity: fr-session-bind.sh
    pi.on("session_start", async (_event: unknown, ctx: OmpContext) => {
      try {
        // First: omp rebuilds its shell config once these handlers have ended.
        shellPrefix.install(pinPrefix(await bounded(identity(), budgetMs, undefined), HARNESS));
      } catch {
        // each command carries the pin itself
      }
      try {
        const sid = note(ctx);
        if (isSub(ctx) || !sid) return undefined; // a subagent never rebinds its parent
        const cwd = cwdOr(ctx);
        refreshStatus(ctx, cwd);
        // A session that starts in an fr workspace is bound to it at once.
        if (markerValid(cwd)) void bind(["isolation", "attach", "--session", sid, "--repo", cwd, "--harness", HARNESS], cwd).catch(() => {});
      } catch {
        // bind and status never block
      }
      return undefined;
    });

    // super-fr-parity: fr-session-unbind.sh
    pi.on("session_shutdown", async (event: { reason?: unknown }, ctx: OmpContext) => {
      try {
        const sid = note(ctx);
        // `/reload` and `/reload keep` end this instance with reason "reload" (captured:
        // tests/fixtures/omp/events/session_shutdown-main-reload.json), not the session: the
        // reloaded instance finds the binding in place (spec 2027-01-omp-plugin-recovery R5).
        if (event?.reason === "reload") return undefined;
        // omp fires this for every subagent too (omp-h4): only the main session detaches.
        if (sid && !isSub(ctx)) detached(unbindArgs(sid), cwdOr(ctx));
      } catch {
        // unbind never blocks
      }
      return undefined;
    });

    pi.on("tool_result", async (event: { toolName?: unknown; toolCallId?: unknown; input?: unknown }, ctx: OmpContext) => {
      try {
        if (event?.toolName === "bash" && typeof event.toolCallId === "string") shells.forget(event.toolCallId);
        const sid = note(ctx);
        if (!isSub(ctx)) checkRelease(ctx);
        if (event?.toolName !== "bash" || isSub(ctx) || !sid) return undefined;
        const input = (event.input && typeof event.input === "object" ? event.input : {}) as Record<string, unknown>;
        const command = typeof input.command === "string" ? input.command : "";
        const cwd = cwdOr(ctx); // the model's bash runs in the session's directory (l-security-r1)
        // omp stores and reports the command as it was sent to it (omp-h4): judged without the
        // pin, which it may carry.
        const args = bindArgs(command, cwd, sid, HARNESS, process.env.HOME ?? "", { pinPrefixed: true });
        if (args) {
          void bind(args, cwd).catch(() => {});
          refreshStatus(ctx, cwdOr(ctx));
        }
      } catch {
        // bind never blocks
      }
      return undefined;
    });

    // super-fr-parity: fr-isolation-required.sh
    type ToolCallEvent = { toolName?: unknown; toolCallId?: unknown; parentToolCallId?: unknown; input?: unknown };
    pi.on("tool_call", async (event: ToolCallEvent, ctx: OmpContext): Promise<ToolCallAnswer> => {
      const left = deadline(budgetMs);
      const toolName = event?.toolName;
      try {
        const sid = note(ctx);
        const cwd = cwdOf(ctx);
        const input = (event?.input && typeof event.input === "object" ? event.input : {}) as Record<string, unknown>;

        if (toolName === "read") {
          // super-fr-parity: fr-pipeline-sentinel.sh
          const skill = typeof input.path === "string" ? SKILL_URL.exec(input.path)?.[1] : undefined;
          if (skill) await armFor(ctx, sid, skill, cwdOr(ctx));
          return undefined;
        }

        if (toolName === "task") {
          // super-fr-parity: fr-phase-executor-guard.sh
          const agent = isolatedTask(input);
          return agent ? block(isolatedTaskRefusal(agent)) : undefined;
        }

        // The write, shell and code gates need the session's directory (p3-r3).
        if (cwd === undefined) {
          const gated = toolName === "eval" || toolName === "bash" || writeTargets(toolName, input).kind !== "skip";
          return gated ? block(NO_CWD) : undefined;
        }

        if (toolName === "eval") {
          const gate = await gateFor(sid);
          if ("refusal" in gate) return block(gate.refusal);
          const refusal = codeRefusal("eval", cwd, gate.id, decide);
          return refusal ? block(refusal) : undefined;
        }

        if (toolName === "bash") {
          // super-fr-parity: fr-isolation-guard.sh
          const command = typeof input.command === "string" ? input.command : "";
          // Where the model's bash runs: the session's directory, ALWAYS (l-security-r1, r6).
          // Measured in omp 19.6.1's own bash tool (the bundle inside its binary): its schema
          // is `{command, timeout?, pty?, notify?}` (plus `name`/`ready` for a service) and is
          // strict, so it takes no `cwd`; a `cwd` key in the input is not where the command
          // runs, and is ignored here. omp runs each call with an explicit directory, the
          // session's (`session.cwd`, which is `ctx.cwd`) or a LEADING `cd <dir> &&` it parses
          // itself (which the shell gate below judges as written). Its shell process is kept per
          // session, but a `cd` inside a command does not carry over: omp tells the model
          // "[next call: cwd → <session cwd>]" when one moved, and starts the next call there.
          // Only a user `!cd <dir>` moves the session's directory, and omp then reports the new
          // one as `ctx.cwd`.
          const here = cwd;
          const gate = await gateFor(sid);
          if ("refusal" in gate) return block(gate.refusal);
          const refusal = decide(command, here, gate.id, SHELL_OPTIONS);
          if (refusal) return block(refusal);
          // super-fr-parity: fr-merged-pr-push-guard.sh
          const pushRefusal = await bounded(decidePush(command, here, gate.id, options.prState), left(), undefined);
          if (pushRefusal) return block(pushRefusal);
          // super-fr-parity: fr-approval-guard.sh
          // Judged on the command as written; a subagent works on its main session's run.
          const approvalRefusal = await decideApproval(command, here, async () => (sid ? [sid, ...(await ancestry(sid)).ancestors] : []));
          if (approvalRefusal) return block(approvalRefusal);
          // The command as the model meant it: a copied pin is taken off.
          const written = stripPinPrefix(command);
          const asWritten = written === command ? undefined : { input: { ...input, command: written } };
          // omp's own resolve / reject / propose reach it exactly as written (#2041): a pinned
          // line never finalizes a pending preview, and these commands start no `fr`.
          if (isOmpOwnCommand(written)) return asWritten;
          if (typeof event.toolCallId === "string") shells.remember(event.toolCallId, { cwd: here, changesDir: changesDir(command) });
          // super-fr-parity: fr-binary-pin.sh
          // omp adds the pin when it runs the command, but not to a `pty: true` call in its terminal:
          // that one only gets a copy of the kept shell's environment, which can fail (measured).
          if (input.pty !== true && shellPrefix.holds()) return asWritten;
          const pinned = await bounded(identity(), left(), undefined);
          return { input: { ...input, command: pinPrefix(pinned, HARNESS) + written } };
        }

        // A call nested in bash means its parent shell's directory (p3-r2).
        const parent = event?.parentToolCallId;
        const base = typeof parent === "string" && parent !== "" ? shells.directoryFor(parent) : cwd;
        return writeGate(toolName, input, base, left);
      } catch (error) {
        if (toolName === "read") return undefined; // arming never blocks
        return block(`fr-isolation: the ${String(toolName)} gate failed, so the call is blocked: ${String(error)}`);
      }
    });

    pi.on("user_bash", async (event: { command?: unknown; cwd?: unknown }, ctx: OmpContext): Promise<UserRunAnswer> => {
      try {
        const gate = await gateFor(note(ctx));
        if ("refusal" in gate) return refusedRun(gate.refusal);
        const cwd = cwdOf(ctx);
        if (cwd === undefined) return refusedRun(NO_CWD);
        const here = shellCwd(cwd, event?.cwd);
        const command = typeof event?.command === "string" ? event.command : "";
        const refusal = decide(command, here, gate.id, SHELL_OPTIONS);
        if (refusal) return refusedRun(refusal);
        shellPrefix.beforeUserCommand(command);
        return undefined;
      } catch (error) {
        return refusedRun(`fr-isolation: the shell gate failed, so the command is refused: ${String(error)}`);
      }
    });

    pi.on("user_python", async (event: { cwd?: unknown }, ctx: OmpContext): Promise<UserRunAnswer> => {
      try {
        const gate = await gateFor(note(ctx));
        if ("refusal" in gate) return refusedRun(gate.refusal);
        const cwd = cwdOf(ctx);
        if (cwd === undefined) return refusedRun(NO_CWD);
        const here = shellCwd(cwd, event?.cwd);
        const refusal = codeRefusal("user_python", here, gate.id, decide);
        return refusal ? refusedRun(refusal) : undefined;
      } catch (error) {
        return refusedRun(`fr-isolation: the code gate failed, so the cell is refused: ${String(error)}`);
      }
    });

    // super-fr-parity: fr-acceptance-nag.sh
    pi.on("before_agent_start", async (event: { prompt?: unknown; systemPrompt?: unknown }, ctx: OmpContext) => {
      const added: string[] = [];
      let system: unknown[] | undefined;
      try {
        const sid = note(ctx);
        if (!isSub(ctx)) checkRelease(ctx);
        const cwd = cwdOr(ctx);
        // A slash-command invocation of a pipeline skill reaches omp only as this prompt (omp-h6).
        const skill = typeof event?.prompt === "string" ? SLASH_SKILL.exec(event.prompt)?.[1] : undefined;
        if (skill) await armFor(ctx, sid, skill, cwd);
        if (!Array.isArray(event?.systemPrompt)) return undefined;
        system = event.systemPrompt as unknown[];
        // The five rules reach no omp session any other way (omp-h3): every agent kind gets
        // each rule its prompt does not already hold, once.
        for (const rule of rules()) {
          if (missingRules([rule], [...system, ...added]).length > 0) added.push(rule.text);
        }
        if (!isSub(ctx) && firstServe(served, sid)) {
          const nag = await bounded(nagFor(cwd, askNag), budgetMs, undefined);
          if (nag) added.push(nag);
        }
      } catch {
        // the rules and the nag never block
      }
      return system && added.length > 0 ? { systemPrompt: [...system, ...added] } : undefined;
    });

    // super-fr-parity: fr-run-idle-guard.sh
    pi.on("session_stop", async (event: { stop_hook_active?: unknown }, ctx: OmpContext) => {
      try {
        const sid = note(ctx);
        if (event?.stop_hook_active === true || isSub(ctx) || !sid) return undefined;
        // Where the session's binding points, read as fr-run-idle-guard.sh reads it; never the
        // session's own directory (super-fr#2041): omp keeps every session in the base clone
        // (its bash never moves the session directory), where the default branch holds no run.
        // A session that starts in a workspace is bound by session_start. No binding, no ask:
        // reading one file costs no git call, so the handler stays inside its budget.
        const where = boundWorktree(sid);
        if (!where) return undefined;
        const nudge = await bounded(idleNudgeFor(checkIdle, where, actedOn, sid, true), budgetMs, undefined);
        return nudge ? { decision: "block", reason: nudge } : undefined;
      } catch {
        return undefined; // a failed check lets the session stop
      }
    });

    pi.on("before_subagent_spawn", async (event: { agent?: unknown }, ctx: OmpContext) => {
      try {
        const sid = note(ctx);
        // Asked where the session's binding points, as session_stop asks (super-fr#2041 walk3):
        // the session's own directory is the base clone on the default branch, where no run is
        // open, so fr answered no model there and the executor ran on the session's model. A
        // subagent that spawns is asked about its nearest bound ancestor's workspace. An unbound
        // session is never asked: omp keeps its own model, as on any answer naming none.
        const where = sid ? await spawnWorkspace(sid) : undefined;
        if (!where) return undefined;
        const model = await bounded(spawnModelFor(event?.agent, where, askModel), budgetMs, undefined);
        return model ? { model } : undefined;
      } catch {
        return undefined; // omp keeps its own choice
      }
    });
  };
}

export default createExtension();
