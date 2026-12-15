// The omp extension's release, which the core's S1 transition gate reads
// (packages/fr-harness-core/src/marker.ts `setReleaseSource`; spec 2026-12-15-omp-harness §B).
//
// omp loads the bundle from an installed Claude plugin at `<plugin>/hooks/pre/fr-omp.js`, so
// the release is the `version` of `<plugin>/.claude-plugin/plugin.json`, two directories above
// the bundle; in the source tree (`packages/fr-omp-extension/src`) it is this package's own
// package.json one directory up (never another package's). Read at each decision.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { majorMinor, setReleaseSource } from "@derio-net/fr-harness-core/src/marker";

const PACKAGE_NAME = "@derio-net/fr-omp-extension";
const PLUGIN_NAME = "super-fr";
const MODULE_DIR = dirname(fileURLToPath(import.meta.url));

function versionOf(path: string, name: string): string | undefined {
  try {
    const manifest = JSON.parse(readFileSync(path, "utf-8"));
    const version = manifest?.version;
    return manifest?.name === name && typeof version === "string" && majorMinor(version) ? version : undefined;
  } catch {
    return undefined;
  }
}

/** The release `dir` (the bundle's directory) names. */
export function readRelease(dir: string): string | undefined {
  return (
    versionOf(join(dir, "..", "..", ".claude-plugin", "plugin.json"), PLUGIN_NAME) ??
    versionOf(join(dir, "..", "package.json"), PACKAGE_NAME)
  );
}

/** Where the release is read from: this module's directory, or *dir* (tests pin a side). */
export function setVersionDir(dir: string | undefined): void {
  const from = dir ?? MODULE_DIR;
  setReleaseSource(() => readRelease(from));
}

setVersionDir(undefined);
