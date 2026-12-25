// The write gate on omp (spec 2026-12-15-omp-harness R6, §D): every path-writing tool call,
// in each wire shape phase 1 captured (tests/fixtures/omp/tool_call/), is blocked with fr's
// reason in an fr-enabled base clone with no marker and allowed in a valid workspace; a write
// input whose targets cannot all be read is blocked (fail closed).
import { afterEach, beforeEach, describe, expect, test } from "bun:test";

import { execFileSync } from "node:child_process";
import { chmodSync, mkdirSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";

import { ARTIFACT_ROOT } from "../../fr-harness-core/test/artifact-root";
import { createExtension } from "../src/index";
import { ctxFor, fakeHost, toolCall } from "./host";
import { makeRepos, type Repos } from "./repos";

let repos: Repos;

beforeEach(() => {
  repos = makeRepos();
});

afterEach(() => {
  repos.restore();
});

/** The gate's answer to `event` in `cwd`. A nested call (one naming its parent bash call, as
 * omp re-emits a tool run inside bash, omp-h1) is preceded by that parent, run in `cwd`. */
async function answerIn(cwd: string, event: unknown): Promise<unknown> {
  const host = fakeHost();
  createExtension({ identify: async () => undefined })(host.api);
  const parent = (event as { parentToolCallId?: unknown }).parentToolCallId;
  if (typeof parent === "string") {
    await host.answer("tool_call", { toolName: "bash", toolCallId: parent, input: { command: "ast_edit" } }, ctxFor(cwd));
  }
  return host.answer("tool_call", event, ctxFor(cwd));
}

const WRITERS = [
  "write.json",
  "edit-sloppy.json",
  "edit-hashline.json",
  "edit-apply_patch.json",
  "edit-apply_patch-add-delete-move.json",
  "edit-replace.json",
  "edit-patch.json",
  "ast_edit-nested-in-bash.json",
];

describe("each captured path-writing tool call", () => {
  for (const name of WRITERS) {
    test(`${name}: blocked in the base clone, with fr's reason`, async () => {
      const answer = (await answerIn(repos.base, toolCall(name))) as { block?: boolean; reason?: string };
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: edit to `.+` blocked — not inside an fr-isolation workspace/);
    });

    test(`${name}: allowed in a valid workspace`, async () => {
      expect(await answerIn(repos.workspace, toolCall(name))).toBeUndefined();
    });
  }

  test("FR_BASE_OK=1 lets a base-clone write through", async () => {
    process.env.FR_BASE_OK = "1";
    expect(await answerIn(repos.base, toolCall("write.json"))).toBeUndefined();
  });

  test("a write outside any fr-enabled repo is allowed", async () => {
    expect(await answerIn(repos.root, toolCall("write.json"))).toBeUndefined();
  });

  test("a read-only tool is never judged", async () => {
    expect(await answerIn(repos.base, { toolName: "read", toolCallId: "t", input: { path: "hello.txt" } })).toBeUndefined();
  });
});

// #2231: omp's `write` also takes addresses that name no file. The ones listed in paths.ts are
// not judged as edits; every other address and every real path still is.
describe("a write to an omp address (#2231)", () => {
  const write = (input: Record<string, unknown>) => ({ toolName: "write", toolCallId: "t", input: { content: "x", ...input } });
  const answered = async (cwd: string, event: unknown) =>
    (await answerIn(cwd, event)) as { block?: boolean; reason?: string } | undefined;
  const messages = [
    "agent://ReleaseFactsReview",
    "agent://Parent.Child-2",
    "agent://all",
    "agent://4242/Reviewer",
    "agent://Reviewer?progress",
    "agent://Reviewer/model",
    "proc://3/kill",
    "proc://dev-server/mode",
  ];
  for (const path of messages) {
    test(`${path}: names no file, so allowed in the base clone`, async () => {
      expect(await answerIn(repos.base, write({ path }))).toBeUndefined();
    });
  }

  const judged = [
    "README.md",
    "./agent://Reviewer",
    "agent:/Reviewer",
    "agent://",
    "agent://../README.md",
    "agent://Reviewer/../../README.md",
    "agent://Reviewer README.md",
    "Agent://Reviewer",
    "proc://3",
    "proc://3/kill/../../README.md",
    "local://notes.md",
    "cfg://edit/mode/save",
    "ssh://localhost/tmp/x",
    "mcp://server/resource",
    "conflict://1",
    "vault://notes.md",
    "file:///tmp/x",
    "frobnicate://x",
  ];
  for (const path of judged) {
    test(`${path}: still refused in the base clone`, async () => {
      const answer = await answered(repos.base, write({ path }));
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: edit to `.+` blocked — not inside an fr-isolation workspace/);
    });
  }

  test("a real base-clone file by its file:// address: still refused", async () => {
    const answer = await answered(repos.base, write({ path: `file://${repos.base}/README.md` }));
    expect(answer?.block).toBe(true);
  });

  test("a call that also names a real base-clone path is judged, from the base clone and from a workspace", async () => {
    for (const input of [
      { path: "agent://Reviewer", paths: [`${repos.base}/README.md`] },
      { path: `${repos.base}/README.md`, target: "agent://Reviewer" },
      { path: "agent://Reviewer", note: `${repos.base}/README.md` },
    ]) {
      for (const cwd of [repos.base, repos.workspace]) {
        expect((await answered(cwd, write(input)))?.block).toBe(true);
      }
    }
  });

  test("an unusable value beside a message address is still unreadable", async () => {
    const answer = await answered(repos.base, write({ path: "agent://Reviewer", target: 42 }));
    expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
  });

  test("only `write`: edit, ast_edit and an unknown tool stay judged", async () => {
    const path = "agent://Reviewer";
    for (const event of [
      { toolName: "edit", toolCallId: "t", input: { path, old_string: "a", new_string: "b" } },
      { toolName: "ast_edit", toolCallId: "t", input: { ops: [{ pat: "a", out: "b" }], paths: [path] } },
      { toolName: "frobnicate", toolCallId: "t", input: { path } },
    ]) {
      expect((await answered(repos.base, event))?.block).toBe(true);
    }
  });
});

// Review finding d-r4: omp takes more spellings of a path than an absolute or a `~/` one. A
// target is judged as omp reads it too, so none of them reaches the base clone from a workspace.
describe("a base-clone path in one of omp's other spellings (d-r4)", () => {
  const spellings: Array<[string, (base: string) => string]> = [
    ["@/abs", (base) => `@${base}/README.md`],
    [":/abs", (base) => `:${base}/README.md`],
    ["file:///abs", (base) => `file://${base}/README.md`],
    ["FILE:///abs, percent-encoded", (base) => `FILE://${base}/READ%4DE.md`],
    ["[/abs#TAG]", (base) => `[${base}/README.md#1A2B]`],
    ["[/abs]", (base) => `[${base}/README.md]`],
    ["[@/abs#TAG] with a trailing space", (base) => `[@${base}/README.md#1A2B] `],
    ["[[/abs]]", (base) => `[[${base}/README.md]]`],
    ["[[/abs#TAG]#TAG]", (base) => `[[${base}/README.md#1A2B]#1A2B]`],
    ['"/abs"', (base) => `"${base}/README.md"`],
    ["'/abs'", (base) => `'${base}/README.md'`],
    ["a leading space", (base) => ` ${base}/README.md`],
    ["~\\x/../", () => "~\\x/../base/README.md"],
    ["@~/", () => "@~/README.md"],
    ["~name", () => "~README.md"],
  ];
  const calls: Array<[string, (path: string) => Record<string, unknown>]> = [
    ["write", (path) => ({ path, content: "x" })],
    ["edit", (path) => ({ path, old_string: "a", new_string: "b" })],
    ["ast_edit", (path) => ({ ops: [{ pat: "a", out: "b" }], paths: [path] })],
  ];
  for (const [toolName, input] of calls) {
    for (const [name, spell] of spellings) {
      test(`${toolName} ${name}: refused from a workspace`, async () => {
        process.env.HOME = repos.base;
        const answer = (await answerIn(repos.workspace, { toolName, toolCallId: "t", input: input(spell(repos.base)) })) as {
          block?: boolean;
        };
        expect(answer?.block).toBe(true);
      });
    }
  }

  test("the same spellings of a workspace file, and names that only look alike, are allowed there", async () => {
    const file = `${repos.workspace}/hello.txt`;
    const names = ["@scope/x.txt", "[id].ts", "a:b.txt", "two words.txt", "a,b;c.txt"];
    for (const path of [`@${file}`, `:${file}`, `[${file}#1A2B]`, `"${file}"`, `file://${file}`, ...names]) {
      for (const [toolName, input] of calls) {
        if (toolName === "ast_edit" && path.startsWith("[")) continue; // a bracket glob, refused there anyway
        expect(await answerIn(repos.workspace, { toolName, toolCallId: "t", input: input(path) })).toBeUndefined();
      }
    }
  });

  const texts: Array<[string, (base: string) => string]> = [
    ['sloppy @@:open "/abs" (d-r7)', (base) => `@@:open "${base}/README.md"\n@@:rep\nx`],
    ["hashline MV /abs (d-r8)", (base) => `[hello.txt#3030]\nMV ${base}/README.md`],
    ['hashline MV "/abs" after an edit (d-r8)', (base) => `[hello.txt#3030]\nPUT 1:\n+bye\nMV "${base}/README.md"`],
    ["hashline MV '/abs' (d-r12)", (base) => `[hello.txt#3030]\nMV '${base}/new.txt'`],
    ["hashline ['/abs'#TAG] (d-r12)", (base) => `['${base}/README.md'#1A2B]\nREM`],
  ];
  for (const [name, text] of texts) {
    test(`edit ${name}: refused from a workspace`, async () => {
      const event = { toolName: "edit", toolCallId: "t", input: { input: text(repos.base) } };
      const answer = (await answerIn(repos.workspace, event)) as { block?: boolean };
      expect(answer?.block).toBe(true);
    });
  }

  test("a hashline move inside the workspace, and MV as text, are allowed", async () => {
    for (const input of [
      "[hello.txt#3030]\nMV bye.txt",
      `[hello.txt#3030]\nPUT 1:\n+MV ${repos.base}/README.md`,
      `@@:open hello.txt\n@@:rep\nMV ${repos.base}/README.md`,
    ]) {
      expect(await answerIn(repos.workspace, { toolName: "edit", toolCallId: "t", input: { input } })).toBeUndefined();
    }
  });

  // d-r10, d-r13: from the base clone (or with no known directory) an absolute workspace path is
  // allowed whatever its name holds, and never read as a list or with its quotes on.
  test("spaced, listed-looking and quoted names of a workspace file are allowed from anywhere", async () => {
    mkdirSync(join(repos.workspace, "my dir"));
    for (const name of ["my file.ts", "a,b.ts", "a;b.ts", "my dir/x.ts"]) writeFileSync(join(repos.workspace, name), "x\n");
    const ws = repos.workspace;
    const names = ["my file.ts", "a,b.ts", "a;b.ts", "my dir", "my dir/x.ts", "my dir/new.ts", "my dir/*.ts"];
    const lists = [
      `${ws}/hello.txt, ${ws}/src/app.js`,
      `${ws}/hello.txt; ${ws}/src; `,
      `${ws}/hello.txt ${ws}/src/app.js`,
      `${ws}/hello.txt;"${ws}/my file.ts"`,
      `${ws}/hello.txt "${ws}/src/app.js"`,
      `${ws}/hello.txt, ${ws}/src/*.js`,
    ];
    const edits = [...names.map((name) => `${ws}/${name}`), ...lists].map((path) => ({
      toolName: "ast_edit",
      toolCallId: "t",
      input: { ops: [{ pat: "a", out: "b" }], paths: [path] },
    }));
    const scripted = {
      toolName: "edit",
      toolCallId: "t",
      input: { input: `[${ws}/hello.txt#1A2B]\nPUT 1:\n+set -e\nmv a.txt b.txt` }, // d-r15: content
    };
    const moves = ['"', "'", ""].map((quote) => ({
      toolName: "edit",
      toolCallId: "t",
      input: { input: `[${repos.workspace}/hello.txt#1A2B]\nMV ${quote}${repos.workspace}/my new.txt${quote}` },
    }));
    // d-r17: an op's pattern and replacement are code, whatever they look like
    const comments = [
      { pat: "// TODO: drop this; see #12", out: "x" },
      { pat: "a", out: "// removed: foo, bar" },
    ].map((op) => ({ toolName: "ast_edit", toolCallId: "t", input: { ops: [op], paths: [`${ws}/hello.txt`] } }));
    for (const event of [...edits, ...moves, scripted, ...comments]) {
      expect(await answerIn(repos.base, event)).toBeUndefined();
      const host = fakeHost();
      createExtension({ identify: async () => undefined })(host.api);
      const orphan = { ...event, parentToolCallId: "toolu_never_seen" }; // no known directory
      expect(await host.answer("tool_call", orphan, ctxFor(repos.base))).toBeUndefined();
    }
  });

  test("the rename of a patch edit is a target (d-r16)", async () => {
    const patch = (rename: string | null) => ({
      toolName: "edit",
      toolCallId: "t",
      input: { path: `${repos.workspace}/hello.txt`, edits: [{ op: "update", rename, diff: "@@\n-hello\n+bye\n" }] },
    });
    const blocked = async (cwd: string, rename: string | null) =>
      ((await answerIn(cwd, patch(rename))) as { block?: boolean } | undefined)?.block ?? false;
    expect(await blocked(repos.base, "bye.txt")).toBe(true);
    expect(await blocked(repos.workspace, `@${repos.base}/bye.txt`)).toBe(true);
    expect(await blocked(repos.base, `${repos.workspace}/bye.txt`)).toBe(false);
    expect(await blocked(repos.workspace, "bye.txt")).toBe(false);
    expect(await blocked(repos.base, null)).toBe(false);
  });

  test("an ast_edit list reaches a base clone whose path has a space (d-r11)", async () => {
    const spaced = join(repos.root, "My Proj");
    execFileSync("cp", ["-R", repos.base, spaced]);
    for (const entry of [`${spaced}/README.md`, `"${spaced}/README.md"`, `${spaced}/*.md`]) {
      const input = { ops: [{ pat: "a", out: "b" }], paths: [`hello.txt;${entry}`] };
      const answer = (await answerIn(repos.workspace, { toolName: "ast_edit", toolCallId: "t", input })) as { block?: boolean };
      expect(answer?.block).toBe(true);
    }
  });

  const lists: Array<[string, (base: string) => string]> = [
    ["w.ts;/abs", (base) => `w.ts;${base}/README.md`],
    ["w.ts,/abs", (base) => `w.ts,${base}/README.md`],
    ["hello.txt /abs", (base) => `hello.txt ${base}/README.md`],
    ["hello.txt:1-2 @/abs", (base) => `hello.txt:1-2 @${base}/README.md`],
    ["hello.txt, /abs hello.txt", (base) => `hello.txt, ${base}/README.md hello.txt`],
    ["w.ts;/abs glob", (base) => `w.ts;${base}/src/*.ts`],
    ["src/*.js;/abs", (base) => `src/*.js;${base}/README.md`],
    ["src/*.js /abs", (base) => `src/*.js ${base}/README.md`],
    ['w.ts; "/abs"', (base) => `w.ts; "${base}/README.md"`],
  ];
  for (const [name, spell] of lists) {
    test(`ast_edit ${name}: every entry of the list is judged (d-r5)`, async () => {
      const input = { ops: [{ pat: "a", out: "b" }], paths: [spell(repos.base)] };
      const answer = (await answerIn(repos.workspace, { toolName: "ast_edit", toolCallId: "t", input })) as { block?: boolean };
      expect(answer?.block).toBe(true);
    });
  }

  test("an ast_edit list of workspace paths is allowed there", async () => {
    const input = { ops: [{ pat: "a", out: "b" }], paths: ["hello.txt; src/app.js, @scope/x.ts"] };
    expect(await answerIn(repos.workspace, { toolName: "ast_edit", toolCallId: "t", input })).toBeUndefined();
  });
});

describe("a write input the gate cannot read fails closed", () => {
  const unreadable = [
    { toolName: "edit", toolCallId: "t", input: { input: "no header at all\n+x" } },
    { toolName: "edit", toolCallId: "t", input: { input: "*** Begin Patch\n*** End Patch\n" } },
    { toolName: "write", toolCallId: "t", input: { content: "x" } },
    { toolName: "ast_edit", toolCallId: "t", input: { ops: [{ pat: "a", out: "b" }] } },
  ];
  for (const event of unreadable) {
    test(`${event.toolName} ${JSON.stringify(event.input).slice(0, 40)}: blocked in the base clone and in a workspace`, async () => {
      for (const cwd of [repos.base, repos.workspace]) {
        const answer = (await answerIn(cwd, event)) as { block?: boolean; reason?: string };
        expect(answer?.block).toBe(true);
        expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
      }
    });
  }

  // Review finding p3-r1: spec R6 blocks an unreadable write input with no cwd condition; the
  // cwd says nothing about where the unread targets are.
  test("outside any repo an unreadable write is blocked too, naming the escape", async () => {
    for (const event of unreadable) {
      const answer = (await answerIn(repos.root, event)) as { block?: boolean; reason?: string };
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
      expect(answer?.reason).toMatch(/FR_BASE_OK=1/);
    }
  });

  test("a strict header naming a base-clone path plus a loose one, from a cwd outside any repo: blocked", async () => {
    const input = { input: `@@:open ${repos.base}/README.md\n@@:rep\nx\n  @@:open other.txt\n@@:rep\ny` };
    const answer = (await answerIn(repos.root, { toolName: "edit", toolCallId: "t", input })) as { block?: boolean };
    expect(answer?.block).toBe(true);
  });

  test("FR_BASE_OK=1 lets an unreadable write through", async () => {
    process.env.FR_BASE_OK = "1";
    expect(await answerIn(repos.root, unreadable[0])).toBeUndefined();
  });

  test("a ctx that throws blocks the write (the gate's own verdict)", async () => {
    const host = fakeHost();
    createExtension({ identify: async () => undefined })(host.api);
    const ctx = ctxFor(repos.workspace);
    Object.defineProperty(ctx, "cwd", {
      get() {
        throw new Error("boom");
      },
    });
    const answer = (await host.answer("tool_call", toolCall("write.json"), ctx)) as { block?: boolean };
    expect(answer?.block).toBe(true);
  });
});

// Review finding sec-1: a second section header written so that a lenient parser would act on
// it but the strict extractor would skip it must make the whole input unreadable, never let a
// gated path ride along with an allowed one. One case per edit mode.
describe("a smuggled second header fails closed (sec-1)", () => {
  const smuggled: Array<[string, Record<string, unknown>]> = [
    ["sloppy, indented @@:open", { input: "@@:open hello.txt\n@@:find\nhello\n@@:rep\nbye\n  @@:open other.txt\n@@:rep\nx" }],
    ["sloppy, @@:OPEN", { input: "@@:open hello.txt\n@@:find\nhello\n@@:rep\nbye\n@@:OPEN other.txt" }],
    ["hashline, indented section", { input: "[hello.txt#3030]\nPUT 1:\n+bye\n [other.txt#1111]\nPUT 1:\n+x", path: "hello.txt", paths: ["hello.txt"] }],
    ["apply_patch, indented header", { input: "*** Begin Patch\n*** Update File: hello.txt\n@@\n-hello\n+bye\n *** Add File: other.txt\n+x\n*** End Patch\n" }],
    ["apply_patch, lower-case header", { input: "*** Begin Patch\n*** Update File: hello.txt\n@@\n-hello\n+bye\n*** add file: other.txt\n+x\n*** End Patch\n" }],
    ["patch, a header inside a diff", { path: "hello.txt", edits: [{ op: "update", diff: "@@\n-hello\n+bye\n*** Update File:  \n" }] }],
    ["patch, an indented header inside a diff", { path: "hello.txt", edits: [{ op: "update", diff: " *** Add File: other.txt\n+x\n" }] }],
  ];
  for (const [name, input] of smuggled) {
    test(`${name}: unreadable, so blocked even in a workspace`, async () => {
      const answer = (await answerIn(repos.workspace, { toolName: "edit", toolCallId: "t", input })) as {
        block?: boolean;
        reason?: string;
      };
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
    });
  }

  test("replace: an extra path-named key is judged too", async () => {
    const input = { path: "hello.txt", old_string: "hello", new_string: "bye", new_path: `${repos.base}/README.md` };
    const answer = (await answerIn(repos.workspace, { toolName: "edit", toolCallId: "t", input })) as { block?: boolean };
    expect(answer?.block).toBe(true);
  });
});

describe("a ~/ path is the home directory (sec-2)", () => {
  test("a write to ~/<file> is judged where ~ points, not under the cwd", async () => {
    process.env.HOME = repos.base;
    const event = { toolName: "write", toolCallId: "t", input: { path: "~/x.txt", content: "x" } };
    const answer = (await answerIn(repos.workspace, event)) as { block?: boolean; reason?: string };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr-isolation: edit to `~\/x.txt` blocked/);
  });

  test("an unknown tool's ~/ string is found as a path", async () => {
    process.env.HOME = repos.base;
    const event = { toolName: "frobnicate", toolCallId: "t", input: { note: "~/x.txt" } };
    const answer = (await answerIn(repos.workspace, event)) as { block?: boolean };
    expect(answer?.block).toBe(true);
  });
});

// Review finding sec-4: a known writer whose path-named field holds a value that is not a usable
// path is refused whole, never judged on its usable siblings alone.
describe("an unusable value under a path-named key fails closed (sec-4)", () => {
  const bad: Array<[string, unknown]> = [
    ["a non-string", 42],
    ["an empty string", ""],
    ["a multi-line string", "hello.txt\nREADME.md"],
    ["an over-long string", "x".repeat(5000)],
    ["a mixed array with one bad entry", ["hello.txt", 7]],
  ];
  const writers: Array<[string, (value: unknown) => Record<string, unknown>]> = [
    ["write", (value) => ({ path: "hello.txt", paths: value, content: "x" })],
    ["edit", (value) => ({ input: "@@:open hello.txt\n@@:rep\nx", path: value, paths: ["hello.txt"] })],
    ["ast_edit", (value) => ({ ops: [{ pat: "a", out: "b" }], paths: ["src/app.js"], target: value })],
  ];
  for (const [tool, shape] of writers) {
    for (const [what, value] of bad) {
      test(`${tool} with ${what}: unreadable, so blocked even in a workspace`, async () => {
        const event = { toolName: tool, toolCallId: "t", input: shape(value) };
        const answer = (await answerIn(repos.workspace, event)) as { block?: boolean; reason?: string };
        expect(answer?.block).toBe(true);
        expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
      });
    }
  }
});

// Review finding p3-r2: a tool run inside bash reaches the gate as its own tool_call, with
// relative paths that mean the PARENT bash call's directory, not the session's.
describe("a nested call is judged where its parent bash runs (p3-r2)", () => {
  const nested = (paths: string[], parent = "toolu_parent") => ({
    toolName: "ast_edit",
    toolCallId: `${parent}:cmd:0`,
    parentToolCallId: parent,
    input: { ops: [{ pat: "a", out: "b" }], paths },
  });
  const bashIn = (cwd: string, command: string, extra: Record<string, unknown> = {}) => ({
    toolName: "bash",
    toolCallId: "toolu_parent",
    input: { command, ...extra },
  });
  type Answer = { block?: boolean; reason?: string } | undefined;

  async function run(steps: Array<[string, unknown]>, cwd: string): Promise<Answer> {
    const host = fakeHost();
    createExtension({ identify: async () => undefined })(host.api);
    let last: unknown;
    for (const [event, payload] of steps) last = await host.answer(event, payload, ctxFor(cwd));
    return last as Answer;
  }

  test("an unknown parent: unreadable, so blocked even in a workspace", async () => {
    const answer = await run([["tool_call", nested(["hello.txt"])]], repos.workspace);
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
  });

  test("a parent in the base clone: relative paths are judged there", async () => {
    const answer = await run(
      [
        ["tool_call", bashIn(repos.base, "ast_edit")],
        ["tool_call", nested(["hello.txt"])],
      ],
      repos.base
    );
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr-isolation: edit to `hello.txt` blocked — not inside/);
  });

  // l-security-r1: omp's model bash takes no `cwd` input (its schema is strict and names none,
  // omp 19.6.1), so one in the input says nothing about where the parent runs.
  test("a parent's `cwd` input naming a workspace does not place it there", async () => {
    const answer = await run(
      [
        ["tool_call", bashIn(repos.base, "ast_edit", { cwd: repos.workspace })],
        ["tool_call", nested(["hello.txt"])],
      ],
      repos.base
    );
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr-isolation: edit to `hello.txt` blocked — not inside/);
  });

  // l-security-r6: omp starts every bash call in the session's directory; a `cd` in an earlier,
  // finished call does not carry over (omp 19.6.1: "[next call: cwd → <session cwd>]"). This pins
  // that the extension makes the same assumption: the next call is placed at ctx.cwd.
  test("a finished call's `cd` does not move the next call", async () => {
    const host = fakeHost();
    createExtension({ identify: async () => undefined })(host.api);
    const first = { toolName: "bash", toolCallId: "toolu_first", input: { command: `cd ${repos.base}` } };
    await host.answer("tool_call", first, ctxFor(repos.workspace));
    await host.answer("tool_result", { ...first }, ctxFor(repos.workspace));
    await host.answer("tool_call", bashIn(repos.workspace, "ast_edit"), ctxFor(repos.workspace));
    expect(await host.answer("tool_call", nested(["hello.txt"]), ctxFor(repos.workspace))).toBeUndefined();
  });

  test("a parent in the workspace: its relative paths are allowed", async () => {
    const answer = await run(
      [
        ["tool_call", bashIn(repos.workspace, "ast_edit")],
        ["tool_call", nested(["hello.txt"])],
      ],
      repos.workspace
    );
    expect(answer).toBeUndefined();
  });

  // sec-7: the parent's directory is known only when its command holds no way to move it.
  const moves = [
    `cd ${"/tmp"} && ast_edit`,
    "pushd x; ast_edit",
    "(cd x; ast_edit)",
    "true;cd x",
    "popd",
    "git -C /x ast_edit",
    "env -C /x ast_edit",
    "make --chdir=/x",
    "make --directory=/x",
    "eval \"$CMD\"",
    "exec ast_edit",
    "sh -c 'cd /x; ast_edit'",
    "bash -c ast_edit",
    "zsh -c ast_edit",
    "c\\d /x && ast_edit",
    '"cd" /x && ast_edit',
    "c'd' /x && ast_edit",
    "echo $(cd /x) && ast_edit",
    "echo `cd /x`; ast_edit",
    "python3 -c 'import os; os.chdir(\"/x\")'",
    "source ./env.sh && ast_edit",
    ". ./env.sh && ast_edit",
    "$GO /x && ast_edit",
    // sec-8: the allowlist refuses every shape it does not name
    "ls $x && ast_edit",
    "ast_edit $(pwd)",
    "git --chdir=x status",
    "true\nast_edit",
    "ls | cat",
    "echo x > y.txt",
    "ast_edit 'console.log($A)' src",
    "a & b",
    // sec-10: only a fixed set of programs may start a simple command
    "env -C /x ast_edit src",
    "sudo ast_edit",
    "make && ast_edit",
    "git -xC /x status && ast_edit",
    "git --chd=/x status && ast_edit",
    "xargs ast_edit",
    "npm run build && ast_edit",
    "A=1 ast_edit",
    "ast_edit && cd",
    "ls && ls cd",
    // sec-11: an option word, or a word bash may expand into one
    "ast_edit *",
    "ast_edit ?x",
    "ast_edit --cwd=/x src/a.ts",
    "ast_edit -C /x src/a.ts",
    "ast_edit --chdir /x",
    "ls -la && ast_edit src/a.ts",
    "ast_edit x=* src/a.ts",
    "ast_edit a=?b",
  ];
  for (const command of moves) {
    test(`a parent that changes directory (${command}): unreadable, so blocked`, async () => {
      const answer = await run(
        [
          ["tool_call", bashIn(repos.workspace, command)],
          ["tool_call", nested(["hello.txt"])],
        ],
        repos.workspace
      );
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
    });
  }

  // sec-8: the shapes the allowlist names are placed at the parent's directory.
  for (const command of ["ast_edit", "ls && ast_edit src/**/*.ts", "ast_edit src/**/*.ts", "ls ./*.ts && ast_edit src/a.ts", "echo start; ast_edit src/app.js a*; ls src", "pwd && ast_edit x@1:y%2+z,w k=v"]) {
    test(`an allowlisted parent (${command}) is placed`, async () => {
      const host = fakeHost();
      createExtension({ identify: async () => undefined })(host.api);
      await host.answer("tool_call", bashIn(repos.workspace, command), ctxFor(repos.workspace));
      expect(await host.answer("tool_call", nested(["hello.txt"]), ctxFor(repos.workspace))).toBeUndefined();
    });
  }

  test("a parent is forgotten once its tool_result arrives", async () => {
    const answer = await run(
      [
        ["tool_call", bashIn(repos.workspace, "ast_edit")],
        ["tool_result", { toolName: "bash", toolCallId: "toolu_parent", input: { command: "ast_edit" } }],
        ["tool_call", nested(["hello.txt"])],
      ],
      repos.workspace
    );
    expect(answer?.block).toBe(true);
  });
});

// #2041's client-live walk: a nested ast_edit whose parent bash line holds options, quotes, `$`,
// `time` or a pipe was blocked as unresolvable even when every path it named was absolute. An
// absolute path means the same file wherever the parent shell runs, so it is judged on its own
// merits; only a relative one needs the parent's directory, and stays blocked without it.
describe("a nested call whose parent cannot be placed: absolute targets are judged (#2041)", () => {
  type Answer = { block?: boolean; reason?: string } | undefined;
  const nestedIn = (paths: string[]) => ({
    toolName: "ast_edit",
    toolCallId: "toolu_walk:cmd:0",
    parentToolCallId: "toolu_walk",
    input: { ops: [{ pat: "add($A, $B)", out: "plus($A, $B)" }], paths },
  });
  // The walk's own command lines, with its scratch directory as `<dir>`.
  const parents = (dir: string) => [
    `ast_edit --ops '[{"pat":"add($A, $B)","out":"plus($A, $B)"}]' --paths ${dir}/src/calc.py`,
    `time ast_edit @${dir}/req-abs.json`,
    `ast_edit @"${dir}/req-abs.json" | cat`,
    "ast_edit @$TMPDIR/omp-walks/req-abs.json",
  ];

  async function nested(cwd: string, parent: string, paths: string[]): Promise<Answer> {
    const host = fakeHost();
    createExtension({ identify: async () => undefined })(host.api);
    await host.answer("tool_call", { toolName: "bash", toolCallId: "toolu_walk", input: { command: parent } }, ctxFor(cwd));
    return (await host.answer("tool_call", nestedIn(paths), ctxFor(cwd))) as Answer;
  }

  test("each walk line, an absolute file in a workspace: allowed", async () => {
    mkdirSync(join(repos.workspace, "src"), { recursive: true });
    for (const parent of parents(repos.workspace)) {
      expect(await nested(repos.base, parent, [join(repos.workspace, "src", "calc.py")])).toBeUndefined();
    }
  });

  test("each walk line, an absolute file in a plain directory: allowed", async () => {
    for (const parent of parents(repos.root)) {
      expect(await nested(repos.workspace, parent, [join(repos.root, "calc.py")])).toBeUndefined();
    }
  });

  test("each walk line, an absolute file in the base clone: blocked with fr's edit reason", async () => {
    for (const parent of parents(repos.base)) {
      const answer = await nested(repos.workspace, parent, [join(repos.base, "hello.txt")]);
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: edit to `.+hello\.txt` blocked — not inside an fr-isolation workspace/);
    }
  });

  test("an absolute directory or glob is judged by its scope: the base clone blocked, a workspace allowed", async () => {
    const parent = parents(repos.workspace)[0];
    for (const paths of [[repos.base], [`${repos.base}/**/*.md`]]) {
      expect((await nested(repos.workspace, parent, paths))?.block).toBe(true);
    }
    expect(await nested(repos.base, parent, [repos.workspace, `${repos.workspace}/**/*.js`])).toBeUndefined();
  });

  test("an absolute path that climbs with `..` or links into the base clone: blocked", async () => {
    const parent = parents(repos.workspace)[0];
    const climbs = `${repos.workspace}/${relative(repos.workspace, join(repos.base, "hello.txt"))}`;
    expect(climbs).toContain("/../");
    symlinkSync(repos.base, join(repos.workspace, "to-base"));
    for (const target of [climbs, join(repos.workspace, "to-base", "hello.txt")]) {
      const answer = await nested(repos.workspace, parent, [target]);
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: edit to `.+` blocked — not inside an fr-isolation workspace/);
    }
  });

  test("an unknown parent with an absolute workspace path: allowed", async () => {
    const host = fakeHost();
    createExtension({ identify: async () => undefined })(host.api);
    const event = { ...nestedIn([join(repos.workspace, "hello.txt")]), parentToolCallId: "toolu_never_seen" };
    expect(await host.answer("tool_call", event, ctxFor(repos.base))).toBeUndefined();
  });

  // Still fail closed: a relative target means the parent's directory, which cannot be told.
  for (const paths of [["src/calc.py"], ["."], ["**/*.py"], ["~/calc.py"]]) {
    test(`a relative target (${paths[0]}) with such a parent: unreadable, blocked in a workspace and in the base clone`, async () => {
      for (const cwd of [repos.workspace, repos.base]) {
        const answer = await nested(cwd, parents(repos.workspace)[0], paths);
        expect(answer?.block).toBe(true);
        expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
      }
    });
  }

  test("one relative target among absolute ones blocks the whole call", async () => {
    const answer = await nested(repos.workspace, parents(repos.workspace)[1], [join(repos.workspace, "a.py"), "b.py"]);
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/^fr-isolation: edit with an unresolvable patch target blocked/);
  });
});

// omp's finalize tools (`resolve`, `reject`) and `propose` write nothing themselves: what
// `resolve` applies was judged when its preview was staged. Their reason text is never a target,
// even one that looks like an absolute path, or a pending preview could never be finalized.
describe("omp's finalize and plan tools are not writers", () => {
  for (const toolName of ["resolve", "reject", "propose"]) {
    test(`${toolName}, top level or nested, with a path-like reason: not judged`, async () => {
      const input = toolName === "propose" ? { title: `${repos.base}/plan` } : { reason: `${repos.base}/README.md was wrong` };
      expect(await answerIn(repos.base, { toolName, toolCallId: "t", input })).toBeUndefined();
      const nestedEvent = { toolName, toolCallId: "toolu_p:cmd:0", parentToolCallId: "toolu_p", input };
      expect(await answerIn(repos.base, nestedEvent)).toBeUndefined();
    });
  }
});

// p3-r2: an ast_edit path that is a directory or a glob reaches every file under it, so it is
// acceptable only inside a valid workspace or a git repo that is not fr-enabled.
describe("an ast_edit directory or glob must lie inside a workspace or a plain repo (p3-r2)", () => {
  const astEdit = (paths: string[]) => ({ toolName: "ast_edit", toolCallId: "t", input: { ops: [{ pat: "a", out: "b" }], paths } });

  const allowed: Array<[string, () => string[], () => string]> = [
    ["the workspace itself (.)", () => ["."], () => repos.workspace],
    ["a glob inside the workspace", () => ["**/*.js"], () => repos.workspace],
    ["an absolute glob inside the workspace", () => [`${repos.workspace}/src/*.js`], () => repos.root],
  ];
  for (const [name, paths, cwd] of allowed) {
    test(`${name}: allowed`, async () => {
      expect(await answerIn(cwd(), astEdit(paths()))).toBeUndefined();
    });
  }

});

describe("an ast_edit directory or glob, more (sec-5, sec-6)", () => {
  const astEdit = (paths: string[]) => ({ toolName: "ast_edit", toolCallId: "t", input: { ops: [{ pat: "a", out: "b" }], paths } });

  // sec-5: a brace or class can spell `..` where no whole segment is `..`.
  // sec-9: the glob part is an allowlist too.
  for (const glob of [
    "src/{..,x}/f",
    "a/[.][.]/b",
    "**/{a,..}/**",
    "src/{.,x}{.,y}/**",
    "src/[!x][!x]/**",
    "src/*..*/f",
    "src/{a,b",
    "src/[.-/]/**",
    "{a,..}/*",
    ".*/x",
    "src/.*/x",
    "a/\\.\\./b/*",
    "a/*\\*",
    "!src/*.ts",
    "src/!(x)/*",
  ]) {
    test(`a glob that may climb (${glob}): blocked`, async () => {
      const answer = (await answerIn(repos.workspace, astEdit([glob]))) as { block?: boolean };
      expect(answer?.block).toBe(true);
    });
  }

  // sec-6: a directory or glob reaches every repo nested under it.
  for (const glob of ["src/**/*.ts", "**/*.js", "src/a?.test.ts", "lib/**/x-y_z.d.ts"]) {
    test(`an allowlisted glob (${glob}) in the workspace: allowed`, async () => {
      expect(await answerIn(repos.workspace, astEdit([glob]))).toBeUndefined();
    });
  }

  test("a workspace subtree that holds a nested fr-enabled clone: blocked", async () => {
    const nested = join(repos.workspace, "vendor", "clone");
    mkdirSync(join(nested, ARTIFACT_ROOT, "plans"), { recursive: true });
    execFileSync("git", ["init", "-q"], { cwd: nested });
    for (const paths of [["."], ["vendor"], ["**/*.md"]]) {
      const answer = (await answerIn(repos.workspace, astEdit(paths))) as { block?: boolean; reason?: string };
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/nested git repository/);
    }
    // a sibling directory that holds no nested repo stays allowed
    mkdirSync(join(repos.workspace, "src"), { recursive: true });
    expect(await answerIn(repos.workspace, astEdit(["src", "src/**/*.js"]))).toBeUndefined();
  });

  test("a plain repo whose subtree holds a base clone: blocked; a clean plain repo: allowed", async () => {
    const plain = join(repos.root, "plain");
    mkdirSync(join(plain, "lib"), { recursive: true });
    execFileSync("git", ["init", "-q"], { cwd: plain });
    expect(await answerIn(repos.root, astEdit([plain, `${plain}/**/*.js`]))).toBeUndefined();
    execFileSync("git", ["clone", "-q", repos.base, join(plain, "lib", "base")]);
    const answer = (await answerIn(repos.root, astEdit([plain]))) as { block?: boolean };
    expect(answer?.block).toBe(true);
  });

  test("a directory linked to one outside the scope: blocked", async () => {
    mkdirSync(join(repos.workspace, "src"), { recursive: true });
    symlinkSync(repos.base, join(repos.workspace, "src", "out"));
    const answer = (await answerIn(repos.workspace, astEdit(["src"]))) as { block?: boolean };
    expect(answer?.block).toBe(true);
  });
});

describe("an ast_edit directory in a plain repo (p3-r2)", () => {
  const astEdit = (paths: string[]) => ({ toolName: "ast_edit", toolCallId: "t", input: { ops: [{ pat: "a", out: "b" }], paths } });

  test("a directory and a glob in a git repo that is not fr-enabled: allowed", async () => {
    const plain = join(repos.root, "plain");
    mkdirSync(plain);
    execFileSync("git", ["init", "-q"], { cwd: plain });
    expect(await answerIn(repos.root, astEdit([plain, `${plain}/**/*.js`]))).toBeUndefined();
  });

  const blocked: Array<[string, () => string[], () => string]> = [
    ["/", () => ["/"], () => repos.workspace],
    ["an ancestor of the base clone", () => [repos.root], () => repos.workspace],
    ["the base clone's toplevel", () => [repos.base], () => repos.workspace],
    ["the base clone as . ", () => ["."], () => repos.base],
    ["a glob over an ancestor of the base clone", () => [`${repos.root}/**/*.md`], () => repos.workspace],
    ["a glob that climbs out with ..", () => ["src/*/../../../../**"], () => repos.workspace],
    ["a glob in the base clone", () => ["*.md"], () => repos.base],
  ];
  for (const [name, paths, cwd] of blocked) {
    test(`${name}: blocked`, async () => {
      const answer = (await answerIn(cwd(), astEdit(paths()))) as { block?: boolean; reason?: string };
      expect(answer?.block).toBe(true);
      expect(answer?.reason).toMatch(/^fr-isolation: /);
    });
  }
});

// Review finding p3-r4: the gate's git calls in one tool_call share the 20 s budget (spec §D).
// A stub git in front of the real one counts its calls and, when asked, is slow.
describe("the write gate's budget (p3-r4)", () => {
  const realGit = Bun.which("git") as string;
  let saved: string | undefined;
  let log: string;
  beforeEach(() => {
    saved = process.env.FR_GIT_CANDIDATES;
    log = join(repos.root, "git-calls.log");
    writeFileSync(log, "");
  });
  afterEach(() => {
    if (saved === undefined) delete process.env.FR_GIT_CANDIDATES;
    else process.env.FR_GIT_CANDIDATES = saved;
  });
  function stubGit(sleep: string): void {
    const stub = join(repos.root, "bin", `git-stub-${sleep}`);
    writeFileSync(stub, `#!/bin/sh\necho x >> '${log}'\nsleep ${sleep}\nexec '${realGit}' "$@"\n`);
    chmodSync(stub, 0o755);
    process.env.FR_GIT_CANDIDATES = stub;
  }
  const calls = () => readFileSync(log, "utf-8").split("\n").filter(Boolean).length;
  const writeOf = (paths: string[]) => ({ toolName: "write", toolCallId: "t", input: { path: paths[0], paths, content: "x" } });

  test("many paths in one directory resolve the marker once", async () => {
    stubGit("0");
    const host = fakeHost();
    createExtension({ identify: async () => undefined })(host.api);
    const ctx = ctxFor(repos.workspace);
    await host.answer("tool_call", writeOf(["a.txt"]), ctx); // warm the core's own caches
    writeFileSync(log, "");
    expect(await host.answer("tool_call", writeOf(["b.txt"]), ctx)).toBeUndefined();
    const one = calls();
    writeFileSync(log, "");
    const many = Array.from({ length: 30 }, (_, i) => `f${i}.txt`);
    expect(await host.answer("tool_call", writeOf(many), ctx)).toBeUndefined();
    expect(calls()).toBe(one);
  });

  test("a slow git that spends the budget blocks the call", async () => {
    stubGit("0.3");
    const host = fakeHost();
    createExtension({ identify: async () => undefined, budgetMs: 500 })(host.api);
    const paths = Array.from({ length: 10 }, (_, i) => `d${i}/x.txt`);
    const answer = (await host.answer("tool_call", writeOf(paths), ctxFor(repos.workspace))) as { block?: boolean; reason?: string };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/budget/);
  });

  test("an ast_edit directory walk that outlasts the budget blocks the call", async () => {
    const host = fakeHost();
    createExtension({ identify: async () => undefined, budgetMs: 0 })(host.api);
    const event = { toolName: "ast_edit", toolCallId: "t", input: { ops: [{ pat: "a", out: "b" }], paths: ["."] } };
    const answer = (await host.answer("tool_call", event, ctxFor(repos.workspace))) as { block?: boolean; reason?: string };
    expect(answer?.block).toBe(true);
    expect(answer?.reason).toMatch(/budget/);
  });
});
