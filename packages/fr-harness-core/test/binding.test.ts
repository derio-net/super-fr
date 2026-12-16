// The session index read the way fr-run-idle-guard.sh reads it (super-fr#2041): `worktree`
// alone, only while it is a directory; everything else is no binding.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { boundWorktree, indexableSession, sessionsDir } from "../src/binding";

let root: string;
let sessions: string;
let worktree: string;

beforeEach(() => {
  root = mkdtempSync(join(tmpdir(), "fr-binding-"));
  sessions = join(root, "sessions");
  worktree = join(root, "worktree");
  mkdirSync(sessions);
  mkdirSync(worktree);
});

afterEach(() => {
  rmSync(root, { recursive: true, force: true });
});

const env = (): NodeJS.ProcessEnv => ({ FR_SESSIONS_DIR: sessions });
const index = (sid: string, body: unknown) =>
  writeFileSync(join(sessions, `${sid}.json`), typeof body === "string" ? body : JSON.stringify(body));

describe("boundWorktree", () => {
  test("the index's worktree, as fr writes it", () => {
    // The shape fr.isolation.sessions._write_index writes (and the gh#2041 walk's omp session held).
    index("01a27e0b-c8c2-73c6-837f-095c07bcc711", {
      session_id: "01a27e0b-c8c2-73c6-837f-095c07bcc711",
      harness: "omp",
      repo_root: "/work/fixture",
      branch: "feat/calc-subtract",
      worktree,
      profile: "host",
      attached_at: "2026-12-16T09:56:50.228892+00:00",
    });
    expect(boundWorktree("01a27e0b-c8c2-73c6-837f-095c07bcc711", env())).toBe(worktree);
  });

  test("no index, no binding", () => {
    expect(boundWorktree("nobody", env())).toBeUndefined();
  });

  test("a worktree that is gone, or not a directory, is no binding", () => {
    index("gone", { worktree: join(root, "reaped") });
    expect(boundWorktree("gone", env())).toBeUndefined();
    writeFileSync(join(root, "a-file"), "x");
    index("file", { worktree: join(root, "a-file") });
    expect(boundWorktree("file", env())).toBeUndefined();
  });

  test("a malformed index is no binding", () => {
    for (const [sid, body] of [
      ["garbage", "{not json"],
      ["list", "[]"],
      ["null", "null"],
      ["number", { worktree: 7 }],
      ["empty", { worktree: "" }],
      ["missing", { branch: "feat/x" }],
    ] as const) {
      index(sid, body);
      expect(boundWorktree(sid, env())).toBeUndefined();
    }
  });

  test("a session id that is not one file of the index is never read", () => {
    mkdirSync(join(sessions, "sub"));
    writeFileSync(join(sessions, "sub", "x.json"), JSON.stringify({ worktree }));
    for (const sid of ["", ".", "..", "sub/x", "../sessions/sub/x"]) {
      expect(indexableSession(sid)).toBe(false);
      expect(boundWorktree(sid, env())).toBeUndefined();
    }
  });

  test("the index lives under HOME unless FR_SESSIONS_DIR says otherwise", () => {
    expect(sessionsDir({ HOME: "/home/u" })).toBe(join("/home/u", ".cache", "fr", "sessions"));
    expect(sessionsDir({ HOME: "/home/u", FR_SESSIONS_DIR: "/elsewhere" })).toBe("/elsewhere");
    expect(sessionsDir({})).toBeUndefined();
    expect(boundWorktree("x", {})).toBeUndefined();
  });
});
