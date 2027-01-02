// Where the extension reads its release (spec 2027-01-omp-plugin-recovery R2): omp's copy of
// the plugin says `current` in plugin.json so its directory never moves, and keeps the real
// release in hooks/VERSION, which is read first.
import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { readRelease, releaseIn } from "../src/release";

let plugin: string;
let bundleDir: string;

const manifest = (version: string) =>
  writeFileSync(join(plugin, ".claude-plugin", "plugin.json"), JSON.stringify({ name: "super-fr", version }));
const versionFile = (text: string) => writeFileSync(join(plugin, "hooks", "VERSION"), text);

beforeEach(() => {
  plugin = mkdtempSync(join(tmpdir(), "fr-omp-release-"));
  bundleDir = join(plugin, "hooks", "pre");
  mkdirSync(join(plugin, ".claude-plugin"));
  mkdirSync(bundleDir, { recursive: true });
});

afterEach(() => {
  rmSync(plugin, { recursive: true, force: true });
});

describe("readRelease: hooks/VERSION first (R2)", () => {
  test("omp's copy: plugin.json says current, hooks/VERSION holds the release", () => {
    manifest("current");
    versionFile("11.24.0\n");
    expect(readRelease(bundleDir)).toBe("11.24.0");
  });

  test("hooks/VERSION wins when plugin.json holds a release too", () => {
    manifest("11.23.0");
    versionFile("11.24.0\n");
    expect(readRelease(bundleDir)).toBe("11.24.0");
  });

  for (const [what, write] of [
    ["missing", () => {}],
    ["empty", () => versionFile("")],
    ["holding no release", () => versionFile("current\n")],
  ] as const) {
    test(`hooks/VERSION ${what}: plugin.json's release`, () => {
      manifest("11.23.0");
      write();
      expect(readRelease(bundleDir)).toBe("11.23.0");
    });
  }

  test("neither: this package's package.json, one directory above the bundle's", () => {
    manifest("current");
    writeFileSync(join(plugin, "hooks", "package.json"), JSON.stringify({ name: "@derio-net/fr-omp-extension", version: "11.22.0" }));
    expect(readRelease(bundleDir)).toBe("11.22.0");
  });

  test("nothing readable: no release", () => {
    manifest("current");
    expect(readRelease(bundleDir)).toBeUndefined();
  });
});

describe("releaseIn: only the release, never other text from the file", () => {
  test("the first line's release, whatever follows it", () => {
    versionFile("11.24.0-rc.1 $(touch /tmp/x) \u001b[31m\nsecond line\n");
    expect(releaseIn(join(plugin, "hooks", "VERSION"))).toBe("11.24.0-rc.1");
  });

  test("a file that cannot be read holds none", () => {
    mkdirSync(join(plugin, "hooks", "VERSION"));
    expect(releaseIn(join(plugin, "hooks", "VERSION"))).toBeUndefined();
  });
});
