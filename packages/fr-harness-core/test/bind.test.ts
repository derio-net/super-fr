// Session bind/unbind (spec 2026-10-20-opencode-2-support R11). The argv for
// each command is compared against the REAL bash hook
// (plugins/super-fr/hooks/fr-session-bind.sh) run with a stub `fr` that records
// its arguments — only `--harness` differs (claude there, opencode here).
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { bindArgs, unbindArgs } from "../src/bind";

const HOOK = resolve(import.meta.dir, "../../../plugins/super-fr/hooks/fr-session-bind.sh");
let root = "";

beforeAll(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-bind-")));
  mkdirSync(join(root, "bin"));
  mkdirSync(join(root, "repo", "sub"), { recursive: true });
  mkdirSync(join(root, "home", "w"), { recursive: true });
  const fr = join(root, "bin", "fr");
  writeFileSync(fr, `#!/bin/sh\nfor a in "$@"; do printf '%s\\n' "$a"; done > "${root}/argv"\n`);
  chmodSync(fr, 0o755);
});

afterAll(() => rmSync(root, { recursive: true, force: true }));

function bashArgv(command: string, cwd: string): string[] | undefined {
  rmSync(join(root, "argv"), { force: true });
  const out = spawnSync("bash", [HOOK], {
    input: JSON.stringify({ session_id: "ses_1", cwd, tool_name: "Bash", tool_input: { command } }),
    env: { ...process.env, HOME: join(root, "home"), PATH: `${join(root, "bin")}:${process.env.PATH}` },
    encoding: "utf-8",
  });
  expect(out.status).toBe(0);
  if (!existsSync(join(root, "argv"))) return undefined;
  return readFileSync(join(root, "argv"), "utf-8").split("\n").filter((l) => l !== "");
}

const COMMANDS = [
  "fr isolation up --branch feat/x",
  "fr isolation exec -- ls",
  "fr isolation down",
  "fr run start fr-goal --branch feat/y",
  "uv run fr run start fr-goal --branch=feat/z",
  "FR_ISOLATION_TARGET=worktree fr isolation up --branch 'feat/q'",
  "cd sub && fr isolation up --branch a --branch b",
  "cd ~/w; fr isolation exec --branch \"w b\" -- ls",
  "cd missing && fr isolation up",
  "echo fr isolation up",
  "fr run advance",
  "fr isolation status",
  "ls\nfr isolation up",
];

describe("bind", () => {
  test.each(COMMANDS)("matches the bash hook's argv for %p", (command) => {
    const cwd = join(root, "repo");
    const bash = bashArgv(command, cwd);
    const ts = bindArgs(command, cwd, "ses_1", "opencode", join(root, "home"));
    expect(ts?.map((a) => (a === "opencode" ? "claude" : a))).toEqual(bash);
  });

  test("the comparison is not vacuous", () => {
    expect(bashArgv("fr isolation up --branch x", join(root, "repo"))).toContain("attach");
  });
});

test("unbind detaches the session wherever it is bound", () => {
  expect(unbindArgs("ses_1")).toEqual(["isolation", "detach", "--session", "ses_1"]);
});
