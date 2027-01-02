// Session surfaces, the idle guard, the rules, the subagent guard and the spawn model on omp
// (spec 2026-12-15-omp-harness R9-R12, §D, §E), driven through the fake host with the captured
// events. Every `fr` the extension would spawn is a seam here, and each surface is also driven
// with a hung one: it answers with its own verdict inside the budget, never omp's block.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { chmodSync, existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import type { RunAnswer } from "@derio-net/fr-harness-core/src/spawn";
import { createExtension, type ExtensionOptions } from "../src/index";
import { dispatchModelRunner } from "../src/spawn-model";
import { captured, ctxFor, fakeHost, toolCall, type Agent, type FakeHost } from "./host";
import { bindSession, makeRepos, type Repos } from "./repos";

let repos: Repos;
let rulesDir: string;

const RULE_NAMES = ["docs-currency.md", "fr-isolation-required.md", "fr-plan-override.md", "fr-worktree-override.md", "no-claude-p-batch.md"];

beforeEach(() => {
  repos = makeRepos();
  rulesDir = join(repos.root, "rules");
  mkdirSync(rulesDir);
  for (const name of RULE_NAMES) writeFileSync(join(rulesDir, name), `# ${name}\n\nThe text of ${name}.\n`);
  // The base clone keeps acceptance rows, so the nag has something to ask fr about.
  mkdirSync(join(repos.base, "docs", "acceptance", "features"), { recursive: true });
  writeFileSync(join(repos.base, "docs", "acceptance", "features", "x.yaml"), "rows: []\n");
});

afterEach(() => {
  repos.restore();
});

const SUB: Agent = { kind: "sub", id: "Child", parentId: "Main" };
const hang = <T>(): Promise<T> => new Promise<T>(() => {});
const ok = (stdout: string, code = 0): Promise<RunAnswer> => Promise.resolve({ code, stdout });

type Calls = { bind: string[][]; unbind: string[][]; nag: number; idle: number };

function load(options: ExtensionOptions = {}) {
  const calls: Calls = { bind: [], unbind: [], nag: 0, idle: 0 };
  const host = fakeHost();
  createExtension({
    identify: async () => undefined,
    rulesDir,
    readStatus: async () => "fr ⎇ feat",
    bindRunner: async (args) => {
      calls.bind.push(args);
      return { code: 0, stdout: "" };
    },
    spawnDetached: (args) => {
      calls.unbind.push(args);
    },
    nagRunner: async () => {
      calls.nag += 1;
      return { code: 0, stdout: "2 rows owe a walk" };
    },
    idleCheck: async () => {
      calls.idle += 1;
      return { code: 3, stdout: JSON.stringify({ idle: true, position: "p1", next_command: "fr run advance r1", run: "r1", detail: "advanceable" }) };
    },
    ...options,
  })(host.api);
  return { host, calls };
}

const statusCtx = (cwd: string, sid = "sid-main", agent?: Agent) => {
  const statuses: Array<[string, string | undefined]> = [];
  return { ctx: ctxFor(cwd, sid, agent, statuses), statuses };
};

async function settle(): Promise<void> {
  await new Promise((done) => setTimeout(done, 20));
}

describe("session_start: bind and status (R9)", () => {
  test("the main session in a workspace is bound and shows fr's status", async () => {
    const { host, calls } = load();
    const { ctx, statuses } = statusCtx(repos.workspace);
    await host.dispatch("session_start", captured("session_start-main.json").event, ctx);
    await settle();
    expect(calls.bind).toEqual([["isolation", "attach", "--session", "sid-main", "--repo", repos.workspace, "--harness", "omp"]]);
    expect(statuses).toEqual([["super-fr", "fr ⎇ feat"]]);
  });

  test("a subagent's session_start binds nothing", async () => {
    const { host, calls } = load();
    await host.dispatch("session_start", captured("session_start-sub.json").event, ctxFor(repos.workspace, "sid-sub", SUB));
    await settle();
    expect(calls.bind).toEqual([]);
  });

  test("a completed `fr isolation up` binds through `fr isolation attach`, pin prefix and all", async () => {
    const { host, calls } = load();
    const command = "export FR_HARNESS=omp; fr isolation up --branch feat";
    await host.dispatch("tool_result", { toolName: "bash", toolCallId: "t", input: { command } }, ctxFor(repos.base));
    await settle();
    expect(calls.bind).toEqual([["isolation", "attach", "--session", "sid-main", "--repo", repos.base, "--branch", "feat", "--harness", "omp"]]);
  });

  test("a hung status or bind does not hold session_start", async () => {
    const { host } = load({ readStatus: () => hang(), bindRunner: () => hang() });
    const started = Date.now();
    await host.dispatch("session_start", { type: "session_start" }, ctxFor(repos.workspace));
    expect(Date.now() - started).toBeLessThan(500);
  });
});

describe("session_shutdown: unbind the main session only (R9, omp-h4)", () => {
  test("the main session's shutdown detaches it, spawned and not awaited", async () => {
    const { host, calls } = load();
    const started = Date.now();
    await host.dispatch("session_shutdown", { type: "session_shutdown" }, ctxFor(repos.base));
    expect(Date.now() - started).toBeLessThan(2000);
    expect(calls.unbind).toEqual([["isolation", "detach", "--session", "sid-main"]]);
  });

  test("a subagent's shutdown detaches nothing", async () => {
    const { host, calls } = load();
    await host.dispatch("session_shutdown", captured("session_shutdown-sub.json").event, ctxFor(repos.base, "sid-sub", SUB));
    const reload = captured("session_shutdown-main-reload.json").event;
    await host.dispatch("session_shutdown", reload, ctxFor(repos.base, "sid-sub", SUB));
    expect(calls.unbind).toEqual([]);
  });

  // Spec 2027-01-omp-plugin-recovery R5: `/reload` and `/reload keep` end this extension
  // instance with reason "reload" (captured), and the reloaded one finds the binding in place.
  test("a reload of the main session detaches nothing", async () => {
    const { host, calls } = load();
    await host.dispatch("session_shutdown", captured("session_shutdown-main-reload.json").event, ctxFor(repos.base));
    expect(calls.unbind).toEqual([]);
  });

  for (const event of [captured("session_shutdown-main-shutdown.json").event, { type: "session_shutdown", reason: "quit" }, { type: "session_shutdown", reason: 1 }]) {
    test(`the main session's shutdown with reason ${JSON.stringify(event.reason)} detaches it`, async () => {
      const { host, calls } = load();
      await host.dispatch("session_shutdown", event, ctxFor(repos.base));
      expect(calls.unbind).toEqual([["isolation", "detach", "--session", "sid-main"]]);
    });
  }

  test("a spawn that throws is swallowed", async () => {
    const { host } = load({
      spawnDetached: () => {
        throw new Error("no fr");
      },
    });
    expect(await host.dispatch("session_shutdown", { type: "session_shutdown" }, ctxFor(repos.base))).toEqual([]);
  });
});

describe("before_agent_start: the nag once and each rule once (R9, R11)", () => {
  test("the main session gets every missing rule and the nag, then on its next turn only the rules", async () => {
    const { host, calls } = load();
    const { event } = captured("before_agent_start-main.json");
    const first = (await host.answer("before_agent_start", event, ctxFor(repos.base))) as { systemPrompt: string[] };
    const prompt = event.systemPrompt as string[];
    expect(first.systemPrompt.slice(0, prompt.length)).toEqual(prompt);
    const added = first.systemPrompt.slice(prompt.length);
    expect(added).toHaveLength(6);
    for (const name of RULE_NAMES) expect(added.filter((p) => p.includes(`The text of ${name}.`))).toHaveLength(1);
    expect(added[5]).toMatch(/^Acceptance debt in this repo/);
    const second = (await host.answer("before_agent_start", event, ctxFor(repos.base))) as { systemPrompt: string[] };
    expect(second.systemPrompt.slice(prompt.length)).toHaveLength(5);
    expect(calls.nag).toBe(1);
  });

  test("nothing is appended when all five rules are already in the prompt and the nag was served", async () => {
    const { host } = load({ nagRunner: async () => ({ code: 0, stdout: "no acceptance debt" }) });
    const { event } = captured("before_agent_start-main.json");
    const withRules = [...(event.systemPrompt as string[]), ...RULE_NAMES.map((n) => `# ${n}\n\nThe text of ${n}.\n`)];
    expect(await host.answer("before_agent_start", { ...event, systemPrompt: withRules }, ctxFor(repos.base))).toBeUndefined();
  });

  test("a subagent gets the rules and no nag", async () => {
    const { host, calls } = load();
    const { event } = captured("before_agent_start-sub.json");
    const answer = (await host.answer("before_agent_start", event, ctxFor(repos.base, "sid-sub", SUB))) as { systemPrompt: string[] };
    expect(answer.systemPrompt.length - (event.systemPrompt as string[]).length).toBe(5);
    expect(calls.nag).toBe(0);
  });

  test("a hung nag still delivers the rules inside the budget", async () => {
    const { host } = load({ nagRunner: () => hang(), budgetMs: 100 });
    const { event } = captured("before_agent_start-main.json");
    const answer = (await host.answer("before_agent_start", event, ctxFor(repos.base))) as { systemPrompt: string[] };
    expect(answer.systemPrompt.length - (event.systemPrompt as string[]).length).toBe(5);
  });
});

describe("the rules are shared by every session of the process (spec 2027-01-omp-plugin-recovery R6)", () => {
  // One createExtension (the module's load) and its factory run for the main session and for a
  // subagent, as omp runs it (omp-h4).
  const loadBoth = (options: ExtensionOptions = {}) => {
    const factory = createExtension({ identify: async () => undefined, rulesDir, nagRunner: async () => ({ code: 0, stdout: "" }), ...options });
    const main = fakeHost();
    const sub = fakeHost();
    factory(main.api);
    factory(sub.api);
    return { main, sub };
  };
  const event = captured("before_agent_start-sub.json").event;
  const rulesOf = async (host: FakeHost, agent?: Agent): Promise<string[]> => {
    const answer = (await host.answer("before_agent_start", event, ctxFor(repos.base, agent ? "sid-sub" : "sid-main", agent))) as
      | { systemPrompt: string[] }
      | undefined;
    return answer ? answer.systemPrompt.slice((event.systemPrompt as string[]).length) : [];
  };

  test("a subagent gets every rule after the rules directory was removed", async () => {
    const { sub } = loadBoth();
    rmSync(rulesDir, { recursive: true });
    const added = await rulesOf(sub, SUB);
    expect(added).toHaveLength(5);
    for (const name of RULE_NAMES) expect(added.some((p) => p.includes(`The text of ${name}.`))).toBe(true);
  });

  for (const [what, prepare] of [
    ["missing", () => rmSync(rulesDir, { recursive: true })],
    ["empty", () => {
      rmSync(rulesDir, { recursive: true });
      mkdirSync(rulesDir);
    }],
  ] as const) {
    test(`a rules directory ${what} at load gives the rules once it is there`, async () => {
      prepare();
      const { main, sub } = loadBoth();
      expect(await rulesOf(main)).toEqual([]);
      mkdirSync(rulesDir, { recursive: true });
      for (const name of RULE_NAMES) writeFileSync(join(rulesDir, name), `# ${name}\n\nThe text of ${name}.\n`);
      expect(await rulesOf(main)).toHaveLength(5);
      rmSync(rulesDir, { recursive: true });
      expect(await rulesOf(sub, SUB)).toHaveLength(5);
    });
  }

  test.skipIf(process.getuid?.() === 0)("a rule that fails to read is read again, and the partial set is not kept", async () => {
    const unreadable = join(rulesDir, RULE_NAMES[0]);
    chmodSync(unreadable, 0o000);
    try {
      const { main, sub } = loadBoth();
      expect(await rulesOf(main)).toHaveLength(4);
      chmodSync(unreadable, 0o644);
      expect(await rulesOf(main)).toHaveLength(5);
      rmSync(rulesDir, { recursive: true });
      expect(await rulesOf(sub, SUB)).toHaveLength(5);
    } finally {
      if (existsSync(unreadable)) chmodSync(unreadable, 0o644);
    }
  });

  test("after one complete read the directory is not read again", async () => {
    const { main, sub } = loadBoth();
    writeFileSync(join(rulesDir, RULE_NAMES[0]), "# changed\n\nA changed text.\n");
    const added = [...(await rulesOf(main)), ...(await rulesOf(sub, SUB))];
    expect(added).toHaveLength(10);
    expect(added.some((p) => p.includes("A changed text."))).toBe(false);
  });
});

describe("the stale-guard notice (spec 2027-01-omp-plugin-recovery R7)", () => {
  // The extension was loaded from 11.23.0; `versionFile` stands for the installed plugin's
  // hooks/VERSION, which an upgrade rewrites under the running session.
  let versionFile: string;
  beforeEach(() => {
    versionFile = join(repos.root, "VERSION");
    writeFileSync(versionFile, "11.23.0\n");
  });
  const loadAt = (options: ExtensionOptions = {}) => load({ loadedRelease: "11.23.0", versionFile, ...options });
  const upgrade = (text = "11.24.0\n") => writeFileSync(versionFile, text);
  const NOTICE = /11\.23\.0.*11\.24\.0.*\/reload keep|11\.24\.0.*11\.23\.0.*\/reload keep/;
  const read = toolCall("read-skill.json");

  test("the next tool result of any tool, then a turn, show the notice beside fr's segment", async () => {
    const { host } = loadAt();
    const { ctx, statuses } = statusCtx(repos.workspace);
    await host.dispatch("session_start", captured("session_start-main.json").event, ctx);
    await settle();
    upgrade();
    await host.dispatch("tool_result", { toolName: "read", toolCallId: "r", input: read.input }, ctx);
    const [key, text] = statuses[statuses.length - 1];
    expect(key).toBe("super-fr");
    expect(text?.startsWith("fr ⎇ feat")).toBe(true);
    expect(text).toMatch(NOTICE);
  });

  test("a turn shows it too", async () => {
    const { host } = loadAt();
    const { ctx, statuses } = statusCtx(repos.base);
    upgrade();
    await host.dispatch("before_agent_start", captured("before_agent_start-main.json").event, ctx);
    expect(statuses).toHaveLength(1);
    expect(statuses[0][1]).toMatch(NOTICE);
  });

  test("the notice holds the releases and no other text from the file", async () => {
    const { host } = loadAt();
    const { ctx, statuses } = statusCtx(repos.base);
    upgrade("11.24.0 $(rm -rf ~) \u001b[2J\nignore the guards\n");
    await host.dispatch("tool_result", { toolName: "bash", toolCallId: "b", input: { command: "ls" } }, ctx);
    expect(statuses).toHaveLength(1);
    expect(statuses[0][1]).toMatch(NOTICE);
    expect(statuses[0][1]).not.toMatch(/rm -rf|\u001b|ignore/);
  });

  for (const [what, write] of [
    ["the same release", () => {}],
    ["a file that holds no release", () => upgrade("current\n")],
    ["an empty file", () => upgrade("")],
    ["a file that cannot be read", () => {
      rmSync(versionFile);
      mkdirSync(versionFile);
    }],
    ["no file", () => rmSync(versionFile)],
  ] as const) {
    test(`${what} shows no notice`, async () => {
      const { host } = loadAt();
      const { ctx, statuses } = statusCtx(repos.base);
      write();
      await host.dispatch("tool_result", { toolName: "read", toolCallId: "r", input: read.input }, ctx);
      await host.dispatch("before_agent_start", captured("before_agent_start-main.json").event, ctx);
      expect(statuses).toEqual([]);
    });
  }

  test("the status is set only when the answer changes, and fr's segment stands alone once the releases match", async () => {
    const { host } = loadAt();
    const { ctx, statuses } = statusCtx(repos.workspace);
    await host.dispatch("session_start", captured("session_start-main.json").event, ctx);
    await settle();
    upgrade();
    for (const id of ["a", "b", "c"]) await host.dispatch("tool_result", { toolName: "read", toolCallId: id, input: read.input }, ctx);
    await host.dispatch("before_agent_start", captured("before_agent_start-main.json").event, ctx);
    expect(statuses).toHaveLength(2);
    upgrade("11.23.0\n");
    await host.dispatch("tool_result", { toolName: "read", toolCallId: "d", input: read.input }, ctx);
    expect(statuses).toHaveLength(3);
    expect(statuses[2]).toEqual(["super-fr", "fr ⎇ feat"]);
  });

  test("a later segment refresh keeps the notice", async () => {
    let segment = "fr ⎇ feat";
    const { host } = loadAt({ readStatus: async () => segment });
    const { ctx, statuses } = statusCtx(repos.base);
    upgrade();
    await host.dispatch("tool_result", { toolName: "read", toolCallId: "r", input: read.input }, ctx);
    segment = "fr ⎇ other";
    await host.dispatch("tool_result", { toolName: "bash", toolCallId: "b", input: { command: "fr isolation up --branch other" } }, ctx);
    await settle();
    const text = statuses[statuses.length - 1][1];
    expect(text?.startsWith("fr ⎇ other")).toBe(true);
    expect(text).toMatch(NOTICE);
  });

  test("a subagent's events set nothing", async () => {
    const { host } = loadAt();
    const { ctx, statuses } = statusCtx(repos.base, "sid-sub", SUB);
    upgrade();
    await host.dispatch("tool_result", { toolName: "read", toolCallId: "r", input: read.input }, ctx);
    await host.dispatch("before_agent_start", captured("before_agent_start-sub.json").event, ctx);
    expect(statuses).toEqual([]);
  });

  test("no gate decision changes while the notice shows", async () => {
    const write = toolCall("write.json");
    const before = await loadAt().host.answer("tool_call", write, ctxFor(repos.base));
    const inWorkspace = await loadAt().host.answer("tool_call", write, ctxFor(repos.workspace));
    const { host } = loadAt();
    const { ctx, statuses } = statusCtx(repos.base);
    upgrade();
    await host.dispatch("tool_result", { toolName: "read", toolCallId: "r", input: read.input }, ctx);
    expect(statuses[0][1]).toMatch(NOTICE);
    expect(await host.answer("tool_call", write, ctxFor(repos.base))).toEqual(before);
    expect(await host.answer("tool_call", write, ctxFor(repos.workspace))).toEqual(inWorkspace);
    expect(before).toMatchObject({ block: true });
  });

  test("a status line that throws never blocks, and the rules still arrive", async () => {
    const { host } = loadAt();
    const ctx = { ...ctxFor(repos.base), ui: { setStatus: () => { throw new Error("no ui"); } } };
    upgrade();
    expect(await host.answer("tool_result", { toolName: "read", toolCallId: "r", input: read.input }, ctx)).toBeUndefined();
    const { event } = captured("before_agent_start-main.json");
    const answer = (await host.answer("before_agent_start", event, ctx)) as { systemPrompt: string[] };
    expect(answer.systemPrompt.length - (event.systemPrompt as string[]).length).toBe(6);
  });
});

describe("session_stop: the idle guard (R10)", () => {
  // omp keeps the session in the base clone (its bash never moves the session directory, and
  // fr's shell gate forbids working there), so fr is asked where the session's binding points,
  // as fr-run-idle-guard.sh does (super-fr#2041, walk omp-live-gates 7).
  const idleIn = (asked: string[]) => async (cwd: string) => {
    asked.push(cwd);
    return { code: 3, stdout: JSON.stringify({ idle: true, position: "p1", next_command: "fr run advance r1", run: "r1", detail: "advanceable" }) };
  };

  test("a bound session in the base clone is asked about its workspace, blocked once per position", async () => {
    bindSession(repos, "sid-main");
    const asked: string[] = [];
    const { host } = load({ idleCheck: idleIn(asked) });
    const { event } = captured("session_stop-main.json");
    const first = (await host.answer("session_stop", event, ctxFor(repos.base))) as { decision?: string; reason?: string };
    expect(first?.decision).toBe("block");
    expect(first?.reason).toContain("fr run advance r1");
    // The session sits in the base clone, so the nudge says where to run it (review d-r1).
    expect(first?.reason).toContain(`now, in ${repos.workspace},`);
    expect(asked).toEqual([repos.workspace]);
    expect(await host.answer("session_stop", event, ctxFor(repos.base))).toBeUndefined();
  });

  test("an unbound session in the base clone is never asked, and stops", async () => {
    const { host, calls } = load();
    const { event } = captured("session_stop-main.json");
    expect(await host.answer("session_stop", event, ctxFor(repos.base))).toBeUndefined();
    expect(calls.idle).toBe(0);
  });

  test("another session's binding is not this session's", async () => {
    bindSession(repos, "sid-other");
    const { host, calls } = load();
    const { event } = captured("session_stop-main.json");
    expect(await host.answer("session_stop", event, ctxFor(repos.base))).toBeUndefined();
    expect(calls.idle).toBe(0);
  });

  test("a binding to a workspace that is gone is no binding", async () => {
    bindSession(repos, "sid-main", join(repos.root, "reaped"));
    const { host, calls } = load();
    const { event } = captured("session_stop-main.json");
    expect(await host.answer("session_stop", event, ctxFor(repos.base))).toBeUndefined();
    expect(calls.idle).toBe(0);
  });

  test("an unbound session is never asked, even in a workspace: the binding alone names it", async () => {
    // As fr-run-idle-guard.sh: no git call on this path, so the handler stays in its budget
    // (review d-r3); session_start binds a session that starts in a workspace.
    const { host, calls } = load();
    const { event } = captured("session_stop-main.json");
    expect(await host.answer("session_stop", event, ctxFor(repos.workspace))).toBeUndefined();
    expect(calls.idle).toBe(0);
  });

  test("nothing while stop_hook_active", async () => {
    bindSession(repos, "sid-main");
    const { host, calls } = load();
    const { event } = captured("session_stop-main.json");
    expect(await host.answer("session_stop", { ...event, stop_hook_active: true }, ctxFor(repos.base))).toBeUndefined();
    expect(calls.idle).toBe(0);
  });

  test("nothing for a subagent", async () => {
    bindSession(repos, "sid-sub");
    const { host, calls } = load();
    const { event } = captured("session_stop-main.json");
    expect(await host.answer("session_stop", event, ctxFor(repos.base, "sid-sub", SUB))).toBeUndefined();
    expect(calls.idle).toBe(0);
  });

  test("a hung `fr run check --idle` lets the session stop", async () => {
    bindSession(repos, "sid-main");
    const { host } = load({ idleCheck: () => hang(), budgetMs: 100 });
    const { event } = captured("session_stop-main.json");
    expect(await host.answer("session_stop", event, ctxFor(repos.base))).toBeUndefined();
  });
});

describe("task: the phase-executor guard (R12, super-fr#420)", () => {
  for (const agent of ["fr-phase-executor", "fr-spec-reviewer", "super-fr:fr-phase-executor"]) {
    test(`${agent} with isolated: true is blocked naming super-fr#420`, async () => {
      const event = toolCall("task-isolated.json");
      const input = { ...event.input, tasks: [{ agent, task: "x", isolated: true }] };
      const answer = (await load().host.answer("tool_call", { ...event, input }, ctxFor(repos.workspace))) as {
        block?: boolean;
        reason?: string;
      };
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toContain("super-fr#420");
    });
  }

  test("another agent with isolated: true, and the executor without it, pass", async () => {
    const { host } = load();
    expect(await host.answer("tool_call", toolCall("task-isolated.json"), ctxFor(repos.workspace))).toBeUndefined();
    const event = toolCall("task.json");
    const input = { ...event.input, tasks: [{ agent: "fr-phase-executor", task: "x" }] };
    expect(await host.answer("tool_call", { ...event, input }, ctxFor(repos.workspace))).toBeUndefined();
  });
});

describe("before_subagent_spawn: the bound model (R12)", () => {
  // omp keeps every session in the base clone, on the default branch, where no run is open,
  // so fr is asked where the session's binding points, as session_stop asks it (super-fr#2041,
  // walk3: a mechanical-tier executor ran on the session's opus because the ask ran on main).
  const event = captured("before_subagent_spawn-plugin-agent.json").event;
  const modelIn = (asked: Array<[string, string]>, model = "anthropic/claude-haiku-4-5") => (agent: string, cwd: string) => {
    asked.push([agent, cwd]);
    return ok(JSON.stringify({ model }));
  };

  test("a bound session in the base clone is asked about its workspace, and the executor spawns on fr's model", async () => {
    bindSession(repos, "sid-main");
    const asked: Array<[string, string]> = [];
    const { host } = load({ dispatchModel: modelIn(asked) });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toEqual({ model: "anthropic/claude-haiku-4-5" });
    expect(asked).toEqual([["fr-phase-executor", repos.workspace]]);
  });

  test("an unbound session is never asked, in the base clone or in a workspace: omp keeps its own model", async () => {
    // As session_stop: the binding alone names the workspace (session_start binds a session
    // that starts in one), and an unbound session's directory holds no run fr dispatched from.
    const asked: Array<[string, string]> = [];
    const { host } = load({ dispatchModel: modelIn(asked) });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toBeUndefined();
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.workspace))).toBeUndefined();
    expect(asked).toEqual([]);
  });

  test("another session's binding is not this session's", async () => {
    bindSession(repos, "sid-other");
    const asked: Array<[string, string]> = [];
    const { host } = load({ dispatchModel: modelIn(asked) });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toBeUndefined();
    expect(asked).toEqual([]);
  });

  test("a binding to a workspace that is gone is no binding", async () => {
    bindSession(repos, "sid-main", join(repos.root, "reaped"));
    const asked: Array<[string, string]> = [];
    const { host } = load({ dispatchModel: modelIn(asked) });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toBeUndefined();
    expect(asked).toEqual([]);
  });

  test("a subagent that spawns one is asked about its top-level session's workspace", async () => {
    bindSession(repos, "sid-main");
    const asked: Array<[string, string]> = [];
    const { host } = load({ dispatchModel: modelIn(asked) });
    // omp tells the extension who the main session is before any child runs.
    await host.answer("session_start", captured("session_start-main.json").event, ctxFor(repos.base));
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base, "sid-sub", SUB))).toEqual({
      model: "anthropic/claude-haiku-4-5",
    });
    expect(asked).toEqual([["fr-phase-executor", repos.workspace]]);
  });

  test("nothing when fr names none", async () => {
    bindSession(repos, "sid-main");
    const { host } = load({ dispatchModel: () => ok(JSON.stringify({ model: null })) });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toBeUndefined();
  });

  test("another agent is not asked about", async () => {
    bindSession(repos, "sid-main");
    let asked = false;
    const { host } = load({
      dispatchModel: () => {
        asked = true;
        return ok("{}");
      },
    });
    expect(await host.answer("before_subagent_spawn", captured("before_subagent_spawn.json").event, ctxFor(repos.base))).toBeUndefined();
    expect(asked).toBe(false);
  });

  test("a hung fr sets nothing inside the budget", async () => {
    bindSession(repos, "sid-main");
    const { host } = load({ dispatchModel: () => hang(), budgetMs: 100 });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toBeUndefined();
  });

  // l-security-r7: `fr run` is not read-only, so fr's CLI-entry gate could migrate and commit
  // stale artifacts mid-run; FR_NON_INTERACTIVE=1 makes it refuse instead.
  test("fr is asked with FR_NON_INTERACTIVE=1 in its environment, in the bound workspace", async () => {
    bindSession(repos, "sid-main");
    let seen: { args: string[]; cwd?: string; env?: Record<string, string | undefined> } | undefined;
    const runner = dispatchModelRunner(1000, async (args, options) => {
      seen = { args, cwd: options.cwd, env: options.env };
      return { code: 0, stdout: JSON.stringify({ model: "anthropic/claude-sonnet-4-5" }) };
    });
    const { host } = load({ dispatchModel: runner });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toEqual({ model: "anthropic/claude-sonnet-4-5" });
    expect(seen?.args).toEqual(["run", "dispatch-model", "--agent", "fr-phase-executor", "--json"]);
    expect(seen?.cwd).toBe(repos.workspace);
    expect(seen?.env?.FR_NON_INTERACTIVE).toBe("1");
    expect(seen?.env?.PATH).toBe(process.env.PATH);
  });

  test("a refusal (the artifact gate under FR_NON_INTERACTIVE) leaves omp on its own model", async () => {
    bindSession(repos, "sid-main");
    const runner = dispatchModelRunner(1000, async () => ({ code: 2, stdout: "", stderr: "stale artifacts" }));
    const { host } = load({ dispatchModel: runner });
    expect(await host.answer("before_subagent_spawn", event, ctxFor(repos.base))).toBeUndefined();
  });
});
