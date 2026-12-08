// What the handlers read off a session's info — shared, so nag, bind, claim and
// idle all ask the same question the same way (consumer-delivery R4-R7).

export type SessionInfo = { id?: unknown; parentID?: unknown; location?: { directory?: unknown } | null };

/** Where fr is asked: the session's own `location.directory` (gh#1371 — a
 * session can live in another checkout than the plugin), else `fallback`. */
export function sessionDirectory(info: SessionInfo, fallback: string): string {
  const directory = info.location?.directory;
  return typeof directory === "string" && directory !== "" ? directory : fallback;
}

// The gates follow the session (gh#1371, #1552): the shell gate, the edit gate
// and the pipeline sentinel judge in the `location.directory` of the session an
// event names, as Claude Code's hooks judge in the hook input's `cwd`. One
// OpenCode server can hold sessions in another checkout than the plugin's; judged
// in the plugin's directory, a base-clone command there could pass and a
// workspace command be refused. Spec 2026-11-19-consumer-followups R4.

/** `globalThis` key for the process-wide session-id → directory cache. */
export const SHARED_SESSION_DIRECTORIES = Symbol.for("super-fr.fr-opencode-plugin.session.directories");

/** Shared across plugin reloads (OpenCode 2 can load the delivered plugin twice),
 * as `sharedClaimed()` and `sharedServed()` are. */
export function sharedSessionDirectories(): Map<string, string> {
  const slot = globalThis as Record<symbol, Map<string, string> | undefined>;
  return (slot[SHARED_SESSION_DIRECTORIES] ??= new Map<string, string>());
}

/** `globalThis` key for the process-wide session-id → parentID cache ("" = root). */
export const SHARED_SESSION_PARENTS = Symbol.for("super-fr.fr-opencode-plugin.session.parents");

export function sharedSessionParents(): Map<string, string> {
  const slot = globalThis as Record<symbol, Map<string, string> | undefined>;
  return (slot[SHARED_SESSION_PARENTS] ??= new Map<string, string>());
}

const DEFAULT_LOOKUP_TIMEOUT_MS = 2000;

/** One bounded `session.get`: the answered info of exactly that session, else
 * `undefined` (no `get`, a rejection, a timeout, a non-object or foreign-id
 * answer). A late rejection is swallowed. Never rejects. */
async function boundedLookup(session: unknown, sessionID: string, timeoutMs: number): Promise<SessionInfo | undefined> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    const get = (session as { get?: unknown } | null | undefined)?.get;
    if (typeof get !== "function") return undefined;
    const timeout = new Promise<undefined>((resolve) => {
      timer = setTimeout(() => resolve(undefined), timeoutMs);
    });
    const lookup = Promise.resolve().then(() => get.call(session, { sessionID }));
    // A lookup that rejects after the timer won must not surface as an
    // unhandled rejection.
    lookup.catch(() => undefined);
    const info = (await Promise.race([lookup, timeout])) as SessionInfo | null | undefined;
    if (!info || typeof info !== "object" || info.id !== sessionID) return undefined;
    return info;
  } catch {
    return undefined;
  } finally {
    if (timer !== undefined) clearTimeout(timer);
  }
}

function parentOf(info: SessionInfo): string {
  return typeof info.parentID === "string" ? info.parentID : "";
}

export type SessionAncestryOptions = {
  /** `ctx.session` — only its `get({sessionID})` is used. */
  session: unknown;
  /** Each lookup slower than this counts as failed. Default 2000 (R4). */
  timeoutMs?: number;
  /** Answered parent links by session id. The plugin passes `sharedSessionParents()`. */
  cache?: Map<string, string>;
};

const MAX_HOPS = 16;

/** Why a walk stopped short of a root: a lookup that failed, timed out or
 * answered wrongly; a parent link seen twice; or the hop cap. */
export type WalkStop = "lookup" | "cycle" | "cap";

/** A walk's result. `stopped` is set exactly when `complete` is false. */
export type Ancestry = { ancestors: string[]; complete: boolean; stopped?: WalkStop };

/** A session's ancestors, parent first, and whether the walk reached a root.
 * Failures end the walk with what was found (`complete: false`); only answered
 * lookups are cached. Never rejects (R4, R5). */
export function createSessionAncestry(
  options: SessionAncestryOptions
): (sessionID: unknown) => Promise<Ancestry> {
  const { session } = options;
  const timeoutMs = options.timeoutMs ?? DEFAULT_LOOKUP_TIMEOUT_MS;
  const cache = options.cache ?? sharedSessionParents();
  return async (sessionID) => {
    const ancestors: string[] = [];
    try {
      if (typeof sessionID !== "string" || sessionID === "") return { ancestors, complete: false, stopped: "lookup" };
      const seen = new Set<string>([sessionID]);
      let current = sessionID;
      for (let hop = 0; hop < MAX_HOPS; hop += 1) {
        let parent = cache.get(current);
        if (parent === undefined) {
          const info = await boundedLookup(session, current, timeoutMs);
          if (!info) return { ancestors, complete: false, stopped: "lookup" };
          parent = parentOf(info);
          cache.set(current, parent);
        }
        if (parent === "") return { ancestors, complete: true };
        if (seen.has(parent)) return { ancestors, complete: false, stopped: "cycle" };
        seen.add(parent);
        ancestors.push(parent);
        current = parent;
      }
      // Cap reached: complete only if the last ancestor is a root — asked once
      // more when its own link is not cached yet (p1-r3).
      let last = cache.get(current);
      if (last === undefined) {
        const info = await boundedLookup(session, current, timeoutMs);
        if (!info) return { ancestors, complete: false, stopped: "lookup" };
        last = parentOf(info);
        cache.set(current, last);
      }
      return last === "" ? { ancestors, complete: true } : { ancestors, complete: false, stopped: "cap" };
    } catch {
      return { ancestors, complete: false, stopped: "lookup" };
    }
  };
}

export type SessionDirectoryResolverOptions = {
  /** `ctx.session` — only its `get({sessionID})` is used. */
  session: unknown;
  /** The plugin's directory: the answer whenever the lookup fails. */
  fallback: string;
  /** A lookup slower than this counts as failed. Default 2000 (R4). */
  timeoutMs?: number;
  /** Found directories by session id. The plugin passes `sharedSessionDirectories()`. */
  cache?: Map<string, string>;
  /** Answered parent links (R6): the lookup this resolver already makes feeds the ancestry walk. */
  parents?: Map<string, string>;
};

/** The session's own directory — top-level or child, never its parent's — or
 * `fallback` when the lookup fails, times out, answers about another session or
 * names no directory. Only a found directory is cached, so a failure is asked
 * again next call. Never rejects. */
export function createSessionDirectoryResolver(
  options: SessionDirectoryResolverOptions
): (sessionID: unknown) => Promise<string> {
  const { session, fallback, parents } = options;
  const timeoutMs = options.timeoutMs ?? DEFAULT_LOOKUP_TIMEOUT_MS;
  const cache = options.cache ?? new Map<string, string>();
  return async (sessionID) => {
    if (typeof sessionID !== "string" || sessionID === "") return fallback;
    const known = cache.get(sessionID);
    if (known !== undefined) return known;
    try {
      const info = await boundedLookup(session, sessionID, timeoutMs);
      if (!info) return fallback;
      parents?.set(sessionID, parentOf(info));
      const directory = sessionDirectory(info, "");
      if (directory === "") return fallback;
      cache.set(sessionID, directory);
      return directory;
    } catch {
      return fallback;
    }
  };
}
