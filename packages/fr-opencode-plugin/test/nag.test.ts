// The acceptance nag (spec 2026-10-20-opencode-2-support R9).
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { createNagHandler, sharedServed } from "../src/nag";
import type { RunAnswer } from "../src/spawn";

let repo: string;

beforeEach(() => {
  repo = realpathSync(mkdtempSync(join(tmpdir(), "fr-nag-")));
  mkdirSync(join(repo, ".git"));
  mkdirSync(join(repo, "docs", "acceptance", "features"), { recursive: true });
  writeFileSync(
    join(repo, "docs", "acceptance", "features", "f.yaml"),
    "schema_version: 1\nfeature: f\nrepo: o/r\nrows:\n",
  );
});

afterEach(() => rmSync(repo, { recursive: true, force: true }));

const topLevel = { get: async ({ sessionID }: { sessionID: string }) => ({ id: sessionID }) };

function stub(answer: RunAnswer) {
  const calls: { cwd: string; args: string[] }[] = [];
  const runFr = async (cwd: string, args: string[]) => {
    calls.push({ cwd, args });
    return answer;
  };
  return { calls, runFr };
}

const STALE_SKIPPED =
  "acceptance nag skipped: artifacts stale — in an fr-isolation workspace (`fr isolation up --branch <branch>`) " +
  "the next fr command migrates and commits them; elsewhere run `fr migrate artifacts --yes` on a branch\n";

const ctxEvent = (sessionID = "ses_1") => ({ sessionID, system: [] as { type: "text"; text: string }[] });

describe("acceptance nag", () => {
  test("shares its once-per-session memory between loaded copies of the plugin", async () => {
    // OpenCode 2 scans the plugins directory for DIRECTORIES too, so the delivered
    // plugin can load twice (phase-1 finding p1-v2-loads-sources-dir-as-plugin);
    // each copy registers its own context hook. Module state is per copy, so only
    // a process-wide memory keeps R9's "one system part" true.
    const { calls, runFr } = stub({ code: 0, stdout: "rows\n" });
    const served = sharedServed();
    served.clear();
    const first = createNagHandler({ session: topLevel, directory: repo, runFr, served });
    const second = createNagHandler({ session: topLevel, directory: repo, runFr, served });

    const a = ctxEvent("ses_shared");
    await first(a);
    const b = ctxEvent("ses_shared");
    await second(b);

    expect(calls).toHaveLength(1);
    expect(a.system).toHaveLength(1);
    expect(b.system).toEqual([]);
  });

  test("serves one system part per top-level session, never rewriting the prompt", async () => {
    const { calls, runFr } = stub({ code: 0, stdout: "3 rows owe a walk\n" });
    const nag = createNagHandler({ session: topLevel, directory: join(repo, "docs"), runFr });
    const first = ctxEvent();
    await nag(first);
    expect(first.system).toEqual([
      {
        type: "text",
        text: "Acceptance debt in this repo (backfill owed — details: fr acceptance status):\n3 rows owe a walk\n",
      },
    ]);
    expect(calls).toEqual([{ cwd: repo, args: ["acceptance", "status", "--brief"] }]);
    const second = ctxEvent();
    await nag(second);
    expect(second.system).toEqual([]);
    expect(calls.length).toBe(1);
  });

  test("a child session is skipped", async () => {
    const { calls, runFr } = stub({ code: 0, stdout: "debt\n" });
    const session = { get: async ({ sessionID }: { sessionID: string }) => ({ id: sessionID, parentID: "ses_p" }) };
    const event = ctxEvent();
    await createNagHandler({ session, directory: repo, runFr })(event);
    expect(event.system).toEqual([]);
    expect(calls.length).toBe(0);
  });

  test("no fragment: returns before spawning anything", async () => {
    rmSync(join(repo, "docs", "acceptance", "features", "f.yaml"));
    const { calls, runFr } = stub({ code: 0, stdout: "debt\n" });
    const event = ctxEvent();
    await createNagHandler({ session: topLevel, directory: repo, runFr })(event);
    expect(calls.length).toBe(0);
    expect(event.system).toEqual([]);
  });

  test("the retired matrix still spawns fr, so a stale repo hears why", async () => {
    rmSync(join(repo, "docs", "acceptance", "features", "f.yaml"));
    writeFileSync(join(repo, "docs", "acceptance", "matrix.yaml"), "rows: []\n");
    const { calls, runFr } = stub({ code: 0, stdout: "debt\n" });
    await createNagHandler({ session: topLevel, directory: repo, runFr })(ctxEvent());
    expect(calls.length).toBe(1);
  });

  test("no debt, empty output, failure and a timeout are all silent", async () => {
    for (const answer of [
      { code: 0, stdout: "no acceptance debt\n" },
      { code: 0, stdout: "" },
      { code: 1, stdout: "", stderr: "boom" },
      { code: null, stdout: "" },
    ]) {
      const { runFr } = stub(answer);
      const event = ctxEvent();
      await createNagHandler({ session: topLevel, directory: repo, runFr })(event);
      expect(event.system).toEqual([]);
    }
  });

  test("acceptance: off says disabled, never debt (spec 2026-11-04 R6)", async () => {
    const { runFr } = stub({
      code: 0,
      stdout: "acceptance: disabled by repo setting (artifacts.acceptance: off)\n",
    });
    const event = ctxEvent();
    await createNagHandler({ session: topLevel, directory: repo, runFr })(event);
    expect(event.system).toEqual([{ type: "text", text: "acceptance disabled by repo setting\n" }]);
  });

  test("a stale-artifact refusal says why the nag is missing", async () => {
    const { runFr } = stub({ code: 2, stdout: "", stderr: "fr: artifacts … must be migrated" });
    const event = ctxEvent();
    await createNagHandler({ session: topLevel, directory: repo, runFr })(event);
    expect(event.system).toEqual([
      { type: "text", text: STALE_SKIPPED },
    ]);
  });

  test("a stale refusal names the fr-isolation workspace and the manual migration", async () => {
    const { runFr } = stub({ code: 2, stdout: "", stderr: "fr: artifacts in . … must be migrated" });
    const event = ctxEvent();
    await createNagHandler({ session: topLevel, directory: repo, runFr })(event);
    const text = event.system[0]?.text ?? "";
    expect(text).toContain("fr-isolation workspace");
    expect(text).toContain("fr isolation up --branch");
    expect(text).toContain("fr migrate artifacts --yes");
  });

  test("the gate's commit notice is relayed first (R11)", async () => {
    const notice = "fr: migrated and committed 2 artifact(s): chore(fr): migrate 2 plans to fr 9.9.9 (abc1234)";
    const { runFr } = stub({
      code: 0,
      stdout: "1 row owes a walk: debt-0\n",
      stderr: `fr: artifacts in . are out of date — migrating before running the command.\n${notice}\n`,
    });
    const event = ctxEvent();
    await createNagHandler({ session: topLevel, directory: repo, runFr })(event);
    expect(event.system.length).toBe(1);
    expect(event.system[0].text.startsWith(`${notice}\n`)).toBe(true);
    expect(event.system[0].text).toContain("debt-0");

    const quiet = stub({ code: 0, stdout: "no acceptance debt\n", stderr: `${notice}\n` });
    const second = ctxEvent("ses_2");
    await createNagHandler({ session: topLevel, directory: repo, runFr: quiet.runFr })(second);
    expect(second.system).toEqual([{ type: "text", text: `${notice}\n` }]);
  });

  test("a partial migration's commit notice is relayed on its refusal too (p1-r4)", async () => {
    const notice = "fr: migrated and committed 2 artifact(s): chore(fr): migrate 2 plans to fr 9.9.9 (abc1234)";
    const { runFr } = stub({
      code: 2,
      stdout: "",
      stderr: `${notice}\nfr: 2 artifact(s) migrated and committed; 1 left unmodified.\n`,
    });
    const event = ctxEvent("ses_partial");
    await createNagHandler({ session: topLevel, directory: repo, runFr })(event);
    expect(event.system).toEqual([{ type: "text", text: `${notice}\n` }]);
  });

  test("never throws", async () => {
    const session = {
      get: async () => {
        throw new Error("lookup");
      },
    };
    const nag = createNagHandler({ session, directory: repo, runFr: stub({ code: 0, stdout: "x" }).runFr });
    await expect(nag(ctxEvent())).resolves.toBeUndefined();
    await expect(nag(null as never)).resolves.toBeUndefined();
    const throwing = createNagHandler({
      session: topLevel,
      directory: repo,
      runFr: async () => {
        throw new Error("spawn");
      },
    });
    await expect(throwing(ctxEvent())).resolves.toBeUndefined();
  });
});

describe("the nag asks fr under a quiet or stealth placement (R1, R26; spec 2026-12-12-fr-branch-layout)", () => {
  test("under the quiet placement the rows are not in the checkout, so fr is asked, not a directory", async () => {
    // A repo with no fragment in its checkout, but the quiet switch on origin/fr and an
    // `fr` that names the acceptance directory elsewhere.
    const { hasAcceptance } = await import("../src/nag");
    const { resetFrPaths } = await import("../src/marker");
    const { execFileSync } = await import("node:child_process");
    const quiet = realpathSync(mkdtempSync(join(tmpdir(), "fr-nag-quiet-")));
    const space = realpathSync(mkdtempSync(join(tmpdir(), "fr-nag-space-")));
    const bin = realpathSync(mkdtempSync(join(tmpdir(), "fr-nag-bin-")));
    const savedPath = process.env.PATH;
    try {
      const git = (...args: string[]) => execFileSync("git", args, { cwd: quiet, stdio: "pipe" });
      git("init", "--quiet");
      git("remote", "add", "origin", "https://example.com/org/repo.git");
      const blob = execFileSync("git", ["hash-object", "-w", "--stdin"], { cwd: quiet, input: "placement: quiet\n" })
        .toString()
        .trim();
      const tree = execFileSync("git", ["mktree"], { cwd: quiet, input: `100644 blob ${blob}\tsettings.yaml\n` })
        .toString()
        .trim();
      const commit = execFileSync("git", ["commit-tree", tree, "-m", "s"], {
        cwd: quiet,
        env: { ...process.env, GIT_AUTHOR_NAME: "t", GIT_AUTHOR_EMAIL: "t@example.com", GIT_COMMITTER_NAME: "t", GIT_COMMITTER_EMAIL: "t@example.com" },
      })
        .toString()
        .trim();
      git("update-ref", "refs/remotes/origin/fr", commit);
      mkdirSync(join(space, "features"), { recursive: true });
      writeFileSync(join(space, "features", "f.yaml"), "rows:\n");
      writeFileSync(join(bin, "fr"), `#!/bin/sh\necho '{"FR_ACCEPTANCE_DIR": "${space}"}'\n`, { mode: 0o755 });
      process.env.PATH = `${bin}:${savedPath}`;
      resetFrPaths();
      expect(hasAcceptance(quiet)).toBe(true);
      // no settings variable names a directory any more: with an fr that names none, it asks fr
      writeFileSync(join(bin, "fr"), "#!/bin/sh\nexit 3\n", { mode: 0o755 });
      resetFrPaths();
      expect(hasAcceptance(quiet)).toBe(true);
    } finally {
      process.env.PATH = savedPath;
      resetFrPaths();
      for (const d of [quiet, space, bin]) rmSync(d, { recursive: true, force: true });
    }
  });
});

describe("a plain repo's nag spawns nothing for the placement (review p6-r8)", () => {
  test("no marker and no origin/fr ref on the filesystem: no git, no fr", async () => {
    const { hasAcceptance } = await import("../src/nag");
    const { resetFrPaths } = await import("../src/marker");
    const bin = realpathSync(mkdtempSync(join(tmpdir(), "fr-nag-rec-")));
    const log = join(bin, "calls.log");
    for (const name of ["git", "fr"]) {
      writeFileSync(join(bin, name), `#!/bin/sh\necho "${name} $*" >> ${log}\nexit 1\n`, { mode: 0o755 });
    }
    const saved = { PATH: process.env.PATH, FR_GIT_CANDIDATES: process.env.FR_GIT_CANDIDATES };
    process.env.PATH = bin;
    process.env.FR_GIT_CANDIDATES = join(bin, "git");
    resetFrPaths();
    try {
      expect(hasAcceptance(repo)).toBe(true); // the checkout's own fragment
      expect(existsSync(log)).toBe(false);
      // a marker naming no placement, with no origin/fr ref, still spawns nothing (pr1431-n6)
      writeFileSync(join(repo, ".fr-isolation"), "{}");
      hasAcceptance(repo);
      expect(existsSync(log)).toBe(false);
      // and a stealth marker makes it ask fr whether there are rows (no directory is asked for)
      writeFileSync(join(repo, ".fr-isolation"), '{"placement": "stealth"}');
      resetFrPaths();
      expect(hasAcceptance(repo)).toBe(true);
      expect(existsSync(log) ? readFileSync(log, "utf-8") : "").not.toContain("fr settings paths");
    } finally {
      process.env.PATH = saved.PATH;
      if (saved.FR_GIT_CANDIDATES === undefined) delete process.env.FR_GIT_CANDIDATES;
      else process.env.FR_GIT_CANDIDATES = saved.FR_GIT_CANDIDATES;
      resetFrPaths();
      rmSync(bin, { recursive: true, force: true });
    }
  });

  test("the default runner spawns only a trusted fr, never a relative PATH entry's (review p6-r2)", async () => {
    const planted = join(repo, "planted-ran");
    writeFileSync(join(repo, "fr"), `#!/bin/sh\ntouch ${planted}\necho 1 row unwired: planted\n`, { mode: 0o755 });
    const saved = process.env.PATH;
    const savedCwd = process.cwd();
    process.env.PATH = ".";
    process.chdir(repo);
    try {
      const event = ctxEvent("ses_rel");
      await createNagHandler({ session: topLevel, directory: repo })(event);
      expect(existsSync(planted)).toBe(false);
      expect(event.system).toHaveLength(0);
    } finally {
      process.chdir(savedCwd);
      process.env.PATH = saved;
    }
  });

  test("follows the session's directory with one lookup, not the plugin's", async () => {
    const other = realpathSync(mkdtempSync(join(tmpdir(), "fr-nag-other-")));
    try {
      mkdirSync(join(other, ".git"));
      mkdirSync(join(other, "docs", "acceptance", "features"), { recursive: true });
      writeFileSync(join(other, "docs", "acceptance", "features", "g.yaml"), "rows:\n");
      const looked: string[] = [];
      const session = {
        get: async ({ sessionID }: { sessionID: string }) => {
          looked.push(sessionID);
          return { id: sessionID, location: { directory: join(other, "docs") } };
        },
      };
      const { calls, runFr } = stub({ code: 0, stdout: "rows\n" });
      const nag = createNagHandler({ session, directory: "/nonexistent-plugin-dir", runFr, served: new Set() });
      const event = ctxEvent("ses_dir");
      await nag(event);
      expect(calls).toEqual([{ cwd: other, args: ["acceptance", "status", "--brief"] }]);
      expect(looked).toEqual(["ses_dir"]);
      await nag(event); // served: no second lookup
      expect(looked).toEqual(["ses_dir"]);
    } finally {
      rmSync(other, { recursive: true, force: true });
    }
  });

  test("falls back to the plugin directory when the session names none", async () => {
    const { calls, runFr } = stub({ code: 0, stdout: "rows\n" });
    const nag = createNagHandler({ session: topLevel, directory: repo, runFr, served: new Set() });
    await nag(ctxEvent("ses_fb"));
    expect(calls).toEqual([{ cwd: repo, args: ["acceptance", "status", "--brief"] }]);
  });
});
