// The omp extension: fr's gates and session surfaces over packages/fr-harness-core (spec
// 2026-12-15-omp-harness R5-R12, §D). omp loads it from the installed super-fr plugin's
// `hooks/pre/fr-omp.js` (scripts/build-ts.sh omp bundles this file there) as
// `export default function (pi: ExtensionAPI)`.
//
// omp turns an uncaught error or a timeout in a handler into a BLOCK of the tool, so every
// handler here catches its own errors and returns its surface's own verdict: block for the
// write gate and the shell gate (fail closed), allow everywhere else.
import { decideEditPath, decideUnresolvableTarget } from "@derio-net/fr-harness-core/src/edit";
import { createIdentityOnce, frIdentify, type Identify } from "@derio-net/fr-harness-core/src/pin";
// Side effect: names this extension's release to the core's S1 transition gate.
import "./release";
import type { ExtensionAPI, OmpContext, ToolCallAnswer } from "./omp";
import { writeTargets } from "./paths";

export type ExtensionOptions = {
  /** `fr --identity` (test seam). */
  identify?: Identify;
};

function cwdOf(ctx: OmpContext): string {
  const cwd = ctx.cwd;
  return typeof cwd === "string" && cwd !== "" ? cwd : process.cwd();
}

function block(reason: string): ToolCallAnswer {
  return { block: true, reason };
}

/** The write gate: undefined to allow, else the block. Throws nothing. */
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

export function createExtension(options: ExtensionOptions = {}) {
  return function frOmp(pi: ExtensionAPI): void {
    createIdentityOnce(options.identify ?? frIdentify());

    // super-fr-parity: fr-isolation-required.sh
    pi.on("tool_call", async (event: { toolName?: unknown; input?: unknown }, ctx: OmpContext): Promise<ToolCallAnswer> => {
      try {
        return writeGate(event?.toolName, event?.input, cwdOf(ctx));
      } catch (error) {
        return block(`fr-isolation: the write gate failed, so the call is blocked: ${String(error)}`);
      }
    });
  };
}

export default createExtension();
