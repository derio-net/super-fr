// The edit gate's decision for one target path — the TypeScript port of
// plugins/super-fr/hooks/fr-isolation-required.sh (see that script for the authoritative
// decision-logic comments). Harness-neutral (spec 2026-12-15-omp-harness R4, R6): it takes a
// directory and a path and returns fr's refusal, or undefined to allow. Which tool calls name
// which paths is each adapter's (OpenCode: its index.ts; omp: fr-omp-extension's paths.ts),
// and so is the FR_BASE_OK escape, which an adapter reads before it asks.
//
// (Its parity marker is on the adapter lines that run it.)
import { lstatSync, readlinkSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, resolve } from "node:path";

import { matchesAllowlist, resolveMarker, switchDifferNote, type MarkerResolution } from "./marker";

/** `target` with a leading `~` or `~/` expanded to the home directory, as a shell and the
 * harness tools expand it (marker.ts expands it the same way); any other form unchanged. */
export function expandHome(target: string): string {
  const home = process.env.HOME || homedir();
  if (target === "~") return home;
  if (target.startsWith("~/")) return join(home, target.slice(2));
  return target;
}

/** `target` resolved against `directory` (a leading `~` is the home directory, never a
 * directory named `~`), every symlink followed. Throws (with fr's message) when a link
 * cannot be inspected or the chain exceeds 40 hops. */
export function normalizeTarget(directory: string, target: string): string {
  let resolved = resolve(directory, expandHome(target));
  for (let hops = 0; hops < 40; hops += 1) {
    let stat: ReturnType<typeof lstatSync>;
    try {
      stat = lstatSync(resolved);
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === "ENOENT") return resolved;
      throw new Error(`fr-isolation: cannot inspect target symlink: ${resolved}`);
    }
    if (!stat.isSymbolicLink()) return resolved;
    resolved = resolve(dirname(resolved), readlinkSync(resolved));
  }
  throw new Error("fr-isolation: target symlink chain exceeds 40 hops");
}

/** The refusal for writing `target` (relative to `directory`), or undefined to allow.
 * Fail closed: a target that cannot be inspected is refused with the reason. `resolve` is the
 * marker resolution to use (default `resolveMarker`); an adapter judging many paths in one call
 * passes a cached one (omp, spec §D's shared budget). */
export function decideEditPath(
  directory: string,
  target: string,
  resolve: (file: string) => MarkerResolution = resolveMarker
): string | undefined {
  let file: string;
  try {
    file = normalizeTarget(directory, target);
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
  const resolution = resolve(file);
  if (!resolution.toplevel || !resolution.frEnabled) return undefined; // not fr-enabled — allow
  if (resolution.hasValidMarker) return undefined; // valid isolation workspace — allow
  if (resolution.placementTarget) return undefined; // the quiet fr worktree / stealth clone (pr1431-r6)
  if (matchesAllowlist(resolution.toplevel, file)) return undefined;

  if (resolution.drift) {
    const { marker, head } = resolution.drift;
    return (
      `fr-isolation: edit to \`${target}\` blocked — this workspace was registered for ` +
      `${marker} but has ${head} checked out, so fr's state no longer describes it. ` +
      `Switch back with \`git switch ${marker}\`; to keep working on ${head}, then give ` +
      `it its own workspace with \`fr isolation up --branch ${head}\` (#553).`
    );
  }
  return (
    `fr-isolation: edit to \`${target}\` blocked — not inside an fr-isolation ` +
    "workspace." +
    switchDifferNote(resolution.toplevel) +
    " Enter isolation (`fr isolation up --branch <branch>` / fr-goal) and edit in the " +
    "worktree; or add the path to `.fr/isolation-allow`; or set FR_BASE_OK=1 for " +
    "a deliberate base-clone edit. See ~/.claude/rules/fr-isolation-required.md (#328)."
  );
}

/** The refusal for a write whose target paths cannot all be read, judged in `directory`:
 * refused anywhere in an fr-enabled repo (even an isolated worktree: the call is ambiguous),
 * allowed outside one. */
export function decideUnresolvableTarget(directory: string): string | undefined {
  let resolution: ReturnType<typeof resolveMarker>;
  try {
    resolution = resolveMarker(normalizeTarget(directory, ".fr-unresolvable-patch-target"));
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
  if (!resolution.toplevel || !resolution.frEnabled) return undefined;
  if (!resolution.hasValidMarker) {
    return (
      "fr-isolation: edit with an unresolvable patch target blocked — not inside an fr-isolation " +
      "workspace. Enter isolation (`fr isolation up --branch <branch>` / fr-goal) and edit in the worktree; " +
      "or add the path to `.fr/isolation-allow`; or set FR_BASE_OK=1 for a deliberate " +
      "base-clone edit. See ~/.claude/rules/fr-isolation-required.md (#328)."
    );
  }
  // A malformed patch is ambiguous even in an isolated worktree.
  return "fr-isolation: edit with an unresolvable patch target blocked";
}
