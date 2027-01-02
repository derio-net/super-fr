// The plugin the bundle is delivered in, and every file the extension reads from it. omp loads
// the bundle from `<plugin>/hooks/pre/fr-omp.js` (scripts/build-ts.sh omp), so the plugin is two
// directories above it. In the source tree (`packages/fr-omp-extension/src`) the plugin paths
// name nothing, and the package's own package.json is one directory up.
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

/** The directory of the running module: the bundle's, once built. */
export const BUNDLE_DIR = dirname(fileURLToPath(import.meta.url));

export type PluginFiles = {
  /** `hooks/VERSION`: the release, in omp's copy of the plugin (scripts/install.sh writes it). */
  version: string;
  /** `.claude-plugin/plugin.json`: `current` in omp's copy, the release anywhere else. */
  manifest: string;
  /** The source tree's package.json (this package's). */
  packageJson: string;
  /** The shipped rules. */
  rules: string;
  /** The status line's segment. */
  statusScript: string;
};

/** The files of the plugin whose bundle sits in `bundleDir`. */
export function pluginFiles(bundleDir: string): PluginFiles {
  const root = join(bundleDir, "..", "..");
  return {
    version: join(root, "hooks", "VERSION"),
    manifest: join(root, ".claude-plugin", "plugin.json"),
    packageJson: join(bundleDir, "..", "package.json"),
    rules: join(root, "rules"),
    statusScript: join(root, "scripts", "fr-statusline-segment.sh"),
  };
}
