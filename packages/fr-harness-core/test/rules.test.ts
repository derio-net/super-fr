// The shipped rules' decision half (consumer-delivery R2; spec 2026-12-15-omp-harness R4):
// the texts, and which of them a system prompt still lacks. The OpenCode `context` hook over
// them is tested in packages/fr-opencode-plugin/test/rules.test.ts.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { loadRules, missingRules } from "../src/rules";

let dir: string;
beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), "fr-core-rules-"));
});
afterEach(() => rmSync(dir, { recursive: true, force: true }));

const quiet = () => undefined;
const load = () => loadRules(dir, (d) => readdirSync(d), (p) => readFileSync(p, "utf8"), quiet);

describe("loadRules", () => {
  test("the *.md files in name order, empty ones dropped", () => {
    writeFileSync(join(dir, "b.md"), "RULE B\n");
    writeFileSync(join(dir, "a.md"), "RULE A\n");
    writeFileSync(join(dir, "empty.md"), "  \n");
    writeFileSync(join(dir, "skip.txt"), "NOT A RULE");
    const loaded = load();
    expect(loaded.complete).toBe(true);
    expect(loaded.rules.map((r) => r.text)).toEqual(["RULE A\n", "RULE B\n"]);
  });

  test("a missing dir is no rules and complete; an unlistable one warns and is incomplete", () => {
    expect(loadRules(join(dir, "absent"), () => { throw Object.assign(new Error("x"), { code: "ENOENT" }); }, () => "", quiet))
      .toEqual({ rules: [], complete: true });
    const warned: string[] = [];
    const loaded = loadRules(dir, () => { throw Object.assign(new Error("x"), { code: "EACCES" }); }, () => "", (l) => warned.push(l));
    expect(loaded).toEqual({ rules: [], complete: false });
    expect(warned).toHaveLength(1);
  });
});

describe("missingRules", () => {
  test("a part holding the text, a string part, or an Instructions header for the file holds the rule", () => {
    writeFileSync(join(dir, "a.md"), "RULE A\n");
    writeFileSync(join(dir, "b.md"), "RULE B\n");
    const { rules } = load();
    expect(missingRules(rules, []).map((r) => r.text)).toEqual(["RULE A\n", "RULE B\n"]);
    expect(missingRules(rules, [{ type: "text", text: "x RULE A y" }]).map((r) => r.text)).toEqual(["RULE B\n"]);
    expect(missingRules(rules, ["RULE B"]).map((r) => r.text)).toEqual(["RULE A\n"]);
    expect(missingRules(rules, [{ text: "Instructions from: /other/a.md\nchanged text" }]).map((r) => r.text)).toEqual([
      "RULE B\n",
    ]);
    expect(missingRules(rules, [{ text: "Instructions from: /other/xa.md\n" }, 3, null])).toHaveLength(2);
  });
});
