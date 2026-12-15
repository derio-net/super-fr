// Where a nested tool call's relative paths mean something, and how far an `ast_edit` path
// reaches (spec 2026-12-15-omp-harness R6, §D; review finding p3-r2).
//
// A tool run inside `bash` reaches the extension as its own `tool_call`, naming its parent by
// `parentToolCallId` (plan journal omp-h1). Its relative paths mean the parent shell's
// directory, not the session's: the parent's own `cwd` input, or wherever a `cd` in its command
// moved it. So the extension remembers each bash call's directory until its `tool_result`, and a
// nested call whose parent is unknown, or whose parent's command changes directory, cannot be
// placed: its input is unreadable, and the write gate blocks it.
//
// An `ast_edit` path that is a directory or a glob rewrites every matching file under it, so the
// edit decision for one path (which judges the path's parent directory) does not cover it. It is
// acceptable only when the directory it names lies inside a valid isolation workspace or inside a
// git repo that is not fr-enabled; anything else (no toplevel at all, e.g. `/`, or an ancestor
// of a base clone) is blocked.
import { normalizeTarget } from "@derio-net/fr-harness-core/src/edit";
import type { MarkerResolution } from "@derio-net/fr-harness-core/src/marker";
import { statSync } from "node:fs";
import { join } from "node:path";

/** A bash call's place, remembered until its tool_result. */
export type ShellPlace = { cwd: string; changesDir: boolean };

/** At most this many bash calls are remembered at once; the oldest is dropped first. */
export const MAX_SHELLS = 256;

// A word that changes the shell's directory, at a command position (start, or after a
// separator, a subshell or a group opener). Deliberately broad: a false match only blocks a
// nested call, never allows one.
const CHANGES_DIR = /(^|[\s;&|(){`!])(cd|pushd|popd)(?=$|[\s;&|()<>])/;

export function changesDir(command: string): boolean {
  return CHANGES_DIR.test(command);
}

/** The bash calls in flight, by toolCallId. */
export class Shells {
  private readonly places = new Map<string, ShellPlace>();

  remember(id: string, place: ShellPlace): void {
    this.places.delete(id);
    this.places.set(id, place);
    while (this.places.size > MAX_SHELLS) {
      const oldest = this.places.keys().next().value;
      if (oldest === undefined) break;
      this.places.delete(oldest);
    }
  }

  forget(id: string): void {
    this.places.delete(id);
  }

  /** The directory a nested call's relative paths mean, or undefined when it cannot be told. */
  directoryFor(parentId: string): string | undefined {
    const place = this.places.get(parentId);
    return place && !place.changesDir ? place.cwd : undefined;
  }

  get size(): number {
    return this.places.size;
  }
}

const GLOB = /[*?[{]/;

export type Resolve = (file: string) => MarkerResolution;

export type Scope = { verdict: "path" } | { verdict: "allow" } | { verdict: "block"; reason: string };

/** How far one `ast_edit` path reaches: `path` when it is neither a directory nor a glob (the
 * ordinary edit decision judges it), `allow` when the directory it names lies inside a valid
 * workspace or a plain (not fr-enabled) git repo, else `block` with the reason. */
export function astEditScope(base: string, target: string, resolve: Resolve): Scope {
  const refusal = (why: string) => ({
    verdict: "block" as const,
    reason:
      `fr-isolation: ast_edit over \`${target}\` blocked — ${why}, so it reaches files fr cannot ` +
      "list; a directory or glob is allowed only inside an fr-isolation workspace or a git repo " +
      "that is not fr-enabled. Narrow it to the workspace, or set FR_BASE_OK=1 for a deliberate write.",
  });
  let directory = target;
  const glob = GLOB.test(target);
  if (glob) {
    const segments = target.split("/");
    const first = segments.findIndex((segment) => GLOB.test(segment));
    if (segments.slice(first).includes("..")) return refusal("it is a glob that climbs with `..`");
    const prefix = segments.slice(0, first).join("/");
    directory = prefix !== "" ? prefix : target.startsWith("/") ? "/" : ".";
  }
  let resolved: string;
  try {
    resolved = normalizeTarget(base, directory);
  } catch (error) {
    return { verdict: "block", reason: error instanceof Error ? error.message : String(error) };
  }
  if (!glob) {
    let isDir = false;
    try {
      isDir = statSync(resolved).isDirectory();
    } catch {
      isDir = false;
    }
    if (!isDir) return { verdict: "path" };
  }
  const resolution = resolve(join(resolved, ".fr-ast-edit-scope"));
  if (resolution.toplevel && (resolution.hasValidMarker || !resolution.frEnabled)) return { verdict: "allow" };
  if (!resolution.toplevel) return refusal(`\`${resolved}\` is inside no git repository`);
  return refusal(`\`${resolved}\` is inside an fr-enabled repo outside an fr-isolation workspace`);
}
