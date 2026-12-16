// A child (subagent) session is judged through its nearest armed ancestor
// (spec 2026-12-01-opencode-child-guard R1-R7b).
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { sharedAnnounced } from "@derio-net/fr-harness-core/src/sentinel";
import { sharedSessionDirectories, sharedSessionParents } from "../src/session";
import { load } from "./fake";
import { ARTIFACT_ROOT } from "../../fr-harness-core/test/artifact-root";

let root: string;
let repoA: string;
let repoB: string;
let wtA: string;
const saved: Record<string, string | undefined> = {};

function git(cwd: string, ...args: string[]): void {
  execFileSync("git", ["-c", "user.email=t@example.com", "-c", "user.name=t", ...args], { cwd, stdio: "pipe" });
}

function frEnabledRepo(dir: string): void {
  mkdirSync(join(dir, ARTIFACT_ROOT, "plans"), { recursive: true });
  writeFileSync(join(dir, "README.md"), "x\n");
  git(dir, "init", "-q");
  git(dir, "add", ".");
  git(dir, "commit", "-q", "-m", "init");
}

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-child-gates-")));
  repoA = join(root, "a");
  repoB = join(root, "b");
  frEnabledRepo(repoA);
  frEnabledRepo(repoB);
  wtA = join(root, "home", ".cache", "fr", "worktrees", "a", "feat");
  mkdirSync(join(root, "home", ".cache", "fr", "worktrees", "a"), { recursive: true });
  git(repoA, "worktree", "add", "-q", "-b", "feat", wtA);
  writeFileSync(join(wtA, ".fr-isolation"), JSON.stringify({ toplevel: wtA, mode: "worktree", branch: "feat" }));
  mkdirSync(join(root, "bin"));
  const gh = join(root, "bin", "gh");
  writeFileSync(gh, `#!/bin/sh\nif [ "$(pwd -P)" = "${wtA}" ]; then echo '{"state":"MERGED"}'; else exit 1; fi\n`);
  chmodSync(gh, 0o755);
  for (const k of ["HOME", "PATH", "FR_SENTINEL_DIR", "FR_CD_ALLOW_PREFIXES", "FR_BASE_OK"]) saved[k] = process.env[k];
  process.env.HOME = join(root, "home");
  process.env.PATH = `${join(root, "bin")}:${process.env.PATH}`;
  process.env.FR_SENTINEL_DIR = join(root, "sentinels");
  process.env.FR_CD_ALLOW_PREFIXES = join(root, "home", ".cache", "fr", "worktrees");
  delete process.env.FR_BASE_OK;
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

/** gc -> c -> p (root). Every session lives in `dir`. Counts get() calls. */
function family(dir: string, tree: Record<string, string | undefined> = { ses_gc: "ses_c", ses_c: "ses_p", ses_p: undefined }) {
  const calls: string[] = [];
  return {
    calls,
    get: async ({ sessionID }: { sessionID: string }) => {
      calls.push(sessionID);
      if (!(sessionID in tree)) throw new Error("unknown");
      return { id: sessionID, parentID: tree[sessionID], location: { directory: dir } };
    },
  };
}

function arm(id: string, repoRoot: string): void {
  mkdirSync(join(root, "sentinels"), { recursive: true });
  writeFileSync(
    join(root, "sentinels", `${id}.json`),
    JSON.stringify({ repo_root: repoRoot, skill: "fr-goal", started_at: new Date().toISOString() })
  );
}

const shell = (id: string, command: string) => ({ tool: "shell", sessionID: id, input: { command } });
const skill = (id: string, name = "fr-brainstorming") => ({ tool: "skill", sessionID: id, status: "completed", input: { id: name } });
const sentinelFile = (id: string) => join(root, "sentinels", `${id}.json`);
const readSentinel = (id: string) => JSON.parse(readFileSync(sentinelFile(id), "utf8")) as { repo_root: string; workspaces?: string[] };

describe("a child's shell and push calls", () => {
  test("a child is refused in the base clone through its parent's sentinel (R1)", async () => {
    const { executeBefore } = await load({ directory: repoA, session: family(repoA) });
    arm("ses_p", repoA);
    await expect(executeBefore(shell("ses_c", "git status"))).rejects.toThrow(/^fr pipeline active/);
    await expect(executeBefore(shell("ses_gc", "git status"))).rejects.toThrow(/^fr pipeline active/);
  });

  test("the same call led by cd into the workspace is allowed (R1)", async () => {
    const { executeBefore } = await load({ directory: repoA, session: family(repoA) });
    arm("ses_p", repoA);
    await expect(executeBefore(shell("ses_c", `cd ${wtA} && git status`))).resolves.toBeUndefined();
  });

  test("a child's push from the workspace is refused when the PR merged (R2)", async () => {
    const { executeBefore } = await load({ directory: repoA, session: family(wtA) });
    arm("ses_p", repoA);
    await expect(executeBefore(shell("ses_c", "git push"))).rejects.toThrow(/^Pre-push guard: this branch's PR is MERGED/);
  });

  test("the child's own sentinel decides before the ancestor's (R3)", async () => {
    const { executeBefore } = await load({ directory: repoA, session: family(repoA) });
    arm("ses_p", repoA);
    arm("ses_c", repoB); // names another repo: a base-clone-A command is outside it
    await expect(executeBefore(shell("ses_c", "git status"))).resolves.toBeUndefined();
  });

  test("no sentinel anywhere allows (R3)", async () => {
    const { executeBefore } = await load({ directory: repoA, session: family(repoA) });
    await expect(executeBefore(shell("ses_c", "git status"))).resolves.toBeUndefined();
  });

  test("a rejecting or timed-out lookup allows without throwing (R5)", async () => {
    arm("ses_p", repoA);
    const rejecting = await load({
      directory: repoA,
      session: {
        get: async () => {
          throw new Error("nope");
        },
      },
    });
    await expect(rejecting.executeBefore(shell("ses_c", "git status"))).resolves.toBeUndefined();
    sharedSessionDirectories().clear();
    sharedSessionParents().clear();
    const hanging = await load({ directory: repoA, session: { get: () => new Promise(() => undefined) } });
    await expect(hanging.executeBefore(shell("ses_c", "git status"))).resolves.toBeUndefined();
  }, 15000);

  test("an armed top-level session asks only the directory lookup (R6)", async () => {
    const session = family(repoA);
    const { executeBefore } = await load({ directory: repoA, session });
    arm("ses_p", repoA);
    await expect(executeBefore(shell("ses_p", "git status"))).rejects.toThrow(/^fr pipeline active/);
    // (the child-claim handler makes its own lookup; no walk adds an ancestor's)
    expect(new Set(session.calls)).toEqual(new Set(["ses_p"]));
  });

  test("an empty sentinel directory triggers no ancestry walk (R6)", async () => {
    const session = family(repoA);
    const { executeBefore } = await load({ directory: repoA, session });
    await executeBefore(shell("ses_gc", "git status"));
    expect(new Set(session.calls)).toEqual(new Set(["ses_gc"]));
  });

  test("the child's own lookup is reused as the walk's first hop (R6)", async () => {
    const session = family(repoA);
    const { executeBefore } = await load({ directory: repoA, session });
    arm("ses_p", repoA);
    await expect(executeBefore(shell("ses_c", "git status"))).rejects.toThrow(/^fr pipeline active/);
    // the walk adds no lookup of the event's session beyond what claim/directory make
    sharedSessionDirectories().clear();
    sharedSessionParents().clear();
    rmSync(join(root, "sentinels"), { recursive: true, force: true }); // no walk possible: baseline
    const withoutWalk = family(repoA);
    const plain = await load({ directory: repoA, session: withoutWalk });
    await plain.executeBefore(shell("ses_c", "git status"));
    expect(session.calls.filter((id) => id === "ses_c").length).toBe(withoutWalk.calls.filter((id) => id === "ses_c").length);
  });
  test("a child's call heals an orphaned ancestor sentinel, as the ancestor's own would (R1)", async () => {
    mkdirSync(join(root, "sentinels"), { recursive: true });
    writeFileSync(
      sentinelFile("ses_p"),
      JSON.stringify({ repo_root: repoA, skill: "fr-goal", started_at: new Date().toISOString(), workspaces: ["worktrees/a/gone"] })
    );
    const { executeBefore } = await load({ directory: repoA, session: family(repoA) });
    await expect(executeBefore(shell("ses_c", "git status"))).resolves.toBeUndefined();
    expect(existsSync(sentinelFile("ses_p"))).toBe(false);
  });

  test("a completed non-pipeline skill walks no ancestor (p1-r1)", async () => {
    const session = family(repoA);
    const { executeAfter } = await load({ directory: repoA, session });
    await executeAfter(skill("ses_c", "fr-acceptance"));
    expect(session.calls).not.toContain("ses_p");
    expect(existsSync(join(root, "sentinels"))).toBe(false);
  });
  test("the NEAREST armed ancestor decides, not the root (l-tests-r1)", async () => {
    arm("ses_c", repoB);
    arm("ses_p", repoA);
    const { executeBefore } = await load({ directory: repoA, session: family(repoA) });
    // ses_c (repo B) is nearer to ses_gc than ses_p (repo A): a call in A's base clone is allowed.
    await expect(executeBefore(shell("ses_gc", "git status"))).resolves.toBeUndefined();
  });

  test("a walk that fails partway still gates through the ancestor it found (l-tests-r2)", async () => {
    arm("ses_p", repoA);
    // ses_c's parent link answers; looking up ses_p itself fails.
    const { executeBefore } = await load({ directory: repoA, session: family(repoA, { ses_c: "ses_p" }) });
    await expect(executeBefore(shell("ses_c", "git status"))).rejects.toThrow(/^fr pipeline active/);
  });

  test("a failed walk is announced once per session, naming it and the reason (l-errors-r1)", async () => {
    arm("ses_x", repoA);
    const seen: string[] = [];
    const original = console.error;
    console.error = (...args: unknown[]) => void seen.push(args.join(" "));
    try {
      const { executeBefore } = await load({ directory: repoA, session: family(repoA, { ses_c: "ses_p" }) });
      await executeBefore(shell("ses_c", "git status"));
      await executeBefore(shell("ses_c", "git status"));
    } finally {
      console.error = original;
    }
    const about = seen.filter((line) => line.includes("ses_c"));
    expect(about.length).toBe(1);
    expect(about[0]).toMatch(/lookup/);
    expect(about[0]).toMatch(/fail open|FAIL OPEN/i);
  });
});

describe("a child's pipeline skill arms the root (R7)", () => {
  test("writes the root's sentinel, none for the child (R7)", async () => {
    const { executeAfter } = await load({ directory: repoA, session: family(repoA) });
    await executeAfter(skill("ses_c"));
    expect(existsSync(sentinelFile("ses_p"))).toBe(true);
    expect(existsSync(sentinelFile("ses_c"))).toBe(false);
    expect(realpathSync(readSentinel("ses_p").repo_root)).toBe(repoA);
  });

  test("a grandchild arms the root too (R7)", async () => {
    const { executeAfter } = await load({ directory: repoA, session: family(repoA) });
    await executeAfter(skill("ses_gc"));
    expect(existsSync(sentinelFile("ses_p"))).toBe(true);
    expect(existsSync(sentinelFile("ses_gc"))).toBe(false);
  });

  test("an incomplete walk writes under the session's own id (R7)", async () => {
    const { executeAfter } = await load({
      directory: repoA,
      session: {
        get: async () => {
          throw new Error("nope");
        },
      },
    });
    await executeAfter(skill("ses_c"));
    expect(existsSync(sentinelFile("ses_c"))).toBe(true);
  });

  test("a walk that fails partway writes under the session's own id, not the found parent (l-tests-r2)", async () => {
    const { executeAfter } = await load({ directory: repoA, session: family(repoA, { ses_c: "ses_p" }) });
    await executeAfter(skill("ses_c"));
    expect(existsSync(sentinelFile("ses_c"))).toBe(true);
    expect(existsSync(sentinelFile("ses_p"))).toBe(false);
  });

  test("a top-level session still arms itself", async () => {
    const { executeAfter } = await load({ directory: repoA, session: family(repoA) });
    await executeAfter(skill("ses_p"));
    expect(existsSync(sentinelFile("ses_p"))).toBe(true);
  });

  test("a child in another repo's base clone re-points the root's sentinel (R7b)", async () => {
    const { executeAfter } = await load({ directory: repoA, session: family(repoB) });
    const ws = "worktrees/a/live";
    mkdirSync(join(root, "home", ".cache", "fr", ws), { recursive: true });
    mkdirSync(join(root, "sentinels"), { recursive: true });
    writeFileSync(sentinelFile("ses_p"), JSON.stringify({ repo_root: repoA, skill: "fr-goal", started_at: "x", workspaces: [ws] }));
    await executeAfter(skill("ses_c"));
    const body = readSentinel("ses_p");
    expect(realpathSync(body.repo_root)).toBe(repoB);
    expect(body.workspaces).toBeUndefined();
  });

  test("a child in the same repo carries the root's live workspaces (R7b)", async () => {
    const { executeAfter } = await load({ directory: repoA, session: family(repoA) });
    const ws = "worktrees/a/live";
    mkdirSync(join(root, "home", ".cache", "fr", ws), { recursive: true });
    mkdirSync(join(root, "sentinels"), { recursive: true });
    writeFileSync(
      sentinelFile("ses_p"),
      JSON.stringify({ repo_root: realpathSync(repoA), skill: "fr-goal", started_at: "x", workspaces: [ws] })
    );
    await executeAfter(skill("ses_c"));
    expect(readSentinel("ses_p").workspaces).toEqual([ws]);
  });

  test("a child in a linked worktree writes nothing", async () => {
    const { executeAfter } = await load({ directory: repoA, session: family(wtA) });
    await executeAfter(skill("ses_c"));
    expect(existsSync(sentinelFile("ses_p"))).toBe(false);
    expect(existsSync(sentinelFile("ses_c"))).toBe(false);
  });
});
