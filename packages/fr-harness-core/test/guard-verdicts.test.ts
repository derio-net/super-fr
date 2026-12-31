// The shell gate against the CAPTURED verdict table (spec 2026-10-20-opencode-2-support §B).
//
// tests/fixtures/hooks/guard-verdicts.yaml was captured by running the bash
// guard (plugins/super-fr/hooks/fr-isolation-guard.sh) in the sandbox
// guard-world.sh builds; tests/unit/test_hooks_guard.py re-runs every row
// against that script. Here every row runs through the TypeScript port in the
// SAME sandbox (the same builder script), and must reach the same verdict, the
// same refusal text and the same sentinel state. A change to one engine that
// is not a change to both goes red on one side.
import { afterAll, beforeAll, describe, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { decideShell } from "../src/guard";
import { pinPrefix } from "../src/pin";
import { ARTIFACT_ROOT } from "./artifact-root";

const FIXTURES = resolve(import.meta.dir, "../../../tests/fixtures/hooks");

type Row = {
  id: string;
  command: string;
  cwd: string;
  sentinel: Record<string, unknown> | null;
  env?: Record<string, string>;
  expected: "allow" | "deny";
  reason: string | null;
  sentinel_after: "present" | "absent" | null;
};

const table = Bun.YAML.parse(readFileSync(join(FIXTURES, "guard-verdicts.yaml"), "utf-8")) as {
  placeholders: Record<string, string>;
  session: string;
  rows: Row[];
};

let root = "";
// PATH and FR_GIT_CANDIDATES are here because a row deliberately removes git
// (the git-unresolvable row, gh#1221): the port must resolve git from these,
// and every row after it must see the real environment again.
const ENV_KEYS = [
  "HOME",
  "FR_SENTINEL_DIR",
  "FR_CD_ALLOW_PREFIXES",
  "FR_BASE_OK",
  "KUBERNETES_SERVICE_HOST",
  "PATH",
  "FR_GIT_CANDIDATES",
];
const saved: Record<string, string | undefined> = {};

function abs(rel: string): string {
  return rel ? `${root}/${rel}` : root;
}

function expand(value: string): string {
  for (const [key, rel] of Object.entries(table.placeholders)) value = value.split(key).join(abs(rel));
  return value;
}

function collapse(value: string): string {
  for (const [key, rel] of Object.entries(table.placeholders)) value = value.split(abs(rel)).join(key);
  return value;
}

beforeAll(() => {
  for (const key of ENV_KEYS) saved[key] = process.env[key];
  const tmp = realpathSync(mkdtempSync(join(tmpdir(), "fr-guard-verdicts-")));
  execFileSync("bash", [join(FIXTURES, "guard-world.sh"), join(tmp, "world"), ARTIFACT_ROOT], { stdio: "pipe" });
  root = realpathSync(join(tmp, "world"));
});

afterAll(() => {
  for (const key of ENV_KEYS) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
  if (root) rmSync(resolve(root, ".."), { recursive: true, force: true });
});

describe("the TypeScript shell gate decides every captured row as the bash guard did", () => {
  test("the table is non-trivial", () => {
    expect(table.rows.length).toBeGreaterThanOrEqual(20);
    expect(table.rows.some((r) => r.expected === "deny")).toBe(true);
    expect(table.rows.some((r) => r.sentinel_after === "absent")).toBe(true);
  });

  for (const row of table.rows) {
    test(row.id, () => {
      const sentinel = arrange(row);
      const refusal = decideShell(expand(row.command), expand(row.cwd), table.session);
      expect(observed(row, refusal, sentinel)).toEqual(captured(row));
    });
  }
});

// The omp adapter writes pin.ts's pinPrefix onto every command (spec 2026-12-15-omp-harness R8)
// and says so with `pinPrefixed`; the gate then judges the command as it was written. OpenCode
// writes no prefix and passes no option, so an `export …;` line is judged whole, as bash does.
describe("a pinned command is judged as the command the agent wrote (review finding p2-r2)", () => {
  const ID = "9.2.8 /opt/fr/lib/python3.14/site-packages/fr";
  for (const row of table.rows) {
    test(`pinned: ${row.id}`, () => {
      const sentinel = arrange(row);
      const command = pinPrefix(ID, "omp") + expand(row.command);
      const refusal = decideShell(command, expand(row.cwd), table.session, { pinPrefixed: true });
      expect(observed(row, refusal, sentinel)).toEqual(captured(row));
    });
  }

  test("without the option a pinned `cd <worktree> && …` loses the cd allowance, as in bash", () => {
    const row = table.rows.find((r) => r.id === "cd-worktree-compound");
    if (!row) throw new Error("no cd-worktree-compound row");
    expect(row.expected).toBe("allow");
    arrange(row);
    const command = pinPrefix(ID, "omp") + expand(row.command);
    expect(decideShell(command, expand(row.cwd), table.session)).toBeDefined();
    expect(decideShell(command, expand(row.cwd), table.session, { pinPrefixed: true })).toBeUndefined();
  });

  test("without the option a pinned `fr isolation …` is not the lifecycle verb, as in bash", () => {
    const row = table.rows.find((r) => r.id === "fr-isolation-status-rider");
    if (!row) throw new Error("no fr-isolation-status-rider row");
    expect(row.expected).toBe("allow");
    arrange(row);
    const command = pinPrefix(undefined, "omp") + expand(row.command);
    expect(decideShell(command, expand(row.cwd), table.session)).toBeDefined();
    expect(decideShell(command, expand(row.cwd), table.session, { pinPrefixed: true })).toBeUndefined();
  });
});

/** The row's environment and sentinel, as the capture had them; the sentinel's path. */
function arrange(row: Row): string {
  for (const key of ["FR_BASE_OK", "KUBERNETES_SERVICE_HOST", "PATH", "FR_GIT_CANDIDATES"]) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
  process.env.HOME = abs("home");
  process.env.FR_SENTINEL_DIR = abs("sentinels");
  process.env.FR_CD_ALLOW_PREFIXES = `${abs("home/.cache/fr/worktrees")}:${abs("scratch")}`;
  Object.assign(process.env, row.env ?? {});

  const sentinels = abs("sentinels");
  rmSync(sentinels, { recursive: true, force: true });
  mkdirSync(sentinels);
  const sentinel = join(sentinels, `${table.session}.json`);
  if (row.sentinel) {
    const data: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(row.sentinel)) data[k] = typeof v === "string" ? expand(v) : v;
    data.skill = "fr-goal";
    writeFileSync(sentinel, JSON.stringify(data));
  }
  return sentinel;
}

function observed(row: Row, refusal: string | undefined, sentinel: string) {
  return {
    expected: refusal ? "deny" : "allow",
    reason: refusal ? collapse(refusal) : null,
    sentinel_after: row.sentinel ? (existsSync(sentinel) ? "present" : "absent") : null,
  };
}

function captured(row: Row) {
  return { expected: row.expected, reason: row.reason, sentinel_after: row.sentinel_after };
}
