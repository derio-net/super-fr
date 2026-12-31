// A fake omp ExtensionAPI: it records every `pi.on(<event>, handler)` registration and
// dispatches events to them the way omp 19.6.1 does (one handler call per registration,
// `(event, ctx)`), returning what the handlers return. The events are the captures under
// tests/fixtures/omp/ (spec 2026-12-15-omp-harness §H); a capture of the
// `{ev, agent, sid, event}` form carries its own ctx, and a bare `tool_call` capture takes the
// ctx a test gives it.
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";

import type { ExtensionAPI, OmpContext } from "../src/omp";

export const FIXTURES = resolve(import.meta.dir, "..", "..", "..", "tests", "fixtures", "omp");

type Handler = (event: unknown, ctx: OmpContext) => unknown;

/** omp's shell-config slice, `api.pi.settings.getShellConfig()`. omp 19.9.1 keeps a cached copy
 * of process.env as the shells' environment and rebuilds it once the main session's
 * session_start handlers have ended (spec 2026-12-batch-omp-command-visibility, Background).
 * The switches stand for the hosts that do not: `absent` (no slice), `throws`, `drop` (names
 * omp leaves out, as with a project `.env` that names them), `set` (other values), `stale`
 * (never rebuilt). */
export type ShellSlice = {
  absent?: boolean;
  throws?: boolean;
  drop?: string[];
  set?: Record<string, string>;
  stale?: boolean;
};

export type FakeHost = {
  api: ExtensionAPI;
  events: () => string[];
  /** Every handler registered for `event`, called in order; the results of those that
   * returned something. */
  dispatch: (event: string, payload: unknown, ctx: OmpContext) => Promise<unknown[]>;
  /** The one handler's answer (the extension registers each event once). */
  answer: (event: string, payload: unknown, ctx: OmpContext) => Promise<unknown>;
};

export function fakeHost(shell: ShellSlice = {}): FakeHost {
  const handlers = new Map<string, Handler[]>();
  const build = (): Record<string, string | undefined> => {
    const env: Record<string, string | undefined> = { ...process.env, ...shell.set };
    for (const name of shell.drop ?? []) delete env[name];
    return env;
  };
  let shellEnv = build();
  const api: ExtensionAPI = {
    on(event: string, handler: Handler) {
      const list = handlers.get(event) ?? [];
      list.push(handler);
      handlers.set(event, list);
    },
  };
  if (!shell.absent) {
    api.pi = {
      settings: {
        getShellConfig: () => {
          if (shell.throws) throw new Error("no shell config");
          return { shell: "/bin/sh", env: shellEnv };
        },
      },
    };
  }
  const dispatch = async (event: string, payload: unknown, ctx: OmpContext) => {
    const out: unknown[] = [];
    for (const handler of handlers.get(event) ?? []) {
      const answer = await handler(payload, ctx);
      if (answer !== undefined) out.push(answer);
    }
    if (event === "session_start" && ctx.agent?.kind !== "sub" && !shell.stale) shellEnv = build();
    return out;
  };
  return {
    api,
    events: () => [...handlers.keys()].sort(),
    dispatch,
    answer: async (event, payload, ctx) => (await dispatch(event, payload, ctx))[0],
  };
}

export type Agent = { kind: "main" | "sub"; id: string; parentId?: string };
export const MAIN: Agent = { kind: "main", id: "Main" };

/** A ctx as omp passes it: the session's cwd, agent, session id and a status recorder. */
export function ctxFor(
  cwd: string,
  sid = "sid-main",
  agent: Agent = MAIN,
  statuses?: Array<[string, string | undefined]>
): OmpContext {
  return {
    cwd,
    agent,
    sessionManager: { getSessionId: () => sid },
    ui: {
      setStatus: (key: string, text: string | undefined) => {
        statuses?.push([key, text]);
      },
    },
  };
}

/** A fixture file, parsed. */
export function fixture(rel: string): Record<string, unknown> {
  return JSON.parse(readFileSync(join(FIXTURES, rel), "utf-8")) as Record<string, unknown>;
}

/** A `tool_call` capture as the event a handler receives. */
export function toolCall(rel: string): { toolName: string; toolCallId: string; input: Record<string, unknown> } {
  return fixture(join("tool_call", rel)) as never;
}

/** An `{ev, agent, sid, event}` capture: the event (a redacted `systemPromptParts` becomes the
 * `systemPrompt: string[]` omp sends, each part's head standing for the part) and its agent
 * and session id. */
export function captured(rel: string): { name: string; event: Record<string, unknown>; agent: Agent; sid: string } {
  const raw = fixture(join("events", rel)) as { ev: string; agent: Agent; sid: string; event: Record<string, unknown> };
  const event = { ...raw.event };
  if (Array.isArray(event.systemPromptParts)) {
    event.systemPrompt = (event.systemPromptParts as Array<{ head: string }>).map((p) => p.head);
    delete event.systemPromptParts;
  }
  return { name: raw.ev, event, agent: raw.agent, sid: raw.sid };
}
