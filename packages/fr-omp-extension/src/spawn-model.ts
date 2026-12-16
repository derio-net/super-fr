// The subagent's model on omp (spec 2026-12-15-omp-harness R12, §E). omp drops the `model` of
// an agent a Claude plugin ships, so fr-goal's tier binding reaches a `task` subagent only
// through `before_subagent_spawn`, which may return `{model}`. fr answers which model:
// `fr run dispatch-model --agent <name> --json` prints `{"model": "<provider/id>"}` for the
// run's one open attempt dispatching that agent, and `{"model": null}` for none or several.
// Anything else (no fr, a refusal, a timeout, other JSON) sets nothing: omp keeps its own
// choice. NEVER THROWS.
//
// `cwd` is the workspace the session is bound to (index.ts `spawnWorkspace`), never the
// session's own directory: omp keeps that in the base clone on the default branch, where no
// run is open (super-fr#2041 walk3). omp 19.7.0 takes the returned `model` as a model pattern
// (`emitBeforeSubagentSpawn` -> the task's `modelOverride`): a `provider/id` resolves to itself.
import { runFr } from "@derio-net/fr-harness-core/src/fr";
import type { RunAnswer } from "@derio-net/fr-harness-core/src/spawn";

/** The agents fr-goal dispatches whose model fr binds. */
export const BOUND_AGENTS = new Set(["fr-phase-executor", "fr-spec-reviewer"]);

export const DEFAULT_DISPATCH_MODEL_TIMEOUT_MS = 20_000;

/** `fr run dispatch-model --agent <agent> --json` in `cwd`. */
export type DispatchModel = (agent: string, cwd: string) => Promise<RunAnswer>;

/** The environment `fr run dispatch-model` runs in: this process's, with `FR_NON_INTERACTIVE=1`
 * (l-security-r7). The `run` group is not read-only, so fr's CLI-entry artifact gate would
 * otherwise migrate and COMMIT stale artifacts in a workspace mid-run, from a hook. With it the
 * gate refuses instead, the command fails, and omp keeps its own model, as on any failure. */
export function dispatchModelEnv(env: NodeJS.ProcessEnv = process.env): Record<string, string | undefined> {
  return { ...env, FR_NON_INTERACTIVE: "1" };
}

export function dispatchModelRunner(
  timeoutMs: number = DEFAULT_DISPATCH_MODEL_TIMEOUT_MS,
  runner: typeof runFr = runFr
): DispatchModel {
  return (agent, cwd) =>
    runner(["run", "dispatch-model", "--agent", agent, "--json"], { cwd, timeoutMs, env: dispatchModelEnv() });
}

/** An agent name without a `<plugin>:` namespace. */
export function bareAgent(name: unknown): string {
  if (typeof name !== "string") return "";
  return name.includes(":") ? name.slice(name.lastIndexOf(":") + 1) : name;
}

/** The model fr's answer names, or undefined. */
export function parseDispatchModel(answer: RunAnswer): string | undefined {
  if (answer.code !== 0) return undefined;
  try {
    const model = (JSON.parse(answer.stdout) as { model?: unknown } | null)?.model;
    return typeof model === "string" && model.trim() !== "" ? model.trim() : undefined;
  } catch {
    return undefined;
  }
}

/** The model to spawn `agent` on, asked only for a bound agent. */
export async function spawnModelFor(agent: unknown, cwd: string, ask: DispatchModel): Promise<string | undefined> {
  const name = bareAgent(agent);
  if (!BOUND_AGENTS.has(name)) return undefined;
  try {
    return parseDispatchModel(await ask(name, cwd));
  } catch {
    return undefined;
  }
}
