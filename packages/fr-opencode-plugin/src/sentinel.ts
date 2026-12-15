// The OpenCode half of the pipeline sentinel: which `execute.after` event is a completed
// skill call, and where its skill name sits. What arming means (the file, its keys, the
// lock, the collection) is the core's (packages/fr-harness-core/src/sentinel.ts), which
// takes plain values (spec 2026-12-15-omp-harness R4, review finding p2-r3).
import { isPipelineSkill, writePipelineSentinel } from "@derio-net/fr-harness-core/src/sentinel";

/** The label the core's walk-stop line names an OpenCode session by. */
export const HARNESS_LABEL = "OpenCode";

export type SkillCallEvent = {
  tool?: unknown;
  sessionID?: unknown;
  status?: unknown;
  input?: unknown;
};

/** The skill a V2 `skill` call names. Measured on OpenCode 2.0.32: the input is
 * `{id: "fr-goal"}`; the other spellings are kept as the bash hook keeps its. */
export function skillName(input: unknown): string {
  if (!input || typeof input !== "object") return "";
  const args = input as Record<string, unknown>;
  for (const key of ["id", "name", "skill", "skill_name"]) {
    if (typeof args[key] === "string") return args[key] as string;
  }
  return "";
}

/** True for a completed `skill` call naming a pipeline skill — the only call the
 * writer acts on, so the only one worth an ancestry walk (p1-r1). */
export function isPipelineSkillCall(event: SkillCallEvent | null | undefined): boolean {
  return !!event && event.tool === "skill" && event.status === "completed" && isPipelineSkill(skillName(event.input));
}

/** `execute.after` for a completed `skill` call in `cwd`: arm the pipeline through the
 * core. `key` names the sentinel file (default: the event's session). Never throws. */
export function writeSkillSentinel(event: SkillCallEvent | null | undefined, cwd: string, key?: string): void {
  try {
    if (!isPipelineSkillCall(event) || !event) return;
    const sessionID = event.sessionID;
    if (typeof sessionID !== "string") return;
    writePipelineSentinel(sessionID, skillName(event.input), cwd, key);
  } catch {
    // never throws: it follows a call that already ran
  }
}
