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

  test("outside an fr-enabled repo an unreadable write is allowed", async () => {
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
