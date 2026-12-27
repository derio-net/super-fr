// OpenCode plugin: deny Edit/Write-class tool calls targeting tracked
// source in an fr-enabled repo unless a valid .fr-isolation marker is
// present. Ports plugins/super-fr/hooks/fr-isolation-required.sh (a Claude
// Code PreToolUse hook) to OpenCode's tool `execute.before` hook — see that
// script for the authoritative decision-logic comments; this file mirrors
// its behavior exactly (fail-closed on ambiguity, same two escape hatches).
//
// OpenCode 2 loads a plugin only as a DEFINITION — `export default { id, setup }`
// — and registers every hook through the context `setup` receives
// (spec 2026-10-20-opencode-2-support §A). A 1.x hook object is refused at load
// ("Plugin must export a default definition with an id and an effect or setup
// function"), which left every gate below inert.
//
// The `super-fr-parity:` marker below is how `fr harness parity --check`
// observes what this plugin ports: OpenCode has no registration file, only
// source, so the marker IS the declaration (spec §3.B). Add one line per
// shipped hook this plugin ports; `fr.harness.observe` errors if a marker
// names a script absent from plugins/super-fr/hooks/.
// super-fr-parity: fr-isolation-required.sh
//
// The event subscription below is the OpenCode half of the idle guard (gh#518)
// — see ./idle.ts. It CONTINUES an idle run where Claude Code's Stop hook
// blocks the stop, which is why parity.yaml declares it `partial`, not `enforced`.
// super-fr-parity: fr-run-idle-guard.sh
//
// `execute.before` also carries the child-session claim (gh#530) — see
// ./claim.ts. It ports no hook script (a Claude Code dispatch returns its id at
// once), so it has no marker; parity.yaml's `dispatch-holder-identity` row
// describes it.
//
// Run-session identity needs no plugin code on OpenCode 2: OpenCode itself
// places the ISSUING session's id in every spawned command's environment as
// `OPENCODE_SESSION_ID` (measured 2026-10-20; see spec 2026-10-20-opencode-2
// R6). fr reads it and walks `parent_id` to the root. A plugin-side export
// was built and removed: `create.before` never sees the id, and the id the
// shell receives is already correct.
//
// `create.before` carries the fr-binary pin (super-fr#746) — see ./pin.ts:
// the fr this plugin spawns, exported for the shell tool as FR_HARNESS_FR. It is
// the OpenCode half of Claude Code's SessionStart hook:
// super-fr-parity: fr-binary-pin.sh
//
// Phase 2 of the OpenCode 2 port (spec 2026-10-20-opencode-2-support R3, R4,
// R9, R10, R11) adds the bash enforcement around a live pipeline:
//   - sentinel — `execute.after` on a completed `skill` call arms the session's
//     pipeline sentinel (fr-pipeline-sentinel.sh);
//   - guard — `execute.before` on `shell` refuses base-repo commands while it
//     is armed, judging the WHOLE command line (fr-isolation-guard.sh); its
//     contract with the bash script is the captured verdict table
//     tests/fixtures/hooks/guard-verdicts.yaml;
//   - push — the merged-PR push guard on the same hook (fr-merged-pr-push-guard.sh);
//   - approval — on the same hook, a session working on a run (or a child of one) is refused a
//     `gh` merge, ready or approval-label command (fr-approval-guard.sh);
//   - ./nag — the acceptance nag, one system part at a top-level session's
//     first model request (fr-acceptance-nag.sh);
//   - ./bind — attach on `fr isolation up|exec` / `fr run start`
//     and on `session.deleted` (fr-session-bind.sh, fr-session-unbind.sh);
//   - ./rules — the shipped rules delivered into `<plugin dir>/rules/`, appended
//     as system parts on the `context` hook unless already present (no marker:
//     parity does not model rule delivery).
// The sentinel, guard and push decisions are whole modules of the harness-neutral core
// (packages/fr-harness-core, spec 2026-12-15-omp-harness R4); the OpenCode hooks that
// run them are in this file, so their markers are here:
// super-fr-parity: fr-pipeline-sentinel.sh
// super-fr-parity: fr-isolation-guard.sh
// super-fr-parity: fr-merged-pr-push-guard.sh
// super-fr-parity: fr-approval-guard.sh
// ./nag and ./bind carry their own marker, on the handler it credits; parity.yaml
// declares every OpenCode cell.
//
// The shell gate, the push guard, the edit gate and the sentinel judge in the
// SESSION's directory — the `location.directory` of the session the event names,
// looked up once per session (./session) — never the plugin's, because one
// OpenCode server can hold sessions in another checkout (gh#1371, #1552). Claude
// Code's hooks read the session's `cwd` from the hook input, so the two now agree.
// A failed lookup falls back to the plugin's directory. Unbind alone stays in the
// plugin's directory (consumer-delivery R7): a deleted session has nothing to ask.
//
// A CHILD session (an OpenCode subagent) has no sentinel of its own: the shell
// gate and the push guard judge it with its nearest armed ancestor's sentinel
// (the core's sentinel `gatingSession`, ./session `createSessionAncestry`), and a child's
// completed pipeline skill arms its ROOT session, as on Claude Code, where a
// subagent shares the root's session id (spec 2026-12-01-opencode-child-guard).
//
// EXPORT DISCIPLINE: this module's only export is the default definition.
// Helpers live in ./idle, ./claim, ./pin, ./nag, ./bind, ./rules, ./release and
// ./session, and in the core's marker, sentinel, guard, push, approval, git, fr and spawn.
import type { Plugin } from "@opencode/plugin";
import { dirname, isAbsolute, join } from "node:path";
import { fileURLToPath } from "node:url";
import { resolveGit } from "@derio-net/fr-harness-core/src/git";
import { decideShell } from "@derio-net/fr-harness-core/src/guard";
import { decideEditPath, decideUnresolvableTarget } from "@derio-net/fr-harness-core/src/edit";
import { warnIfFrUnresolved } from "@derio-net/fr-harness-core/src/marker";
import { decideApproval } from "@derio-net/fr-harness-core/src/approval";
import { decidePush } from "@derio-net/fr-harness-core/src/push";
import { announceWalkStop, gatingSession } from "@derio-net/fr-harness-core/src/sentinel";
import { HARNESS_LABEL, isPipelineSkillCall, writeSkillSentinel } from "./sentinel";
import { createBindHandler, createUnbindHandler, shellCwd } from "./bind";
import { createClaimHandler, sharedClaimed } from "./claim";
import { createIdleHandler, runIdleLoop, sharedActedOn } from "./idle";
import { createNagHandler, sharedServed } from "./nag";
import { createPinHandler, type ShellCreateEvent } from "./pin";
// Side effect: names this plugin's release to the core's S1 transition gate.
import "./release";
import { createRulesHandler } from "./rules";
import {
  createSessionAncestry,
  createSessionDirectoryResolver,
  sharedSessionDirectories,
  sharedSessionParents,
} from "./session";

// This is intentionally a short exclusion list, not a writer allowlist: new
// path-carrying tools fail closed. The shell tool (`shell` in OpenCode 2,
// `bash` before) is not judged here: the shell gate (./guard) judges its whole
// command line. The other built-ins can only read files.
const NON_WRITING_TOOLS = new Set(["bash", "shell", "glob", "grep", "list", "read"]);
const PATH_KEYS = new Set([
  "filePath",
  "path",
  "file",
  "filename",
  "file_path",
  "paths",
  "files",
  "source",
  "source_path",
  "destination",
  "destination_path",
  "target",
  "target_path",
  "oldPath",
  "newPath",
  "old_path",
  "new_path",
]);
const PATCH_KEYS = new Set(["patchText", "patch", "diff"]);
const PATCH_PREFIXES = ["*** Add File:", "*** Update File:", "*** Delete File:", "*** Move to:"];
const MAX_PATH_BYTES = 4096;
// A path is one line and fits in PATH_MAX; a multi-line or huge string is a
// content/patch blob, never a target. Without this, `write` whose `content`
// begins with `//` is read as an absolute path and the gate refuses the call
// with "cannot inspect target symlink" (ENAMETOOLONG) — found while fixing
// gh#1221.

interface Targets {
  paths: string[];
  unresolvablePatch: boolean;
}

function looksLikePath(value: string): boolean {
  return !value.includes("\n") && value.length <= MAX_PATH_BYTES;
}

function collectPathValues(value: unknown, key: string | undefined, targets: Set<string>): void {
  if (typeof value === "string") {
    if ((key !== undefined && PATH_KEYS.has(key)) || (looksLikePath(value) && isAbsolute(value))) {
      targets.add(value);
    }
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value) collectPathValues(item, key, targets);
    return;
  }
  if (value && typeof value === "object") {
    for (const [childKey, childValue] of Object.entries(value)) {
      collectPathValues(childValue, childKey, targets);
    }
  }
}

function extractTargets(input: unknown): Targets {
  if (!input || typeof input !== "object") return { paths: [], unresolvablePatch: false };
  const args = input as Record<string, unknown>;

  const targets = new Set<string>();
  collectPathValues(args, undefined, targets);
  let unresolvablePatch = false;
  for (const [key, value] of Object.entries(args)) {
    if (!PATCH_KEYS.has(key) || typeof value !== "string") continue;
    let found = false;
    // Match OpenCode's apply_patch parser: split only on LF, then match its
    // exact prefixes and trim the suffix.
    for (const line of value.split("\n")) {
      const prefix = PATCH_PREFIXES.find((candidate) => line.startsWith(candidate));
      if (!prefix) continue;
      targets.add(line.slice(prefix.length).trim());
      found = true;
    }
    if (!found) unresolvablePatch = true;
  }
  return { paths: [...targets].filter(Boolean), unresolvablePatch };
}

// The event is NOT annotated here with a hand-copied OpenCode type: the call
// site passes the real `execute.before` event, so a renamed field is a compile
// error there (the gate's one assumption is that the tool name is `tool`).
type GateEvent = { tool: string; input?: unknown };

/** The edit gate: throws to reject the call, which OpenCode 2 allows from
 * `execute.before` alone. */
/** True when the edit gate passes the call without judging it, so it needs no
 * directory (and the hook need not look the session up for it). */
function gateSkips(event: GateEvent): boolean {
  // OpenCode cannot intercept filesystem effects of Bash. Other known
  // read-only tools are excluded; every remaining tool is inspected.
  if (typeof event.tool === "string" && NON_WRITING_TOOLS.has(event.tool)) return true;
  // Deliberate base-clone edit — the documented escape hatch.
  return process.env.FR_BASE_OK === "1";
}

async function gate(directory: string, event: GateEvent): Promise<void> {
  if (gateSkips(event)) return;

  const targets = extractTargets(event.input);
  if (targets.unresolvablePatch) {
    const refusal = decideUnresolvableTarget(directory);
    if (refusal) throw new Error(refusal);
  }
  // Each target through the core's edit decision (packages/fr-harness-core/src/edit.ts).
  for (const target of targets.paths) {
    const refusal = decideEditPath(directory, target);
    if (refusal) throw new Error(refusal);
  }
}

/** One warning per process: a reload (`setup` runs again) must not repeat it. */
let announcedMissingGit = false;

/**
 * gh#1221: git is this plugin's other load-bearing dependency, and with it
 * unreachable every toplevel probe answers "no repo", so both gates degrade to
 * allow — the bash guard's documented fail-open posture
 * (`plugins/super-fr/hooks/lib/fr-isolation-decision.sh`). Fail-open is
 * deliberate; staying SILENT about it is not, because the operator then reads an
 * allow as a verified decision. So say it once, at load, where it is fixable.
 */
function warnIfGitUnresolved(): void {
  if (announcedMissingGit || resolveGit() !== null) return;
  announcedMissingGit = true;
  console.error(
    "super-fr: no executable git found (PATH and FR_GIT_CANDIDATES); the isolation " +
      "gates will FAIL OPEN (allow every edit and shell command). Install git or set " +
      "FR_GIT_CANDIDATES=/abs/path/to/git. See gh#1221."
  );
}

const plugin: Plugin.Plugin = {
  id: "super-fr",
  async setup(ctx) {
    warnIfGitUnresolved();
    warnIfFrUnresolved();
    const directory = ctx.location.directory;
    const claimChild = createClaimHandler({
      session: ctx.session,
      directory,
      claimed: sharedClaimed(),
    });
    const exportPin = createPinHandler();
    const idle = createIdleHandler({ session: ctx.session, directory, actedOn: sharedActedOn() });
    const bind = createBindHandler({ session: ctx.session, directory });
    // Unbind stays in the plugin's directory (consumer-delivery R7).
    const unbind = createUnbindHandler({ directory });
    const rules = createRulesHandler({ rulesDir: join(dirname(fileURLToPath(import.meta.url)), "rules") });
    const nag = createNagHandler({ session: ctx.session, directory, served: sharedServed() });
    // Where the gates judge: the event's session's own directory, else the plugin's.
    const sessionDir = createSessionDirectoryResolver({
      session: ctx.session,
      fallback: directory,
      cache: sharedSessionDirectories(),
      parents: sharedSessionParents(),
    });
    const ancestry = createSessionAncestry({ session: ctx.session, cache: sharedSessionParents() });

    await ctx.tool.hook("execute.before", async (event) => {
      // Before the gate, and whatever the tool: a child's first call of ANY
      // kind is the earliest moment it can be named. Neither throws.
      await claimChild(event);
      // Look the session up only when a gate will judge this call: an uncached
      // failed lookup is paid per call, so a read-only tool pays nothing (p1-r1).
      const judged = event.tool === "shell" || !gateSkips(event);
      const here = judged ? await sessionDir(event.sessionID) : directory;
      if (event.tool === "shell") {
        // The shell gate decides on the WHOLE command line, before any path
        // inspection (R3); a refusal rejects this call alone.
        const input = (event.input ?? {}) as { command?: unknown; workdir?: unknown };
        const command = typeof input.command === "string" ? input.command : "";
        const cwd = shellCwd(here, input.workdir);
        // A child session is judged with the nearest armed ancestor's sentinel.
        const gateID = await gatingSession(event.sessionID, ancestry, HARNESS_LABEL);
        const refusal = decideShell(command, cwd, gateID);
        if (refusal) throw new Error(refusal);
        const pushRefusal = await decidePush(command, cwd, gateID);
        if (pushRefusal) throw new Error(pushRefusal);
        // A child works on its root's run: its own and its ancestors' bindings and sentinels. The
        // session's own directory counts too, not the call's `workdir`.
        const approvalRefusal = await decideApproval(command, here, async () => [
          event.sessionID,
          ...(await ancestry(event.sessionID)).ancestors,
        ]);
        if (approvalRefusal) throw new Error(approvalRefusal);
      }
      await gate(here, event);
    });
    await ctx.tool.hook("execute.after", async (event) => {
      // Neither throws: they follow a call that already ran.
      // Only a completed skill call can arm the sentinel; any other call skips
      // the session lookup (p1-r1).
      if (event.tool === "skill" && event.status === "completed") {
        const cwd = await sessionDir(event.sessionID);
        // A child arms its ROOT session (R7); an incomplete walk arms the child itself.
        // Only a pipeline skill can arm, so only it pays the walk (p1-r1).
        const walked = isPipelineSkillCall(event) ? await ancestry(event.sessionID) : { ancestors: [], complete: false };
        const key = walked.complete && walked.ancestors.length > 0 ? walked.ancestors[walked.ancestors.length - 1] : undefined;
        if (isPipelineSkillCall(event) && !walked.complete && typeof event.sessionID === "string") {
          announceWalkStop(HARNESS_LABEL, event.sessionID, walked.stopped ?? "lookup", "a pipeline skill it completes arms only itself, not its top-level session");
        }
        writeSkillSentinel(event, cwd, key);
      }
      await bind(event);
    });
    await ctx.session.hook("context", async (event) => {
      await rules(event as never);
      await nag(event);
    });
    await ctx.shell.hook("create.before", async (event) => {
      await exportPin(event as ShellCreateEvent);
    });

    const controller = new AbortController();
    void runIdleLoop(
      ctx.event,
      async (event) => {
        await unbind(event);
        await idle(event);
      },
      controller.signal
    );
    return () => controller.abort();
  },
};

export default plugin;
