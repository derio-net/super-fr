// The shared behavioural table of the edit gate (review p2-r6): the cases in
// tests/fixtures/isolation-decision-cases.json, which tests/unit/test_isolation_decision_cases.py
// drives through the bash library. A logic edit to one engine alone fails one of the two suites.
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import {
  allowlistProtected,
  configTreeOk,
  placementEnabled,
  readSwitch,
  resetFrPaths,
  resolveMarker,
  setReleaseSource,
  stealthHeadMatches,
  switchIsQuiet,
} from "../src/marker";
import { OPEN_RELEASE } from "./setup";

type Side = null | { settings: string | null };
const CASES = JSON.parse(
  readFileSync(join(import.meta.dir, "..", "..", "..", "tests", "fixtures", "isolation-decision-cases.json"), "utf-8")
);

function git(cwd: string, args: string[], input?: string): string {
  return execFileSync("git", ["-c", "user.email=t@t", "-c", "user.name=t", ...args], { cwd, input })
    .toString()
    .trim();
}

function switchRef(repo: string, ref: string, path: string[], settings: string | null): void {
  let tree: string;
  if (settings === null) {
    const blob = git(repo, ["hash-object", "-w", "--stdin"], "other\n");
    tree = git(repo, ["mktree"], `100644 blob ${blob}\tnotes.md\n`);
  } else {
    const blob = git(repo, ["hash-object", "-w", "--stdin"], settings);
    tree = git(repo, ["mktree"], `100644 blob ${blob}\t${path[path.length - 1]}\n`);
    for (const name of path.slice(0, -1).reverse()) tree = git(repo, ["mktree"], `040000 tree ${tree}\t${name}\n`);
  }
  const commit = git(repo, ["commit-tree", tree, "-m", "switch"]);
  git(repo, ["update-ref", ref, commit]);
}

function withoutFr<T>(run: () => T): T {
  const saved = process.env.PATH;
  const bin = mkdtempSync(join(tmpdir(), "fr-cases-nofr-"));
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

type Answers = { read: boolean; enabled: boolean; quiet: boolean };

// Each switch case runs on both sides of S1's transition (spec 2026-11-28-s1-followups R7,
// R8, R10): the preload pins 9.1.0, and the ended side names a release of 9.2.0.
const ENDED_RELEASE = (): string => "9.2.0";

describe("shared cases: switch", () => {
  for (const [side, c] of (CASES.switch as ({ id: string; new: Side; old: Side; ended: Answers } & Answers)[]).flatMap(
    (c) => [["open", c] as const, ["ended", c] as const],
  )) {
    test(`${c.id} (${side})`, () => {
      const want = side === "open" ? c : c.ended;
      setReleaseSource(side === "open" ? OPEN_RELEASE : ENDED_RELEASE);
      const root = realpathSync(mkdtempSync(join(tmpdir(), "fr-cases-")));
      try {
        const repo = join(root, "r");
        mkdirSync(repo);
        git(repo, ["init", "-q", "-b", "main"]);
        git(repo, ["remote", "add", "origin", "https://example.com/org/repo.git"]);
        if (c.new !== null) switchRef(repo, "refs/remotes/origin/fr-config", [".fr", "settings.yaml"], c.new.settings);
        if (c.old !== null) switchRef(repo, "refs/remotes/origin/fr", ["settings.yaml"], c.old.settings);
        withoutFr(() => {
          const text = readSwitch(repo);
          expect([text !== undefined, placementEnabled(repo), text !== undefined && switchIsQuiet(text)]).toEqual([
            want.read,
            want.enabled,
            want.quiet,
          ]);
        });
      } finally {
        setReleaseSource(OPEN_RELEASE);
        rmSync(root, { recursive: true, force: true });
      }
    });
  }
});

describe("shared cases: allowlist self-protection", () => {
  for (const c of CASES.allowlist as { id: string; rel: string; protected: boolean }[]) {
    test(c.id, () => {
      const top = realpathSync(mkdtempSync(join(tmpdir(), "fr-cases-")));
      try {
        expect(allowlistProtected(top, `${top}/${c.rel}`, c.rel)).toBe(c.protected);
      } finally {
        rmSync(top, { recursive: true, force: true });
      }
    });
  }
});

describe("shared cases: configuration tree", () => {
  for (const c of CASES.config_tree as { id: string; depth: 0 | 1; names: string[]; ok: boolean }[]) {
    test(c.id, () => expect(configTreeOk(c.depth, c.names)).toBe(c.ok));
  }
});

describe("shared cases: stealth clone naming", () => {
  for (const c of CASES.stealth_head as { id: string; clone: string; branch: string; head: string; ok: boolean }[]) {
    test(c.id, () => expect(stealthHeadMatches(c.clone, c.branch, c.head)).toBe(c.ok));
  }
});

// A Cloud worker's checkout adopted with a grant (spec 2026-12-batch-cloud-worker-adoption R11):
// OpenCode and omp refuse it, so marker.ts answers "no valid marker" for every case, even one whose
// grant is signed by a listed throwaway key and holds for Python and the Claude Code guards.
type GrantedCase = {
  id: string;
  marker?: Record<string, unknown> | null;
  env?: Record<string, string | null>;
  checkout?: string;
};

describe("shared cases: granted checkouts are refused", () => {
  let keys = "";
  beforeAll(() => {
    keys = mkdtempSync(join(tmpdir(), "fr-cases-keys-"));
    execFileSync("ssh-keygen", ["-q", "-t", "ed25519", "-N", "", "-C", "", "-f", join(keys, "operator")]);
  });
  afterAll(() => rmSync(keys, { recursive: true, force: true }));
  for (const c of CASES.granted as GrantedCase[]) {
    test(c.id, () => {
      const root = realpathSync(mkdtempSync(join(tmpdir(), "fr-cases-granted-")));
      const saved = { ...process.env };
      try {
        const repo = join(root, "widgets");
        mkdirSync(repo);
        git(repo, ["init", "-q", "-b", "main"]);
        writeFileSync(join(repo, "README.md"), "x\n");
        git(repo, ["add", "-A"]);
        git(repo, ["commit", "-qm", "seed"]);
        git(repo, ["remote", "add", "origin", "https://github.com/Derio-Net/Widgets.git"]);
        git(repo, ["checkout", "-q", "-b", "feat/x"]);
        const revision = git(repo, ["rev-parse", "HEAD"]);
        const pub = readFileSync(join(keys, "operator.pub"), "utf-8").split(" ").slice(0, 2).join(" ");
        const list = `operator namespaces="fr-worker-grant" ${pub}\n`;
        const listBlob = git(repo, ["hash-object", "-w", "--stdin"], list);
        const switchBlob = git(repo, ["hash-object", "-w", "--stdin"], "schema: 1\nplacement: quiet\n");
        const inner = git(repo, ["mktree"], `100644 blob ${switchBlob}\tsettings.yaml\n100644 blob ${listBlob}\tworker-signers\n`);
        const tree = git(repo, ["mktree"], `040000 tree ${inner}\t.fr\n`);
        const config = git(repo, ["commit-tree", tree, "-m", "fr-config"]);
        git(repo, ["update-ref", "refs/remotes/origin/fr-config", config]);
        git(repo, ["update-ref", "refs/fr/worker-signers", config]);
        let top = repo;
        if (c.checkout === "linked") {
          git(repo, ["checkout", "-q", "main"]);
          top = join(root, "linked");
          git(repo, ["worktree", "add", "-q", top, "feat/x"]);
        }
        const now = Math.floor(Date.now() / 1000);
        const text = JSON.stringify({
          branch: "feat/x",
          checkout: top,
          expires: now + 86400,
          id: "0123456789abcdef",
          issued: now,
          repo: "derio-net/widgets",
          revision,
          role: "worker",
          session: "worker1",
          v: 1,
        });
        const signature = execFileSync("ssh-keygen", ["-Y", "sign", "-f", join(keys, "operator"), "-n", "fr-worker-grant"], {
          input: text,
        }).toString();
        if (c.marker !== null) {
          const marker: Record<string, unknown> = {
            toplevel: top,
            branch: "feat/x",
            mode: "granted",
            placement: "quiet",
            grant: { text, signer: "operator", signature },
          };
          for (const [k, v] of Object.entries(c.marker ?? {})) {
            if (v === null) delete marker[k];
            else marker[k] = v;
          }
          writeFileSync(join(top, ".fr-isolation"), JSON.stringify(marker));
        }
        process.env.CLAUDE_CODE_REMOTE = "true";
        process.env.CLAUDE_CODE_REMOTE_SESSION_ID = "cse_worker1";
        process.env.FR_GRANTS_ACCEPTED = "1";
        for (const [k, v] of Object.entries(c.env ?? {})) {
          if (v === null) delete process.env[k];
          else process.env[k] = v;
        }
        withoutFr(() => {
          const verdict = resolveMarker(join(top, "work.txt"));
          expect([verdict.frEnabled, verdict.hasValidMarker]).toEqual([true, false]);
        });
      } finally {
        for (const k of Object.keys(process.env)) if (!(k in saved)) delete process.env[k];
        Object.assign(process.env, saved);
        rmSync(root, { recursive: true, force: true });
      }
    });
  }
});
