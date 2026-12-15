// The write gate on omp (spec 2026-12-15-omp-harness R6, §D): every path-writing tool call,
// in each wire shape phase 1 captured (tests/fixtures/omp/tool_call/), is blocked with fr's
// reason in an fr-enabled base clone with no marker and allowed in a valid workspace; a write
// input whose targets cannot all be read is blocked (fail closed).
import { afterEach, beforeEach, describe, expect, test } from "bun:test";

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

async function answerIn(cwd: string, event: unknown): Promise<unknown> {
  const host = fakeHost();
  createExtension({ identify: async () => undefined })(host.api);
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
