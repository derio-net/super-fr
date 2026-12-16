// The idle guard's decision half (gh#518; spec 2026-12-15-omp-harness R4): fr's verdict read
// strictly, the once-per-position memory and the nudge. The OpenCode event handler over it is
// tested in packages/fr-opencode-plugin/test/idle.test.ts.
import { describe, expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { firstAtPosition, idleNudgeFor, parseIdleVerdict, type FrAnswer } from "../src/idle";

const IDLE = { idle: true, run: "r1", position: "p1", detail: "step x is ready", next_command: "fr run advance r1" };
const ok = (body: unknown, code: number | null = 3): FrAnswer => ({ code, stdout: JSON.stringify(body) });

describe("parseIdleVerdict", () => {
  test("a clean idle answer", () => {
    expect(parseIdleVerdict(ok(IDLE))).toEqual({
      position: "p1",
      nextCommand: "fr run advance r1",
      run: "r1",
      detail: "step x is ready",
    });
  });

  test("anything else is undefined", () => {
    for (const answer of [
      ok(IDLE, 0),
      ok(IDLE, null),
      { code: 3, stdout: "not json {" },
      ok([1], 3),
      ok({ ...IDLE, idle: "true" }),
      ok({ ...IDLE, position: "" }),
      ok({ ...IDLE, next_command: null }),
    ]) {
      expect(parseIdleVerdict(answer)).toBeUndefined();
    }
  });
});

describe("the once-per-position memory", () => {
  test("first at a position, then not until it moves; sessions apart", () => {
    const acted = new Map<string, string>();
    expect(firstAtPosition(acted, "s1", "p1")).toBe(true);
    expect(firstAtPosition(acted, "s1", "p1")).toBe(false);
    expect(firstAtPosition(acted, "s2", "p1")).toBe(true);
    expect(firstAtPosition(acted, "s1", "p2")).toBe(true);
  });

  test("idleNudgeFor asks once and words the nudge with fr's next command", async () => {
    const asked: string[] = [];
    const check = async (cwd: string) => {
      asked.push(cwd);
      return ok(IDLE);
    };
    const acted = new Map<string, string>();
    const text = await idleNudgeFor(check, "/w", acted, "s1");
    expect(text).toContain("fr run advance r1");
    expect(text).toContain("fr run r1 is idle — step x is ready");
    expect(await idleNudgeFor(check, "/w", acted, "s1")).toBeUndefined();
    expect(asked).toEqual(["/w", "/w"]);
    expect(text).not.toContain("in /w");
  });

  test("idleNudgeFor names the directory when asked to (an adapter whose session sits elsewhere)", async () => {
    const text = await idleNudgeFor(async () => ok(IDLE), "/work/feat", new Map(), "s1", true);
    expect(text).toContain("run `fr run advance r1` now, in /work/feat, and act on");
  });
});

test("idle.ts never names a step or unit state — the predicate is fr's", () => {
  const code = readFileSync(join(import.meta.dir, "..", "src", "idle.ts"), "utf8")
    .split("\n")
    .filter((line) => !line.trim().startsWith("//"))
    .join("\n");
  for (const word of ["pending", "running", "blocked", "attempts", "units", "cursor", "gate"]) {
    expect(code).not.toContain(word);
  }
});
