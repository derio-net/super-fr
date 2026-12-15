// The acceptance nag — the OpenCode 2 port of plugins/super-fr/hooks/fr-acceptance-nag.sh
// (spec 2026-10-20-opencode-2-support R9).
//
// super-fr-parity: fr-acceptance-nag.sh
//
// At a top-level session's FIRST model request, `ctx.session.hook("context")`
// appends one system part carrying `fr acceptance status --brief` — the open
// acceptance debt. It never rewrites the operator's prompt text.
//
// Rules, as in the bash hook:
//   - at most ONCE per top-level session (remembered before the spawn, so a
//     failing `fr` is not retried on every request);
//   - child sessions are skipped, and a session that cannot be looked up is not
//     assumed to be top-level;
//   - a repo with no acceptance fragment (docs/acceptance/features/*.yaml) and
//     no retired docs/acceptance/matrix.yaml returns BEFORE any process spawn
//     (the repo root is found on the filesystem, not via git). That holds for a plain
//     repo: the placement is looked for (git for the switch, `fr settings paths`) only
//     when the filesystem shows a `.fr-isolation` marker or a `refs/remotes/origin/fr`
//     ref, loose, packed or in a reftable (review p6-r8);
//   - `fr` is the absolute file `resolveFr` names, never a bare name a relative PATH
//     entry could answer from the repo (review p6-r2);
//   - bounded (a short timeout), silent on every failure — except the stale
//     artifact refusal, which says why the nag is missing;
//   - NEVER THROWS.
import { existsSync, readdirSync } from "node:fs";
import { dirname, isAbsolute, join, resolve } from "node:path";
import { runFr as runResolvedFr } from "@derio-net/fr-harness-core/src/fr";
import { frPaths, placementEnabled, switchRefMaybe } from "@derio-net/fr-harness-core/src/marker";
import { sessionDirectory, type SessionInfo } from "@derio-net/fr-harness-core/src/session-dir";
import type { RunAnswer } from "@derio-net/fr-harness-core/src/spawn";

const DEFAULT_TIMEOUT_MS = 10_000;

/** The acceptance directory: the placement's answer (`fr settings paths --json
 * --no-create`) on a quiet or stealth repo (R1, R26: it is not in the checkout there), else
 * the checkout's own layout, which is also the fallback when `fr` gives no usable answer.
 * A plain repo (no marker file, no `origin/fr` ref on the filesystem) spawns nothing. */
function acceptanceDirOf(root: string): string {
  const candidate = existsSync(join(root, ".fr-isolation")) || switchRefMaybe(root);
  if (candidate && placementEnabled(root)) {
    const named = frPaths(root)?.acceptanceDir;
    if (named !== undefined && isAbsolute(named)) return named;
  }
  return join(root, "docs", "acceptance"); // fr-paths-fallback
}

/** Whether the repo keeps acceptance rows: a fragment under <acceptance dir>/features/
 * (spec 2026-11-04-repo-feature-settings R16), or the retired matrix still waiting
 * for its migration (R19), so `fr` can say it is stale. Never throws. */
export function hasAcceptance(root: string): boolean {
  try {
    const dir = acceptanceDirOf(root);
    const features = join(dir, "features");
    if (existsSync(features) && readdirSync(features).some((name) => name.endsWith(".yaml"))) {
      return true;
    }
    return existsSync(join(dir, "matrix.yaml"));
  } catch {
    return false;
  }
}

/** The artifact gate's commit notice (`fr.artifacts.trigger.COMMIT_NOTICE_PREFIX`). */
const COMMIT_NOTICE = "fr: migrated and committed";

const STALE_SKIPPED =
  "acceptance nag skipped: artifacts stale — in an fr-isolation workspace (`fr isolation up --branch <branch>`) " +
  "the next fr command migrates and commits them; elsewhere run `fr migrate artifacts --yes` on a branch\n";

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
  runFr?: (cwd: string, args: string[]) => Promise<RunAnswer>;
  timeoutMs?: number;
  /** Once-per-session memory. The plugin passes `sharedServed()`, because
   * OpenCode 2 can load the delivered plugin twice (phase-1 finding
   * p1-v2-loads-sources-dir-as-plugin): module state is per copy, globalThis is
   * not, so each copy would otherwise nag every top-level session again. */
  served?: Set<string>;
};

type ContextEvent = { sessionID?: unknown; system?: unknown };

/** The nearest ancestor holding `.git` (file or dir) — no spawn. */
function repoRootOf(directory: string): string | undefined {
  let dir = resolve(directory);
  for (;;) {
    if (existsSync(join(dir, ".git"))) return dir;
    const parent = dirname(dir);
    if (parent === dir) return undefined;
    dir = parent;
  }
}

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
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const runFr =
    options.runFr ??
    ((cwd: string, args: string[]): Promise<RunAnswer> => runResolvedFr(args, { cwd, timeoutMs }));
  const served = options.served ?? new Set<string>();

  return async (event: ContextEvent | null | undefined): Promise<void> => {
    try {
      if (!event || !Array.isArray(event.system)) return;
      const sessionID = event.sessionID;
      if (typeof sessionID !== "string" || sessionID === "" || served.has(sessionID)) return;

      served.add(sessionID); // before any await: one attempt per session
      // One lookup gives both the top-level check and the directory fr is asked
      // in: the session's own, which can be another checkout than the plugin's.
      const info = await topLevelInfo(options.session, sessionID);
      if (!info) return;

      const root = repoRootOf(sessionDirectory(info, options.directory));
      if (!root || !hasAcceptance(root)) return;

      const answer = await runFr(root, ["acceptance", "status", "--brief"]);
      let text: string | undefined;
      const err = answer.stderr ?? "";
      if (answer.code !== 0) {
        if (err.includes("must be migrated") || err.includes("migrate artifacts")) {
          text = STALE_SKIPPED;
        }
      } else {
        const out = answer.stdout.replace(/\n+$/, "");
        if (out.includes("disabled by repo setting")) {
          text = "acceptance disabled by repo setting\n"; // R6, as the bash hook says it
        } else if (out !== "" && !out.includes("no acceptance debt")) {
          text = `Acceptance debt in this repo (backfill owed — details: fr acceptance status):\n${out}\n`;
        }
      }
      // The gate may have migrated and committed on the way in (spec
      // 2026-11-01-auto-migrate-own-commit R11): relay its one-line notice first,
      // on a refusal too: a partial migration commits, then exits 2 (review p1-r4).
      const notice = err.split("\n").find((line) => line.startsWith(COMMIT_NOTICE));
      if (notice) text = `${notice}\n${text ?? ""}`;
      if (text) (event.system as { type: "text"; text: string }[]).push({ type: "text", text });
    } catch {
      // Fail open, always. See the header.
    }
  };
}
