// The core's S1 transition gate reads the release its adapter names (spec
// 2026-12-15-omp-harness §B); the OpenCode adapter's file lookup is tested beside it.
import { afterEach, expect, test } from "bun:test";

import { setReleaseSource, transitionEnded } from "../src/marker";
import { OPEN_RELEASE } from "./setup";

afterEach(() => {
  setReleaseSource(OPEN_RELEASE);
  delete process.env.FR_OLD_PATHS;
});

for (const [version, ended] of [
  ["9.1.0", false],
  ["9.2.0-rc.1", true],
  ["10.0.0", true],
  ["not-a-version", true],
  [undefined, true],
] as const) {
  test(`release ${version ?? "(none)"} -> ${ended ? "ended" : "open"}`, () => {
    setReleaseSource(() => version);
    expect(transitionEnded()).toBe(ended);
  });
}

test("the source is asked at each decision", () => {
  let version = "9.1.0";
  setReleaseSource(() => version);
  expect(transitionEnded()).toBe(false);
  version = "9.2.0";
  expect(transitionEnded()).toBe(true);
});

test("a source that throws counts as ended", () => {
  setReleaseSource(() => {
    throw new Error("unreadable");
  });
  expect(transitionEnded()).toBe(true);
});
