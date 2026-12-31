// The pin through omp's PI_SHELL_PREFIX (super-fr#2390, spec
// 2026-12-batch-omp-command-visibility): once omp's shell config holds it, an allowed command
// reaches omp as the model wrote it; in any other case the command carries the pin itself.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { join } from "node:path";

import { pinPrefix } from "@derio-net/fr-harness-core/src/pin";
import { createExtension, type ExtensionOptions } from "../src/index";
import { ctxFor, fakeHost, MAIN, type Agent, type FakeHost, type ShellSlice } from "./host";
import { arm, makeRepos, type Repos } from "./repos";

const ID = "9.9.9 /opt/it's fr";
const PIN = pinPrefix(ID, "omp");
const PREFIX = PIN.trim();
const SUB: Agent = { kind: "sub", id: "Child", parentId: "Main" };

let repos: Repos;
beforeEach(() => {
  repos = makeRepos();
});
afterEach(() => {
  repos.restore();
});

function load(shell: ShellSlice = "omp", options: ExtensionOptions = {}): FakeHost {
  const host = fakeHost(shell);
  createExtension({ identify: async () => ID, readStatus: async () => "", bindRunner: async () => ({ code: 0, stdout: "" }), ...options })(host.api);
  return host;
}

const at = (cwd = repos.base, sid = "sid-main", agent: Agent = MAIN) => ctxFor(cwd, sid, agent);
const start = (host: FakeHost, ctx = at()) => host.dispatch("session_start", { type: "session_start" }, ctx);
const user = (host: FakeHost, command: string) => host.answer("user_bash", { command, cwd: repos.base }, at());
const omp = (host: FakeHost) => host.api.pi?.settings?.getShellConfig?.()?.prefix;

/** The command omp receives: the input's when the handler answers nothing. */
async function sent(host: FakeHost, command: string, ctx = at()): Promise<string | undefined> {
  const answer = (await host.answer("tool_call", { toolName: "bash", toolCallId: "t1", input: { command } }, ctx)) as
    | { input?: { command?: string } }
    | undefined;
  return answer === undefined ? command : answer.input?.command;
}

describe("once omp's shell config holds the pin", () => {
  test("a command reaches omp as written, for a subagent and in an armed workspace too", async () => {
    const host = load();
    await start(host);
    expect(omp(host)).toBe(PREFIX);
    expect(await sent(host, "git status")).toBe("git status");
    expect(await sent(host, "git status", at(repos.base, "sid-sub", SUB))).toBe("git status");
    arm(repos, "sid-main");
    expect(await sent(host, "git status", at(repos.workspace))).toBe("git status");
  });

  test("a copied pin is taken off", async () => {
    const host = load();
    await start(host);
    expect(await sent(host, `${PIN}git status`)).toBe("git status");
    expect(await sent(host, `${PIN}reject x`)).toBe("reject x");
  });

  test("the gates still block", async () => {
    arm(repos, "sid-main");
    const host = load();
    await start(host);
    const answer = await host.answer("tool_call", { toolName: "bash", toolCallId: "t1", input: { command: "echo hi > x" } }, at());
    expect(answer).toMatchObject({ block: true });
  });

  test("a nested ast_edit is judged in its parent's directory, as under a pinned command", async () => {
    const host = load();
    await start(host);
    await sent(host, "ls", at(repos.workspace));
    const nested = (paths: string[]) =>
      host.answer(
        "tool_call",
        { toolName: "ast_edit", toolCallId: "t2", parentToolCallId: "t1", input: { ops: [{ pat: "a", out: "b" }], paths } },
        at(repos.workspace)
      );
    expect(await nested(["README.md"])).toBeUndefined();
    expect(await nested([join(repos.base, "README.md")])).toMatchObject({ block: true });
  });
});

describe("a subagent", () => {
  // omp gives each subagent its own instance of the extension, on the main agent's shell config,
  // which it does not build again for the subagent's session_start (measured).
  test("its own instance leaves commands as written", async () => {
    const host = load();
    await start(host);
    const child: FakeHost = { ...fakeHost() };
    child.api.pi = host.api.pi;
    createExtension({ identify: async () => ID })(child.api);
    const sub = at(repos.base, "sid-sub", SUB);
    expect(await sent(child, "ls", sub)).toBe(`${PIN}ls`); // before its session_start
    await start(child, sub);
    expect(await sent(child, "ls", sub)).toBe("ls");
  });
});

describe("the other fields of a call", () => {
  const input = { i: "Serving", command: "", name: "svc", ready: { port: 1 }, timeout: 7 };
  for (const [name, shell, command, expected] of [
    ["a copied pin is taken off", "omp", `${PIN}serve`, "serve"],
    ["the command carries the pin", "absent", "serve", `${PIN}serve`],
  ] as const) {
    test(`stay when ${name}`, async () => {
      const host = load(shell);
      await start(host);
      const answer = await host.answer("tool_call", { toolName: "bash", toolCallId: "t1", input: { ...input, command } }, at());
      expect(answer).toEqual({ input: { ...input, command: expected } });
    });
  }
});

describe("the command carries the pin itself", () => {
  test("in a PTY call, which omp runs without its prefix", async () => {
    const host = load();
    await start(host);
    const call = (pty: boolean) =>
      host.answer("tool_call", { toolName: "bash", toolCallId: "t1", input: { command: "top", pty } }, at());
    expect(await call(true)).toEqual({ input: { command: `${PIN}top`, pty: true } });
    expect(await call(false)).toBeUndefined();
  });

  for (const shell of ["absent", "throws", "ignores"] as const) {
    test(`on an omp whose shell config ${shell === "ignores" ? "ignores the prefix" : `is ${shell}`}`, async () => {
      const host = load(shell);
      await start(host);
      expect(await sent(host, "ls")).toBe(`${PIN}ls`);
      expect(await user(host, "cd sub")).toBeUndefined();
      expect(await sent(host, "ls")).toBe(`${PIN}ls`);
    });
  }

  test("before session_start has ended", async () => {
    expect(await sent(load(), "ls")).toBe(`${PIN}ls`);
  });

  test("when something else replaced the prefix", async () => {
    const host = load();
    await start(host);
    const config = host.api.pi?.settings?.getShellConfig?.();
    if (config) config.prefix = "nice";
    expect(await sent(host, "ls")).toBe(`${PIN}ls`);
    expect(omp(host)).toBe("nice"); // not ours to change
  });
});

describe("the operator's own prefix", () => {
  for (const name of ["PI_SHELL_PREFIX", "CLAUDE_CODE_SHELL_PREFIX"]) {
    test(`${name} stays behind the pin, once, over sessions and an outer omp's pin`, async () => {
      process.env[name] = `${pinPrefix("1.0.0 /outer/fr", "omp")}nice -n 5`;
      const host = load();
      await start(host);
      await start(host, at(repos.base, "sid-2"));
      expect(omp(host)).toBe(`${PREFIX} nice -n 5`);
      expect(await sent(host, "ls")).toBe("ls");
    });
  }
});

describe("the operator's `!` commands", () => {
  test("a lone cd runs without the pin, so that omp moves the session; anything after it has it", async () => {
    process.env.PI_SHELL_PREFIX = "nice";
    const host = load();
    await start(host);
    for (const command of ["cd", "cd sub", " cd 'a $b' ", 'cd "a b"/c', "cd a\\ b", "cd ~/x", "cd -- sub"]) {
      expect(await user(host, command)).toBeUndefined();
      expect(omp(host)).toBe("nice"); // omp's one read for the `!cd`
      expect(omp(host)).toBe(`${PREFIX} nice`); // a command judged before it and run after it
    }
    // Not read by omp yet: judging the next command puts the pin back.
    await user(host, "cd sub");
    expect(await sent(host, "ls")).toBe("ls");
    expect(omp(host)).toBe(`${PREFIX} nice`);
  });

  test("a lone cd that omp never runs (another extension answered it) does not keep the pin off", async () => {
    const host = load();
    await start(host);
    await user(host, "cd sub");
    await Bun.sleep(1100);
    expect(omp(host)).toBe(PREFIX);
  });

  test("any other command keeps the pin", async () => {
    const host = load();
    await start(host);
    const commands = ["fr status", "cd sub && fr status", "cd sub; fr status", "cd sub\nfr status", "cdx"];
    for (const command of [...commands, "cd $(fr x)", "cd `fr x`", 'cd "$(fr x)"', "cd <(fr x)", `cd "\\"'$(fr x)'"\\"`, "cd a*", "cd 'open"]) {
      expect(await user(host, command)).toBeUndefined();
      expect(omp(host)).toBe(PREFIX);
    }
  });

  test("a refused cd changes nothing", async () => {
    const host = load("omp", { shellDecision: () => "refused" });
    await start(host);
    expect(await user(host, "cd sub")).toBeDefined();
    expect(omp(host)).toBe(PREFIX);
  });
});

describe("no identity", () => {
  test("a missing fr leaves FR_HARNESS=omp alone in the prefix", async () => {
    const host = load("omp", { identify: async () => undefined });
    await start(host);
    expect(omp(host)).toBe("export FR_HARNESS=omp;");
    expect(await sent(host, "ls")).toBe("ls");
  });

  test("a hung fr ends session_start within the budget", async () => {
    const host = load("omp", { identify: () => new Promise(() => {}), budgetMs: 50 });
    await start(host);
    expect(omp(host)).toBe("export FR_HARNESS=omp;");
  });
});
