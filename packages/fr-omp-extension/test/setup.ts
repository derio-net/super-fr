// Preloaded before every test file (bunfig.toml): pin the pre-9.2 side of S1's transition
// (spec 2026-11-28-s1-followups R10). release.ts reads the release from the installed plugin's
// .claude-plugin/plugin.json two directories above the bundle, else this package's
// package.json, whose version moves with every release; so the suite reads a fixture plugin
// manifest of 9.1.0 instead.
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { setVersionDir } from "../src/release";

const plugin = mkdtempSync(join(tmpdir(), "fr-omp-open-version-"));
mkdirSync(join(plugin, ".claude-plugin"));
mkdirSync(join(plugin, "hooks", "pre"), { recursive: true });
writeFileSync(join(plugin, ".claude-plugin", "plugin.json"), JSON.stringify({ name: "super-fr", version: "9.1.0" }));
setVersionDir(join(plugin, "hooks", "pre"));
delete process.env.FR_OLD_PATHS;

export const OPEN_VERSION_DIR = join(plugin, "hooks", "pre");
