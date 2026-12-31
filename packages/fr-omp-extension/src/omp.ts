// The slice of omp's extension API this extension reads (omp 19.6.1, measured: plan journal
// omp-h1..omp-h6, omp-h21). omp ships no type package for it, so these are written from the
// captures under tests/fixtures/omp/ and every field is read defensively: a handler that meets
// a shape it does not know returns its surface's own verdict, never throws.

/** `ctx.agent`: `main` for the session the operator drives, `sub` for a `task` subagent, whose
 * `parentId` is its parent AGENT's id (`Main`), not a session id. */
export type AgentInfo = { kind?: unknown; id?: unknown; parentId?: unknown; name?: unknown };

/** The handler's second argument. `cwd` is a getter on omp's context object. */
export type OmpContext = {
  cwd?: unknown;
  agent?: AgentInfo;
  sessionManager?: { getSessionId?: () => unknown };
  ui?: { setStatus?: (key: string, text: string | undefined) => void };
};

/** omp's settings as the extension API exposes them, `pi.pi.settings` (omp 19.9.1, measured:
 * spec 2026-12-batch-omp-command-visibility). `getShellConfig().env` is the environment omp
 * gives each `bash` call: a copy of its process.env, rebuilt once the main session's
 * session_start handlers have ended, without what a project `.env` names. */
export type OmpSettings = { getShellConfig?: () => { env?: unknown } | undefined };

/** `export default function (pi: ExtensionAPI)`; `pi.on(<event>, handler)`. The event is
 * whatever omp sends; each handler narrows it itself. */
export type ExtensionAPI = {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  on(event: string, handler: (event: any, ctx: OmpContext) => unknown): void;
  pi?: { settings?: OmpSettings };
};

/** A `tool_call` handler's verdicts: block the call, or replace its input. */
export type ToolCallAnswer = { block: true; reason: string } | { input: Record<string, unknown> } | undefined;
