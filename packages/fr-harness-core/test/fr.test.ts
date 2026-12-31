// fr's own children and the pin in this process's environment (super-fr#2390, spec
// 2026-12-batch-omp-command-visibility R6). On omp the pin lives in process.env, so every `fr`
// the plugin starts would inherit it; that `fr` is the harness's own, so it starts without it.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { resetPinnedFr, resolveFr, runFr, withoutPin, writePin } from "../src/fr";
import { frPaths, resetFrPaths } from "../src/marker";

const ID = "5.5.0 /opt/fr/site-packages/fr";
const KEYS = ["PATH", "FR_HARNESS_FR", "FR_HARNESS", "FR_TEST_KEPT"];

let root = "";
let saved: Record<string, string | undefined> = {};

/** A stand-in `fr` first on PATH running `body`. */
function standIn(body: string, dir = join(root, "bin")): string {
  mkdirSync(dir, { recursive: true });
  const fr = join(dir, "fr");
  writeFileSync(fr, `#!/bin/sh\n${body}\n`, { mode: 0o755 });
  return fr;
}

beforeEach(() => {
  root = realpathSync(mkdtempSync(join(tmpdir(), "fr-children-")));
  saved = Object.fromEntries(KEYS.map((k) => [k, process.env[k]]));
  process.env.PATH = `${join(root, "bin")}:${process.env.PATH}`;
  delete process.env.FR_HARNESS_FR;
  delete process.env.FR_HARNESS;
  resetPinnedFr();
  resetFrPaths();
});

afterEach(() => {
  for (const [k, v] of Object.entries(saved)) {
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  resetPinnedFr();
  resetFrPaths();
  rmSync(root, { recursive: true, force: true });
});

/** The variables a child printed with `env`. */
function vars(stdout: string): Map<string, string> {
  const out = new Map<string, string>();
  for (const line of stdout.split("\n")) {
    const eq = line.indexOf("=");
    if (eq > 0) out.set(line.slice(0, eq), line.slice(eq + 1));
  }
  return out;
}

describe("fr's own children start without the pin", () => {
  test("runFr drops FR_HARNESS_FR from this process's environment and keeps the rest", async () => {
    standIn("env");
    process.env.FR_HARNESS_FR = ID;
    process.env.FR_HARNESS = "omp";
    process.env.FR_TEST_KEPT = "yes";
    const child = vars((await runFr([], { timeoutMs: 5000 })).stdout);
    expect(child.has("FR_HARNESS_FR")).toBe(false);
    expect(child.get("FR_HARNESS")).toBe("omp");
    expect(child.get("FR_TEST_KEPT")).toBe("yes");
  });

  test("runFr drops it from an environment the caller passes, too", async () => {
    standIn("env");
    const env = { ...process.env, FR_HARNESS_FR: ID, FR_NON_INTERACTIVE: "1" };
    const child = vars((await runFr([], { timeoutMs: 5000, env })).stdout);
    expect(child.has("FR_HARNESS_FR")).toBe(false);
    expect(child.get("FR_NON_INTERACTIVE")).toBe("1");
  });

  test("frPaths reads the answer of an fr that would refuse a foreign pin", () => {
    // fr/binary_identity.py refuses at CLI entry when the pin names another fr.
    standIn(`[ -n "$FR_HARNESS_FR" ] && { echo refused >&2; exit 1; }\necho '{"FR_PLACEMENT": "quiet"}'`);
    process.env.FR_HARNESS_FR = "0.0.1 /somewhere/else/fr";
    expect(frPaths(root)?.placement).toBe("quiet");
  });

  test("withoutPin leaves the given environment as it was", () => {
    const env = { FR_HARNESS_FR: ID, FR_HARNESS: "omp" };
    expect(withoutPin(env)).toEqual({ FR_HARNESS: "omp" });
    expect(env.FR_HARNESS_FR).toBe(ID);
  });
});

describe("writing the pin into this process's environment", () => {
  test("both variables with an identity; the harness alone without one", () => {
    expect(writePin(ID, "omp")).toEqual({ FR_HARNESS_FR: ID, FR_HARNESS: "omp" });
    expect(process.env.FR_HARNESS_FR).toBe(ID);
    expect(process.env.FR_HARNESS).toBe("omp");
  });

  test("an inherited absolute path stays the fr to start, after one write and after two", () => {
    standIn("exit 0"); // the fr PATH would give
    const inherited = standIn("exit 0", join(root, "pinned"));
    process.env.FR_HARNESS_FR = inherited;
    writePin(ID, "omp");
    expect(process.env.FR_HARNESS_FR).toBe(ID);
    expect(resolveFr()).toBe(realpathSync(inherited));
    writePin(ID, "omp");
    expect(resolveFr()).toBe(realpathSync(inherited));
    resetPinnedFr();
    expect(resolveFr()).toBe(realpathSync(join(root, "bin", "fr")));
  });

  test("with no identity an inherited pin stays as it was", () => {
    process.env.FR_HARNESS_FR = "4.0.0 /inherited/fr";
    expect(writePin(undefined, "omp")).toEqual({ FR_HARNESS: "omp" });
    expect(process.env.FR_HARNESS_FR).toBe("4.0.0 /inherited/fr");
    expect(process.env.FR_HARNESS).toBe("omp");
  });
});
