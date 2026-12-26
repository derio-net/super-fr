// Drive a DELIVERED OpenCode plugin bundle with one `shell` call and print its verdict on one line:
// `refused: <reason>` or `allowed`. tests/scenarios/approval-shell-guard.sh runs it against the
// copy scripts/deliver-opencode-plugin.sh installs, so the scenario judges the delivered file.
//
//   bun run tests/scenarios/_opencode_shell.ts <index.js> <session-id> <directory> <command>
//
// Every session it is asked about is a top-level one living in <directory>. The environment
// (HOME, FR_SENTINEL_DIR, FR_SESSIONS_DIR) is the caller's.
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [bundle, sessionID, directory, command] = process.argv.slice(2);
if (!bundle || !sessionID || !directory || command === undefined) {
  console.error("usage: _opencode_shell.ts <index.js> <session-id> <directory> <command>");
  process.exit(2);
}

type Hook = (event: unknown) => Promise<void>;
const hooks = new Map<string, Hook>();
const register = (domain: string) => async (name: string, callback: Hook) => {
  hooks.set(`${domain}:${name}`, callback);
  return { dispose: () => undefined };
};
const ctx = {
  location: { directory, project: { id: "prj", directory, canonical: directory } },
  session: {
    get: async ({ sessionID: id }: { sessionID: string }) => ({ id, parentID: undefined, location: { directory } }),
    hook: register("session"),
  },
  tool: { hook: register("tool") },
  shell: { hook: register("shell") },
  event: { subscribe: () => (async function* () {})() },
};

// The bundle is named on the command line: the delivered copy, not these sources.
const mod = (await import(pathToFileURL(resolve(bundle)).href)) as {
  default: { setup: (ctx: unknown) => Promise<(() => void) | void> };
};
const cleanup = await mod.default.setup(ctx);
const before = hooks.get("tool:execute.before");
if (!before) {
  console.error("the bundle registered no execute.before hook");
  process.exit(2);
}
try {
  await before({ tool: "shell", sessionID, input: { command } });
  console.log("allowed");
} catch (error) {
  console.log(`refused: ${error instanceof Error ? error.message : String(error)}`);
}
if (typeof cleanup === "function") cleanup();
process.exit(0);
