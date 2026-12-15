---
fr_schema: 3
---
# omp (oh-my-pi) as a fully supported fr harness

## Background

fr runs on Claude Code (the native plugin `plugins/super-fr`, hooks in
`plugins/super-fr/hooks/hooks.json`), OpenCode 2.x (the TypeScript plugin
`packages/fr-opencode-plugin`, about 3,300 lines, plus the `.opencode/` mirrors) and Hermes.
`fr.harness.model.HARNESSES` is `("claude-code", "opencode", "hermes", "codex",
"copilot-cli")`; omp is not in it. A November design (`feat/copilot-plugin`, stopped at
brainstorm, nothing shipped) covered Copilot CLI, Pi and omp together; this feature takes omp
alone (decision `d-scope`).

Facts this design rests on, measured 2026-12-15 on omp 19.6.1 (Homebrew, the operator's
machine, a throwaway `HOME`) and read from `github.com/can1357/oh-my-pi` at the same version:

- **Packaging.** `omp plugin marketplace add <path>` accepts this repo's Claude marketplace
  (`derio-net--super-fr`) and `omp plugin install super-fr@derio-net--super-fr` installs the
  plugin into `~/.omp/plugins/cache/plugins/…`. omp's `claude-plugins` discovery provider
  loads, from an installed Claude plugin, `skills/`, `rules/`, `commands/`, `agents/`,
  `.mcp.json` and `hooks/pre|post/<file>`. It never reads `hooks/hooks.json`. A hook file is
  loaded only when its name ends in `.ts` or `.js` (`Bve` in the binary), as an **extension
  module**; a `.sh` file there is discovered and never run. An agent from a Claude plugin has
  its `model` discarded and its tools translated to omp names.
- **Extension API.** `export default function (pi: ExtensionAPI)`, `pi.on(<event>, handler)`.
  - `tool_call` `{toolCallId, parentToolCallId?, toolName, input}` returns `{block, reason}` or
    `{input}` (replaces the arguments); **an error or timeout in a handler blocks the tool**
    (default 30 s).
  - `session_stop` `{session_id, session_file?, stop_hook_active, …}` returns `{continue: true,
    additionalContext}` (advisory, capped at 8) or Claude's `{decision: "block", reason}`
    (not capped). It never fires for a task subagent.
  - `session_start`, `session_shutdown` (2 s budget), `before_agent_start` (returns
    `systemPrompt: string[]` or `message`), `before_subagent_spawn` `{agent, invocationKind,
    …}` returning `{model?, block?, reason?}`, `tool_result`, `user_bash`.
  - `ctx.sessionManager.getSessionId()`, `ctx.agent` `{kind: main|sub, id, parentId?}`,
    `ctx.ui.setStatus(key, text)`.
- **Tools.** `bash {command, timeout?, pty?, …}`, no env input; every command gets
  `PI_SESSION_ID`, `PI_SESSION_FILE`, `PI_TOOL_CALL_ID`. `write {path, content}`. `edit` has
  five wire modes chosen per model or setting (`sloppy` default: `{input}` with `@@:open
  <path>`; `hashline`: `{input}` with `[<path>#<tag>]` sections; `apply_patch`: `*** Update
  File: <path>`; `replace {path, old_string, new_string}`; `patch {path, edits[]}`); the
  event view may carry derived `path`/`paths` fields. `task {context, tasks: [{agent, task,
  model?, isolated?, …}]}`; `isolated` exists only when `task.isolation.enabled`.
- **Context.** Task subagents drop `AGENTS.md` and keep `RULES.md` and `CLAUDE.md`.
- **CLI.** `--model <provider/id>` (fuzzy without a provider), `--session-id <uuid>` (open, or
  start under it), `--resume`, `--restore <id|path>` (resume, then finish the interrupted turn
  and its subagents), `-p`. `omp models` lists models.
- **Storage.** Transcripts are `~/.omp/agent/sessions/<encoded-cwd>/<ts>_<sessionId>.jsonl`;
  each assistant message carries `usage {input, output, cacheRead, cacheWrite, totalTokens,
  cost {…, total}}`, `provider`, `model`; `model_usage` entries record side calls.
- **herdr.** herdr 0.9.5's `agent start --kind` accepts `omp`. `fr_herdr.runner.HARNESSES` is
  `claude` and `opencode`; restart, replacement and recovery are written for those two.

Open facts the first phase measures before anything depends on them (Design §G).

## Requirements

| ID | Requirement |
|---|---|
| R1 | `fr.harness.model.HARNESSES` gains `omp`; every `parity.yaml` surface carries an `omp` cell, and `TOOL_VOCABULARY`, `ARGUMENT_VOCABULARY` and the prose harness labels gain their `omp` entries. |
| R2 | Every `omp` cell is at least as strong as the `opencode` cell of the same surface (`enforced` > `partial` > `advisory` > `absent` > `unsupported`), or carries a `scope_note` naming the omp capability that is missing. No `omp` cell is `unsupported`. `fr-phase-executor-guard`, `fr-run-idle-guard`, `fr-isolation-required`, `fr-isolation-guard` and `fr-merged-pr-push-guard` are `enforced` on omp. |
| R3 | `fr harness parity --check` observes `omp` from `// super-fr-parity:` markers in the omp adapter's source and fails on a declared `omp` cell no marker backs. |
| R4 | The harness-neutral modules of `packages/fr-opencode-plugin` (marker, git, fr, spawn, guard, push, nag, pin, rules, idle, bind, sentinel) move into one package, `packages/fr-harness-core`. The OpenCode plugin imports them and keeps its behaviour: its bun tests assert what they asserted before, and OpenCode's delivered plugin directory still loads. |
| R5 | A new package, `packages/fr-omp-extension`, is the omp adapter over `fr-harness-core`. A build script bundles it into one self-contained module, `plugins/super-fr/hooks/pre/fr-omp.js`, committed. The bundle's header records a digest of its sources; a Python tripwire fails when the digest is stale, and CI's bun job rebuilds it and fails on any byte difference. Claude Code's behaviour is unchanged by the file. |
| R6 | On omp the extension blocks, with fr's reason, a file write to a path the edit gate denies, for `write` and for every `edit` wire mode (`sloppy`, `hashline`, `apply_patch`, `replace`, `patch`); an `edit` whose target paths cannot all be read is blocked (fail closed). |
| R7 | On omp the extension applies the shell gate and the merged-PR push guard to `bash` `command`, and the shell gate to `user_bash`. |
| R8 | On omp every model-issued `bash` command runs with the binary pin (`FR_HARNESS_FR`) and `FR_HARNESS=omp` in its environment, by a prefix the extension adds to `input.command`; the command the model wrote is otherwise unchanged. |
| R9 | On omp the extension runs the pipeline sentinel, session bind on `session_start` and unbind on `session_shutdown`, the acceptance nag once per session, and the status line through `ctx.ui.setStatus`. |
| R10 | On omp the idle guard answers `session_stop` of the main session with `{decision: "block", reason}` naming the next command whenever `fr run check --idle` says the run is idle, at most once per run position, as the Claude Code Stop hook does. |
| R11 | The five shipped rules reach every omp session, the main session and each task subagent, exactly once. |
| R12 | On omp, fr-goal dispatches a phase executor and the spec reviewer through the `task` tool, using the agents `plugins/super-fr/agents/` provides. The extension's `before_subagent_spawn` sets the subagent's model to the model of the run's open dispatch record for that agent, read from `fr`; with no open record it sets nothing. A `task` call that asks for an isolated workspace for `fr-phase-executor` or `fr-spec-reviewer` is blocked, naming super-fr#420. With no `task` tool, fr-goal runs the phase inline as it does today. |
| R13 | `fr.harness.detect` recognises an omp session from `FR_HARNESS=omp`, and the session id from `PI_SESSION_ID`. |
| R14 | The run's session and the gates that read a session store (`operator-gate`, `out-of-scope-operator-guard`, `spec-review-independence`, `visual-evidence`, `deliver-tests-provenance`, `dispatch-holder-identity`) read omp's session JSONL: the top-level session of the calling process, never a subagent's. A store fr cannot read records the evidence as unverified with a warning, as on OpenCode, never as passed. |
| R15 | `fr.usage` has an omp reader over the session JSONL that returns the harness's own tokens and dollars per session, side calls included, and returns `unavailable`, never zeros, when it cannot read them. `fr usage` classifies omp's tool names. |
| R16 | `fr models` accepts omp bindings in omp's `provider/id` form and refuses another form by name; the binding check reports an omp binding's health from `omp models`, or `unprobed` with the reason when omp cannot answer. |
| R17 | `fr_herdr` runs omp: the harness table gains `omp` (herdr kind `omp`, `--model`), a batch whose `launch.harness` is `omp` dispatches into a herdr tab that starts `omp --session-id <uuid> --model <model>` with the uuid fr chose and recorded, takes up the brief, and status, focus, message, close and adopt work for it as for Claude. |
| R18 | `fr_herdr` restarts an idle omp session, replaces it on a new model and recovers it after its pane is lost, each by reopening the recorded session id with `--restore`, so the run's turn and its subagents carry on; it refuses, naming the session, when no session id was recorded. |
| R19 | `scripts/install.sh`, when `omp` is on `PATH`, registers the installed marketplace with omp and installs or upgrades `super-fr` from it; `--uninstall` removes only those; with no `omp`, nothing omp-related runs. |
| R20 | Skill, agent and rule prose names an omp-specific tool or argument only inside a scoped `**Harness — <topic>:**` clause; the clauses that name OpenCode's or Claude Code's tools also say what omp does; the neutrality scan covers them. |
| R21 | The README harness table, an operator page for omp (`docs/omp.md`) and both copies of the fr-isolation rule describe omp, and `fr docs check` passes. |

## Approaches

**Delivery.** (a) Ride omp's Claude-marketplace support: skills, rules and agents arrive from
`plugins/super-fr` unchanged and only the gates are new, as one bundled extension module
inside the plugin. (b) A separate extension package plus generated `.omp/` mirrors of skills,
rules and agents, as OpenCode has. (c) Both. The operator chose (a) (`d-delivery`): one source
of truth, no mirror to drift.

**Shared code.** Extract a core package, or import the OpenCode plugin's modules in place and
let the bundler inline them. The operator chose extraction (`d-core`): omp should not depend
on a package named for another harness, and the seam is where Pi would plug in later.

**herdr depth.** Full lifecycle, dispatch with a refusing lifecycle, or no herdr. The operator
chose the full lifecycle (`d-herdr`): omp's `--session-id` and `--restore` give it a resume
path as dependable as Claude's.

## Design

### A. Vocabulary and parity (R1–R3, R13, R20)

`HARNESSES` gains `omp`; `parity.yaml` gains an `omp` cell on every row in the same change
(the model is closed-world over `HARNESSES`). Target cells:

| surface | opencode | omp | how |
|---|---|---|---|
| fr-isolation-required | enforced | enforced | `tool_call` on write tools (§C) |
| fr-isolation-guard | enforced | enforced | `tool_call` on `bash`, `user_bash` |
| fr-merged-pr-push-guard | enforced | enforced | `tool_call` on `bash` |
| fr-phase-executor-guard | absent | enforced | `tool_call` on `task` with `isolated` |
| fr-run-idle-guard | enforced | enforced | `session_stop` → `{decision: block}` |
| fr-binary-pin | partial | partial | command prefix (model-issued `bash` only; `user_bash` and MCP children not pinned) |
| fr-acceptance-nag | partial | partial or better | `before_agent_start` |
| fr-pipeline-sentinel | partial | partial or better | `tool_call` on skill reads |
| fr-session-bind / -unbind | partial | partial or better | `session_start` / `session_shutdown` |
| fr-worktree-create / -remove | absent | absent | omp has no worktree event; the isolation it offers is refused by the phase-executor guard |
| status-line | partial | partial | `ctx.ui.setStatus` |
| subagent-dispatch | enforced | enforced | `task` + `before_subagent_spawn` (§D) |
| session-store surfaces | partial/enforced | same as opencode | omp JSONL readers (§E) |
| usage-capture | partial | partial | omp JSONL reader (§E) |
| model-binding-probe | partial | partial | `omp models` (§E) |

A cell lands at the strength phase 1 measures, never the one hoped for, with a `scope_note`
where it falls short of the `opencode` cell (R2). `observe.py` reads `// super-fr-parity:
<script>` markers in `packages/fr-omp-extension/src/*.ts`, where registration happens.
`TOOL_VOCABULARY["omp"]` holds omp's `task` tool spelling in prose that no other harness
claims (the existing test forbids a name two harnesses claim); phase 1 settles the spelling.
`detect.py` maps `FR_HARNESS=omp` to `omp` (Pi also sets `PI_SESSION_ID`, so that variable
alone does not identify omp).

### B. The shared core (R4)

`packages/fr-harness-core` (TypeScript/Bun, excluded from the uv workspace, its own
`package.json`, wired into CI's bun job) takes `marker`, `git`, `fr`, `spawn`, `guard`,
`push`, `nag`, `pin`, `rules`, `idle`, `bind` and `sentinel` from `fr-opencode-plugin/src`,
with their tests. Each takes plain values (a path, a command line, a session id) and returns a
decision; none imports a harness API. The OpenCode plugin keeps `index.ts`, `session.ts`,
`claim.ts`, `tools.ts` and `tui/`, and its `// super-fr-parity:` markers move to the adapter
lines that register each surface. `scripts/deliver-opencode-plugin.sh` delivers the core with
the plugin, since OpenCode loads one directory. `version_surfaces.py` lists the core's
`package.json`.

### C. The omp extension (R5–R11)

`packages/fr-omp-extension/src/index.ts` exports the factory and registers:

- **Write gate.** `tool_call` on `write` (`path`) and on the edit tool in each wire mode. A
  path-extraction function per mode (`@@:open`, `[<path>#…]`, `*** Add|Update|Delete File:`,
  `path`) returns every target path, preferring the event's derived `path`/`paths` when
  present; a parse that yields no path, or an input it does not recognise, blocks. Each path
  goes through the core's edit decision. Fixture inputs captured from omp in phase 1 drive the
  tests.
- **Shell gate and push guard.** `tool_call` on `bash` and `user_bash` → the core's command
  decision with the whole command line.
- **Pin.** After the gates allow a `bash` call, the handler returns `{input}` with the
  `command` prefixed by `export FR_HARNESS_FR=<pin> FR_HARNESS=omp; `. The pin is the core's
  computed `fr` identity.
- **Session surfaces.** `session_start` → bind and status; `session_shutdown` → unbind within
  omp's 2 s budget (spawned detached, as the OpenCode plugin does); `before_agent_start` → the
  nag once per session, and the rules (below).
- **Idle guard.** `session_stop` with `stop_hook_active` false and `ctx.agent.kind` main →
  `fr run check --idle`; idle → `{decision: "block", reason: <next command>}`, once per run
  position (the core's predicate).
- **Rules.** If omp's `claude-plugins` provider applies `plugins/super-fr/rules/*.md` to every
  request in the main session and in subagents, the extension adds nothing. Otherwise
  `before_agent_start` appends the rule texts not already in `systemPrompt` (the core's
  duplicate test), which reaches subagents too if `before_agent_start` fires for them. If
  neither reaches subagents, install.sh writes an include of the rules into
  `~/.omp/agent/RULES.md` between marker lines it owns. Phase 1 decides which, and R11 holds
  either way.

`scripts/build-omp-extension.sh` runs `bun build --target=bun --format=esm` with the core and
the extension as inputs, writes `plugins/super-fr/hooks/pre/fr-omp.js` with a header line
`// fr-omp-extension sha256:<digest of the sorted source files>`, and `--check` rebuilds into
a temp file and diffs. The file name is the hook's tool name to omp; omp loads it as a module
and its tool name has no effect on an extension module (phase 1 confirms). Claude Code reads
only `hooks.json`, so the file is inert there.

### D. Subagents (R12)

The `task` tool discovers `fr-phase-executor` and `fr-spec-reviewer` from the plugin's
`agents/`, with their `model` dropped. `before_subagent_spawn` for one of those two agents
asks `fr run dispatch-model --agent <name> --json` (a new read-only verb over the run cursor
of the workspace's branch, returning the open dispatch record's resolved model, or none) and
returns `{model}` when there is one. The `tool_call` handler on `task` blocks any item naming
one of the two agents with `isolated: true`. fr-goal's skill gains an omp clause under its
existing dispatch heading: the `task` tool, one item, the brief as the task.

### E. Readers (R14–R16)

`fr/run/observed.py` and `telemetry.py` gain an omp store: the JSONL file named by
`PI_SESSION_FILE` (else found by `PI_SESSION_ID` under `~/.omp/agent/sessions/`), walked to
the root session when it is a subagent's (the link is measured in phase 1). Each existing
question (an operator answer after a gate opened, a shell command that wrote a log, which
agent held a dispatch) is answered from its tool-call and message entries. `fr/usage/readers/omp.py`
sums `usage` from assistant messages and `model_usage` entries per session; dollars are omp's
`cost.total`. `fr/bindings/probe.py` gains an omp prober over `omp models`; when that cannot
show liveness, omp bindings report `unprobed` with the reason.

### F. herdr (R17, R18)

`HARNESSES["omp"] = Harness(kind="omp", model_flag="--model")`, plus a session-id argument:
at dispatch fr generates a lowercase UUID, passes `--session-id <uuid>`, and records it on the
batch's session record beside the pane. `validate_model` accepts omp's `provider/id`.
`_HARNESSES` (adopt/list) maps herdr's `omp` kind. Restart, replacement and recovery take an
omp branch: restart sends omp's exit, waits for the pane to be idle, starts `omp --restore
<uuid> --model <current>`; replacement does the same with the new model; recovery opens a new
pane and runs the same command. A session with no recorded uuid (adopted from outside) is
refused by restart, replacement and recovery with the harness and session named. The
stalled-prompt rules follow the fixture phase 1 captures from herdr's view of omp.

### G. Measurements owed by phase 1

Phase 1 measures on omp 19.6.x and herdr, records each answer as a plan-journal discovery,
and captures fixtures under `tests/fixtures/omp/` and `tests/fixtures/herdr/omp/`:

1. The `tool_call` `input` of each `edit` wire mode and of `write`, `bash`, `user_bash`, `task`;
   whether the derived `path`/`paths` fields appear.
2. Whether a `hooks/pre/*.js` file in an installed Claude plugin loads as an extension module
   regardless of its name, and loads once.
3. Whether plugin `rules/*.md` apply to every request, and to subagents; whether
   `before_agent_start` fires for a task subagent.
4. How a subagent's JSONL names its parent session; whether `PI_SESSION_ID` in a subagent's
   `bash` is the child's or the parent's.
5. Whether `task` blocks until the subagent ends (the `dispatch-holder-identity` cell).
6. The prose spelling of omp's `task` tool for `TOOL_VOCABULARY`.
7. herdr's ready/working/idle view of an omp pane, omp's exit key sequence, and `--restore`
   under herdr.
8. What `omp models` reports for a binding that no longer serves.

### Non-goals

- Pi and Copilot CLI (decision `d-scope`).
- cncd: its ingest carries no harness for any harness, so omp is not behind OpenCode there.
- omp's own `task.isolation` worktrees as an fr isolation mode.
- `fr-claude-cloud`: its sessions are Claude Code cloud sessions by construction.

## Design shape

```
packages/
  fr-harness-core/                 NEW  (moved from fr-opencode-plugin/src, R4)
    src/{marker,git,fr,spawn,guard,push,nag,pin,rules,idle,bind,sentinel}.ts
    test/…                         moved with them
  fr-opencode-plugin/src/          index.ts session.ts claim.ts tools.ts tui/  → import core
  fr-omp-extension/                NEW  (R5–R12)
    src/index.ts                   factory: registers events, parity markers
    src/paths.ts                   edit wire modes → target paths (fail closed)
    src/spawn-model.ts             before_subagent_spawn → fr run dispatch-model
    test/…                         fake ExtensionAPI host, fixtures from tests/fixtures/omp/
  fr/src/fr/
    harness/{model,parity.yaml,observe,detect,prose}.py   + omp
    run/{observed,telemetry}.py    + omp JSONL store           (R14)
    commands/run_cmd.py            + `fr run dispatch-model`   (R12)
    usage/readers/omp.py           NEW                         (R15)
    bindings/probe.py              + omp prober                (R16)
  fr-herdr/src/fr_herdr/
    runner.py                      + omp harness, session uuid (R17)
    restart.py replacement.py recovery.py   + omp --restore branch (R18)
plugins/super-fr/
  hooks/pre/fr-omp.js              GENERATED bundle (header digest; tripwire)
  skills/…, rules/…, agents/…      omp harness clauses            (R20)
scripts/
  build-omp-extension.sh           NEW  bun build, --check
  install.sh                       + omp marketplace add / plugin install   (R19)
docs/omp.md                        NEW                            (R21)
```

```
omp session ──tool_call──▶ fr-omp.js ──▶ fr-harness-core decision ──▶ block | {input: pinned}
            ──session_stop─▶ fr run check --idle ──▶ {decision: block, reason}
            ──before_subagent_spawn─▶ fr run dispatch-model ──▶ {model}
```

## Verification

strategy: candidate
- omp-live-gates: client-live — only a real omp session shows a model's write and shell calls blocked with fr's reason and an idle run held at stop
- omp-live-subagents: client-live — only a real `task` dispatch shows the executor running on the tier's model and the rules reaching it
- herdr-omp-live: client-live — only a live herdr shows an omp batch dispatched, restarted, replaced and recovered without losing the run
- omp-operator-docs: none — `fr docs check` (CI `docs-check`) and the `docs-accuracy` lens verify the pages

Candidate scenarios under `tests/scenarios/` install the candidate into a throwaway `HOME`,
run `omp plugin marketplace add` and `omp plugin install` against it, check what omp
discovers, and drive the bundled extension with captured events through a fake host.

## Test Plan

1. Unit: `HARNESSES` and the vocabularies carry `omp`; `parity.yaml` parses; no `omp` cell is
   `unsupported`; each is at least the `opencode` cell or carries a scope note; the five
   surfaces R2 names are `enforced`.
2. Unit: the omp observer reads the extension's markers; `fr harness parity --check` fails when
   one is removed.
3. Bun: the core's tests; the OpenCode plugin's tests unchanged in what they assert, green over
   the core.
4. Bun: the omp extension over a fake host, per surface: each `edit` wire mode's fixture
   blocked outside isolation and allowed inside; an unparseable `edit` blocked; `bash` and
   `user_bash` gated; push guard; the pin prefix; `session_stop` blocked once per position and
   never for a subagent; the nag once; rules once; `task` with `isolated` blocked for the two
   agents; `before_subagent_spawn` returns the dispatch record's model and nothing without one.
5. Tripwire: the bundle's digest matches its sources; CI's bun job rebuilds it byte-equal.
6. Unit: `fr run dispatch-model` over cursors with and without an open record.
7. Unit: the omp store readers over captured JSONL (root walk from a subagent, an operator
   answer, a log-writing command, a dispatch holder); an unreadable store is unverified.
8. Unit: the omp usage reader sums a captured session and returns `unavailable` on a missing
   one; `fr models` accepts `provider/id` for omp and refuses another form.
9. Unit: `fr_herdr` over the stubbed `_run_herdr` seam: omp dispatch argv with `--session-id`
   and `--model`, the uuid recorded, adopt/list kinds; restart, replacement and recovery argv
   with `--restore`; refusal with no recorded uuid.
10. Scenario (`candidate`): install.sh into a throwaway `HOME` with `omp` on `PATH` registers the
    marketplace and installs `super-fr`; omp discovers the skills, rules, agents and the
    extension; `--uninstall` removes exactly those; with no `omp`, nothing runs.
11. client-live walks: `omp-live-gates`, `omp-live-subagents`, `herdr-omp-live`.
