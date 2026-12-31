// The pin through omp's shell environment (super-fr#2390, spec
// 2026-12-batch-omp-command-visibility R1-R8): an allowed bash command reaches omp as the model
// wrote it once omp's shell environment holds the pin, and carries the fixed prefix only when
// it cannot be told to, or after a command that names a pin variable.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { chmodSync, existsSync, mkdirSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { pinPrefix } from "@derio-net/fr-harness-core/src/pin";
import { createExtension, type ExtensionOptions } from "../src/index";
import type { OmpContext } from "../src/omp";
import { ctxFor, fakeHost, MAIN, type Agent, type FakeHost, type ShellSlice } from "./host";
import { arm, makeRepos, type Repos } from "./repos";

const ID = "9.9.9 /opt/fr pkg";
const PREFIX = pinPrefix(ID, "omp");
const SUB: Agent = { kind: "sub", id: "Child", parentId: "Main" };

let repos: Repos;

beforeEach(() => {
  repos = makeRepos();
});

afterEach(() => {
  repos.restore();
});

function load(shell: ShellSlice = {}, options: ExtensionOptions = {}): FakeHost {
  const host = fakeHost(shell);
  createExtension({
    identify: async () => ID,
    readStatus: async () => "",
    bindRunner: async () => ({ code: 0, stdout: "" }),
    spawnDetached: () => {},
    ...options,
  })(host.api);
  return host;
}

const at = (cwd?: string, sid = "sid-main", agent: Agent = MAIN): OmpContext => ctxFor(cwd ?? repos.base, sid, agent);

async function started(host: FakeHost, ctx = at()): Promise<void> {
  await host.dispatch("session_start", { type: "session_start" }, ctx);
}

let calls = 0;

type Sent = { id: string; command?: string; blocked?: string };

/** One bash tool_call: the command omp receives (the input's when the answer leaves it), or the
 * block's reason. */
async function send(host: FakeHost, command: string, ctx = at(), more: Record<string, unknown> = {}): Promise<Sent> {
  const id = `call_${++calls}`;
  const answer = (await host.answer("tool_call", { toolName: "bash", toolCallId: id, input: { command, ...more } }, ctx)) as
    | { block?: boolean; reason?: string; input?: { command?: string } }
    | undefined;
  if (answer?.block) return { id, blocked: answer.reason };
  return { id, command: answer === undefined ? command : answer.input?.command };
}

/** omp's events after the call ran: its tool_result (`details`), then tool_execution_end. */
async function ran(host: FakeHost, id: string, details: unknown, ctx = at(), more: Record<string, unknown> = {}): Promise<void> {
  await host.dispatch("tool_result", { toolName: "bash", toolCallId: id, input: {}, isError: false, details, ...more }, ctx);
  await host.dispatch("tool_execution_end", { toolName: "bash", toolCallId: id }, ctx);
}

const ended = (status: number) => ({ trace: { status } });
const BACKGROUND = { async: { state: "running", jobId: "sleep-1", type: "bash" } };
/** The other result shapes of omp 19.9.1 (measured, but for the aborted and PTY ones, which are
 * read from its bundle). */
const VISUALIZATION_OFF = { timeoutSeconds: 300, wallTimeMs: 3.1 };
const SERVICE = { service: { name: "svc1", state: "running", ready: true, timedOut: false, pid: 1 } };
const TIMED_OUT = { timedOut: true, timeoutSeconds: 3, wallTimeMs: 3003 };

/** The message omp sends once the background job `jobId` ended. */
async function jobEnded(host: FakeHost, jobId: string, ctx = at()): Promise<void> {
  const details = { jobs: [{ jobId, type: "bash", status: "failed", durationMs: 3003 }] };
  await host.dispatch("message_end", { type: "message_end", message: { role: "custom", customType: "async-result", details } }, ctx);
}

/** A call the approval card denied: tool_execution_end and no tool_result (measured). */
async function denied(host: FakeHost, id: string, ctx = at()): Promise<void> {
  await host.dispatch("tool_execution_end", { toolName: "bash", toolCallId: id }, ctx);
}

describe("an allowed command reaches omp as written (R1, R8)", () => {
  test("after session_start it is left unchanged, and the pin is in process.env", async () => {
    const host = load();
    await started(host);
    expect(await host.answer("tool_call", { toolName: "bash", toolCallId: "t", input: { command: "git status --short" } }, at())).toBeUndefined();
    expect(process.env.FR_HARNESS_FR).toBe(ID);
    expect(process.env.FR_HARNESS).toBe("omp");
  });

  test("also in a workspace while the pipeline is armed, and for a subagent", async () => {
    arm(repos, "sid-main");
    const host = load();
    await started(host, at(repos.workspace));
    expect((await send(host, "git status", at(repos.workspace))).command).toBe("git status");
    expect((await send(host, "ls", at(repos.workspace, "sid-sub", SUB))).command).toBe("ls");
  });

  test("a copied prefix is taken off and does not mark the session", async () => {
    const host = load();
    await started(host);
    const copied = await send(host, `${PREFIX}ls`);
    expect(copied.command).toBe("ls");
    await ran(host, copied.id, ended(0));
    expect((await send(host, "ls")).command).toBe("ls");
  });

  test("omp's own commands reach it as written", async () => {
    const host = load();
    await started(host);
    expect((await send(host, "reject x")).command).toBe("reject x");
    expect((await send(host, `${PREFIX}reject x`)).command).toBe("reject x");
  });
});

describe("the prefix when omp's shell environment cannot be told to hold the pin (R3)", () => {
  const cases: Array<[string, ShellSlice]> = [
    ["no shell-config slice", { absent: true }],
    ["a slice that throws", { throws: true }],
    ["a pin that omp drops (a project .env)", { drop: ["FR_HARNESS_FR"] }],
    ["a stale copy", { stale: true }],
    ["a foreign value", { set: { FR_HARNESS_FR: "1.0.0 /other/fr" } }],
  ];
  for (const [name, shell] of cases) {
    test(name, async () => {
      const host = load(shell);
      await started(host);
      expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
    });
  }

  test("before session_start has ended", async () => {
    // The identity never comes: session_start waits for it until the budget is spent, and the
    // call judged meanwhile carries the prefix (without an identity, as none is known).
    const host = load({}, { identify: () => new Promise<string | undefined>(() => {}), budgetMs: 1000 });
    const starting = started(host);
    expect((await send(host, "ls")).command).toBe("export FR_HARNESS=omp; ls");
    await starting;
    expect((await send(host, "ls")).command).toBe("ls");
  });

  describe("a direnv file that names a pin variable", () => {
    const named = "export FR_HARNESS_FR=other\n";

    test("in the session's directory, or one above it", async () => {
      for (const [dir, name] of [
        [repos.base, ".envrc"],
        [repos.root, ".env"],
      ] as const) {
        writeFileSync(join(dir, name), named);
        const host = load();
        await started(host);
        expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
        writeFileSync(join(dir, name), "export OTHER=1\n");
      }
      const host = load();
      await started(host);
      expect((await send(host, "ls")).command).toBe("ls");
    });

    test("in the target of a leading cd, or one above it", async () => {
      const deep = join(repos.workspace, "deep");
      mkdirSync(deep);
      writeFileSync(join(repos.workspace, ".env"), "FR_HARNESS=x\n");
      const host = load();
      await started(host);
      expect((await send(host, `cd ${deep} && ls`)).command).toBe(`${PREFIX}cd ${deep} && ls`);
      expect((await send(host, "cd deep && ls", at(repos.workspace))).command).toBe(`${PREFIX}cd deep && ls`);
      expect((await send(host, "ls")).command).toBe("ls"); // the workspace is no ancestor of the base clone
    });

    test("above the real path of a link", async () => {
      const real = join(repos.root, "real");
      mkdirSync(join(real, "sub"), { recursive: true });
      mkdirSync(join(repos.root, "elsewhere"));
      writeFileSync(join(real, ".envrc"), named);
      const link = join(repos.root, "elsewhere", "link");
      symlinkSync(join(real, "sub"), link);
      const host = load();
      await started(host);
      expect((await send(host, `cd ${link} && ls`)).command).toBe(`${PREFIX}cd ${link} && ls`);
      expect((await send(host, "ls", at(link))).command).toBe(`${PREFIX}ls`);
      expect((await send(host, "ls")).command).toBe("ls");
    });

    test("in a cd target written with escapes or joined quotes", async () => {
      const dir = join(repos.root, "sp ace");
      mkdirSync(dir);
      writeFileSync(join(dir, ".envrc"), named);
      const host = load();
      await started(host);
      const r = repos.root;
      for (const word of [`${r}/sp\\ ace`, `'${r}/sp ace'`, `"${r}/sp ace"`, `${r}/'sp 'ace`, `"${r}"/sp" "ace`]) {
        expect((await send(host, `cd ${word} && ls`)).command).toBe(`${PREFIX}cd ${word} && ls`);
        expect((await send(host, `cd ${word}; ls`)).command).toBe(`${PREFIX}cd ${word}; ls`);
      }
      // omp runs these in the session's directory: the word is expanded, or cd is not alone.
      for (const command of ['cd "$X/sp ace" && ls', "cd sp* && ls", "cd nowhere && ls", "cd && ls"]) {
        expect((await send(host, command)).command).toBe(command);
      }
    });

    test("a file over 256 KiB, or one that cannot be read, counts as naming one", async () => {
      writeFileSync(join(repos.base, ".envrc"), "#".repeat(256 * 1024 + 1));
      let host = load();
      await started(host);
      expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
      writeFileSync(join(repos.base, ".envrc"), "export OTHER=1\n");
      chmodSync(join(repos.base, ".envrc"), 0o000);
      host = load();
      await started(host);
      const readable = (() => {
        try {
          readFileSync(join(repos.base, ".envrc"));
          return true; // root reads it anyway
        } catch {
          return false;
        }
      })();
      expect((await send(host, "ls")).command).toBe(readable ? "ls" : `${PREFIX}ls`);
    });

    test("a .env directory is skipped", async () => {
      mkdirSync(join(repos.base, ".env"));
      writeFileSync(join(repos.base, ".env", "FR_HARNESS_FR"), named);
      const host = load();
      await started(host);
      expect((await send(host, "ls")).command).toBe("ls");
    });
  });
});

describe("a command that names a pin variable re-pins the next calls (R4)", () => {
  test("it is shown as written; the next call carries the prefix until one has run to its end", async () => {
    const host = load();
    await started(host);
    const naming = await send(host, "unset FR_HARNESS_FR");
    expect(naming.command).toBe("unset FR_HARNESS_FR");
    await ran(host, naming.id, ended(0));
    const restoring = await send(host, "ls");
    expect(restoring.command).toBe(`${PREFIX}ls`);
    await ran(host, restoring.id, ended(1)); // a failing command restored the pin too
    expect((await send(host, "ls")).command).toBe("ls");
  });

  for (const [name, finish] of [
    ["denied (no tool_result)", (host: FakeHost, id: string) => denied(host, id)],
    ["moved to the background", (host: FakeHost, id: string) => ran(host, id, BACKGROUND)],
    ["a result that says nothing (aborted)", (host: FakeHost, id: string) => ran(host, id, undefined, at(), { isError: true })],
    ["an error with no exit status", (host: FakeHost, id: string) => ran(host, id, { wallTimeMs: 3, trace: { status: "0" } }, at(), { isError: true })],
    ["timed out", (host: FakeHost, id: string) => ran(host, id, TIMED_OUT)],
    ["a service", (host: FakeHost, id: string) => ran(host, id, SERVICE)],
    [
      "in a forked shell whose state was dropped",
      (host: FakeHost, id: string) => ran(host, id, ended(0), at(), { content: [{ type: "text", text: "a\n\n[shell busy; state not kept]" }] }),
    ],
  ] as const) {
    test(`a restoring call ${name} keeps the mark`, async () => {
      const host = load();
      await started(host);
      await ran(host, (await send(host, "export FR_HARNESS=x")).id, ended(0));
      await finish(host, (await send(host, "ls")).id);
      const next = await send(host, "ls");
      expect(next.command).toBe(`${PREFIX}ls`);
      await ran(host, next.id, ended(0));
      expect((await send(host, "ls")).command).toBe("ls");
    });
  }

  test("a restoring call started before the naming call ended does not count", async () => {
    const host = load();
    await started(host);
    const naming = await send(host, "unset FR_HARNESS_FR");
    const beside = await send(host, "ls");
    expect(beside.command).toBe(`${PREFIX}ls`);
    await ran(host, naming.id, ended(0));
    await ran(host, beside.id, ended(0));
    expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
  });

  test("a restoring call started before a later naming call does not count", async () => {
    const host = load();
    await started(host);
    await ran(host, (await send(host, "unset FR_HARNESS_FR")).id, ended(0));
    const restoring = await send(host, "ls");
    expect(restoring.command).toBe(`${PREFIX}ls`);
    const later = await send(host, "export FR_HARNESS_FR=x");
    expect(later.command).toBe(`${PREFIX}export FR_HARNESS_FR=x`); // the session is marked
    await ran(host, later.id, ended(0));
    await ran(host, restoring.id, ended(0));
    expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
  });

  test("a naming call that omp moved to the background stays open until its job ended", async () => {
    const host = load();
    await started(host);
    await ran(host, (await send(host, "sleep 9; unset FR_HARNESS")).id, BACKGROUND);
    for (let i = 0; i < 3; i += 1) {
      const next = await send(host, "ls");
      expect(next.command).toBe(`${PREFIX}ls`);
      await ran(host, next.id, ended(0));
    }
    await jobEnded(host, "other-job");
    await jobEnded(host, "sleep-1", at(repos.base, "sid-other")); // another session's job of that name
    await ran(host, (await send(host, "ls")).id, ended(0));
    expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
    await jobEnded(host, "sleep-1");
    const restoring = await send(host, "ls");
    expect(restoring.command).toBe(`${PREFIX}ls`);
    await ran(host, restoring.id, ended(0));
    expect((await send(host, "ls")).command).toBe("ls");
  });

  for (const [name, details, more] of [
    ["timed out", TIMED_OUT, { isError: true }],
    ["aborted", undefined, { isError: true }],
    ["with omp's shell visualization off", VISUALIZATION_OFF, {}],
    ["with it off, and failed", { ...VISUALIZATION_OFF, exitCode: 1 }, { isError: true }],
  ] as const) {
    test(`a naming call ${name} has ended: one restoring call is enough`, async () => {
      const host = load();
      await started(host);
      await ran(host, (await send(host, "echo $FR_HARNESS_FR")).id, details, at(), more);
      const restoring = await send(host, "ls");
      expect(restoring.command).toBe(`${PREFIX}ls`);
      await ran(host, restoring.id, VISUALIZATION_OFF);
      expect((await send(host, "ls")).command).toBe("ls");
    });
  }

  test("a service that names a variable changes nothing in the kept shell", async () => {
    const host = load();
    await started(host);
    await ran(host, (await send(host, "unset FR_HARNESS_FR; serve", at(), { name: "svc1" })).id, SERVICE);
    expect((await send(host, "ls")).command).toBe("ls");
  });

  test("a PTY call restores nothing: it runs in a process of its own", async () => {
    const host = load();
    await started(host);
    await ran(host, (await send(host, "unset FR_HARNESS_FR")).id, ended(0));
    const pty = await send(host, "ls", at(), { pty: true });
    expect(pty.command).toBe(`${PREFIX}ls`);
    await ran(host, pty.id, { wallTimeMs: 3 });
    expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
  });

  test("a call judged while a naming call is still in its gates is prefixed; a blocked naming call is forgotten", async () => {
    arm(repos, "sid-main");
    const ws = at(repos.workspace);
    const state = Promise.withResolvers<{ code: number; stdout: string }>();
    const host = load({}, { prState: () => state.promise });
    await started(host, ws);
    const pushing = send(host, "FR_HARNESS_FR=x git push origin feat", ws);
    expect((await send(host, "ls", ws)).command).toBe(`${PREFIX}ls`);
    state.resolve({ code: 0, stdout: '{"state": "MERGED"}' });
    expect((await pushing).blocked).toMatch(/^Pre-push guard/);
    expect((await send(host, "ls", ws)).command).toBe("ls");
  });

  test("a blocked restoring call changes nothing", async () => {
    arm(repos, "sid-main");
    const ws = at(repos.workspace);
    const host = load({}, { prState: async () => ({ code: 0, stdout: '{"state": "MERGED"}' }) });
    await started(host, ws);
    await ran(host, (await send(host, "unset FR_HARNESS_FR", ws)).id, ended(0), ws);
    expect((await send(host, "git push origin feat", ws)).blocked).toMatch(/^Pre-push guard/);
    const next = await send(host, "ls", ws);
    expect(next.command).toBe(`${PREFIX}ls`);
    await ran(host, next.id, ended(0), ws);
    expect((await send(host, "ls", ws)).command).toBe("ls");
  });

  test("a denied naming call is forgotten", async () => {
    const host = load();
    await started(host);
    await denied(host, (await send(host, "unset FR_HARNESS_FR")).id);
    expect((await send(host, "ls")).command).toBe("ls");
  });

  test("omp's own commands neither mark nor restore", async () => {
    const host = load();
    await started(host);
    await ran(host, (await send(host, "reject FR_HARNESS")).id, ended(0));
    expect((await send(host, "ls")).command).toBe("ls");
    await ran(host, (await send(host, "unset FR_HARNESS")).id, ended(0));
    const own = await send(host, "resolve done");
    expect(own.command).toBe("resolve done");
    await ran(host, own.id, ended(0));
    expect((await send(host, "ls")).command).toBe(`${PREFIX}ls`);
  });

  test("another session and a subagent keep their own record", async () => {
    const host = load();
    await started(host);
    await started(host, at(repos.base, "sid-sub", SUB));
    await ran(host, (await send(host, "unset FR_HARNESS_FR")).id, ended(0));
    expect((await send(host, "ls", at(repos.base, "sid-other"))).command).toBe("ls");
    expect((await send(host, "ls", at(repos.base, "sid-sub", SUB))).command).toBe("ls");
    // A subagent's results reach its own record.
    const sub = at(repos.base, "sid-sub", SUB);
    await ran(host, (await send(host, "unset FR_HARNESS", sub)).id, ended(0), sub);
    expect((await send(host, "ls", sub)).command).toBe(`${PREFIX}ls`);
  });

  test("calls with no readable session id share one record", async () => {
    const host = load();
    await started(host);
    const none: OmpContext = { ...at(), sessionManager: { getSessionId: () => undefined } };
    await ran(host, (await send(host, "unset FR_HARNESS_FR", none)).id, ended(0), none);
    expect((await send(host, "ls", none)).command).toBe(`${PREFIX}ls`);
    expect((await send(host, "ls")).command).toBe("ls");
  });

  test("an allowed ! command that names a variable marks the session; a refused one does not", async () => {
    const host = load({}, { shellDecision: (command) => (command.includes("REFUSE") ? "refused" : undefined) });
    await started(host);
    const user = (command: string) => host.answer("user_bash", { command, cwd: repos.base }, at());
    expect(await user("export FR_HARNESS=x REFUSE")).toBeDefined();
    expect((await send(host, "ls")).command).toBe("ls");
    expect(await user("unset FR_HARNESS_FR")).toBeUndefined();
    const next = await send(host, "ls");
    expect(next.command).toBe(`${PREFIX}ls`);
    await ran(host, next.id, ended(0));
    expect((await send(host, "ls")).command).toBe("ls");
  });
});

describe("no identity (R5)", () => {
  test("FR_HARNESS=omp alone is written, an inherited pin stays, and the command is unchanged", async () => {
    process.env.FR_HARNESS_FR = "4.0.0 /inherited/fr";
    const host = load({}, { identify: async () => undefined });
    await started(host);
    expect(process.env.FR_HARNESS).toBe("omp");
    expect(process.env.FR_HARNESS_FR).toBe("4.0.0 /inherited/fr");
    expect((await send(host, "ls")).command).toBe("ls");
  });

  test("a hung identity ends session_start within the budget", async () => {
    const host = load({}, { identify: () => new Promise(() => {}), budgetMs: 100 });
    const begun = Date.now();
    await started(host);
    expect(Date.now() - begun).toBeLessThan(2000);
    expect(process.env.FR_HARNESS).toBe("omp");
    expect((await send(host, "ls")).command).toBe("ls");
  });
});

describe("fr's own children (R6)", () => {
  test("the detached unbind starts without FR_HARNESS_FR", async () => {
    const out = join(repos.root, "unbind-env");
    writeFileSync(join(repos.root, "bin", "fr"), `#!/bin/sh\nenv > "${out}.tmp" && mv "${out}.tmp" "${out}"\n`);
    const host = fakeHost();
    createExtension({ identify: async () => ID, readStatus: async () => "", bindRunner: async () => ({ code: 0, stdout: "" }) })(
      host.api
    );
    await started(host);
    expect(process.env.FR_HARNESS_FR).toBe(ID);
    await host.dispatch("session_shutdown", { type: "session_shutdown" }, at());
    // The unbind is detached and never awaited, so the only signal is the file its fr writes.
    for (let waited = 0; waited < 5000 && !existsSync(out); waited += 20) await new Promise((done) => setTimeout(done, 20));
    const env = readFileSync(out, "utf-8");
    expect(env).not.toMatch(/^FR_HARNESS_FR=/m);
    expect(env).toMatch(/^FR_HARNESS=omp$/m);
  });
});

describe("the gates decide as before on both paths (R7)", () => {
  async function both(command: string, cwd: string): Promise<[Sent, Sent]> {
    const prefixed = load();
    const unchanged = load();
    await started(unchanged, at(cwd));
    return [await send(prefixed, command, at(cwd)), await send(unchanged, command, at(cwd))];
  }

  test("the shell gate blocks the same base-clone write, and allows the same workspace call", async () => {
    arm(repos, "sid-main");
    const [a, b] = await both("echo hi > out.txt", repos.base);
    expect(a.blocked).toMatch(/^fr pipeline active/);
    expect(b.blocked).toBe(a.blocked);
    const [c, d] = await both("echo hi > out.txt", repos.workspace);
    expect(c.command).toBe(`${PREFIX}echo hi > out.txt`);
    expect(d.command).toBe("echo hi > out.txt");
  });

  test("a nested ast_edit under an unchanged parent is judged as under a prefixed one", async () => {
    const nested = { toolName: "ast_edit", toolCallId: "p:cmd:0", parentToolCallId: "p", input: { ops: [{ pat: "a", out: "b" }], paths: ["hello.txt"] } };
    const answers: unknown[] = [];
    for (const start of [false, true]) {
      const host = load();
      if (start) await started(host);
      const parent = await host.answer("tool_call", { toolName: "bash", toolCallId: "p", input: { command: "ast_edit" } }, at());
      expect(parent === undefined).toBe(start);
      answers.push(await host.answer("tool_call", nested, at()));
    }
    expect((answers[0] as { reason?: string }).reason).toMatch(/^fr-isolation: edit to `hello.txt` blocked — not inside/);
    expect(answers[1]).toEqual(answers[0]);
  });
});
