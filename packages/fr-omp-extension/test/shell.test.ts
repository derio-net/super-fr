// The shell gate, the merged-PR push guard, the binary pin, the pipeline sentinel and the code
// gate on omp (spec 2026-12-15-omp-harness R7, R8, R9, §D; finding omp-f1).
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { chmodSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { decideShell } from "@derio-net/fr-harness-core/src/guard";
import { pinPrefix } from "@derio-net/fr-harness-core/src/pin";
import { createExtension, type ExtensionOptions } from "../src/index";
import type { OmpContext } from "../src/omp";
import { captured, ctxFor, fakeHost, toolCall, type Agent } from "./host";
import { arm, bindSession, makeRepos, type Repos } from "./repos";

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

// l-security-r1: omp's model bash takes no `cwd` input (omp 19.6.1's schema is strict and names
// none): the gate judges ctx.cwd, never a `cwd` key in the input.
describe("bash: where the command runs", () => {
  test("armed, ctx in the base clone, an input `cwd` naming a workspace: blocked", async () => {
    arm(repos, "sid-main");
    const call = { toolName: "bash", toolCallId: "t1", input: { command: "touch x", cwd: repos.workspace } };
    const answer = (await load().answer("tool_call", call, ctxFor(repos.base))) as { block?: boolean; reason?: string };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr pipeline active/);
  });

  test("user_bash keeps its own cwd: the event's cwd in a workspace runs", async () => {
    arm(repos, "sid-main");
    const event = { ...captured("user_bash.json").event, command: "touch x", cwd: repos.workspace };
    expect(await load().answer("user_bash", event, ctxFor(repos.base))).toBeUndefined();
  });
});

// l-security-r5: a shell decision that fails internally refuses on omp (the core allows it by
// default, which OpenCode keeps). The seam runs the REAL core decision on a command whose
// reading throws inside it, with the options the extension passes.
describe("a shell decision that fails refuses (fail closed)", () => {
  const throwing = {
    split() {
      throw new Error("boom");
    },
  } as unknown as string;
  const failing: ExtensionOptions["shellDecision"] = (_command, cwd, sid, options) =>
    decideShell(throwing, cwd, sid, options);
  const FAILED = /the shell gate failed while judging this command \(Error: boom\)/;

  test("bash is blocked", async () => {
    arm(repos, "sid-main");
    const answer = (await load({ shellDecision: failing }).answer("tool_call", bash("ls"), ctxFor(repos.base))) as {
      block?: boolean;
      reason?: string;
    };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(FAILED);
  });

  test("eval is blocked", async () => {
    arm(repos, "sid-main");
    const call = { toolName: "eval", toolCallId: "t2", input: { code: "1" } };
    const answer = (await load({ shellDecision: failing }).answer("tool_call", call, ctxFor(repos.base))) as {
      block?: boolean;
      reason?: string;
    };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(FAILED);
  });

  for (const event of ["user_bash", "user_python"]) {
    test(`${event} is refused`, async () => {
      arm(repos, "sid-main");
      const payload = { command: "ls", code: "1", cwd: repos.base };
      const answer = (await load({ shellDecision: failing }).answer(event, payload, ctxFor(repos.base))) as {
        result?: { exitCode?: number; output?: string };
      };
      expect(answer?.result?.exitCode).toBe(1);
      expect(answer?.result?.output).toMatch(FAILED);
    });
  }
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

// #2041's client-live walk: after a nested `ast_edit` staged a preview, omp accepts only a next
// bash command that IS `resolve <reason>` or `reject <reason>` (omp 19.7.0 tools/resolve.ts: the
// session's soft tool-choice directive is satisfied when the bash call's invoked command is one of
// them). A pinned line is two commands, so omp refused it until it gave up and the session jammed.
// omp's own in-bash commands that run no program (resolve, reject, propose) reach it unchanged.
describe("omp's own finalize and plan commands are never pinned", () => {
  const WALK_PIN = "export FR_HARNESS_FR='9.4.1 /home/user/super-fr/packages/fr/src/fr' FR_HARNESS=omp; ";
  const verbatim = [
    'reject "discard walk measurement"', // the walk's own line
    'resolve "apply the rename"',
    "reject discard walk measurement",
    "resolve 'apply it, it is right'",
    'resolve "it\'s right"',
    "reject",
    "  reject   \"spaces around\"  ",
    "propose my-plan",
    "reject =x", // after the command word, `=x` is an argument, not an assignment
  ];
  for (const command of verbatim) {
    test(`${JSON.stringify(command)} reaches omp unchanged`, async () => {
      expect(await load().answer("tool_call", bash(command), ctxFor(repos.root))).toBeUndefined();
    });
  }

  test("the walk's pinned line has its pin taken off, so omp sees exactly the finalize command", async () => {
    const answer = (await load().answer("tool_call", bash(`${WALK_PIN}reject "discard walk measurement"`), ctxFor(repos.root))) as {
      input?: { command?: string };
    };
    expect(answer?.input?.command).toBe('reject "discard walk measurement"');
  });

  // Anything more than the one command may run a program, so it is pinned as before.
  const pinned = [
    'reject "x"; fr run status',
    "reject x && fr status",
    "reject x || fr status",
    "reject x | cat",
    "reject x > out.txt",
    'reject "$(fr --identity)"',
    "reject `fr --identity`",
    "reject $REASON",
    "reject x\nfr status",
    "reject x &",
    "reject (x)",
    'reject "unterminated',
    "rejected x",
    "resolvex",
    "echo reject",
    "time reject x",
    "FR_X=1 reject x",
    "REJECT x",
    // the reviewer's edge cases: other whitespace, history, assignment, tilde, comment
    "reject x\r\nfr status",
    "reject\u00a0x",
    "reject ~/x",
    "reject x#y",
    "reject \\x",
  ];
  for (const command of pinned) {
    test(`${JSON.stringify(command)} is not only a finalize command, so it is pinned`, async () => {
      const answer = (await load().answer("tool_call", bash(command), ctxFor(repos.root))) as { input?: { command?: string } };
      expect(answer?.input?.command).toBe(`${pinPrefix("9.9.9 /opt/fr pkg", "omp")}${command}`);
    });
  }

  test("a pinned line that is not only a finalize command keeps its one pin", async () => {
    const line = `${pinPrefix("9.9.9 /opt/fr pkg", "omp")}reject x && fr status`;
    const answer = (await load().answer("tool_call", bash(line), ctxFor(repos.root))) as { input?: { command?: string } };
    expect(answer?.input?.command).toBe(line);
  });

  test("tab-separated and double-quoted `!` words are one finalize command", async () => {
    expect(await load().answer("tool_call", bash('reject\t"done!"\tnow'), ctxFor(repos.root))).toBeUndefined();
  });

  // Deliberate: the shell gate still judges a finalize command as written. In a base clone with
  // an armed pipeline it is refused like any base-repo command.
  test("the shell gate still judges a finalize command", async () => {
    arm(repos, "sid-main");
    const answer = (await load().answer("tool_call", bash('reject "x"'), ctxFor(repos.base))) as { block?: boolean; reason?: string };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr pipeline active/);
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

  test("a bound base session needs a new worktree session for a selective commit", async () => {
    const base = load();
    const ctx = ctxFor(repos.base);
    await base.dispatch("tool_call", { toolName: "read", input: { path: "skill://fr-brainstorming" } }, ctx);
    bindSession(repos, "sid-main");
    const call = {
      ...toolCall("eval-writes-a-file.json"),
      input: { language: "py", code: `d = await commit.draft(repo=${JSON.stringify(repos.workspace)})` },
    };
    const refusal = (await base.answer("tool_call", call, ctx)) as { block: boolean; reason: string };
    expect(refusal.block).toBe(true);
    expect(refusal.reason).toContain("fr isolation status");
    expect(refusal.reason).toContain("new omp session");
    expect(refusal.reason).toContain("omp --cwd <worktree>");
    expect(refusal.reason).toContain("not `--resume`");
    expect(refusal.reason).not.toContain("isolation down");

    arm(repos, "sid-new", repos.workspace);
    expect(await load().answer("tool_call", call, ctxFor(repos.workspace, "sid-new"))).toBeUndefined();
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

// Review finding sec-3: the gates key the sentinel by session, so a call whose session id
// cannot be read must not be judged as "no pipeline" (fail open).
describe("an unreadable session id fails closed on the gated surfaces (sec-3)", () => {
  const broken: Array<[string, () => OmpContext]> = [
    ["getSessionId absent", () => ({ ...ctxFor(repos.base), sessionManager: {} })],
    ["getSessionId returns a non-string", () => ({ ...ctxFor(repos.base), sessionManager: { getSessionId: () => 42 } })],
    [
      "getSessionId throws",
      () => ({
        ...ctxFor(repos.base),
        sessionManager: {
          getSessionId: () => {
            throw new Error("no session");
          },
        },
      }),
    ],
  ];
  let savedPi: string | undefined;
  beforeEach(() => {
    savedPi = process.env.PI_SESSION_ID;
    delete process.env.PI_SESSION_ID;
  });
  afterEach(() => {
    if (savedPi === undefined) delete process.env.PI_SESSION_ID;
    else process.env.PI_SESSION_ID = savedPi;
  });

  for (const [name, ctx] of broken) {
    test(`${name}: bash, eval, user_bash and user_python are refused while a pipeline is armed`, async () => {
      arm(repos, "someone-else");
      const host = load();
      const shell = (await host.answer("tool_call", bash("ls"), ctx())) as { block?: boolean; reason?: string };
      expect(shell?.block).toBe(true);
      expect(shell?.reason).toMatch(/no readable session id/);
      const code = (await host.answer("tool_call", toolCall("eval-writes-a-file.json"), ctx())) as { block?: boolean };
      expect(code?.block).toBe(true);
      const user = (await host.answer("user_bash", { type: "user_bash", command: "ls", cwd: repos.base }, ctx())) as {
        result?: { exitCode?: number; output?: string };
      };
      expect(user?.result?.exitCode).toBe(1);
      expect(user?.result?.output).toMatch(/no readable session id/);
      const py = (await host.answer("user_python", { type: "user_python", code: "1" }, ctx())) as { result?: { exitCode?: number } };
      expect(py?.result?.exitCode).toBe(1);
    });

    test(`${name}: with no pipeline armed anywhere, the call runs`, async () => {
      const answer = (await load().answer("tool_call", bash("ls"), ctx())) as { input?: { command?: string } };
      expect(answer?.input?.command?.endsWith("ls")).toBe(true);
    });
  }

  // Review finding p3-r3: omp-h2 measured that the extension process does not see its own
  // PI_SESSION_ID, so a value there is another session's and never stands in.
  test("PI_SESSION_ID in the extension's environment never stands in for the ctx's id", async () => {
    arm(repos, "sid-env");
    process.env.PI_SESSION_ID = "sid-env";
    const answer = (await load().answer("tool_call", bash("touch x"), { ...ctxFor(repos.base), sessionManager: {} })) as {
      block?: boolean;
      reason?: string;
    };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/no readable session id/);
  });
});

// p3-r3: a pipeline skill loaded with no readable session id cannot be armed. The operator is
// told, loudly, and the gated surfaces refuse for the rest of the session rather than run as if
// no pipeline applied.
describe("a pipeline that cannot be armed refuses the gated surfaces (p3-r3)", () => {
  const noSid = (statuses?: Array<[string, string | undefined]>): OmpContext => ({
    ...ctxFor(repos.base, "x", undefined, statuses),
    sessionManager: {},
  });
  let saved: typeof console.error;
  let lines: string[];
  beforeEach(() => {
    saved = console.error;
    lines = [];
    console.error = (...args: unknown[]) => {
      lines.push(args.map(String).join(" "));
    };
  });
  afterEach(() => {
    console.error = saved;
  });

  const arms: Array<[string, (host: ReturnType<typeof load>, ctx: OmpContext) => Promise<unknown>]> = [
    [
      "a read of skill://fr-goal",
      (host, ctx) => host.dispatch("tool_call", { toolName: "read", toolCallId: "r", input: { path: "skill://fr-goal" } }, ctx),
    ],
    [
      "a slash-command prompt for fr-goal",
      (host, ctx) => {
        const { event } = captured("before_agent_start-skill-slash-command.json");
        return host.dispatch("before_agent_start", { ...event, prompt: String(event.prompt).replace('"fr-progress"', '"fr-goal"') }, ctx);
      },
    ],
  ];
  for (const [name, armIt] of arms) {
    test(`${name}: warned on stderr and the status line, then every gated surface refuses`, async () => {
      const host = load();
      const statuses: Array<[string, string | undefined]> = [];
      await armIt(host, noSid(statuses));
      expect(lines.some((l) => /pipeline not armed: session id unreadable/.test(l))).toBe(true);
      expect(statuses.some(([, text]) => /pipeline not armed: session id unreadable/.test(text ?? ""))).toBe(true);
      // Nothing is armed anywhere, yet the session's gated calls refuse, even with an id.
      for (const ctx of [noSid(), ctxFor(repos.workspace)]) {
        const shell = (await host.answer("tool_call", bash("ls"), ctx)) as { block?: boolean; reason?: string };
        expect(shell?.block).toBe(true);
        expect(shell?.reason).toMatch(/pipeline not armed: session id unreadable/);
        const code = (await host.answer("tool_call", toolCall("eval-writes-a-file.json"), ctx)) as { block?: boolean };
        expect(code?.block).toBe(true);
        const user = (await host.answer("user_bash", { type: "user_bash", command: "ls" }, ctx)) as { result?: { exitCode?: number } };
        expect(user?.result?.exitCode).toBe(1);
        const py = (await host.answer("user_python", { type: "user_python", code: "1" }, ctx)) as { result?: { exitCode?: number } };
        expect(py?.result?.exitCode).toBe(1);
      }
    });
  }

  // Spec 2027-01-omp-plugin-recovery P1.T4.S3: the status line is composed in one place, so the
  // warning stands for the rest of the session, over a later segment refresh. The stale-guard
  // notice stays away: it asks for a reload, which would lift the refusal (l-security-r3).
  test("the warning stays alone, over a later segment refresh and an upgrade", async () => {
    const versionFile = join(repos.root, "VERSION");
    writeFileSync(versionFile, "11.24.0\n");
    const read = Promise.withResolvers<string>();
    let refreshed = false;
    const host = load({
      readStatus: () => {
        refreshed = true;
        return read.promise;
      },
      bindRunner: async () => ({ code: 0, stdout: "" }),
      loadedRelease: "11.23.0",
      versionFile,
    });
    const statuses: Array<[string, string | undefined]> = [];
    await arms[0][1](host, noSid(statuses));
    const withId = ctxFor(repos.workspace, "sid-main", undefined, statuses);
    await host.dispatch("tool_result", bash("fr isolation up --branch feat"), withId);
    read.resolve("fr ⎇ feat");
    // Every promise reaction (the refreshed segment's included) runs before the next macrotask.
    const flushed = Promise.withResolvers<void>();
    setImmediate(flushed.resolve);
    await flushed.promise;
    expect(refreshed).toBe(true);
    expect(statuses[statuses.length - 1][1]).toBe("fr: pipeline not armed: session id unreadable");
    expect(statuses.some(([, text]) => /\/reload/.test(text ?? ""))).toBe(false);
  });

  test("a skill that is no pipeline skill warns nothing and refuses nothing", async () => {
    const host = load();
    await host.dispatch("tool_call", { toolName: "read", toolCallId: "r", input: { path: "skill://fr-progress" } }, noSid());
    expect(lines).toEqual([]);
    const answer = (await host.answer("tool_call", bash("ls"), ctxFor(repos.workspace))) as { block?: boolean };
    expect(answer?.block).toBeUndefined();
  });
});

// p3-r3: a ctx with no readable cwd is refused by the write, shell and code gates; process.cwd()
// is the extension's directory, not the session's, and never stands in.
describe("an unreadable cwd refuses the write, shell and code gates (p3-r3)", () => {
  const cwdless = (cwd: unknown): OmpContext => ({ ...ctxFor(repos.workspace), cwd });
  for (const [name, cwd] of [
    ["absent", undefined],
    ["empty", ""],
    ["a non-string", 7],
  ] as Array<[string, unknown]>) {
    test(`cwd ${name}: write, bash, eval, user_bash and user_python are refused`, async () => {
      const host = load();
      for (const event of [toolCall("write.json"), bash("ls"), toolCall("eval-writes-a-file.json")]) {
        const answer = (await host.answer("tool_call", event, cwdless(cwd))) as { block?: boolean; reason?: string };
        expect(answer?.block).toBe(true);
        expect(answer?.reason).toMatch(/no readable working directory/);
      }
      for (const [event, payload] of [
        ["user_bash", { type: "user_bash", command: "ls" }],
        ["user_python", { type: "user_python", code: "1" }],
      ] as Array<[string, unknown]>) {
        const answer = (await host.answer(event, payload, cwdless(cwd))) as { result?: { exitCode?: number; output?: string } };
        expect(answer?.result?.exitCode).toBe(1);
        expect(answer?.result?.output).toMatch(/no readable working directory/);
      }
    });
  }
});
