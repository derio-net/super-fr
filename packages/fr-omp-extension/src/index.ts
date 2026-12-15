// The omp extension: fr's gates and session surfaces over packages/fr-harness-core (spec
// 2026-12-15-omp-harness R5-R12, §D). omp loads it from the installed super-fr plugin's
// `hooks/pre/fr-omp.js` (scripts/build-ts.sh omp bundles this file there) as
// `export default function (pi: ExtensionAPI)`.
//
// omp turns an uncaught error or a timeout in a handler into a BLOCK of the tool (its default
// handler budget is 30 s), so every handler here catches its own errors and returns its
// surface's own verdict: block for the write gate, the shell gate and the code gate (fail
// closed), allow everywhere else. The spawned `fr`/`gh` calls inside one `tool_call` share one
// 20 s budget (`budgetMs`), below omp's 30 s; the core's git calls are synchronous and each
// bounded by its own timeout.
//
// The `super-fr-parity:` markers sit on the lines that register each ported hook;
// `fr harness parity --check` reads them (fr.harness.observe, spec R3).
//
// Sessions: one extension instance serves the main session and every `task` subagent in the
// process (measured, plan journal omp-h4). `ctx.agent.parentId` names the parent AGENT, so the
// instance learns each agent's session id from the events it sees and walks a subagent up to
// its root: a subagent is gated with its root's sentinel, and a pipeline skill it loads arms
// its root, as on Claude Code and OpenCode.
import { decideEditPath, decideUnresolvableTarget } from "@derio-net/fr-harness-core/src/edit";
import { decideShell } from "@derio-net/fr-harness-core/src/guard";
import { createIdentityOnce, frIdentify, pinPrefix, stripPinPrefix, type Identify } from "@derio-net/fr-harness-core/src/pin";
import { decidePush, type PrStateReader } from "@derio-net/fr-harness-core/src/push";
import { announceWalkStop, gatingSession, writePipelineSentinel } from "@derio-net/fr-harness-core/src/sentinel";
import type { Ancestry } from "@derio-net/fr-harness-core/src/session-dir";
import { isAbsolute, resolve } from "node:path";

// Side effect: names this extension's release to the core's S1 transition gate.
import "./release";
import type { ExtensionAPI, OmpContext, ToolCallAnswer } from "./omp";
import { writeTargets } from "./paths";

export const HARNESS = "omp";
export const DEFAULT_BUDGET_MS = 20_000;

export type ExtensionOptions = {
  /** `fr --identity` (test seam). */
  identify?: Identify;
  /** `gh pr view --json state` in a directory (test seam). */
  prState?: PrStateReader;
  /** The budget the spawned calls of one handler share (test seam). */
  budgetMs?: number;
};

/** A user-run command omp is told failed instead of running it (`user_bash`, `user_python`:
 * a `{block}` answer is ignored there, measured, plan journal omp-h21). */
type UserRunAnswer = { result: { output: string; exitCode: number; cancelled: boolean; truncated: boolean } } | undefined;

function cwdOf(ctx: OmpContext): string {
  const cwd = ctx.cwd;
  return typeof cwd === "string" && cwd !== "" ? cwd : process.cwd();
}

function sessionOf(ctx: OmpContext): string {
  try {
    const id = ctx.sessionManager?.getSessionId?.();
    return typeof id === "string" ? id : "";
  } catch {
    return "";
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

/** The write gate: undefined to allow, else the block. Throws nothing it can help. */
function writeGate(toolName: unknown, input: unknown, cwd: string): ToolCallAnswer {
  if (process.env.FR_BASE_OK === "1") return undefined; // the documented escape hatch
  const targets = writeTargets(toolName, input);
  if (targets.kind === "skip") return undefined;
  if (targets.kind === "unreadable") {
    const refusal = decideUnresolvableTarget(cwd);
    return refusal ? block(refusal) : undefined;
  }
  for (const target of targets.paths) {
    const refusal = decideEditPath(cwd, target);
    if (refusal) return block(refusal);
  }
  return undefined;
}

/** The code gate (spec R7, finding omp-f1): code whose writes cannot be read from its input is
 * judged by the shell gate's rule, as one command that is no fr allowance. */
function codeRefusal(tool: string, cwd: string, gateID: string): string | undefined {
  const refusal = decideShell(tool, cwd, gateID, { pinPrefixed: true });
  if (!refusal) return undefined;
  return (
    `fr-isolation: an omp \`${tool}\` cell runs code whose writes fr cannot read from its input, ` +
    `so while this pipeline is armed it is judged as a base-repo shell command and refused. ${refusal}`
  );
}

/** Where a shell command runs: its own `cwd` input, resolved against the session's. */
function shellCwd(cwd: string, input: unknown): string {
  return typeof input === "string" && input !== "" ? (isAbsolute(input) ? input : resolve(cwd, input)) : cwd;
}

const SKILL_URL = /^skill:\/\/([^/?#]+)/;
const SLASH_SKILL = /^\[IMPORTANT: User invoked the "([^"]+)" skill/;

export function createExtension(options: ExtensionOptions = {}) {
  const budgetMs = options.budgetMs ?? DEFAULT_BUDGET_MS;
  return function frOmp(pi: ExtensionAPI): void {
    const identity = createIdentityOnce(options.identify ?? frIdentify());

    // agent id -> its session id, and session id -> its parent agent id (omp-h4).
    const agentSessions = new Map<string, string>();
    const sessionParents = new Map<string, string | undefined>();
    const note = (ctx: OmpContext): string => {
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
    /** Arm the pipeline for `skill` loaded by `sid` in `cwd`: a subagent arms its root. */
    const armFor = async (sid: string, skill: string, cwd: string): Promise<void> => {
      const walked = await ancestry(sid);
      const root = walked.complete && walked.ancestors.length > 0 ? walked.ancestors[walked.ancestors.length - 1] : undefined;
      if (!walked.complete && sessionParents.get(sid) !== undefined) {
        announceWalkStop(HARNESS, sid, walked.stopped ?? "lookup", "a pipeline skill it loads arms only itself, not its top-level session");
      }
      writePipelineSentinel(sid, skill, cwd, root);
    };

    pi.on("session_start", async (_event: unknown, ctx: OmpContext) => {
      note(ctx);
    });

    // super-fr-parity: fr-isolation-required.sh
    pi.on("tool_call", async (event: { toolName?: unknown; input?: unknown }, ctx: OmpContext): Promise<ToolCallAnswer> => {
      const left = deadline(budgetMs);
      const toolName = event?.toolName;
      try {
        const sid = note(ctx);
        const cwd = cwdOf(ctx);
        const input = (event?.input && typeof event.input === "object" ? event.input : {}) as Record<string, unknown>;

        if (toolName === "read") {
          // super-fr-parity: fr-pipeline-sentinel.sh
          const skill = typeof input.path === "string" ? SKILL_URL.exec(input.path)?.[1] : undefined;
          if (skill) await armFor(sid, skill, cwd);
          return undefined;
        }

        if (toolName === "eval") {
          const gateID = await gatingSession(sid, ancestry, HARNESS);
          const refusal = codeRefusal("eval", cwd, gateID);
          return refusal ? block(refusal) : undefined;
        }

        if (toolName === "bash") {
          // super-fr-parity: fr-isolation-guard.sh
          const command = typeof input.command === "string" ? input.command : "";
          const here = shellCwd(cwd, input.cwd);
          const gateID = await gatingSession(sid, ancestry, HARNESS);
          const refusal = decideShell(command, here, gateID, { pinPrefixed: true });
          if (refusal) return block(refusal);
          // super-fr-parity: fr-merged-pr-push-guard.sh
          const pushRefusal = await bounded(decidePush(command, here, gateID, options.prState), left(), undefined);
          if (pushRefusal) return block(pushRefusal);
          // super-fr-parity: fr-binary-pin.sh
          const pinned = await bounded(identity(), left(), undefined);
          return { input: { ...input, command: pinPrefix(pinned, HARNESS) + stripPinPrefix(command) } };
        }

        return writeGate(toolName, input, cwd);
      } catch (error) {
        if (toolName === "read") return undefined; // arming never blocks
        return block(`fr-isolation: the ${String(toolName)} gate failed, so the call is blocked: ${String(error)}`);
      }
    });

    pi.on("user_bash", async (event: { command?: unknown; cwd?: unknown }, ctx: OmpContext): Promise<UserRunAnswer> => {
      try {
        const sid = note(ctx);
        const here = shellCwd(cwdOf(ctx), event?.cwd);
        const command = typeof event?.command === "string" ? event.command : "";
        const refusal = decideShell(command, here, await gatingSession(sid, ancestry, HARNESS), { pinPrefixed: true });
        return refusal ? refusedRun(refusal) : undefined;
      } catch (error) {
        return refusedRun(`fr-isolation: the shell gate failed, so the command is refused: ${String(error)}`);
      }
    });

    pi.on("user_python", async (event: { cwd?: unknown }, ctx: OmpContext): Promise<UserRunAnswer> => {
      try {
        const sid = note(ctx);
        const here = shellCwd(cwdOf(ctx), event?.cwd);
        const refusal = codeRefusal("user_python", here, await gatingSession(sid, ancestry, HARNESS));
        return refusal ? refusedRun(refusal) : undefined;
      } catch (error) {
        return refusedRun(`fr-isolation: the code gate failed, so the cell is refused: ${String(error)}`);
      }
    });

    pi.on("before_agent_start", async (event: { prompt?: unknown }, ctx: OmpContext) => {
      try {
        const sid = note(ctx);
        const skill = typeof event?.prompt === "string" ? SLASH_SKILL.exec(event.prompt)?.[1] : undefined;
        if (skill) await armFor(sid, skill, cwdOf(ctx));
      } catch {
        // arming never blocks
      }
      return undefined;
    });
  };
}

export default createExtension();
