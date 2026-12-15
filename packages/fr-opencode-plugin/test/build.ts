// A delivered plugin, as scripts/deliver-opencode-plugin.sh makes one: the server entry
// bundled with the core it imports (spec 2026-12-15-omp-harness §C). A copy of src/ is no
// longer a delivered plugin: its imports of @derio-net/fr-harness-core resolve only here.
//
// The bundle is made by the `bun build` CLI in a child process, as the build script runs
// it; `Bun.build` inside a test process failed to resolve the core on a second call.
import { execFileSync } from "node:child_process";
import { join } from "node:path";

/** Bundle src/index.ts into `<outdir>/index.js` and return that path. */
export function buildServer(outdir: string): string {
  const entry = join(import.meta.dir, "..", "src", "index.ts");
  execFileSync(process.execPath, ["build", "--target=bun", "--format=esm", entry, "--outdir", outdir], {
    stdio: ["ignore", "ignore", "pipe"],
  });
  return join(outdir, "index.js");
}
