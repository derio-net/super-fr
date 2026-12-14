// Unit tests for the extracted marker-resolution logic (src/marker.ts),
// isolated from the tool.execute.before wiring in index.test.ts.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

import { resolveMarker } from "../src/marker";

function sh(cmd: string, args: string[], cwd: string): void {
  execFileSync(cmd, args, { cwd, stdio: "pipe" });
}

let repo: string;
let savedK8s: string | undefined;

beforeEach(() => {
  // The `external` branch keys off live container evidence; on the host test
  // runner /.dockerenv and /run/.containerenv are absent, so
  // KUBERNETES_SERVICE_HOST is the controllable evidence. Isolate it per test.
  savedK8s = process.env.KUBERNETES_SERVICE_HOST;
  delete process.env.KUBERNETES_SERVICE_HOST;
  repo = mkdtempSync(join(tmpdir(), "fr-opencode-marker-test-"));
  sh("git", ["init", "--quiet"], repo);
  sh("git", ["config", "user.email", "test@example.com"], repo);
  sh("git", ["config", "user.name", "Test"], repo);
  writeFileSync(join(repo, "README.md"), "placeholder\n");
  sh("git", ["add", "."], repo);
  sh("git", ["commit", "--quiet", "-m", "init"], repo);
});

afterEach(() => {
  if (savedK8s === undefined) delete process.env.KUBERNETES_SERVICE_HOST;
  else process.env.KUBERNETES_SERVICE_HOST = savedK8s;
  rmSync(repo, { recursive: true, force: true });
});

describe("resolveMarker", () => {
  test("frEnabled is false with no devcontainer profile or plans dir", () => {
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.frEnabled).toBe(false);
  });

  test("frEnabled is true when a devcontainer profile exists", () => {
    mkdirSync(join(repo, ".devcontainer", "dev"), { recursive: true });
    writeFileSync(join(repo, ".devcontainer", "dev", "devcontainer.json"), "{}\n");
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.frEnabled).toBe(true);
    expect(result.hasValidMarker).toBe(false);
  });

  test(`frEnabled is true when only ${ARTIFACT_ROOT}/implemented/plans exists`, () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "implemented", "plans", "x"), { recursive: true });
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.frEnabled).toBe(true);
  });

  test(`frEnabled is true when only the legacy ${ARTIFACT_ROOT}/archived-plans exists`, () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "archived-plans", "x"), { recursive: true });
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.frEnabled).toBe(true);
  });

  // Spec 2026-12-09-quiet-cutover R48: either root makes a repo fr-enabled, for good.
  for (const rel of ["plans", "implemented/plans", "archived-plans"].flatMap((below) =>
    [ARTIFACT_ROOT, OLD_ARTIFACT_ROOT].map((root) => `${root}/${below}`),
  )) {
    test(`frEnabled is true when only ${rel} exists`, () => {
      mkdirSync(join(repo, rel, "x"), { recursive: true });
      expect(resolveMarker(join(repo, "README.md")).frEnabled).toBe(true);
    });
  }

  test(`frEnabled is true when a ${ARTIFACT_ROOT}/plans dir exists`, () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.frEnabled).toBe(true);
  });

  test("a marker with mode != worktree is never valid", () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    writeFileSync(
      join(repo, ".fr-isolation"),
      JSON.stringify({ toplevel: repo, mode: "devcontainer" })
    );
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.hasValidMarker).toBe(false);
  });

  test("a linked-worktree marker carrying fr's `target` key stays valid (p2-r20)", () => {
    const wt = mkdtempSync(join(tmpdir(), "fr-opencode-marker-wt-"));
    rmSync(wt, { recursive: true, force: true });
    sh("git", ["worktree", "add", "--quiet", "-b", "feat/target", wt], repo);
    try {
      mkdirSync(join(wt, ARTIFACT_ROOT, "plans"), { recursive: true });
      const top = execFileSync("git", ["rev-parse", "--show-toplevel"], { cwd: wt })
        .toString()
        .trim();
      writeFileSync(
        join(wt, ".fr-isolation"),
        JSON.stringify({ toplevel: top, branch: "feat/target", mode: "worktree", target: "worktree" })
      );
      expect(resolveMarker(join(wt, "README.md")).hasValidMarker).toBe(true);
    } finally {
      rmSync(wt, { recursive: true, force: true });
    }
  });

  test("a marker recorded for a different toplevel is never valid", () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    writeFileSync(
      join(repo, ".fr-isolation"),
      JSON.stringify({ toplevel: "/some/other/path", mode: "worktree" })
    );
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.hasValidMarker).toBe(false);
  });

  test("a marker in the primary working tree (not a linked worktree) is never valid", () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    // Recorded toplevel matches, mode is "worktree", but this IS the primary
    // clone — git-common-dir == git-dir, so it must still fail closed.
    writeFileSync(
      join(repo, ".fr-isolation"),
      JSON.stringify({ toplevel: repo, mode: "worktree" })
    );
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.hasValidMarker).toBe(false);
  });

  test("an external marker with container evidence (KUBERNETES_SERVICE_HOST) is valid", () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    // external mode needs no linked-worktree; the primary clone is fine so long
    // as the toplevel matches AND live container evidence is present.
    writeFileSync(
      join(repo, ".fr-isolation"),
      JSON.stringify({ toplevel: repo, mode: "external" })
    );
    process.env.KUBERNETES_SERVICE_HOST = "10.0.0.1";
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.hasValidMarker).toBe(true);
  });

  test("an external marker with no container evidence is never valid", () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    // No KUBERNETES_SERVICE_HOST, and /.dockerenv and /run/.containerenv are
    // absent on the host runner — a marker forged on a bare host fails closed.
    writeFileSync(
      join(repo, ".fr-isolation"),
      JSON.stringify({ toplevel: repo, mode: "external" })
    );
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.hasValidMarker).toBe(false);
  });

  test("an external marker recorded for a different toplevel is never valid even with evidence", () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    writeFileSync(
      join(repo, ".fr-isolation"),
      JSON.stringify({ toplevel: "/some/other/path", mode: "external" })
    );
    process.env.KUBERNETES_SERVICE_HOST = "10.0.0.1";
    const result = resolveMarker(join(repo, "README.md"));
    expect(result.hasValidMarker).toBe(false);
  });

  test("a worktree marker whose HEAD drifted to another branch is invalid and names both (gh#553)", () => {
    const wt = mkdtempSync(join(tmpdir(), "fr-opencode-marker-wt-"));
    rmSync(wt, { recursive: true, force: true });
    sh("git", ["worktree", "add", "--quiet", "-b", "feat/target", wt], repo);
    try {
      mkdirSync(join(wt, ARTIFACT_ROOT, "plans"), { recursive: true });
      const top = execFileSync("git", ["rev-parse", "--show-toplevel"], { cwd: wt })
        .toString()
        .trim();
      writeFileSync(
        join(wt, ".fr-isolation"),
        JSON.stringify({ toplevel: top, branch: "feat/target", mode: "worktree" })
      );
      sh("git", ["checkout", "--quiet", "-b", "chore/elsewhere"], wt);
      const result = resolveMarker(join(wt, "README.md"));
      expect(result.hasValidMarker).toBe(false);
      expect(result.drift).toEqual({ marker: "feat/target", head: "chore/elsewhere" });

      sh("git", ["checkout", "--quiet", "--detach"], wt); // mid-rebase shape: not drift
      expect(resolveMarker(join(wt, "README.md")).hasValidMarker).toBe(true);
    } finally {
      rmSync(wt, { recursive: true, force: true });
    }
  });
});

// gh#1221: with git unreachable there is no toplevel, so there is no verdict
// at all — `toplevel: null`, `frEnabled: false`. The caller allows; that is the
// bash guard's documented posture, and the plugin says so at load (setup's one
// warning) rather than letting an allow read as a decision.
describe("fail-open when git is unreachable (gh#1221)", () => {
  test("no toplevel, no fr-enabled answer, no marker", () => {
    mkdirSync(join(repo, ".devcontainer", "dev"), { recursive: true });
    writeFileSync(join(repo, ".devcontainer", "dev", "devcontainer.json"), "{}\n");
    const savedPath = process.env.PATH;
    const savedCandidates = process.env.FR_GIT_CANDIDATES;
    const empty = mkdtempSync(join(tmpdir(), "fr-opencode-nogit-"));
    try {
      process.env.PATH = empty;
      process.env.FR_GIT_CANDIDATES = join(empty, "no-such-git");
      expect(resolveMarker(join(repo, "README.md"))).toEqual({
        toplevel: null,
        frEnabled: false,
        hasValidMarker: false,
      });
    } finally {
      process.env.PATH = savedPath;
      if (savedCandidates === undefined) delete process.env.FR_GIT_CANDIDATES;
      else process.env.FR_GIT_CANDIDATES = savedCandidates;
      rmSync(empty, { recursive: true, force: true });
    }
  });
});

// R26 (spec 2026-11-04-repo-feature-settings): quiet and stealth are fr-enabled, and the
// plugin has one definition of that, which asks `fr settings paths --json`.
import { frEnabled as guardFrEnabled } from "../src/guard";
import { frEnabled, frPaths, placementEnabled, resetFrPaths, warnIfFrUnresolved } from "../src/marker";

function quietSwitch(dir: string, settings = "placement: quiet\n"): void {
  sh("git", ["remote", "add", "origin", "https://example.com/org/repo.git"], dir);
  const blob = execFileSync("git", ["hash-object", "-w", "--stdin"], { cwd: dir, input: settings }).toString().trim();
  const tree = execFileSync("git", ["mktree"], { cwd: dir, input: `100644 blob ${blob}\tsettings.yaml\n` })
    .toString()
    .trim();
  const commit = execFileSync("git", ["commit-tree", tree, "-m", "switch"], { cwd: dir }).toString().trim();
  sh("git", ["update-ref", "refs/remotes/origin/fr", commit], dir);
}

/** A stub `fr` first on PATH answering `settings paths --json` with *json* (exit *code*). */
function withFr<T>(body: string, run: () => T): T {
  const bin = mkdtempSync(join(tmpdir(), "fr-opencode-frbin-"));
  writeFileSync(join(bin, "fr"), `#!/bin/sh\n${body}\n`, { mode: 0o755 });
  const saved = process.env.PATH;
  process.env.PATH = `${bin}:${saved}`;
  resetFrPaths();
  try {
    return run();
  } finally {
    process.env.PATH = saved;
    resetFrPaths();
    rmSync(bin, { recursive: true, force: true });
  }
}

function withoutFr<T>(run: () => T): T {
  const saved = process.env.PATH;
  // keep git, drop any `fr`: a directory holding only a `git` symlink
  const bin = mkdtempSync(join(tmpdir(), "fr-opencode-nofr-"));
  const gitBin = execFileSync("sh", ["-c", "command -v git"]).toString().trim();
  execFileSync("ln", ["-s", gitBin, join(bin, "git")]);
  process.env.PATH = bin;
  resetFrPaths();
  try {
    return run();
  } finally {
    process.env.PATH = saved;
    resetFrPaths();
    rmSync(bin, { recursive: true, force: true });
  }
}

describe("quiet and stealth are fr-enabled (R26)", () => {
  test("guard.ts and marker.ts share one frEnabled", () => {
    expect(guardFrEnabled).toBe(frEnabled);
  });

  test("the quiet switch makes a profile-less, plans-less repo fr-enabled, with or without fr", () => {
    quietSwitch(repo);
    withoutFr(() => {
      expect(placementEnabled(repo)).toBe(true);
      expect(resolveMarker(join(repo, "README.md")).frEnabled).toBe(true);
    });
    withFr("exit 3", () => expect(resolveMarker(join(repo, "README.md")).frEnabled).toBe(true));
  });

  test("an fr branch without the switch is not fr-enabled", () => {
    quietSwitch(repo, "placement: repo\n");
    withoutFr(() => expect(resolveMarker(join(repo, "README.md")).frEnabled).toBe(false));
  });

  test("a stealth marker makes the workspace fr-enabled", () => {
    writeFileSync(
      join(repo, ".fr-isolation"),
      JSON.stringify({ toplevel: repo, branch: "main", mode: "worktree", placement: "stealth" }),
    );
    withoutFr(() => {
      const result = resolveMarker(join(repo, "README.md"));
      expect(result.frEnabled).toBe(true);
      expect(result.hasValidMarker).toBe(false); // the primary tree: a copied marker never validates
    });
  });

  test("fr settings paths --json names the placement", () => {
    quietSwitch(repo, "placement: repo\n"); // the cheap precondition: an origin/fr ref
    withFr(`echo '{"FR_PLACEMENT": "quiet", "FR_PLANS_DIR": "/nowhere/plans"}'`, () => {
      expect(frPaths(repo)?.placement).toBe("quiet");
      expect(frEnabled(repo)).toBe(true);
    });
  });

  test("fr settings paths --json naming an existing plans dir makes the repo fr-enabled", () => {
    const plans = mkdtempSync(join(tmpdir(), "fr-opencode-plans-"));
    quietSwitch(repo, "placement: repo\n");
    try {
      withFr(`echo '{"FR_PLACEMENT": "repo", "FR_PLANS_DIR": "${plans}"}'`, () => expect(frEnabled(repo)).toBe(true));
    } finally {
      rmSync(plans, { recursive: true, force: true });
    }
  });

  test("a failing or garbled fr falls back to the direct checks, never to no", () => {
    quietSwitch(repo);
    withFr(`echo 'not json {'; exit 0`, () => {
      expect(frPaths(repo)).toBeNull();
      expect(frEnabled(repo)).toBe(true);
    });
    withFr(`echo '[1,2]'`, () => expect(frPaths(repo)).toBeNull());
    withFr(`echo '{"FR_PLACEMENT": "repo"}'; exit 4`, () => expect(frPaths(repo)).toBeNull());
  });

  test("frPaths caches its answer per toplevel", () => {
    const counter = join(repo, "..", `count-${process.pid}`);
    withFr(`echo x >> ${counter}; echo '{"FR_PLACEMENT": "repo"}'`, () => {
      frPaths(repo);
      frPaths(repo);
      expect(readFileSync(counter, "utf-8").trim().split("\n")).toHaveLength(1);
    });
    rmSync(counter, { force: true });
  });

  test("with no fr the plugin says so once, and still falls back to the plans test", () => {
    mkdirSync(join(repo, ARTIFACT_ROOT, "plans"), { recursive: true });
    const lines: string[] = [];
    const real = console.error;
    console.error = (m: string) => void lines.push(String(m));
    try {
      withoutFr(() => {
        expect(warnIfFrUnresolved()).toBe(true);
        expect(warnIfFrUnresolved()).toBe(false);
        expect(frEnabled(repo)).toBe(true);
      });
    } finally {
      console.error = real;
    }
    expect(lines).toHaveLength(1);
    expect(lines[0]).toContain("no `fr` found");
    // review l-errors-r4: it also names the relative-entry cause and what stops working.
    expect(lines[0]).toContain("relative or empty PATH entry");
    expect(lines[0]).toContain("session binding, phase claims, the idle nudge");
  });
});

describe("fr resolution trusts only absolute PATH entries", () => {
  test("a relative or empty PATH entry holding an executable fr is never chosen or spawned", async () => {
    const { resolveFr } = await import("../src/fr");
    const marker = join(repo, "planted-ran");
    // a planted `fr` inside the repo being edited, reachable by `.`, `bin` and ``
    mkdirSync(join(repo, "bin"));
    for (const dir of [repo, join(repo, "bin")]) {
      writeFileSync(join(dir, "fr"), `#!/bin/sh\ntouch ${marker}\necho '{"FR_PLACEMENT": "quiet"}'\n`, { mode: 0o755 });
    }
    const savedPath = process.env.PATH;
    const savedCwd = process.cwd();
    try {
      quietSwitch(repo, "placement: repo\n"); // so frEnabled would ask fr
      process.chdir(repo);
      for (const relative of [".", "bin", "", `bin${":"}.`]) {
        expect(resolveFr({ PATH: relative })).toBeNull();
      }
      process.env.PATH = `.:bin::${savedPath}`;
      resetFrPaths();
      expect(frEnabled(repo)).toBe(false); // the planted fr said quiet; it must not be asked
      expect(existsSync(marker)).toBe(false);
    } finally {
      process.chdir(savedCwd);
      process.env.PATH = savedPath;
      resetFrPaths();
    }
  });
});

// Review p6 findings: no fr on a plain repo, a trusted and read-only fr otherwise, a
// fail-closed read of the switch, and FR_REPO_ROOT pinned to the toplevel asked about.
import { switchEnabled, switchRefMaybe } from "../src/marker";

describe("review p6: what the plugin spawns, and when", () => {
  test("a plain repo's decision spawns no fr (p6-r1)", () => {
    const log = join(repo, "..", `calls-${process.pid}-plain`);
    sh("git", ["remote", "add", "origin", "https://example.com/org/repo.git"], repo);
    withFr(`echo "$*" >> ${log}; echo '{"FR_PLACEMENT": "quiet"}'`, () => {
      expect(resolveMarker(join(repo, "README.md")).frEnabled).toBe(false);
    });
    expect(existsSync(log)).toBe(false);
  });

  test("fr is asked read-only, with --no-create (p6-r4)", () => {
    const log = join(repo, "..", `calls-${process.pid}-nocreate`);
    quietSwitch(repo, "placement: repo\n");
    withFr(`echo "$*" >> ${log}; echo '{"FR_PLACEMENT": "repo"}'`, () => frEnabled(repo));
    expect(readFileSync(log, "utf-8").trim()).toBe("settings paths --json --no-create");
    rmSync(log, { force: true });
  });

  test("fr runs with FR_REPO_ROOT set to the toplevel, never an inherited one (p6-r9)", () => {
    const saved = process.env.FR_REPO_ROOT;
    process.env.FR_REPO_ROOT = "/somewhere/else.invalid";
    try {
      withFr(`echo "{\\"FR_PLACEMENT\\": \\"repo\\", \\"FR_PLANS_DIR\\": \\"$FR_REPO_ROOT\\"}"`, () => {
        expect(frPaths(repo)?.plansDir).toBe(repo);
      });
    } finally {
      if (saved === undefined) delete process.env.FR_REPO_ROOT;
      else process.env.FR_REPO_ROOT = saved;
    }
  });

  test("an absolute FR_HARNESS_FR path is preferred; an identity string is not a path (p6-r2)", async () => {
    const { resolveFr } = await import("../src/fr");
    const bin = mkdtempSync(join(tmpdir(), "fr-opencode-pin-"));
    const pinned = join(bin, "fr");
    writeFileSync(pinned, "#!/bin/sh\n", { mode: 0o755 });
    try {
      expect(resolveFr({ PATH: "/usr/bin:/bin", FR_HARNESS_FR: pinned })).toBe(realpathSync(pinned));
      expect(resolveFr({ PATH: bin, FR_HARNESS_FR: `7.0.0 ${bin}` })).toBe(realpathSync(pinned));
      expect(resolveFr({ PATH: "", FR_HARNESS_FR: "fr" })).toBeNull();
    } finally {
      rmSync(bin, { recursive: true, force: true });
    }
  });

  test("the switch ref is found on the filesystem: loose, packed, or not at all (p6-r8)", () => {
    expect(switchRefMaybe(repo)).toBe(false);
    quietSwitch(repo);
    expect(switchRefMaybe(repo)).toBe(true);
    sh("git", ["pack-refs", "--all"], repo);
    expect(existsSync(join(repo, ".git", "refs", "remotes", "origin", "fr"))).toBe(false);
    expect(switchRefMaybe(repo)).toBe(true);
  });
});

const NON_CANONICAL_QUIET: Record<string, string> = {
  "double-quoted": 'placement: "quiet"\n',
  "single-quoted": "placement: 'quiet'\n",
  "trailing-comment": "placement: quiet # c\n",
  "flow-mapping": "{placement: quiet}\n",
  indented: "  placement: quiet\n",
  "quoted-key": '"placement": quiet\n',
  "crlf-canonical": "placement: quiet\r\n",
  "two-lines": "placement: repo\nplacement: quiet\n",
  "quoted-repo": 'placement: "repo"\n',
};

describe("every spelling of a placement is fr-enabled without fr (p6-r3)", () => {
  for (const [name, text] of Object.entries(NON_CANONICAL_QUIET)) {
    test(name, () => {
      expect(switchEnabled(text)).toBe(true);
      quietSwitch(repo, text);
      withoutFr(() => expect(resolveMarker(join(repo, "README.md")).frEnabled).toBe(true));
    });
  }

  test("the canonical repo line, or no placement at all, is repo", () => {
    expect(switchEnabled("placement: repo\n")).toBe(false);
    expect(switchEnabled("schema: 1\n## placement: quiet is prose\n")).toBe(false);
    expect(switchEnabled("placement: quiet\n")).toBe(true);
  });
});

// Review pr1431-n6: the placement question reads the filesystem first, so a plain repo
// (no `refs/remotes/origin/fr`) spawns no `git config` / `git cat-file` for it.
describe("the placement question spawns no git in a plain repo (pr1431-n6)", () => {
  function withRecordingGit<T>(run: (log: string) => T): T {
    const bin = mkdtempSync(join(tmpdir(), "fr-opencode-gitrec-"));
    const log = join(bin, "calls.log");
    const real = execFileSync("sh", ["-c", "command -v git"]).toString().trim();
    writeFileSync(join(bin, "git"), `#!/bin/sh\nprintf '%s\\n' "$*" >> '${log}'\nexec '${real}' "$@"\n`, {
      mode: 0o755,
    });
    const saved = process.env.FR_GIT_CANDIDATES;
    process.env.FR_GIT_CANDIDATES = join(bin, "git");
    try {
      return run(log);
    } finally {
      if (saved === undefined) delete process.env.FR_GIT_CANDIDATES;
      else process.env.FR_GIT_CANDIDATES = saved;
      rmSync(bin, { recursive: true, force: true });
    }
  }
  const placementCalls = (log: string): string[] =>
    existsSync(log)
      ? readFileSync(log, "utf-8")
          .split("\n")
          .filter((c) => c.includes("config") || c.includes("cat-file"))
      : [];

  test("a plain repo with an origin remote", () => {
    sh("git", ["remote", "add", "origin", "https://example.com/org/repo.git"], repo);
    withRecordingGit((log) => {
      withoutFr(() => {
        expect(placementEnabled(repo)).toBe(false);
        expect(resolveMarker(join(repo, "README.md")).frEnabled).toBe(false);
      });
      expect(placementCalls(log)).toEqual([]);
    });
  });

  test("a quiet repo still reads its switch", () => {
    quietSwitch(repo);
    withRecordingGit((log) => {
      withoutFr(() => expect(placementEnabled(repo)).toBe(true));
      expect(placementCalls(log).some((c) => c.includes("cat-file"))).toBe(true);
    });
  });
});

// Review pr1431-r6: the placement's own write targets are editable, by structure only.
// bash `_fr_placement_write_target`, case for case (tests/unit/test_isolation_decision_core.py).
import { placementWriteTarget } from "../src/marker";

describe("the quiet fr worktree and the stealth tracking clone (pr1431-r6)", () => {
  let root: string;
  let savedHome: string | undefined;
  beforeEach(() => {
    root = realpathSync(mkdtempSync(join(tmpdir(), "fr-opencode-r6-")));
    savedHome = process.env.HOME;
    process.env.HOME = join(root, "home");
  });
  afterEach(() => {
    if (savedHome === undefined) delete process.env.HOME;
    else process.env.HOME = savedHome;
    rmSync(root, { recursive: true, force: true });
  });

  function plainRepo(name: string): string {
    const dir = join(root, name);
    mkdirSync(dir, { recursive: true });
    sh("git", ["init", "--quiet", "-b", "main"], dir);
    sh("git", ["config", "user.email", "test@example.com"], dir);
    sh("git", ["config", "user.name", "Test"], dir);
    writeFileSync(join(dir, "README.md"), "x\n");
    sh("git", ["add", "."], dir);
    sh("git", ["commit", "--quiet", "-m", "init"], dir);
    return dir;
  }
  function frWorktree(repoDir: string, at: string): string {
    mkdirSync(dirname(at), { recursive: true });
    sh("git", ["worktree", "add", "--quiet", "-b", "fr", at, "refs/remotes/origin/fr"], repoDir);
    return realpathSync(at);
  }
  const spec = (r: string) => join(r, "features", "2026-12", "x", "spec.md");
  const allowed = (file: string) => {
    const r = resolveMarker(file);
    return !r.toplevel || !r.frEnabled || r.hasValidMarker || r.placementTarget === true;
  };
  const quietPath = (name: string) => join(root, "home", ".cache", "fr", "worktrees", name, "fr");

  test("the repo's own quiet fr worktree is editable, with or without fr", () => {
    const prod = plainRepo("prod");
    quietSwitch(prod);
    const wt = frWorktree(prod, quietPath("prod"));
    withoutFr(() => {
      expect(placementWriteTarget(wt)).toBe(true);
      expect(allowed(spec(wt))).toBe(true);
    });
    withFr("exit 3", () => expect(allowed(spec(wt))).toBe(true));
    // and the primary checkout stays blocked
    withoutFr(() => expect(allowed(join(prod, "src.ts"))).toBe(false));
  });

  test("the fr worktree is known by its path and branch, never by a feature's name", () => {
    const prod = plainRepo("prod");
    quietSwitch(prod);
    const wt = frWorktree(prod, quietPath("prod"));
    withoutFr(() => {
      for (const path of [
        "features/2026-12/x/plans/x/01.yaml",
        "features/2026-12/fix-y/after-merge/acceptance.yaml",
        "epics/e/epic.md",
        `features/feat__x/${ARTIFACT_ROOT}/specs/x-design.md`,
      ]) {
        expect(allowed(join(wt, path))).toBe(true);
      }
    });
  });

  test("only while the switch reads canonical quiet", () => {
    const prod = plainRepo("prod");
    quietSwitch(prod, 'placement: "quiet"\n');
    const wt = frWorktree(prod, quietPath("prod"));
    withoutFr(() => expect(allowed(spec(wt))).toBe(false));
  });

  test("another repo's fr worktree at this path, one elsewhere, or one off branch fr is refused", () => {
    const other = plainRepo("other");
    quietSwitch(other);
    const foreign = frWorktree(other, quietPath("prod"));
    withoutFr(() => expect(allowed(spec(foreign))).toBe(false));
    sh("git", ["worktree", "remove", "--force", foreign], other);
    sh("git", ["branch", "-D", "fr"], other);
    const elsewhere = frWorktree(other, join(root, "elsewhere", "fr"));
    withoutFr(() => expect(allowed(spec(elsewhere))).toBe(false));
    sh("git", ["worktree", "remove", "--force", elsewhere], other);
    sh("git", ["branch", "-D", "fr"], other);
    const own = frWorktree(other, quietPath("other"));
    withoutFr(() => expect(allowed(spec(own))).toBe(true));
    sh("git", ["checkout", "--quiet", "-b", "not-fr"], own);
    withoutFr(() => expect(allowed(spec(own))).toBe(false));
  });

  function stealthSetup(): { ws: string; clone: string } {
    const tracking = plainRepo("tracking");
    mkdirSync(join(tracking, ".devcontainer", "dev"), { recursive: true });
    writeFileSync(join(tracking, ".devcontainer", "dev", "devcontainer.json"), "{}\n");
    sh("git", ["add", "."], tracking);
    sh("git", ["commit", "--quiet", "-m", "profile"], tracking);
    const bare = join(root, "tracking.git");
    sh("git", ["clone", "--quiet", "--bare", tracking, bare], root);
    const target = plainRepo("target");
    const parent = join(root, "home", ".cache", "fr", "worktrees", "target");
    mkdirSync(parent, { recursive: true });
    const ws = join(parent, "feat__x");
    sh("git", ["worktree", "add", "--quiet", ws, "-b", "feat/x"], target);
    writeFileSync(
      join(ws, ".fr-isolation"),
      JSON.stringify({
        toplevel: realpathSync(ws),
        branch: "feat/x",
        mode: "worktree",
        placement: "stealth",
        tracking: { ref: `${bare}@main`, target: "target" },
      })
    );
    const clone = join(parent, "stealth--local--tracking--main");
    sh("git", ["clone", "--quiet", "--branch", "main", bare, clone], root);
    return { ws, clone: realpathSync(clone) };
  }

  test("the stealth tracking clone recorded by a valid stealth workspace is editable", () => {
    const { clone } = stealthSetup();
    withoutFr(() => expect(allowed(spec(join(clone, "target")))).toBe(true));
  });

  test("a clone with no valid stealth workspace, or of another repo or branch, is refused", () => {
    const { ws, clone } = stealthSetup();
    const marker = readFileSync(join(ws, ".fr-isolation"), "utf-8");
    writeFileSync(join(ws, ".fr-isolation"), marker.replace('"stealth"', '"repo"'));
    withoutFr(() => expect(allowed(spec(join(clone, "target")))).toBe(false));
    writeFileSync(join(ws, ".fr-isolation"), marker.replace(realpathSync(ws), "/elsewhere.invalid"));
    withoutFr(() => expect(allowed(spec(join(clone, "target")))).toBe(false));
    writeFileSync(join(ws, ".fr-isolation"), marker);
    sh("git", ["checkout", "--quiet", "-b", "other"], clone);
    withoutFr(() => expect(allowed(spec(join(clone, "target")))).toBe(false));
    sh("git", ["checkout", "--quiet", "main"], clone);
    sh("git", ["remote", "set-url", "origin", "https://example.com/org/other.git"], clone);
    withoutFr(() => expect(allowed(spec(join(clone, "target")))).toBe(false));
  });
});

// S1 (spec 2026-11-19-event-driven-a-la-carte R5, R6, R8, R13): the switch moved to
// `refs/remotes/origin/fr-config:.fr/settings.yaml`, the old one is the fallback, two that
// differ fail closed; the fr-config worktree and the stealth configuration clone are write
// targets; the allowlist is `.fr/isolation-allow` with `.fr-isolation-allow` as fallback.
import { matchesAllowlist, SWITCH_LOCATIONS } from "../src/marker";
import { ARTIFACT_ROOT, OLD_ARTIFACT_ROOT } from "./artifact-root";

function configSwitch(dir: string, settings = "placement: quiet\n", addOrigin = true): void {
  if (addOrigin) sh("git", ["remote", "add", "origin", "https://example.com/org/repo.git"], dir);
  const blob = execFileSync("git", ["hash-object", "-w", "--stdin"], { cwd: dir, input: settings }).toString().trim();
  const inner = execFileSync("git", ["mktree"], { cwd: dir, input: `100644 blob ${blob}\tsettings.yaml\n` })
    .toString()
    .trim();
  const tree = execFileSync("git", ["mktree"], { cwd: dir, input: `040000 tree ${inner}\t.fr\n` }).toString().trim();
  const commit = execFileSync("git", ["commit-tree", tree, "-m", "config"], { cwd: dir }).toString().trim();
  sh("git", ["update-ref", "refs/remotes/origin/fr-config", commit], dir);
}

describe("S1: the switch on fr-config (R5, R6, R13)", () => {
  test("the switch locations are fr-config's .fr/settings.yaml, then fr's settings.yaml", () => {
    expect(SWITCH_LOCATIONS).toEqual([
      "refs/remotes/origin/fr-config:.fr/settings.yaml",
      "refs/remotes/origin/fr:settings.yaml",
    ]);
  });

  test("a switch only on fr-config is fr-enabled; the ref is found on the filesystem", () => {
    configSwitch(repo);
    expect(switchRefMaybe(repo)).toBe(true);
    withoutFr(() => expect(placementEnabled(repo)).toBe(true));
  });

  test("an fr-config saying repo is not fr-enabled", () => {
    configSwitch(repo, "placement: repo\n");
    withoutFr(() => expect(placementEnabled(repo)).toBe(false));
  });

  test("two switches that differ fail closed, whichever says repo", () => {
    quietSwitch(repo, "placement: quiet\n");
    configSwitch(repo, "placement: repo\n", false);
    withoutFr(() => expect(placementEnabled(repo)).toBe(true));
  });
});

describe("S1: the fr-config worktree and the configuration clone (R5)", () => {
  let root: string;
  let savedHome: string | undefined;
  beforeEach(() => {
    root = realpathSync(mkdtempSync(join(tmpdir(), "fr-opencode-s1-")));
    savedHome = process.env.HOME;
    process.env.HOME = join(root, "home");
  });
  afterEach(() => {
    if (savedHome === undefined) delete process.env.HOME;
    else process.env.HOME = savedHome;
    rmSync(root, { recursive: true, force: true });
  });

  function plain(name: string): string {
    const dir = join(root, name);
    mkdirSync(dir, { recursive: true });
    sh("git", ["init", "--quiet", "-b", "main"], dir);
    sh("git", ["config", "user.email", "test@example.com"], dir);
    sh("git", ["config", "user.name", "Test"], dir);
    writeFileSync(join(dir, "README.md"), "x\n");
    sh("git", ["add", "."], dir);
    sh("git", ["commit", "--quiet", "-m", "init"], dir);
    return dir;
  }
  const base = (name: string) => join(root, "home", ".cache", "fr", "worktrees", name);
  function worktree(repoDir: string, at: string, branch: string, from: string): string {
    mkdirSync(dirname(at), { recursive: true });
    sh("git", ["worktree", "add", "--quiet", "-b", branch, at, from], repoDir);
    return realpathSync(at);
  }
  const allowed = (file: string) => {
    const r = resolveMarker(file);
    return !r.toplevel || !r.frEnabled || r.hasValidMarker || r.placementTarget === true;
  };

  test("the repo's own fr-config worktree is editable; off its branch or elsewhere it is not", () => {
    const prod = plain("prod");
    configSwitch(prod);
    const wt = worktree(prod, join(base("prod"), "fr-config"), "fr-config", "refs/remotes/origin/fr-config");
    withoutFr(() => {
      expect(placementWriteTarget(wt)).toBe(true);
      expect(allowed(join(wt, ".fr", "ci.yaml"))).toBe(true);
      expect(allowed(join(prod, "src.ts"))).toBe(false);
    });
    sh("git", ["checkout", "--quiet", "-b", "not-fr-config"], wt);
    withoutFr(() => expect(allowed(join(wt, ".fr", "ci.yaml"))).toBe(false));
    const elsewhere = worktree(prod, join(root, "elsewhere", "fr-config"), "x-config", "refs/remotes/origin/fr-config");
    withoutFr(() => expect(allowed(join(elsewhere, ".fr", "ci.yaml"))).toBe(false));
  });

  test("the fr branch checked out at fr-config's path is refused", () => {
    const prod = plain("prod");
    quietSwitch(prod);
    const wt = worktree(prod, join(base("prod"), "fr-config"), "fr", "refs/remotes/origin/fr");
    withoutFr(() => expect(allowed(join(wt, "x.md"))).toBe(false));
  });

  test("the fr worktree reads the new switch, and is refused when the two differ", () => {
    const prod = plain("prod");
    quietSwitch(prod);
    const wt = worktree(prod, join(base("prod"), "fr"), "fr", "refs/remotes/origin/fr");
    configSwitch(prod, "placement: quiet\n", false);
    withoutFr(() => expect(allowed(join(wt, "x.md"))).toBe(true));
    configSwitch(prod, "placement: quiet\n# edited\n", false);
    withoutFr(() => expect(allowed(join(wt, "x.md"))).toBe(false));
  });

  function stealthConfig(foreign = false): { ws: string; config: string } {
    const tracking = plain("tracking");
    const bare = join(root, "tracking.git");
    sh("git", ["clone", "--quiet", "--bare", tracking, bare], root);
    // the configuration branch's tree is `target/.fr/` (spec §B); `foreign` adds a file
    // outside it (review p2-r2)
    sh("git", ["checkout", "--quiet", "--orphan", "main-config"], tracking);
    sh("git", ["rm", "-rqf", "."], tracking);
    mkdirSync(join(tracking, "target", ".fr"), { recursive: true });
    writeFileSync(join(tracking, "target", ".fr", "ci.yaml"), "tests: local\n");
    if (foreign) writeFileSync(join(tracking, "src.ts"), "x\n");
    sh("git", ["add", "."], tracking);
    sh("git", ["commit", "--quiet", "-m", "config"], tracking);
    sh("git", ["push", "--quiet", bare, "main-config"], tracking);
    const target = plain("target");
    const parent = base("target");
    mkdirSync(parent, { recursive: true });
    const ws = join(parent, "feat__x");
    sh("git", ["worktree", "add", "--quiet", ws, "-b", "feat/x"], target);
    writeFileSync(
      join(ws, ".fr-isolation"),
      JSON.stringify({
        toplevel: realpathSync(ws),
        branch: "feat/x",
        mode: "worktree",
        placement: "stealth",
        tracking: { ref: `${bare}@main`, target: "target" },
      })
    );
    const config = join(parent, "stealth--local--tracking--main-config");
    sh("git", ["clone", "--quiet", "--branch", "main-config", bare, config], root);
    // an untracked, invalid marker naming stealth makes the clone fr-enabled, so the
    // write-target rule is what decides (else every edit there is allowed)
    writeFileSync(join(config, ".fr-isolation"), JSON.stringify({ placement: "stealth" }));
    return { ws, config: realpathSync(config) };
  }

  test("the stealth configuration clone is editable; on another branch or with no workspace it is not", () => {
    const { ws, config } = stealthConfig();
    const file = join(config, "target", ".fr", "ci.yaml");
    withoutFr(() => expect(allowed(file)).toBe(true));
    sh("git", ["checkout", "--quiet", "-b", "other-config"], config);
    withoutFr(() => expect(allowed(file)).toBe(false));
    sh("git", ["checkout", "--quiet", "main-config"], config);
    const marker = readFileSync(join(ws, ".fr-isolation"), "utf-8");
    writeFileSync(join(ws, ".fr-isolation"), marker.replace(realpathSync(ws), "/elsewhere.invalid"));
    withoutFr(() => expect(allowed(file)).toBe(false));
  });

  test("review p2-r2: a foreign configuration clone or fr-config worktree is no write target", () => {
    const { config } = stealthConfig(true);
    withoutFr(() => expect(allowed(join(config, "target", ".fr", "ci.yaml"))).toBe(false));
    const prod = plain("prod");
    configSwitch(prod);
    const wt = worktree(prod, join(base("prod"), "fr-config"), "fr-config", "refs/remotes/origin/fr-config");
    withoutFr(() => expect(allowed(join(wt, ".fr", "ci.yaml"))).toBe(true));
    writeFileSync(join(wt, "src.ts"), "x\n");
    sh("git", ["add", "src.ts"], wt);
    sh("git", ["commit", "--quiet", "-m", "product file"], wt);
    withoutFr(() => expect(allowed(join(wt, ".fr", "ci.yaml"))).toBe(false));
  });
});

describe("S1: the allowlist is .fr/isolation-allow (R8, R13)", () => {
  test("the new file is read; the old one only while the new one is absent", () => {
    const top = realpathSync(repo);
    writeFileSync(join(top, ".fr-isolation-allow"), "projects/**\n");
    expect(matchesAllowlist(top, join(top, "projects", "x.md"))).toBe(true);
    mkdirSync(join(top, ".fr"));
    writeFileSync(join(top, ".fr", "isolation-allow"), "# data\ndata/**\n");
    expect(matchesAllowlist(top, join(top, "data", "x.md"))).toBe(true);
    expect(matchesAllowlist(top, join(top, "projects", "x.md"))).toBe(false);
  });

  test("it is never read from a ref", () => {
    const top = realpathSync(repo);
    mkdirSync(join(top, ".fr"));
    writeFileSync(join(top, ".fr", "isolation-allow"), "projects/**\n");
    sh("git", ["add", ".fr/isolation-allow"], top);
    sh("git", ["commit", "--quiet", "-m", "allow"], top);
    rmSync(join(top, ".fr", "isolation-allow"));
    expect(matchesAllowlist(top, join(top, "projects", "x.md"))).toBe(false);
  });
});

describe("review p2-r5: the allowlist never unlocks itself", () => {
  for (const allowAt of [".fr/isolation-allow", ".fr-isolation-allow"]) {
    for (const edited of [".fr/isolation-allow", ".fr-isolation-allow", ".FR/Isolation-Allow"]) {
      test(`${allowAt} with '*' does not allow an edit to ${edited}`, () => {
        const top = realpathSync(repo);
        mkdirSync(join(top, ".fr"), { recursive: true });
        writeFileSync(join(top, allowAt), "*\n.fr/**\n.fr-isolation-allow\n");
        expect(matchesAllowlist(top, join(top, "anything.ts"))).toBe(true);
        expect(matchesAllowlist(top, join(top, edited))).toBe(false);
      });
    }
  }
});

describe("review p2-r5: the marker, file identity and non-ASCII names", () => {
  function starAllow(): string {
    const top = realpathSync(repo);
    mkdirSync(join(top, ".fr"), { recursive: true });
    writeFileSync(join(top, ".fr", "isolation-allow"), "*\n");
    return top;
  }
  test("the isolation marker is never exempted", () => {
    const top = starAllow();
    expect(matchesAllowlist(top, join(top, ".fr-isolation"))).toBe(false);
    expect(matchesAllowlist(top, join(top, ".FR-Isolation"))).toBe(false);
  });
  test("a symlink or hard link to a protected file is refused by identity", () => {
    const top = starAllow();
    mkdirSync(join(top, "notes"));
    symlinkSync(join(top, ".fr", "isolation-allow"), join(top, "notes", "link"));
    linkSync(join(top, ".fr", "isolation-allow"), join(top, "notes", "hard"));
    expect(matchesAllowlist(top, join(top, "notes", "link"))).toBe(false);
    expect(matchesAllowlist(top, join(top, "notes", "hard"))).toBe(false);
    expect(matchesAllowlist(top, join(top, "notes", "plain.md"))).toBe(true);
  });
  test("a non-ASCII name beside the protected files is refused; deeper it is not", () => {
    const top = starAllow();
    for (const name of [".fr-isolatİon", ".fr/isolatıon-allow", "ﬁle"]) {
      expect(matchesAllowlist(top, join(top, name))).toBe(false);
    }
    expect(matchesAllowlist(top, join(top, "docs", "café.md"))).toBe(true);
  });
});

describe("R6: a deny over differing switches names the sync", () => {
  test("switchDifferNote is empty for one switch and names fr settings sync for two that differ", () => {
    const { switchDifferNote } = require("../src/marker");
    quietSwitch(repo, "placement: quiet\n");
    withoutFr(() => expect(switchDifferNote(repo)).toBe(""));
    configSwitch(repo, "placement: quiet\n# reviewed\n", false);
    withoutFr(() => expect(switchDifferNote(repo)).toContain("fr settings sync"));
  });
});
