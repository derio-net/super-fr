// The acceptance nag's decision half (spec 2026-10-20-opencode-2-support R9; spec
// 2026-12-15-omp-harness R4): whether a repo keeps acceptance rows, which `fr` to ask, the
// text a session is given, and the once-per-session rule. When the nag runs (a top-level
// session's first model request) and where its text goes are each adapter's.
//
// Rules, as in the bash hook (plugins/super-fr/hooks/fr-acceptance-nag.sh):
//   - at most ONCE per top-level session (remembered before the spawn, so a
//     failing `fr` is not retried on every request);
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
import { dirname, join, resolve } from "node:path";

import { runFr as runResolvedFr } from "./fr";
import { placementEnabled, switchRefMaybe } from "./marker";
import type { RunAnswer } from "./spawn";

export const DEFAULT_NAG_TIMEOUT_MS = 10_000;

/** `fr <args>` in `cwd`. */
export type NagRunner = (cwd: string, args: string[]) => Promise<RunAnswer>;

/** The default runner: the trusted `fr`, bounded. */
export function nagRunner(timeoutMs: number = DEFAULT_NAG_TIMEOUT_MS): NagRunner {
  return (cwd, args) => runResolvedFr(args, { cwd, timeoutMs });
}

/** The checkout's own acceptance directory: the `fr`-absent fallback. */
function checkoutAcceptanceDir(root: string): string {
  return join(root, "docs", "acceptance"); // fr-paths-fallback
}

/** Whether the repo keeps acceptance rows. On a quiet or stealth repo (found without `fr`: the
 * `.fr-isolation` marker, or an `origin/fr` ref on the filesystem, then the placement) the rows
 * are not in the checkout and no settings variable names where they are, since the clean layout
 * (spec 2026-12-12-fr-branch-layout): the answer is yes, and `fr acceptance status --brief` says
 * whether there are any. Everywhere else a fragment under docs/acceptance/features/ (spec
 * 2026-11-04-repo-feature-settings R16), or the retired matrix still waiting for its migration
 * (R19), so `fr` can say it is stale. A plain repo spawns nothing. Never throws. */
export function hasAcceptance(root: string): boolean {
  try {
    if ((existsSync(join(root, ".fr-isolation")) || switchRefMaybe(root)) && placementEnabled(root)) {
      return true;
    }
    const dir = checkoutAcceptanceDir(root);
    const features = join(dir, "features");
    if (existsSync(features) && readdirSync(features).some((name) => name.endsWith(".yaml"))) {
      return true;
    }
    return existsSync(join(dir, "matrix.yaml"));
  } catch {
    return false;
  }
}

/** The nearest ancestor holding `.git` (file or dir) — no spawn. */
export function repoRootOf(directory: string): string | undefined {
  let dir = resolve(directory);
  for (;;) {
    if (existsSync(join(dir, ".git"))) return dir;
    const parent = dirname(dir);
    if (parent === dir) return undefined;
    dir = parent;
  }
}

/** The artifact gate's commit notice (`fr.artifacts.trigger.COMMIT_NOTICE_PREFIX`). */
const COMMIT_NOTICE = "fr: migrated and committed";

const STALE_SKIPPED =
  "acceptance nag skipped: artifacts stale — in an fr-isolation workspace (`fr isolation up --branch <branch>`) " +
  "the next fr command migrates and commits them; elsewhere run `fr migrate artifacts --yes` on a branch\n";

/** The text `fr acceptance status --brief`'s answer gives the session, or undefined. */
export function nagText(answer: RunAnswer): string | undefined {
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
  return text;
}

/** The nag for a session working in `directory`: undefined (and no spawn) outside a repo or
 * in one with no acceptance rows, else `fr acceptance status --brief`'s text. */
export async function nagFor(directory: string, runFr: NagRunner): Promise<string | undefined> {
  const root = repoRootOf(directory);
  if (!root || !hasAcceptance(root)) return undefined;
  return nagText(await runFr(root, ["acceptance", "status", "--brief"]));
}

/** The once-per-session rule: true the first time `sessionID` is seen, and it is
 * remembered at once, before any await, so a failing `fr` is not asked again. */
export function firstServe(served: Set<string>, sessionID: unknown): sessionID is string {
  if (typeof sessionID !== "string" || sessionID === "" || served.has(sessionID)) return false;
  served.add(sessionID);
  return true;
}
