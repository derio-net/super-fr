// The approval guard (spec 2026-12-batch-only-operator-approves R9). Every command of
// tests/fixtures/approval-commands.json runs through approval.ts and through the bash library
// plugins/super-fr/hooks/lib/fr-approval-command.sh, so the two matchers cannot drift.
import { afterAll, beforeAll, beforeEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { approvalRefusal, decideApproval, matchApprovalCommand, runWorkspace } from "../src/approval";

const REPO = resolve(import.meta.dir, "../../..");
const LIB = join(REPO, "plugins/super-fr/hooks/lib/fr-approval-command.sh");
const CASES: { command: string; match: string | null }[] = JSON.parse(
  readFileSync(join(REPO, "tests/fixtures/approval-commands.json"), "utf-8")
).cases;

function shellMatch(command: string): string | null {
  const out = spawnSync("bash", ["-c", '. "$1"; fr_approval_match "$2"', "x", LIB, command], { encoding: "utf-8" });
  return out.status === 0 ? out.stdout.trim() : null;
}

describe("the matcher", () => {
  test.each(CASES.map((c) => [c.command, c.match] as const))("%p -> %p, in both engines", (command, match) => {
    expect(matchApprovalCommand(command) ?? null).toBe(match);
    expect(shellMatch(command)).toBe(match);
  });

  test("the list is not vacuous: it holds refused and allowed commands", () => {
    expect(CASES.filter((c) => c.match !== null).length).toBeGreaterThan(30);
    expect(CASES.filter((c) => c.match === null).length).toBeGreaterThan(30);
  });
});

let root = "";
const saved: Record<string, string | undefined> = {};

beforeAll(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-approval-")));
  for (const key of ["FR_SENTINEL_DIR", "FR_SESSIONS_DIR", "HOME"]) saved[key] = process.env[key];
  process.env.FR_SENTINEL_DIR = join(root, "sentinels");
  process.env.FR_SESSIONS_DIR = join(root, "sessions");
  process.env.HOME = join(root, "home");
});

afterAll(() => {
  for (const [key, value] of Object.entries(saved)) {
    if (value === undefined) delete process.env[key];
    else process.env[key] = value;
  }
  rmSync(root, { recursive: true, force: true });
});

beforeEach(() => {
  for (const dir of ["sentinels", "sessions", "home"]) {
    rmSync(join(root, dir), { recursive: true, force: true });
    mkdirSync(join(root, dir), { recursive: true });
  }
});

const workspace = (): string => {
  const ws = join(root, "home", ".cache", "fr", "worktrees", "repo", "feat__x");
  mkdirSync(ws, { recursive: true });
  return ws;
};
const bind = (sid: string, worktree: string) =>
  writeFileSync(join(root, "sessions", `${sid}.json`), JSON.stringify({ session_id: sid, worktree }));
const arm = (sid: string, body: unknown) =>
  writeFileSync(join(root, "sentinels", `${sid}.json`), typeof body === "string" ? body : JSON.stringify(body));

const bound = (sid: string, ws: string) =>
  `bound to workspace ${ws}; once that work is over, \`fr isolation detach --session ${sid}\` unbinds it`;

describe("which sessions work on a run", () => {
  test("a binding to a workspace that exists", () => {
    const ws = workspace();
    bind("s1", ws);
    expect(runWorkspace(["s1"], root)).toBe(bound("s1", ws));
  });

  test("a binding to a workspace that is gone is none", () => {
    bind("s1", join(root, "gone"));
    expect(runWorkspace(["s1"], root)).toBeUndefined();
  });

  test("a live sentinel, named by the workspace it lists, else by its repo", () => {
    arm("s1", { repo_root: "/r/repo", skill: "fr-goal" });
    expect(runWorkspace(["s1"], root)).toBe("its fr pipeline is live in /r/repo and lists no workspace; a new session works on no run");
    const ws = workspace();
    arm("s1", { repo_root: "/r/repo", skill: "fr-goal", workspaces: ["worktrees/gone", "worktrees/repo/feat__x"] });
    expect(runWorkspace(["s1"], root)).toBe(
      `its fr pipeline is live in ${ws}; a new session works on no run, and \`fr isolation down --branch <branch>\` only for a workspace that is this session's own and whose work is over`
    );
  });

  test("a sentinel whose workspaces are all gone is none; one that lists none is armed", () => {
    arm("s1", { repo_root: "/r/repo", workspaces: ["worktrees/gone", "worktrees/gone2"] });
    expect(runWorkspace(["s1"], root)).toBeUndefined();
    arm("s1", { repo_root: "/r/repo", workspaces: [] });
    expect(runWorkspace(["s1"], root)).toBe("its fr pipeline is live in /r/repo and lists no workspace; a new session works on no run");
  });

  test("an unbound session that sits in a valid workspace", () => {
    const git = (...args: string[]) => spawnSync("git", ["-c", "user.email=t@t", "-c", "user.name=t", ...args], { cwd: root });
    git("init", "-q", "-b", "main", "repo");
    git("-C", "repo", "commit", "-q", "--allow-empty", "-m", "init");
    git("-C", "repo", "worktree", "add", "-q", "../wt", "-b", "feat");
    const wt = join(root, "wt");
    expect(runWorkspace(["s1"], wt)).toBeUndefined();
    writeFileSync(join(wt, ".fr-isolation"), JSON.stringify({ toplevel: wt, mode: "worktree", branch: "feat" }));
    expect(runWorkspace(["s1"], wt)).toBe(`it sits in workspace ${wt}`);
  });

  test("a subagent counts as the session that started it", () => {
    const ws = workspace();
    bind("root", ws);
    expect(runWorkspace(["child", "root"], root)).toBe(bound("root", ws));
    expect(runWorkspace(["child"], root)).toBeUndefined();
  });

  test("neither, or state that cannot be read, is none", () => {
    expect(runWorkspace(["s1"], root)).toBeUndefined();
    arm("s1", "not json");
    bind("s1", "/");
    writeFileSync(join(root, "sessions", "s1.json"), "{");
    expect(runWorkspace(["s1"], root)).toBeUndefined();
    expect(runWorkspace(["", "../x"], root)).toBeUndefined();
  });
});

describe("decideApproval", () => {
  test("refuses a matched command in a session on a run, naming the workspace and the operator", async () => {
    const ws = workspace();
    bind("s1", ws);
    const refusal = await decideApproval("cd /x && gh pr merge 5", root, () => ["s1"]);
    expect(refusal).toBe(approvalRefusal("gh pr merge", bound("s1", ws)));
    expect(refusal).toContain(ws);
    expect(refusal).toContain("operator");
  });

  test("allows a session not on a run, and never asks for the ids of an unmatched command", async () => {
    expect(await decideApproval("gh pr merge 5", root, () => ["s1"])).toBeUndefined();
    let asked = false;
    bind("s1", workspace());
    expect(
      await decideApproval("gh pr view 5", root, () => {
        asked = true;
        return ["s1"];
      })
    ).toBeUndefined();
    expect(asked).toBe(false);
  });

  test("a failing id read allows", async () => {
    expect(
      await decideApproval("gh pr merge 5", root, async () => {
        throw new Error("boom");
      })
    ).toBeUndefined();
  });
});
