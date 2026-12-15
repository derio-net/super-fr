// The shell gate, the merged-PR push guard, the binary pin, the pipeline sentinel and the code
// gate on omp (spec 2026-12-15-omp-harness R7, R8, R9, §D; finding omp-f1).
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { chmodSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { pinPrefix } from "@derio-net/fr-harness-core/src/pin";
import { createExtension, type ExtensionOptions } from "../src/index";
import { captured, ctxFor, fakeHost, toolCall, type Agent } from "./host";
import { arm, makeRepos, type Repos } from "./repos";

let repos: Repos;

beforeEach(() => {
  repos = makeRepos();
});

afterEach(() => {
  repos.restore();
});

const SUB: Agent = { kind: "sub", id: "Child", parentId: "Main" };

function load(options: ExtensionOptions = {}) {
  const host = fakeHost();
  createExtension({ identify: async () => "9.9.9 /opt/fr pkg", ...options })(host.api);
  return host;
}

const bash = (command: string) => ({ toolName: "bash", toolCallId: "t1", input: { command } });

function sentinel(sid: string): { repo_root: string; skill: string } | undefined {
  const path = join(repos.root, "sentinels", `${sid}.json`);
  return existsSync(path) ? JSON.parse(readFileSync(path, "utf-8")) : undefined;
}

describe("bash: the shell gate", () => {
  test("a base-clone write is blocked while the sentinel is armed", async () => {
    arm(repos, "sid-main");
    const answer = (await load().answer("tool_call", bash("echo hi > out.txt"), ctxFor(repos.base))) as {
      block?: boolean;
      reason?: string;
    };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr pipeline active/);
  });

  test("with no armed sentinel the call runs, pinned", async () => {
    const answer = (await load().answer("tool_call", toolCall("bash.json"), ctxFor(repos.base))) as {
      input?: { command?: string };
    };
    expect(answer?.input?.command).toBe(`${pinPrefix("9.9.9 /opt/fr pkg", "omp")}echo hi > out.txt && cat out.txt`);
  });

  test("a pinned `cd <worktree> && …` keeps its cd allowance, and is not pinned twice", async () => {
    arm(repos, "sid-main");
    const pinned = `${pinPrefix("9.9.9 /opt/fr pkg", "omp")}cd ${repos.workspace} && git status`;
    const answer = (await load().answer("tool_call", bash(pinned), ctxFor(repos.base))) as { input?: { command?: string } };
    expect(answer?.input?.command).toBe(pinned);
  });

  test("a subagent is judged with its parent's sentinel", async () => {
    arm(repos, "sid-main");
    const host = load();
    await host.dispatch("session_start", { type: "session_start" }, ctxFor(repos.base, "sid-main"));
    const answer = (await host.answer("tool_call", bash("touch x"), ctxFor(repos.base, "sid-sub", SUB))) as {
      block?: boolean;
    };
    expect(answer?.block).toBe(true);
  });

  test("a ctx that throws blocks the shell call (the gate's own verdict)", async () => {
    const ctx = ctxFor(repos.base);
    Object.defineProperty(ctx, "cwd", {
      get() {
        throw new Error("boom");
      },
    });
    const answer = (await load().answer("tool_call", bash("ls"), ctx)) as { block?: boolean };
    expect(answer?.block).toBe(true);
  });
});

describe("bash: the merged-PR push guard", () => {
  test("a push to a merged PR's branch is blocked", async () => {
    const gh = join(repos.root, "bin", "gh");
    writeFileSync(gh, "#!/bin/sh\necho '{\"state\":\"MERGED\"}'\n");
    chmodSync(gh, 0o755);
    arm(repos, "sid-main");
    const answer = (await load().answer("tool_call", bash("git push"), ctxFor(repos.workspace))) as {
      block?: boolean;
      reason?: string;
    };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^Pre-push guard: this branch's PR is MERGED/);
  });

  test("a push whose PR state cannot be read is allowed (the guard fails open)", async () => {
    arm(repos, "sid-main");
    const answer = (await load({ prState: () => new Promise(() => {}), budgetMs: 100 }).answer(
      "tool_call",
      bash("git push"),
      ctxFor(repos.workspace)
    )) as { input?: { command?: string } };
    expect(answer?.input?.command?.endsWith("git push")).toBe(true);
  });
});

describe("the pin prefix", () => {
  for (const identity of ["9.2.8 /opt/fr/pkg dir", "9.2.8 /opt/it's/fr"]) {
    test(`quotes the identity ${JSON.stringify(identity)} and leaves the command unchanged`, async () => {
      const answer = (await load({ identify: async () => identity }).answer(
        "tool_call",
        bash("echo 'a b' | wc -c"),
        ctxFor(repos.root)
      )) as { input?: { command?: string } };
      expect(answer?.input?.command).toBe(`${pinPrefix(identity, "omp")}echo 'a b' | wc -c`);
    });
  }

  test("no identity (a hung or missing fr) still names the harness", async () => {
    const answer = (await load({ identify: () => new Promise(() => {}), budgetMs: 100 }).answer(
      "tool_call",
      bash("ls"),
      ctxFor(repos.root)
    )) as { input?: { command?: string } };
    expect(answer?.input?.command).toBe("export FR_HARNESS=omp; ls");
  });
});

describe("user_bash: the shell gate on the command the user wrote", () => {
  test("blocked while armed in the base clone: omp is given a failed result instead of running it", async () => {
    arm(repos, "sid-main");
    const event = { ...captured("user_bash.json").event, command: "echo hi > x", cwd: repos.base };
    const answer = (await load().answer("user_bash", event, ctxFor(repos.base))) as {
      result?: { output?: string; exitCode?: number };
    };
    expect(answer?.result?.exitCode).toBe(1);
    expect(answer?.result?.output).toMatch(/^fr pipeline active/);
  });

  test("runs untouched with no armed sentinel", async () => {
    const event = { ...captured("user_bash.json").event, cwd: repos.base };
    expect(await load().answer("user_bash", event, ctxFor(repos.base))).toBeUndefined();
  });
});

describe("eval and user_python: code the gate cannot read for writes (omp-f1)", () => {
  test("eval is blocked in an fr-enabled base clone while the sentinel is armed", async () => {
    arm(repos, "sid-main");
    const answer = (await load().answer("tool_call", toolCall("eval-writes-a-file.json"), ctxFor(repos.base))) as {
      block?: boolean;
      reason?: string;
    };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/eval/);
    expect(answer?.reason).toMatch(/fr pipeline active/);
  });

  test("eval runs with no armed sentinel, and in a workspace while armed", async () => {
    expect(await load().answer("tool_call", toolCall("eval-writes-a-file.json"), ctxFor(repos.base))).toBeUndefined();
    arm(repos, "sid-main");
    expect(await load().answer("tool_call", toolCall("eval-writes-a-file.json"), ctxFor(repos.workspace))).toBeUndefined();
  });

  test("user_python is blocked the same way", async () => {
    arm(repos, "sid-main");
    const answer = (await load().answer("user_python", { type: "user_python", code: "open('x','w')" }, ctxFor(repos.base))) as {
      result?: { exitCode?: number; output?: string };
    };
    expect(answer?.result?.exitCode).toBe(1);
    expect(answer?.result?.output).toMatch(/fr pipeline active/);
  });
});

describe("the pipeline sentinel", () => {
  test("a read of skill://<pipeline skill> arms the session for its repo", async () => {
    const event = toolCall("read-skill.json");
    await load().dispatch("tool_call", { ...event, input: { path: "skill://fr-goal" } }, ctxFor(repos.base));
    expect(sentinel("sid-main")?.repo_root).toBe(repos.base);
  });

  test("a read of a skill that is no pipeline skill arms nothing", async () => {
    await load().dispatch("tool_call", toolCall("read-skill.json"), ctxFor(repos.base));
    expect(sentinel("sid-main")).toBeUndefined();
  });

  test("a slash-command prompt for a pipeline skill arms the session", async () => {
    const { event } = captured("before_agent_start-skill-slash-command.json");
    const prompt = String(event.prompt).replace('"fr-progress"', '"fr-goal"');
    await load().dispatch("before_agent_start", { ...event, prompt }, ctxFor(repos.base));
    expect(sentinel("sid-main")?.skill).toBe("fr-goal");
    // the captured fr-progress invocation does not
    await load().dispatch("before_agent_start", event, ctxFor(repos.base, "sid-other"));
    expect(sentinel("sid-other")).toBeUndefined();
  });

  test("a subagent's pipeline skill arms its root session", async () => {
    const host = load();
    await host.dispatch("session_start", { type: "session_start" }, ctxFor(repos.base, "sid-main"));
    await host.dispatch(
      "tool_call",
      { toolName: "read", toolCallId: "t", input: { path: "skill://fr-execute" } },
      ctxFor(repos.base, "sid-sub", SUB)
    );
    expect(sentinel("sid-main")?.skill).toBe("fr-execute");
    expect(sentinel("sid-sub")).toBeUndefined();
  });
});
