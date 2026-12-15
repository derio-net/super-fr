// The pipeline sentinel writer (spec 2026-10-20-opencode-2-support R10): the
// TypeScript port of plugins/super-fr/hooks/fr-pipeline-sentinel.sh. It takes plain
// values (spec 2026-12-15-omp-harness R4); which event is a completed skill call is each
// adapter's (OpenCode: packages/fr-opencode-plugin/test/sentinel.test.ts).
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { announceWalkStop, isPipelineSkill, sharedAnnounced, writePipelineSentinel } from "../src/sentinel";

let root: string;
let base: string;
let saved: Record<string, string | undefined>;

function git(cwd: string, ...args: string[]): void {
  execFileSync("git", ["-c", "user.email=t@example.com", "-c", "user.name=t", ...args], { cwd, stdio: "pipe" });
}

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-sentinel-")));
  base = join(root, "base");
  mkdirSync(base);
  git(base, "init", "-q");
  writeFileSync(join(base, "f"), "x\n");
  git(base, "add", "f");
  git(base, "commit", "-q", "-m", "init");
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


describe("writePipelineSentinel", () => {
  test("a pipeline skill in a base repo writes the bash writer's keys", () => {
    writePipelineSentinel("ses_1", "fr-goal", base);
    const data = JSON.parse(readFileSync(sentinelOf("ses_1"), "utf-8"));
    // fr-pipeline-sentinel.sh writes exactly these, and `workspaces` only when
    // it carries a live entry.
    expect(Object.keys(data).sort()).toEqual(["repo_root", "skill", "started_at"]);
    expect(realpathSync(data.repo_root)).toBe(base);
    expect(data.skill).toBe("fr-goal");
    expect(data.started_at).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/);
  });

  test("a key names the file instead of the event's session (R7)", () => {
    writePipelineSentinel("ses_child", "fr-goal", base, "ses_root");
    expect(existsSync(sentinelOf("ses_root"))).toBe(true);
    expect(existsSync(sentinelOf("ses_child"))).toBe(false);
  });

  test.each(["fr-brainstorming", "fr-execute", "super-fr:fr-goal"])("%s arms the pipeline", (id) => {
    expect(isPipelineSkill(id)).toBe(true);
    writePipelineSentinel("ses_1", id, base);
    expect(existsSync(sentinelOf("ses_1"))).toBe(true);
  });

  test("a non-pipeline skill writes nothing", () => {
    expect(isPipelineSkill("fr-plan")).toBe(false);
    writePipelineSentinel("ses_1", "fr-plan", base);
    expect(existsSync(sentinelOf("ses_1"))).toBe(false);
  });

  test("an empty session id, or no directory, writes nothing", () => {
    writePipelineSentinel("", "fr-goal", base);
    writePipelineSentinel("ses_1", "fr-goal", "");
    expect(existsSync(join(root, "sentinels"))).toBe(false);
  });

  test("a linked worktree (the isolation workspace) writes nothing", () => {
    const wt = join(root, "wt");
    git(base, "worktree", "add", "-q", "-b", "feat", wt);
    writeFileSync(join(wt, ".fr-isolation"), JSON.stringify({ toplevel: wt, mode: "worktree", branch: "feat" }));
    writePipelineSentinel("ses_1", "fr-goal", wt);
    expect(existsSync(sentinelOf("ses_1"))).toBe(false);
  });

  test("a non-git directory writes nothing", () => {
    const plain = join(root, "plain");
    mkdirSync(plain);
    writePipelineSentinel("ses_1", "fr-goal", plain);
    expect(existsSync(sentinelOf("ses_1"))).toBe(false);
  });

  test("a sentinel older than 48h is collected, and this session's is written afresh", () => {
    mkdirSync(join(root, "sentinels"));
    const old = sentinelOf("ses_old");
    const mine = sentinelOf("ses_1");
    writeFileSync(old, JSON.stringify({ repo_root: base, workspaces: ["worktrees/gone"] }));
    writeFileSync(mine, JSON.stringify({ repo_root: base, skill: "stale", workspaces: ["worktrees/gone"] }));
    const past = new Date(Date.now() - 49 * 3600 * 1000);
    utimesSync(old, past, past);
    utimesSync(mine, past, past);
    writePipelineSentinel("ses_1", "fr-goal", base);
    expect(existsSync(old)).toBe(false);
    const data = JSON.parse(readFileSync(mine, "utf-8"));
    expect(data.skill).toBe("fr-goal");
    expect(data.workspaces).toBeUndefined();
  });

  test("an old sentinel whose workspace still exists is a parked pipeline, and is kept", () => {
    mkdirSync(join(root, "sentinels"));
    mkdirSync(join(root, "home", ".cache", "fr", "worktrees", "live"), { recursive: true });
    const parked = sentinelOf("ses_parked");
    writeFileSync(parked, JSON.stringify({ repo_root: base, workspaces: ["worktrees/live"] }));
    const past = new Date(Date.now() - 49 * 3600 * 1000);
    utimesSync(parked, past, past);
    writePipelineSentinel("ses_1", "fr-goal", base);
    expect(existsSync(parked)).toBe(true);
  });

  test("a reload carries only the live workspaces of the same repo", () => {
    mkdirSync(join(root, "sentinels"));
    mkdirSync(join(root, "home", ".cache", "fr", "worktrees", "live"), { recursive: true });
    const repoRoot = execFileSync("git", ["-C", base, "rev-parse", "--show-toplevel"]).toString().trim();
    writeFileSync(
      sentinelOf("ses_1"),
      JSON.stringify({ repo_root: repoRoot, skill: "fr-goal", workspaces: ["worktrees/live", "worktrees/gone"] })
    );
    writePipelineSentinel("ses_1", "fr-brainstorming", base);
    const data = JSON.parse(readFileSync(sentinelOf("ses_1"), "utf-8"));
    expect(data.workspaces).toEqual(["worktrees/live"]);
    expect(data.skill).toBe("fr-brainstorming");
  });

  test("the write leaves no temp file and releases the lock", () => {
    writePipelineSentinel("ses_1", "fr-goal", base);
    const left = execFileSync("ls", ["-a", join(root, "sentinels")]).toString().split("\n").filter(Boolean);
    expect(left.sort()).toEqual([".", "..", "ses_1.json"]);
  });

  test("never throws, even with an unwritable sentinel dir", () => {
    process.env.FR_SENTINEL_DIR = "/dev/null/sentinels";
    expect(() => writePipelineSentinel("ses_1", "fr-goal", base)).not.toThrow();
    expect(() => writePipelineSentinel(null as never, null as never, base)).not.toThrow();
  });
});

describe("announceWalkStop", () => {
  test("names the session by the harness label the adapter passes, once per session and consequence", () => {
    sharedAnnounced().clear();
    const lines: string[] = [];
    const original = console.error;
    console.error = (...args: unknown[]) => void lines.push(args.join(" "));
    try {
      announceWalkStop("omp", "ses_9", "cycle", "it is judged alone");
      announceWalkStop("omp", "ses_9", "cycle", "it is judged alone");
    } finally {
      console.error = original;
      sharedAnnounced().clear();
    }
    expect(lines).toHaveLength(1);
    expect(lines[0]).toContain("parent chain of omp session ses_9 (cycle:");
    expect(lines[0]).not.toContain("OpenCode");
  });
});
