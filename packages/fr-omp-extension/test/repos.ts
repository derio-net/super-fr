// Throwaway repos for the extension's tests: an fr-enabled base clone with no marker, and an
// fr linked worktree of it carrying a valid `.fr-isolation` marker, under one temp root that
// also serves as HOME and the sentinel directory. Never the repo under test.
import { execFileSync } from "node:child_process";
import { chmodSync, mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { resetPinnedFr } from "@derio-net/fr-harness-core/src/fr";
import { ARTIFACT_ROOT } from "../../fr-harness-core/test/artifact-root";

export type Repos = { root: string; base: string; workspace: string; restore: () => void };

function git(cwd: string, ...args: string[]): void {
  execFileSync("git", ["-c", "user.email=t@example.com", "-c", "user.name=t", ...args], { cwd, stdio: "pipe" });
}

// session_start writes the pin into process.env (super-fr#2390): restored after each test.
const ENV_KEYS = ["HOME", "PATH", "FR_SENTINEL_DIR", "FR_CD_ALLOW_PREFIXES", "FR_BASE_OK", "FR_HARNESS_FR", "FR_HARNESS", "FR_SESSIONS_DIR"];

/** Build the repos and point HOME and the sentinel dir into the temp root. */
export function makeRepos(): Repos {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "fr-omp-ext-")));
  const base = join(root, "base");
  mkdirSync(join(base, ARTIFACT_ROOT, "plans"), { recursive: true });
  writeFileSync(join(base, ARTIFACT_ROOT, "plans", ".keep"), "");
  writeFileSync(join(base, "README.md"), "x\n");
  writeFileSync(join(base, "hello.txt"), "hello\n");
  git(base, "init", "-q", "-b", "main");
  git(base, "add", ".");
  git(base, "commit", "-q", "-m", "init");
  const workspace = join(root, "home", ".cache", "fr", "worktrees", "base", "feat");
  mkdirSync(join(root, "home", ".cache", "fr", "worktrees", "base"), { recursive: true });
  git(base, "worktree", "add", "-q", "-b", "feat", workspace);
  writeFileSync(join(workspace, ".fr-isolation"), JSON.stringify({ toplevel: workspace, mode: "worktree", branch: "feat" }));
  mkdirSync(join(root, "bin"));
  // A stand-in `fr` that answers nothing, first on PATH: the core never reaches the real one
  // (a hermetic test, and no `fr settings paths` timeout per call).
  writeFileSync(join(root, "bin", "fr"), "#!/bin/sh\nexit 1\n");
  chmodSync(join(root, "bin", "fr"), 0o755);

  const saved: Record<string, string | undefined> = {};
  for (const k of ENV_KEYS) saved[k] = process.env[k];
  process.env.HOME = join(root, "home");
  process.env.PATH = `${join(root, "bin")}:${process.env.PATH}`;
  process.env.FR_SENTINEL_DIR = join(root, "sentinels");
  process.env.FR_CD_ALLOW_PREFIXES = join(root, "home", ".cache", "fr", "worktrees");
  delete process.env.FR_BASE_OK;
  delete process.env.FR_HARNESS_FR;
  delete process.env.FR_HARNESS;
  delete process.env.FR_SESSIONS_DIR; // the session index is $HOME/.cache/fr/sessions
  return {
    root,
    base,
    workspace,
    restore: () => {
      for (const [k, v] of Object.entries(saved)) {
        if (v === undefined) delete process.env[k];
        else process.env[k] = v;
      }
      resetPinnedFr();
      rmSync(root, { recursive: true, force: true });
    },
  };
}

/** Bind `sessionID` to `worktree` in the session index, in the shape fr writes it
 * (`fr.isolation.sessions._write_index`). */
export function bindSession(repos: Repos, sessionID: string, worktree = repos.workspace): void {
  const dir = join(repos.root, "home", ".cache", "fr", "sessions");
  mkdirSync(dir, { recursive: true });
  writeFileSync(
    join(dir, `${sessionID}.json`),
    JSON.stringify({ session_id: sessionID, harness: "omp", repo_root: repos.base, branch: "feat", worktree, profile: "host" })
  );
}

/** Arm `sessionID`'s pipeline sentinel for `repoRoot` directly. */
export function arm(repos: Repos, sessionID: string, repoRoot = repos.base): void {
  mkdirSync(join(repos.root, "sentinels"), { recursive: true });
  writeFileSync(
    join(repos.root, "sentinels", `${sessionID}.json`),
    JSON.stringify({ repo_root: repoRoot, skill: "fr-goal", started_at: new Date().toISOString() })
  );
}
