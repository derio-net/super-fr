// The COMMITTED bundle gates (review finding l-tests-r2). tests/scenarios/omp-extension.sh drives
// the bundle a real omp installed, but it exits 3 (not run) wherever omp is absent, which is
// every CI host. So this test drives the committed plugins/super-fr/hooks/pre/fr-omp.js through
// test/drive.ts with no omp at all, in CI's bun job; tests/integration/test_install_omp.py
// proves install.sh's marketplace copy is byte-equal to it. Together: the file a consumer
// install delivers gates, checked on every pull request.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

import { FIXTURES } from "./host";
import { arm, makeRepos, type Repos } from "./repos";

const REPO = resolve(import.meta.dir, "..", "..", "..");
const BUNDLE = join(REPO, "plugins", "super-fr", "hooks", "pre", "fr-omp.js");
const DRIVE = join(import.meta.dir, "drive.ts");

let repos: Repos;

beforeEach(() => {
  repos = makeRepos();
  arm(repos, "s1");
});

afterEach(() => {
  repos.restore();
});

/** The committed bundle's answer to one event, as drive.ts prints it; after the session's
 * session_start when `started`. */
function drive(event: string, fixturePath: string, cwd: string, started = false): unknown {
  const out = Bun.spawnSync(["bun", "run", DRIVE, ...(started ? ["--session-start"] : []), BUNDLE, event, fixturePath, cwd, "s1", "main"], {
    cwd: REPO,
    env: { ...process.env },
    stdout: "pipe",
    stderr: "pipe",
  });
  expect(out.exitCode).toBe(0);
  const lines = out.stdout.toString().trim().split("\n");
  return JSON.parse(lines[lines.length - 1] ?? "null");
}

function bashCall(input: Record<string, unknown>): string {
  const path = join(repos.root, `bash-${Math.random().toString(36).slice(2)}.json`);
  writeFileSync(path, JSON.stringify({ toolName: "bash", toolCallId: "t", input }));
  return path;
}

describe("the committed bundle, driven with no omp", () => {
  test("a base-clone write is blocked with fr's reason; a workspace write is allowed", () => {
    const write = join(FIXTURES, "tool_call", "write.json");
    const blocked = drive("tool_call", write, repos.base) as { block?: boolean; reason?: string };
    expect(blocked?.block).toBe(true);
    expect(blocked?.reason).toMatch(/not inside an fr-isolation workspace/);
    expect(drive("tool_call", write, repos.workspace)).toBeNull();
  });

  test("a base-clone shell write is blocked while armed; in a workspace it runs, pinned", () => {
    const write = bashCall({ command: "echo hi > out.txt" });
    const blocked = drive("tool_call", write, repos.base) as { block?: boolean; reason?: string };
    expect(blocked?.block).toBe(true);
    expect(blocked?.reason).toMatch(/^fr pipeline active/);
    expect(drive("tool_call", write, repos.base, true)).toEqual(blocked);
    // super-fr#2390: after session_start the pin is in omp's shell environment, and the
    // command reaches omp unchanged; without one it carries the prefix.
    expect(drive("tool_call", write, repos.workspace, true)).toBeNull();
    const ran = drive("tool_call", write, repos.workspace) as { input?: { command?: string } };
    expect(ran?.input?.command).toMatch(/FR_HARNESS=omp; echo hi > out\.txt$/);
  });

  test("a bash input `cwd` naming a workspace does not move the gate (l-security-r1)", () => {
    const call = bashCall({ command: "touch x", cwd: repos.workspace });
    const blocked = drive("tool_call", call, repos.base) as { block?: boolean };
    expect(blocked?.block).toBe(true);
  });
});
