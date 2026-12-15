// The shipped rules for OpenCode (consumer-delivery R2).
//
// OpenCode never reads `~/.claude/rules/`, so install delivers the rules into
// `<plugin dir>/rules/` (scripts/deliver-opencode-plugin.sh) and this handler
// appends each as a system part on the `context` hook. It runs on every
// request, and the hook's `system` may already hold a rule: from a kept part
// of an earlier request, from another loaded copy of this plugin, or from
// opencode.json's `instructions`. So a rule is appended only when no existing
// part already CONTAINS its text, or names the same rule file in an
// `Instructions from: <path>/<file>` header (opencode.json's loader writes
// one), so a checkout whose mirror differs from the installed copy (version
// skew while developing super-fr) still gets one copy. No session lookup: children and top-level
// sessions alike get the rules. Not a ported hook, so no parity marker.
//
// The texts and the duplicate test are the core's (packages/fr-harness-core/src/rules.ts);
// this is the `context` hook over them.
//
// A missing `rules/` dir is silent: it is the designed state of the in-tree
// plugin (`.opencode/plugins/` re-exports this package, and nothing delivers
// rules beside it). A dir that EXISTS but cannot be listed, or a rule file that
// cannot be read, is a broken install: one stderr line names it, and the failed
// load is not cached, so a later request tries again.
//
// NEVER THROWS.
import { readdirSync, readFileSync } from "node:fs";

import { loadRules, missingRules, type Rule } from "@derio-net/fr-harness-core/src/rules";

export type RulesHandlerOptions = {
  rulesDir: string;
  /** Test seam: the directory listing. */
  readdir?: (dir: string) => string[];
  /** Test seam: reading one rule file. */
  readFile?: (path: string) => string;
  /** Test seam: where a warning line goes (stderr, as the plugin's other warnings). */
  warn?: (line: string) => void;
};

type ContextEvent = { sessionID?: unknown; system?: unknown };

export function createRulesHandler(options: RulesHandlerOptions) {
  let cached: Rule[] | undefined;
  const readdir = options.readdir ?? ((d: string) => readdirSync(d));
  const readFile = options.readFile ?? ((p: string) => readFileSync(p, "utf8"));
  const warn = options.warn ?? ((line: string) => console.error(line));

  return async (event: ContextEvent | null | undefined): Promise<void> => {
    try {
      if (!event || !Array.isArray(event.system)) return;
      let rules = cached;
      if (rules === undefined) {
        const loaded = loadRules(options.rulesDir, readdir, readFile, warn);
        rules = loaded.rules;
        if (loaded.complete) cached = rules; // a failed read is retried next request
      }
      const system = event.system as unknown[];
      for (const rule of rules) {
        // One rule at a time, against the parts as they now stand: a rule file listed
        // twice is still appended once.
        if (missingRules([rule], system).length > 0) system.push({ type: "text", text: rule.text });
      }
    } catch {
      // Fail open, always.
    }
  };
}
