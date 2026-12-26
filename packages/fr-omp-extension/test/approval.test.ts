// The approval guard on omp (spec 2026-12-batch-only-operator-approves R9): a model-issued `bash`
// call of a session that works on a run, or of its subagent, is refused; the operator's own `!`
// command never is.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { join } from "node:path";

import { pinPrefix } from "@derio-net/fr-harness-core/src/pin";
import { createExtension } from "../src/index";
import { captured, ctxFor, fakeHost, type Agent } from "./host";
import { arm, bindSession, makeRepos, type Repos } from "./repos";

let repos: Repos;

beforeEach(() => {
  repos = makeRepos();
});

afterEach(() => {
  repos.restore();
});

const SUB: Agent = { kind: "sub", id: "Child", parentId: "Main" };
type Answer = { block?: boolean; reason?: string; input?: { command?: string } } | undefined;

function load() {
  const host = fakeHost();
  createExtension({ identify: async () => "9.9.9 /opt/fr pkg" })(host.api);
  return host;
}

const bash = (command: string, extra: Record<string, unknown> = {}) => ({ toolName: "bash", toolCallId: "t1", input: { command }, ...extra });

describe("the approval guard on omp", () => {
  test("a session bound to a workspace is refused, naming it and the operator", async () => {
    bindSession(repos, "sid-main");
    const answer = (await load().answer("tool_call", bash("gh pr merge 5"), ctxFor(repos.workspace))) as Answer;
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(new RegExp(`^fr-approval-guard: .*\\(bound to workspace ${repos.workspace};.*operator`));
  });

  test("a session with a live sentinel is refused from its workspace", async () => {
    arm(repos, "sid-main");
    const answer = (await load().answer("tool_call", bash(`cd ${repos.workspace} && gh pr ready 5`), ctxFor(repos.base))) as Answer;
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr-approval-guard/);
  });

  test("a subagent counts as its main session", async () => {
    bindSession(repos, "sid-main");
    const host = load();
    await host.dispatch("session_start", { type: "session_start" }, ctxFor(repos.workspace, "sid-main"));
    const answer = (await host.answer(
      "tool_call",
      bash("gh pr edit 5 --add-label approved-fr"),
      ctxFor(repos.workspace, "sid-sub", SUB)
    )) as Answer;
    expect(answer?.block).toBe(true);
  });

  test("a session on no run may merge, and its command is pinned as usual", async () => {
    const answer = (await load().answer("tool_call", bash("gh pr merge 5"), ctxFor(repos.root))) as Answer;
    expect(answer?.block).toBeUndefined();
    expect(answer?.input?.command).toBe(`${pinPrefix("9.9.9 /opt/fr pkg", "omp")}gh pr merge 5`);
  });

  test("a nested or pinned call is judged on the command as written", async () => {
    bindSession(repos, "sid-main");
    const pinned = `${pinPrefix("9.9.9 /opt/fr pkg", "omp")}gh pr merge 5`;
    const nested = bash(pinned, { parentToolCallId: "toolu_parent" });
    const answer = (await load().answer("tool_call", nested, ctxFor(repos.workspace))) as Answer;
    expect(answer?.block).toBe(true);
    const read = (await load().answer("tool_call", bash(`${pinPrefix("9.9.9 /opt/fr pkg", "omp")}gh pr view 5`), ctxFor(repos.workspace))) as Answer;
    expect(read?.block).toBeUndefined();
  });

  test("the operator's own `!` command is never refused by it", async () => {
    bindSession(repos, "sid-main");
    const event = { ...captured("user_bash.json").event, command: "gh pr merge 5", cwd: repos.workspace };
    expect(await load().answer("user_bash", event, ctxFor(repos.workspace))).toBeUndefined();
  });

  test("a binding to a workspace that is gone is no run", async () => {
    bindSession(repos, "sid-main", join(repos.root, "gone"));
    const answer = (await load().answer("tool_call", bash("gh pr merge 5"), ctxFor(repos.root))) as Answer;
    expect(answer?.block).toBeUndefined();
  });

  test("an unbound session that sits in a workspace is refused", async () => {
    const answer = (await load().answer("tool_call", bash("gh pr merge 5"), ctxFor(repos.workspace))) as Answer;
    expect(answer?.reason).toContain(`(it sits in workspace ${repos.workspace})`);
  });
});
