// The edit gate's per-path decision (src/edit.ts), shared by the OpenCode plugin and the omp
// extension (spec 2026-12-15-omp-harness R4, R6). The adapters' own tests drive it through
// their events; this pins the decision itself over plain values.
import { afterEach, beforeEach, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { decideEditPath, decideUnresolvableTarget } from "../src/edit";
import { ARTIFACT_ROOT } from "./artifact-root";

let root: string;
let base: string;

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-core-edit-")));
  base = join(root, "base");
  mkdirSync(join(base, ARTIFACT_ROOT, "plans"), { recursive: true });
  writeFileSync(join(base, ARTIFACT_ROOT, "plans", ".keep"), "");
  execFileSync("git", ["init", "-q"], { cwd: base });
  delete process.env.FR_BASE_OK;
});

afterEach(() => {
  rmSync(root, { recursive: true, force: true });
});

test("a path in an fr-enabled base clone with no marker is refused with fr's reason", () => {
  expect(decideEditPath(base, "x.txt")).toMatch(/^fr-isolation: edit to `x.txt` blocked — not inside an fr-isolation workspace/);
});

test("a path outside any repo is allowed", () => {
  expect(decideEditPath(root, "x.txt")).toBeUndefined();
});

test("a symlink loop is refused rather than followed forever", () => {
  symlinkSync(join(base, "b"), join(base, "a"));
  symlinkSync(join(base, "a"), join(base, "b"));
  expect(decideEditPath(base, "a")).toMatch(/symlink chain exceeds 40 hops|cannot inspect/);
});

test("an unreadable target is refused in an fr-enabled repo and allowed outside one", () => {
  expect(decideUnresolvableTarget(base)).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
  expect(decideUnresolvableTarget(root)).toBeUndefined();
});

test("a leading ~/ is the home directory, not a directory named ~ under the cwd (sec-2)", () => {
  const saved = process.env.HOME;
  process.env.HOME = base;
  try {
    // From outside any repo, `~/x.txt` is a file in the fr-enabled base clone: refused.
    expect(decideEditPath(root, "~/x.txt")).toMatch(/^fr-isolation: edit to `~\/x.txt` blocked/);
    // And from inside the base clone, a home outside any repo is allowed.
    process.env.HOME = root;
    expect(decideEditPath(base, "~/x.txt")).toBeUndefined();
  } finally {
    process.env.HOME = saved;
  }
});
