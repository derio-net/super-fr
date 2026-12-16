// The OpenCode plugin's release, which the core's S1 transition gate reads
// (packages/fr-harness-core/src/marker.ts `setReleaseSource`; spec 2026-11-28-s1-followups R7,
// spec 2026-12-15-omp-harness §B).
//
// The release is `VERSION` beside this module, which scripts/deliver-opencode-plugin.sh writes
// beside the delivered bundle; else, in the source tree, this package's own package.json one
// directory up (never another package's). It is read at each decision, as it was before the
// gate moved to the core.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { majorMinor, setReleaseSource } from "@derio-net/fr-harness-core/src/marker";

const PACKAGE_NAME = "@derio-net/fr-opencode-plugin";
const MODULE_DIR = dirname(fileURLToPath(import.meta.url));

/** The release `dir` holds: its `VERSION`, else `<dir>/../package.json` when that is this package's. */
export function readRelease(dir: string): string | undefined {
  try {
    const version = readFileSync(join(dir, "VERSION"), "utf-8");
    if (majorMinor(version)) return version;
  } catch {
    // no VERSION: the source tree
  }
  try {
    const pkg = JSON.parse(readFileSync(join(dir, "..", "package.json"), "utf-8"));
    return pkg?.name === PACKAGE_NAME && typeof pkg.version === "string" ? pkg.version : undefined;
  } catch {
    return undefined;
  }
}

/** Where the release is read from: this module's directory, or *dir* (tests pin a side). */
export function setVersionDir(dir: string | undefined): void {
  const from = dir ?? MODULE_DIR;
  setReleaseSource(() => readRelease(from));
}

setVersionDir(undefined);
