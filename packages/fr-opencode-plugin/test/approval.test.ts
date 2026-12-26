// The approval guard on OpenCode's `shell` tool (spec 2026-12-batch-only-operator-approves R9): a
// session that works on a run, or a child of one, is refused; any other session is not.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { sharedAnnounced } from "@derio-net/fr-harness-core/src/sentinel";
import { sharedSessionDirectories, sharedSessionParents } from "../src/session";
import { load } from "./fake";

let root: string;
let workspace: string;
const saved: Record<string, string | undefined> = {};

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-oc-approval-")));
  workspace = join(root, "home", ".cache", "fr", "worktrees", "repo", "feat");
  mkdirSync(workspace, { recursive: true });
  mkdirSync(join(root, "sentinels"));
  mkdirSync(join(root, "sessions"));
  mkdirSync(join(root, "repo"));
  for (const k of ["HOME", "FR_SENTINEL_DIR", "FR_SESSIONS_DIR"]) saved[k] = process.env[k];
  process.env.HOME = join(root, "home");
  process.env.FR_SENTINEL_DIR = join(root, "sentinels");
  process.env.FR_SESSIONS_DIR = join(root, "sessions");
  sharedSessionDirectories().clear();
  sharedSessionParents().clear();
  sharedAnnounced().clear();
});

afterEach(() => {
  for (const [k, v] of Object.entries(saved)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  sharedSessionDirectories().clear();
  sharedSessionParents().clear();
  rmSync(root, { recursive: true, force: true });
});

/** c -> p (root); every session lives in the scratch directory, outside any repo. */
const family = () => ({
  get: async ({ sessionID }: { sessionID: string }) => {
    const tree: Record<string, string | undefined> = { ses_c: "ses_p", ses_p: undefined, ses_x: undefined };
    if (!(sessionID in tree)) throw new Error("unknown");
    return { id: sessionID, parentID: tree[sessionID], location: { directory: root } };
  },
});
const shell = (id: string, command: string) => ({ tool: "shell", sessionID: id, input: { command } });
const bind = (id: string) => writeFileSync(join(root, "sessions", `${id}.json`), JSON.stringify({ worktree: workspace }));
const arm = (id: string) =>
  writeFileSync(join(root, "sentinels", `${id}.json`), JSON.stringify({ repo_root: join(root, "repo"), skill: "fr-goal" }));

describe("the approval guard", () => {
  test("a session bound to a workspace is refused, naming it and the operator", async () => {
    bind("ses_p");
    const { executeBefore } = await load({ directory: root, session: family() });
    await expect(executeBefore(shell("ses_p", "gh pr merge 5"))).rejects.toThrow(
      new RegExp(`^fr-approval-guard: this session works on an fr run \\(bound to workspace ${workspace};.*operator`)
    );
  });

  test("a session with a live sentinel is refused", async () => {
    arm("ses_p");
    const { executeBefore } = await load({ directory: root, session: family() });
    await expect(executeBefore(shell("ses_p", "gh pr edit 5 --add-label approved-fr"))).rejects.toThrow(/^fr-approval-guard/);
  });

  test("a child counts as the session that started it", async () => {
    bind("ses_p");
    const { executeBefore } = await load({ directory: root, session: family() });
    await expect(executeBefore(shell("ses_c", "gh pr ready 5"))).rejects.toThrow(/^fr-approval-guard/);
  });

  test("a session on no run, or bound to a workspace that is gone, may merge", async () => {
    const { executeBefore } = await load({ directory: root, session: family() });
    await expect(executeBefore(shell("ses_x", "gh pr merge 5"))).resolves.toBeUndefined();
    writeFileSync(join(root, "sessions", "ses_x.json"), JSON.stringify({ worktree: join(root, "gone") }));
    await expect(executeBefore(shell("ses_x", "gh pr merge 5"))).resolves.toBeUndefined();
  });

  test("an unbound session whose own directory is a workspace is refused", async () => {
    const git = (...args: string[]) =>
      spawnSync("git", ["-c", "user.email=t@t", "-c", "user.name=t", "-C", join(root, "repo"), ...args]);
    git("init", "-q");
    git("commit", "-q", "--allow-empty", "-m", "init");
    const wt = join(root, "wt");
    git("worktree", "add", "-q", wt, "-b", "feat");
    writeFileSync(join(wt, ".fr-isolation"), JSON.stringify({ toplevel: wt, mode: "worktree", branch: "feat" }));
    const session = { get: async ({ sessionID }: { sessionID: string }) => ({ id: sessionID, location: { directory: wt } }) };
    const { executeBefore } = await load({ directory: root, session });
    await expect(executeBefore(shell("ses_x", "gh pr merge 5"))).rejects.toThrow(`(it sits in workspace ${wt})`);
  });

  test("reads and fr's own commands pass in a session on a run", async () => {
    bind("ses_p");
    const { executeBefore } = await load({ directory: root, session: family() });
    await expect(executeBefore(shell("ses_p", "gh pr view 5 --json labels"))).resolves.toBeUndefined();
    await expect(executeBefore(shell("ses_p", "fr triage batch merge b1"))).resolves.toBeUndefined();
  });
});
