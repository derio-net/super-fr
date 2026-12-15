// The OpenCode half of the pipeline sentinel (review finding p2-r3): which `execute.after`
// event is a completed skill call, and where its skill name sits. The core writer
// (packages/fr-harness-core/test/sentinel.test.ts) takes plain values; these assert that the
// OpenCode event reaches it exactly as before the move.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { HARNESS_LABEL, isPipelineSkillCall, skillName, writeSkillSentinel } from "../src/sentinel";

let root: string;
let base: string;
let saved: Record<string, string | undefined>;

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-oc-sentinel-")));
  base = join(root, "base");
  mkdirSync(base);
  const git = (...args: string[]) =>
    execFileSync("git", ["-c", "user.email=t@example.com", "-c", "user.name=t", ...args], { cwd: base, stdio: "pipe" });
  git("init", "-q");
  writeFileSync(join(base, "f"), "x\n");
  git("add", "f");
  git("commit", "-q", "-m", "init");
  mkdirSync(join(root, "home", ".cache", "fr"), { recursive: true });
  saved = { HOME: process.env.HOME, FR_SENTINEL_DIR: process.env.FR_SENTINEL_DIR };
  process.env.HOME = join(root, "home");
  process.env.FR_SENTINEL_DIR = join(root, "sentinels");
});

afterEach(() => {
  for (const [k, v] of Object.entries(saved)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  rmSync(root, { recursive: true, force: true });
});

const sentinelOf = (session: string) => join(root, "sentinels", `${session}.json`);

function skillEvent(id: string, sessionID = "ses_1", status = "completed") {
  return { tool: "skill", sessionID, status, input: { id } };
}

describe("the OpenCode skill-call event", () => {
  test("the label is OpenCode's", () => {
    expect(HARNESS_LABEL).toBe("OpenCode");
  });

  test.each(["id", "name", "skill", "skill_name"])("the skill name is read from %p", (key) => {
    expect(skillName({ [key]: "fr-goal" })).toBe("fr-goal");
  });

  test("a completed pipeline skill call arms its session", () => {
    expect(isPipelineSkillCall(skillEvent("fr-goal"))).toBe(true);
    writeSkillSentinel(skillEvent("fr-goal"), base);
    const data = JSON.parse(readFileSync(sentinelOf("ses_1"), "utf-8"));
    expect(data.skill).toBe("fr-goal");
    expect(realpathSync(data.repo_root)).toBe(base);
  });

  test("a key names the file instead of the event's session (R7)", () => {
    writeSkillSentinel(skillEvent("fr-goal", "ses_child"), base, "ses_root");
    expect(existsSync(sentinelOf("ses_root"))).toBe(true);
    expect(existsSync(sentinelOf("ses_child"))).toBe(false);
  });

  test("a failed skill call, another tool, a non-pipeline skill or no session writes nothing", () => {
    for (const event of [
      skillEvent("fr-goal", "ses_1", "error"),
      { ...skillEvent("fr-goal"), tool: "shell" },
      skillEvent("fr-plan"),
      { ...skillEvent("fr-goal"), sessionID: 7 },
    ]) {
      writeSkillSentinel(event, base);
    }
    expect(existsSync(join(root, "sentinels"))).toBe(false);
  });

  test("never throws", () => {
    process.env.FR_SENTINEL_DIR = "/dev/null/sentinels";
    expect(() => writeSkillSentinel(skillEvent("fr-goal"), base)).not.toThrow();
    expect(() => writeSkillSentinel(null, base)).not.toThrow();
    expect(isPipelineSkillCall(null)).toBe(false);
  });
});
