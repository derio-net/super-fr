// `decideShell`'s failure mode (review finding l-security-r5): an internal failure of the
// decision allows by default (the bash hook's `set -e` behaviour, which OpenCode keeps), and
// refuses under `failClosed`, which the omp extension asks for.
import { afterEach, beforeEach, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { decideShell } from "../src/guard";

let root = "";
let saved: string | undefined;

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-guard-fail-")));
  saved = process.env.FR_SENTINEL_DIR;
  process.env.FR_SENTINEL_DIR = join(root, "sentinels");
  mkdirSync(join(root, "sentinels"));
  mkdirSync(join(root, "repo"));
  writeFileSync(join(root, "sentinels", "sid.json"), JSON.stringify({ repo_root: join(root, "repo"), skill: "fr-goal" }));
});

afterEach(() => {
  if (saved === undefined) delete process.env.FR_SENTINEL_DIR;
  else process.env.FR_SENTINEL_DIR = saved;
  rmSync(root, { recursive: true, force: true });
});

/** A command whose reading throws inside the decision, past the sentinel checks. */
const throwing = {
  split() {
    throw new Error("boom");
  },
} as unknown as string;

test("an internal failure allows by default (the bash hook's behaviour)", () => {
  expect(decideShell(throwing, join(root, "repo"), "sid")).toBeUndefined();
});

test("an internal failure refuses under failClosed, naming the failure", () => {
  const refusal = decideShell(throwing, join(root, "repo"), "sid", { failClosed: true });
  expect(refusal).toMatch(/^fr-isolation: the shell gate failed while judging this command \(Error: boom\)/);
  expect(refusal).toMatch(/fail closed/);
});

test("failClosed changes nothing when the decision does not fail", () => {
  expect(decideShell("ls", join(root, "elsewhere"), "sid", { failClosed: true })).toBeUndefined();
});
