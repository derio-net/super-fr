// The ancestor walk (spec 2026-12-01-opencode-child-guard R4-R6).
import { beforeEach, describe, expect, test } from "bun:test";

import { createSessionAncestry, sharedSessionParents } from "../src/session";

type Tree = Record<string, string | undefined>;

function fakeSession(tree: Tree) {
  const calls: string[] = [];
  return {
    calls,
    get: async ({ sessionID }: { sessionID: string }) => {
      calls.push(sessionID);
      if (!(sessionID in tree)) throw new Error("unknown");
      return { id: sessionID, parentID: tree[sessionID] };
    },
  };
}

beforeEach(() => sharedSessionParents().clear());

describe("createSessionAncestry", () => {
  test("walks parent first to the root", async () => {
    const walk = createSessionAncestry({ session: fakeSession({ c: "p", p: "g", g: undefined }) });
    expect(await walk("c")).toEqual({ ancestors: ["p", "g"], complete: true });
  });

  test("a root has no ancestors and is complete", async () => {
    const walk = createSessionAncestry({ session: fakeSession({ r: undefined }) });
    expect(await walk("r")).toEqual({ ancestors: [], complete: true });
  });

  test("a chain whose 16th ancestor is an unlooked-up root is complete (p1-r3)", async () => {
    const tree: Tree = {};
    for (let i = 0; i < 16; i += 1) tree[`s${i}`] = `s${i + 1}`;
    tree.s16 = undefined;
    const walk = createSessionAncestry({ session: fakeSession(tree) });
    const out = await walk("s0");
    expect(out.ancestors.length).toBe(16);
    expect(out.complete).toBe(true);
  });

  test("stops at 16 hops, incomplete", async () => {
    const tree: Tree = {};
    for (let i = 0; i < 40; i += 1) tree[`s${i}`] = `s${i + 1}`;
    const walk = createSessionAncestry({ session: fakeSession(tree) });
    const out = await walk("s0");
    expect(out.ancestors.length).toBe(16);
    expect(out.complete).toBe(false);
    expect(out.stopped).toBe("cap");
  });

  test("stops on a cycle, incomplete", async () => {
    const walk = createSessionAncestry({ session: fakeSession({ c: "p", p: "c" }) });
    expect(await walk("c")).toEqual({ ancestors: ["p"], complete: false, stopped: "cycle" });
  });

  test("a rejected lookup ends the walk with what was found", async () => {
    const walk = createSessionAncestry({ session: fakeSession({ c: "p" }) });
    expect(await walk("c")).toEqual({ ancestors: ["p"], complete: false, stopped: "lookup" });
  });

  test("a timed-out lookup ends the walk and never rejects", async () => {
    const session = { get: () => new Promise(() => undefined) };
    const walk = createSessionAncestry({ session, timeoutMs: 20 });
    expect(await walk("c")).toEqual({ ancestors: [], complete: false, stopped: "lookup" });
  });

  test("a late rejection is swallowed", async () => {
    const session = { get: () => new Promise((_, reject) => setTimeout(() => reject(new Error("late")), 40)) };
    const walk = createSessionAncestry({ session, timeoutMs: 10 });
    expect(await walk("c")).toEqual({ ancestors: [], complete: false, stopped: "lookup" });
    await new Promise((r) => setTimeout(r, 60));
  });

  test("non-object and foreign-id answers fail the lookup", async () => {
    for (const answer of [null, "x", 3, { id: "other", parentID: "z" }]) {
      sharedSessionParents().clear();
      const walk = createSessionAncestry({ session: { get: async () => answer } });
      expect(await walk("c")).toEqual({ ancestors: [], complete: false, stopped: "lookup" });
    }
  });

  test("a missing get is incomplete, not a throw", async () => {
    const walk = createSessionAncestry({ session: {} });
    expect(await walk("c")).toEqual({ ancestors: [], complete: false, stopped: "lookup" });
  });

  test("answered links are cached and shared across instances", async () => {
    const session = fakeSession({ c: "p", p: undefined });
    await createSessionAncestry({ session })("c");
    expect(session.calls).toEqual(["c", "p"]);
    const again = await createSessionAncestry({ session })("c");
    expect(again).toEqual({ ancestors: ["p"], complete: true });
    expect(session.calls).toEqual(["c", "p"]);
    expect(sharedSessionParents().get("c")).toBe("p");
    expect(sharedSessionParents().get("p")).toBe("");
  });

  test("a failed lookup is not cached", async () => {
    const session = fakeSession({});
    const walk = createSessionAncestry({ session });
    await walk("c");
    await walk("c");
    expect(session.calls).toEqual(["c", "c"]);
    expect(sharedSessionParents().has("c")).toBe(false);
  });
});
