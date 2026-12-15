// The acceptance nag — the OpenCode 2 port of plugins/super-fr/hooks/fr-acceptance-nag.sh
// (spec 2026-10-20-opencode-2-support R9).
//
// super-fr-parity: fr-acceptance-nag.sh
//
// At a top-level session's FIRST model request, `ctx.session.hook("context")`
// appends one system part carrying `fr acceptance status --brief` — the open
// acceptance debt. It never rewrites the operator's prompt text.
//
// The text, the repo checks and the once-per-session rule are the core's
// (packages/fr-harness-core/src/nag.ts). This half: the `context` hook, the top-level
// check (child sessions are skipped, and a session that cannot be looked up is not
// assumed to be top-level), and the session's own directory. NEVER THROWS.
import { firstServe, nagFor, nagRunner, type NagRunner, DEFAULT_NAG_TIMEOUT_MS } from "@derio-net/fr-harness-core/src/nag";
import { sessionDirectory, type SessionInfo } from "@derio-net/fr-harness-core/src/session-dir";

/** `globalThis` key for the nag's process-wide once-per-session memory. */
export const SHARED_SERVED = Symbol.for("super-fr.fr-opencode-plugin.nag.served");

export function sharedServed(): Set<string> {
  const slot = globalThis as Record<symbol, Set<string> | undefined>;
  return (slot[SHARED_SERVED] ??= new Set<string>());
}

export type NagHandlerOptions = {
  /** `ctx.session` — `get({sessionID})`. */
  session: unknown;
  directory: string;
  /** Test seam. Default: `fr <args>` in `cwd`, bounded. */
  runFr?: NagRunner;
  timeoutMs?: number;
  /** Once-per-session memory. The plugin passes `sharedServed()`, because
   * OpenCode 2 can load the delivered plugin twice (phase-1 finding
   * p1-v2-loads-sources-dir-as-plugin): module state is per copy, globalThis is
   * not, so each copy would otherwise nag every top-level session again. */
  served?: Set<string>;
};

type ContextEvent = { sessionID?: unknown; system?: unknown };

/** The session's info when the lookup succeeded and it is top-level, else undefined. */
async function topLevelInfo(session: unknown, id: string): Promise<SessionInfo | undefined> {
  const get = (session as { get?: unknown } | null | undefined)?.get;
  if (typeof get !== "function") return undefined;
  const info = (await (get as (r: { sessionID: string }) => Promise<unknown>).call(session, { sessionID: id })) as
    | SessionInfo
    | null
    | undefined;
  if (!info || typeof info !== "object" || info.id !== id) return undefined;
  return info.parentID === undefined || info.parentID === null ? info : undefined;
}

export function createNagHandler(options: NagHandlerOptions) {
  const runFr = options.runFr ?? nagRunner(options.timeoutMs ?? DEFAULT_NAG_TIMEOUT_MS);
  const served = options.served ?? new Set<string>();

  return async (event: ContextEvent | null | undefined): Promise<void> => {
    try {
      if (!event || !Array.isArray(event.system)) return;
      const sessionID = event.sessionID;
      if (!firstServe(served, sessionID)) return; // remembered before any await
      // One lookup gives both the top-level check and the directory fr is asked
      // in: the session's own, which can be another checkout than the plugin's.
      const info = await topLevelInfo(options.session, sessionID);
      if (!info) return;

      const text = await nagFor(sessionDirectory(info, options.directory), runFr);
      if (text) (event.system as { type: "text"; text: string }[]).push({ type: "text", text });
    } catch {
      // Fail open, always. See the header.
    }
  };
}
