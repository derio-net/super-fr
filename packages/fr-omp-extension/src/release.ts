// The omp extension's release, which the core's S1 transition gate reads
// (packages/fr-harness-core/src/marker.ts `setReleaseSource`; spec 2026-12-15-omp-harness §B) and
// the stale-guard notice compares (index.ts; spec 2027-01-omp-plugin-recovery R7).
//
// Where the release is, in each delivery (the files are named in plugin.ts):
//   * omp's copy of the plugin, which scripts/install.sh builds: its plugin.json says `current`,
//     so omp's plugin directory is the same for every release, and the release is the first
//     line of `<plugin>/hooks/VERSION` (spec 2027-01-omp-plugin-recovery R2);
//   * a plugin installed any other way (Claude Code's marketplace, or the GitHub marketplace
//     added to omp by hand): the `version` of `<plugin>/.claude-plugin/plugin.json`;
//   * the source tree (`packages/fr-omp-extension/src`): this package's own package.json one
//     directory up, never another package's.
// Read in that order, at each decision.
import { readFileSync } from "node:fs";

import { majorMinor, setReleaseSource } from "@derio-net/fr-harness-core/src/marker";

import { BUNDLE_DIR, pluginFiles } from "./plugin";

const PACKAGE_NAME = "@derio-net/fr-omp-extension";
const PLUGIN_NAME = "super-fr";
/** A release at the start of a line: `X.Y`, `X.Y.Z`, a pre-release and build suffix. */
const RELEASE = /^\s*(\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z.]{1,40})?(?:\+[0-9A-Za-z.]{1,40})?)(?![0-9A-Za-z.+-])/;

function versionOf(path: string, name: string): string | undefined {
  try {
    const manifest = JSON.parse(readFileSync(path, "utf-8"));
    const version = manifest?.version;
    return manifest?.name === name && typeof version === "string" && majorMinor(version) ? version : undefined;
  } catch {
    return undefined;
  }
}

/** The release on the first line of `path` (hooks/VERSION), and nothing else the file holds;
 * undefined when it cannot be read or holds none. */
export function releaseIn(path: string): string | undefined {
  try {
    return RELEASE.exec(readFileSync(path, "utf-8").split("\n", 1)[0])?.[1];
  } catch {
    return undefined;
  }
}

/** The release `dir` (the bundle's directory) names. */
export function readRelease(dir: string): string | undefined {
  const files = pluginFiles(dir);
  return releaseIn(files.version) ?? versionOf(files.manifest, PLUGIN_NAME) ?? versionOf(files.packageJson, PACKAGE_NAME);
}

/** Where the release is read from: this module's directory, or *dir* (tests pin a side). */
export function setVersionDir(dir: string | undefined): void {
  const from = dir ?? BUNDLE_DIR;
  setReleaseSource(() => readRelease(from));
}

setVersionDir(undefined);
