---
fr_schema: 3
---
# omp (oh-my-pi) as a fully supported fr harness

## Background

fr runs on Claude Code (the native plugin `plugins/super-fr`, hooks in
`plugins/super-fr/hooks/hooks.json`), OpenCode 2.x (the TypeScript plugin
`packages/fr-opencode-plugin`, about 3,300 lines, plus the `.opencode/` mirrors) and Hermes.
`fr.harness.model.HARNESSES` is `("claude-code", "opencode", "hermes", "codex",
"copilot-cli")` (`packages/fr/src/fr/harness/model.py:23`); omp is not in it. A November
design (`feat/copilot-plugin`, stopped at brainstorm, nothing shipped) covered Copilot CLI, Pi
and omp together; this feature takes omp alone (decision `d-scope`).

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
  and its subagents), `-p`, `--no-session`, `--max-time`. `omp models` lists models.
- **Storage.** Transcripts are `~/.omp/agent/sessions/<encoded-cwd>/<ts>_<sessionId>.jsonl`;
  each assistant message carries `usage {input, output, cacheRead, cacheWrite, totalTokens,
  cost {…, total}}`, `provider`, `model`; `model_usage` entries record side calls.
- **herdr.** herdr 0.9.5's `agent start --kind` accepts `omp`. `fr_herdr.runner.HARNESSES`
  (`runner.py:110-113`) is `claude` and `opencode`; restart, replacement and recovery are
  written for those two, `fr_herdr.managed.Descriptor.harness` is `Literal["opencode",
  "claude"]` (`managed.py:44,49`), and `fr triage batch replace` refuses any other harness
  (`triage_batch_cmd.py:1361`, `--recover` at 1520).
- **The OpenCode plugin's modules** are not all harness-neutral today: `bind`, `idle` and
  `nag` import `./session`, `sentinel` imports its types, `git` and `push` import `./tools`;
  `idle`, `nag`, `rules`, `pin` and `bind` are handler factories over OpenCode's events.
  `scripts/deliver-opencode-plugin.sh` copies `src/*.ts` and `src/tui/*` flat into one
  directory, and `tests/unit/test_opencode_plugin_delivery.py` asserts the copies are
  byte-equal.
- **`fr --identity`** prints `<version> <package directory>` (`binary_identity.py:64`): it
  contains a space.

Open facts the first phase measures before anything depends on them (Design §H).

## Requirements

| ID | Requirement |
|---|---|
| R1 | `fr.harness.model.HARNESSES` and `fr.harness.prose.SUPPORTED_HARNESSES` gain `omp`; every `parity.yaml` surface carries an `omp` cell; `TOOL_VOCABULARY["omp"]` is `{"before_subagent_spawn", "session_stop"}` and `ARGUMENT_VOCABULARY["omp"]` is `{"isolated"}`; the prose harness labels gain omp. |
| R2 | Every `omp` cell is at least as strong as the `opencode` cell of the same surface (`enforced` > `partial` > `advisory` > `absent` > `unsupported`), or carries a `scope_note` naming the omp capability that is missing. No `omp` cell is `unsupported`. `fr-phase-executor-guard`, `fr-run-idle-guard`, `fr-isolation-required`, `fr-isolation-guard` and `fr-merged-pr-push-guard` are `enforced` on omp; a measurement that puts one of these five below `enforced` stops the run and goes to the operator as a spec defect. |
| R3 | `fr harness parity --check` observes `omp` from `// super-fr-parity:` markers in `packages/fr-omp-extension/src` and fails on a declared `omp` cell no marker backs. |
| R4 | The harness-neutral logic of `packages/fr-opencode-plugin` moves into `packages/fr-harness-core`: pure decisions that take plain values and return verdicts, plus the helpers they need (`tools`, the session-directory types). The OpenCode plugin keeps only adapters over OpenCode's events and behaves as before: its bun tests assert what they asserted before, and the delivered plugin directory loads in a real OpenCode 2.x. |
| R5 | `packages/fr-omp-extension` is the omp adapter over the core. A build script bundles it into one self-contained module, `plugins/super-fr/hooks/pre/fr-omp.js`, committed, with a header recording the digest of its sources, of `bun.lock` and the bun version. bun is pinned in one file that the build script and CI both read; the script refuses another version. A Python tripwire fails on a stale digest, CI's bun job rebuilds the bundle and fails on any byte difference, and Claude Code's hooks are unchanged by the file. |
| R6 | On omp the extension blocks, with fr's reason, a call of any tool whose input names a file path to write when the edit gate denies that path: `write`, every `edit` wire mode (`sloppy`, `hashline`, `apply_patch`, `replace`, `patch`) and every other omp tool phase 1 finds that writes a path. A write-tool input whose target paths cannot all be read is blocked (fail closed). |
| R7 | On omp the extension applies the shell gate and the merged-PR push guard to `bash` `command`, and the shell gate to `user_bash`, to the command the model or user wrote. A code-running tool whose input names no path (`eval`, `user_python`) is judged by the shell gate's rule and, since its code cannot be read for writes, blocked in an fr-enabled base clone while the pipeline sentinel is armed (fail closed). |
| R8 | On omp every model-issued `bash` command runs with the binary pin (`FR_HARNESS_FR`, POSIX single-quoted) and `FR_HARNESS=omp` in its environment, by a fixed prefix the extension adds to `input.command`; every fr reader of an omp command (the gates, R14's readers) sees the command without that prefix. |
| R9 | On omp the extension arms the pipeline sentinel when a pipeline skill is invoked (a `read` of `skill://<name>`, or a slash-command prompt that `before_agent_start` carries), binds on `session_start` and unbinds on the main session's `session_shutdown`, shows the acceptance nag once per session, and shows fr's status through `ctx.ui.setStatus`. |
| R10 | On omp the idle guard answers `session_stop` of the main session with `{decision: "block", reason}` naming the next command whenever `fr run check --idle` says the run is idle, at most once per run position, as the Claude Code Stop hook does. |
| R11 | The five shipped rules reach every omp session, the main session and each task subagent, and each rule's text appears once in what the model is sent, whatever else on the host (`~/.claude/rules`, the plugin's `rules/`) also delivers it. |
| R12 | On omp, fr-goal dispatches a phase executor and the spec reviewer through the `task` tool, using the agents `plugins/super-fr/agents/` provides. The extension's `before_subagent_spawn` sets the subagent's model to `Attempt.bound` of the run's one open attempt whose `agent_type`, its tier suffix removed, is the spawned agent's name; with no such attempt, or more than one, it sets nothing. A `task` call that asks for an isolated workspace for `fr-phase-executor` or `fr-spec-reviewer` is blocked, naming super-fr#420. With no `task` tool, fr-goal runs the phase inline as it does today. |
| R13 | `fr.harness.detect` recognises an omp session from `FR_HARNESS=omp`, and fr reads the session id from `PI_SESSION_ID`. |
| R14 | The run's session and the gates that read a session store (`operator-gate`, `out-of-scope-operator-guard`, `spec-review-independence`, `visual-evidence`, `deliver-tests-provenance`, `dispatch-holder-identity`) read omp's session JSONL: the top-level session of the calling process, never a subagent's. A store fr cannot read records the evidence as unverified with a warning, as on OpenCode, never as passed. |
| R15 | `fr.usage` has an omp reader over the session JSONL that returns the harness's own tokens and dollars per session, side calls included, and returns `unavailable`, never zeros, when it cannot read them. `fr usage` classifies omp's tool names. |
| R16 | `fr models` accepts omp bindings in omp's `provider/id` form and refuses another form by name. `fr models check` probes an omp binding with one real omp call: `live` when it answers, `dead` only on a provider error that names the model as unavailable, `unknown` otherwise; a listing in `omp models` alone is never `live`. |
| R17 | `fr_herdr` runs omp: the harness table gains `omp` (herdr kind `omp`, `--model`); a batch whose `launch.harness` is `omp` dispatches into a herdr tab that starts `omp --session-id <uuid> --model <model>` with a uuid fr chose and records in the managed descriptor, takes up the brief, and status, focus, message, close and adopt work for it as for Claude. |
| R18 | An idle omp herdr session is restarted, replaced on a new model (`fr triage batch replace`) and recovered after its pane is lost (`fr triage batch replace --recover`), each by reopening the recorded session id with `--restore`, so the run's turn and its subagents carry on; a session with no recorded id is refused by name. Because fr cannot see a draft in an omp input box (no screen capture; the first C-c clears it), the driver's automatic idle restart skips omp panes, and an operator-run omp restart or replacement refuses unless an explicit flag acknowledges that a draft would be discarded. A recovery that carries a recovery HOLD sends the HOLD brief to the restored session through the normal submission checkpoints, so the HOLD overrides carrying on, as it does for Claude and OpenCode. |
| R19 | `scripts/install.sh`, when `omp` is on `PATH`, registers the installed marketplace with omp and installs or upgrades `super-fr` from it, and when `herdr` is on `PATH` too runs `herdr integration install omp`; `--uninstall` removes only those; with no `omp`, nothing omp-related runs. |
| R20 | Every `**Harness — <topic>:**` clause in skill, agent and rule prose also says what omp does; the neutrality scan holds with omp in `SUPPORTED_HARNESSES`; the edited agents re-render through the `agents` artifact kind, and the OpenCode and Hermes mirrors are regenerated. |
| R21 | The README harness table, an operator page for omp (`docs/omp.md`) and both copies of the fr-isolation rule describe omp, and `fr docs check` passes. |
| R22 | An artifact a released fr would refuse because it records the harness `omp` (a run cursor's `Attempt.harness`, and any other kind that validates a harness against `HARNESSES`) moves its kind's `current_version` with a stamp-only migration, so an older fr reports "written by a newer fr; upgrade" instead of a validation error. |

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

**OpenCode delivery after the split.** Copying sources flat cannot keep imports into a second
package resolvable. Copying the core into a subdirectory and rewriting import paths breaks the
byte-equality test the same way. Bundling the OpenCode plugin with the same pinned bun as the
omp bundle gives one build rule for both harnesses; it is chosen (§C).

## Design

### A. Vocabulary, parity and stamps (R1–R3, R13, R20, R22)

`HARNESSES` and `prose.SUPPORTED_HARNESSES` (`prose.py:145`) gain `omp`; `parity.yaml` gains an
`omp` cell on every row in the same change (the model is closed-world over `HARNESSES`,
`model.py:107-114`). Adding omp to `SUPPORTED_HARNESSES` makes every existing `**Harness —**`
clause (14 in `plugins/super-fr`) invalid until it names omp, so the prose edits of R20 land in
the same phase. Target cells:

| surface | opencode | omp | how |
|---|---|---|---|
| fr-isolation-required | enforced | enforced | `tool_call` on every path-writing tool (§D) |
| fr-isolation-guard | enforced | enforced | `tool_call` on `bash`, `user_bash` |
| fr-merged-pr-push-guard | enforced | enforced | `tool_call` on `bash` |
| fr-phase-executor-guard | absent | enforced | `tool_call` on `task` with `isolated` |
| fr-run-idle-guard | enforced | enforced | `session_stop` → `{decision: block}` |
| fr-binary-pin | partial | partial | command prefix (model-issued `bash` only; `user_bash` and MCP children not pinned) |
| fr-acceptance-nag | partial | partial or better | `before_agent_start` |
| fr-pipeline-sentinel | partial | partial or better | `tool_call` on the skill-load shape phase 1 captures |
| fr-session-bind / -unbind | partial | partial or better | `session_start` / `session_shutdown` |
| fr-worktree-create / -remove | absent | absent | omp has no worktree event; the isolation it offers is refused by the phase-executor guard |
| status-line | partial | partial | `ctx.ui.setStatus` |
| subagent-dispatch | enforced | enforced | `task` + `before_subagent_spawn` (§E) |
| session-store surfaces | partial/enforced | same as opencode | omp JSONL readers (§F) |
| usage-capture | partial | partial | omp JSONL reader (§F) |
| model-binding-probe | partial | partial | real-call prober (§F) |

Apart from R2's five, a cell lands at the strength phase 1 measures, with a `scope_note` where
it falls short of the `opencode` cell. `observe.py` (`109-137`, `160-164`) gains one `_Observer`
for `omp` reading `// super-fr-parity: <script>` markers in `packages/fr-omp-extension/src/*.ts`.

Vocabulary (`packages/fr/src/fr/harness/__init__.py:45-100`): omp's dispatch tool is literally
`task`, whose prose spelling "task tool" OpenCode's entry already claims, and the uniqueness
test forbids two claims. omp therefore claims only names no harness uses —
`TOOL_VOCABULARY["omp"] = {"before_subagent_spawn", "session_stop"}`,
`ARGUMENT_VOCABULARY["omp"] = {"isolated"}` — and omp's clauses may still write "the `task`
tool" inside their own scoped clause. `prose._HARNESS_LABELS` (`prose.py:56-62`) gains
`omp` / "omp". `detect.py` maps `FR_HARNESS=omp` to `omp` (Pi also sets `PI_SESSION_ID`, so that
variable alone does not identify omp); `telemetry.SESSION_ID_ENVS` (`telemetry.py:98-101`) gains
`PI_SESSION_ID` for omp. `long_commands.py` (`19-42`) gains an omp rule: omp's `bash` takes
`timeout` in seconds, default 300.

Stamps (R22): `Attempt.harness` validates against the live `HARNESSES` (`run/model.py:149-158`),
so a cursor recording `omp` raises in a released fr. The `run` kind moves its `current_version`
with a stamp-only migration; phase 1 lists every other kind whose model validates a harness and
moves each the same way. Prose edits to `plugins/super-fr/agents/fr-*.md` follow AGENTS.md's
agents rule: `scripts/sync-agents-data.py`, the `agents` kind's version, `fr.agents.
CANONICAL_SHA256`/`PINNED_AT_VERSION`, the rerender migration, `fr migrate artifacts --yes`;
skill and rule edits run `scripts/sync-opencode.py` and `scripts/sync-hermes.py`.

### B. The shared core (R4)

`packages/fr-harness-core` (TypeScript/Bun, its own `package.json`, excluded from the uv
workspace in `pyproject.toml` like the OpenCode plugin, version surface in
`scripts/version_surfaces.py`, tested in CI's bun job). It holds:

- `tools` and the session-directory helpers and types (`sessionDirectory`, `SessionInfo`,
  `Ancestry`, `WalkStop`) moved out of `session.ts`;
- `marker`, `git`, `fr`, `spawn`, `guard`, `push`, `sentinel` whole;
- the decision halves of `idle` (call `fr run check --idle`, the once-per-position rule), `nag`
  (the text, once-per-session), `pin` (computing the identity, the quoted prefix), `rules` (the
  texts and the duplicate test) and `bind` (the commands to run).

The OpenCode plugin keeps `index.ts`, `claim.ts`, `tui/`, the rest of `session.ts`, and the
OpenCode-event halves of `idle`, `nag`, `pin`, `rules` and `bind` (handler factories over
`create.before`, turn-end events, the `context` hook, `ctx.session`). Each test file moves with
the half it tests; a test that covers both is split, its assertions unchanged. The
`// super-fr-parity:` markers stay on the OpenCode adapter lines.

`marker.ts`'s release lookup (`marker.ts:217-245`, the S1 transition gate) takes its version
from the adapter: OpenCode passes the `VERSION` file beside its delivered bundle, omp passes
the `version` of `.claude-plugin/plugin.json` two directories above its bundle.
`tests/unit/test_transition_gate.py`'s `MARKER_TS` and every Python test that pins a path under
`fr-opencode-plugin/src` — `test_tripwire_artifact_paths.py`, `test_sentinel_lifecycle.py`,
`test_isolation_decision_core.py`, `test_vk_compat_removed.py`, `observe.py`'s
`OPENCODE_SRC_RELPATH` — point at the module's new home, and every path-scanning tripwire scans
`packages/fr-harness-core/src` and `packages/fr-omp-extension/src` too.

### C. Builds and delivery (R4, R5)

A file `.bun-version` at the repo root pins bun. `scripts/build-ts.sh <target>` reads it, refuses
another installed version, and runs `bun build --target=bun --format=esm`; CI's setup-bun step
reads the same file (`bun-version-file`).

- **omp:** `build-ts.sh omp` writes `plugins/super-fr/hooks/pre/fr-omp.js` with a first line
  `// fr-omp-extension sha256:<digest of the sorted source files of the core and the extension,
  bun.lock and .bun-version>`. `--check` rebuilds into a temp file and diffs.
  `tests/unit/test_tripwire_omp_bundle.py` recomputes the digest without bun. The file name is
  only a label to omp (phase 1 confirms). Claude Code reads only `hooks.json`, and the hook
  pairing tripwire and `observe.shipped_scripts` glob `hooks/*.sh` only, so the file is inert
  there.
- **OpenCode:** the OpenCode bundles are committed the same way, so a consumer install needs no
  bun (OpenCode carries its own runtime; an exact bun pin on a consumer machine would fail most
  installs, review finding p2-r1). `build-ts.sh opencode` writes the server entry
  (`packages/fr-opencode-plugin/dist/index.js`) and the TUI segment (`dist/tui/segment.js`), each
  with a first line `// fr-opencode-plugin sha256:<digest of the sorted source files of the core
  and the plugin, bun.lock and .bun-version>`; `tui/index.tsx` is copied unbundled. A Python
  tripwire recomputes the digest without bun, and CI's bun job rebuilds and fails on any byte
  difference. `scripts/deliver-opencode-plugin.sh` copies the committed files into the delivered
  directory, writes `VERSION` beside them and copies the rules as today; it never runs bun.
  `test_opencode_plugin_delivery.py` asserts the delivered files equal the committed ones.
  `tests/integration/test_opencode_plugin_live.py` is the proof that OpenCode 2.x loads both
  bundles; phase 1 ran it first, before the move.

### D. The omp extension (R6–R11)

`packages/fr-omp-extension/src/index.ts` exports the factory and registers, each handler
catching every error itself and returning the surface's own verdict (omp turns an uncaught
error or a timeout into a block): fail closed for the write gate and the shell gate, fail open
for the push guard on ambiguity, the pin, the nag, bind and status, as on OpenCode. The spawned
`fr` and `git` calls inside one `tool_call` handler are bounded to 20 s in total, below omp's
30 s.

- **Write gate.** `tool_call` on every path-writing tool. `paths.ts` has one extractor per
  input shape (`write` `path`; `edit`'s `@@:open`, `[<path>#…]`, `*** Add|Update|Delete File:`,
  `path`; every further tool phase 1 lists), preferring the event's derived `path`/`paths` when
  present. A write-tool input that yields no path, or that it does not recognise, blocks. Each
  path goes through the core's edit decision.
- **Shell gate and push guard.** `tool_call` on `bash` and `user_bash` → the core's command
  decision on the command as written.
- **Pin.** After the gates allow a `bash` call, the handler returns `{input}` whose `command` is
  `export FR_HARNESS_FR='<identity>' FR_HARNESS=omp; ` (the identity single-quoted, an embedded
  `'` written `'\''`) followed by the original. The core's `stripCommandPrefix` (`guard.ts:116`)
  and R14's readers strip exactly this prefix before parsing; phase 1 records whether omp's
  JSONL stores the original or the rewritten command.
- **Sentinel.** `tool_call` `read` of a `skill://<name>` path, and a `before_agent_start` prompt
  starting `[IMPORTANT: User invoked the "<name>" skill` (`omp-h6`) → the core's sentinel
  arming, as OpenCode's `sentinel.ts` does on a skill read.
- **Session surfaces.** `session_start` → bind and status; `session_shutdown` of the main session (`ctx.agent.kind` main;
  it fires for subagents too, `omp-h4`) → unbind within omp's 2 s budget (spawned detached, as the OpenCode plugin does); `before_agent_start` → the
  nag once per session, and the rules (below).
- **Idle guard.** `session_stop` with `stop_hook_active` false and `ctx.agent.kind` main →
  `fr run check --idle`; idle → `{decision: "block", reason: <next command>}`, once per run
  position (the core's predicate).
- **Rules.** Measured (plan journal `omp-h3`): omp delivers a rule file only when it carries
  `alwaysApply` or a description, which the five rules do not, so neither the plugin's
  `rules/*.md` nor `~/.claude/rules/*.md` reaches any omp session, and `RULES.md` does not expand
  a reference. A part appended by `before_agent_start` reaches the main session and every task
  subagent. So `before_agent_start` appends the five rule texts not already in `systemPrompt`
  (the core's duplicate test), in every session; nothing is written to `RULES.md`.
- **Code-running tools.** `eval` and `user_python` carry code, not a path (`omp-h1`, finding
  `omp-f1`): `tool_call` on them applies the shell gate's arming and, in an fr-enabled base clone
  with the sentinel armed, blocks.

### E. Subagents (R12)

The `task` tool discovers `fr-phase-executor` and `fr-spec-reviewer` from the plugin's
`agents/`, their `model` dropped. On omp the brief names the plain agent (`agent_type:
fr-phase-executor`, no tier suffix, since a Claude plugin's agent cannot carry a tier).
`before_subagent_spawn` for one of the two runs `fr run dispatch-model --agent <name> --json`,
a new read-only verb whose body is `fr/run/dispatch_model.py` (a thin command in `run_cmd.py`,
which is at 4,107 of its 4,123-line budget): it returns `Attempt.bound` (`run/model.py:106`) of
the one open attempt in the workspace branch's cursor whose `agent_type`, minus a
`-mechanical|-standard|-hard` suffix, equals the name, and nothing when there are none or
several. The handler returns `{model}` when there is one. The `tool_call` handler on `task`
blocks any item naming one of the two agents with `isolated: true`. fr-goal's skill gains an
omp clause under its dispatch heading: the `task` tool, one item, the brief as the task.

### F. Readers (R13–R16)

`fr/run/observed.py`, `telemetry.py`, `unobserved.py` (`58`), `visual.py` (`503`, `546`) and
`fr/journal/operator.py` (`90`) gain an omp branch over one store module,
`fr/run/omp_store.py`: the JSONL named by `PI_SESSION_FILE` (else found by `PI_SESSION_ID` under
`~/.omp/agent/sessions/`), walked to the root session when it is a subagent's (the link is
measured in phase 1). Each existing question (an operator answer after a gate opened, a shell
command that wrote a log, which agent held a dispatch) is answered from its tool-call and
message entries, commands with R8's prefix stripped. `fr/usage/readers/omp.py` sums `usage`
from assistant messages and `model_usage` entries per session; dollars are omp's `cost.total`;
`usage/sources.py` (`23`), `capture.py` (`57`) and `classify.py` learn omp.

`fr/bindings/probe.py` gains `OmpProber`: one `omp -p --no-session --no-tools --model <m>
--max-time 60 "reply ok"` call; `live` on an answer, `dead` only on a provider error naming
the model as unavailable, `unknown` otherwise; verdicts cached like OpenCode's.
`bindings/__init__.py`'s `default_prober_for` (`23-27`) returns it for omp; `models_cmd.py`'s
form check (`162-166`) and `fr_dispatch/launch.py`'s `validate_model` (`6-8`) accept omp's
`provider/id`.

### G. herdr (R17, R18)

`HARNESSES["omp"] = Harness(kind="omp", model_flag="--model")`. omp takes the managed path that
OpenCode takes (`runner.py:446-490`): at dispatch fr generates a lowercase UUID, launches
`omp --session-id <uuid> --model <model>`, and stores the uuid in `managed.Descriptor.session`
(`managed.py:53`, host-local under `FR_HERDR_CACHE_DIR`); `Descriptor.harness` and
`old_harness` widen to `Literal["opencode", "claude", "omp"]`. `_HARNESSES` (`runner.py:626`)
maps herdr's `omp` kind. Restart, replacement and recovery take an omp branch that reads the
uuid from the descriptor: restart exits omp, waits for the pane to idle and runs `omp --restore
<uuid> --model <current>`; replacement does the same with the new model; recovery opens a new
pane and runs the same command. `fr triage batch replace` (`triage_batch_cmd.py:1361`) and its
`--recover` (`1520`) accept `omp`. herdr reports an omp pane's working/idle state and its session file only with herdr's own omp integration installed (`herdr integration install omp`, measured, plan journal `omp-h7`); without it the pane reads idle forever. So an omp dispatch, restart, replacement or recovery first reads `herdr integration status` and refuses, naming that command, when omp is not installed there. A session with no descriptor uuid (an adopted one, when
herdr's agent list does not report omp's session id) is refused by restart, replacement and
recovery with the harness and session named. The stalled-prompt rules follow the fixture phase
1 captures from herdr's view of omp.

### H. Measurements owed by phase 1

Phase 1 measures on omp 19.6.x and herdr, records each answer as a plan-journal discovery, and
captures fixtures under `tests/fixtures/omp/` and `tests/fixtures/herdr/omp/`:

1. omp's whole built-in tool set, and for every tool that writes a path, plus `bash`,
   `user_bash` and `task`, the `tool_call` `input` it sends; whether the derived `path`/`paths`
   fields appear.
2. Whether a `hooks/pre/*.js` file in an installed Claude plugin loads as an extension module
   whatever its name, and loads once.
3. What reaches the model in the main session and in a task subagent: the plugin's
   `rules/*.md`, `~/.claude/rules/*.md`, and whether `before_agent_start` fires for a subagent;
   whether `RULES.md` can reference a file.
4. How a subagent's JSONL names its parent session; whether `PI_SESSION_ID` in a subagent's
   `bash` is the child's or the parent's; whether the JSONL stores the original or the
   rewritten `bash` command.
5. Whether `task` blocks until the subagent ends (the `dispatch-holder-identity` cell).
6. How omp loads and invokes a plugin skill (tool name and input), for the sentinel.
7. herdr's ready/working/idle view of an omp pane, omp's exit key sequence, `--restore` under
   herdr, and whether herdr's agent list reports omp's session id.
8. What the probe call returns for a served model and for one no longer served.
9. That `tests/integration/test_opencode_plugin_live.py` passes before the move, so R4's
   "behaves as before" has a baseline.
10. Every artifact kind besides `run` whose model validates a harness against `HARNESSES`.

### Non-goals

- Pi and Copilot CLI (decision `d-scope`).
- cncd: its ingest carries no harness for any harness, so omp is not behind OpenCode there.
- omp's own `task.isolation` worktrees as an fr isolation mode.
- `fr-claude-cloud`: its sessions are Claude Code cloud sessions by construction.

## Design shape

```
.bun-version                       NEW  the one bun pin (build script + CI)
pyproject.toml                     exclude fr-harness-core, fr-omp-extension from the uv workspace
packages/
  fr-harness-core/                 NEW  (R4)
    src/{tools,session-dir,marker,git,fr,spawn,guard,push,sentinel}.ts   moved whole
    src/{idle,nag,pin,rules,bind}.ts                                     decision halves
    test/…                         moved / split with them
  fr-opencode-plugin/src/          index claim session tui/ + OpenCode halves of idle nag pin rules bind
  fr-omp-extension/                NEW  (R5–R12)
    src/index.ts                   factory, per-surface try/catch, parity markers
    src/paths.ts                   path-writing tools → target paths (fail closed)
    src/spawn-model.ts             before_subagent_spawn → fr run dispatch-model
    test/…                         fake ExtensionAPI host, fixtures from tests/fixtures/omp/
  fr/src/fr/
    harness/{__init__,model,parity.yaml,observe,detect,prose,long_commands}.py   + omp
    run/{observed,telemetry,unobserved,visual}.py   + omp branch       (R14)
    run/omp_store.py               NEW  JSONL store, root walk, prefix strip
    run/dispatch_model.py          NEW  Attempt.bound lookup      (R12)
    commands/run_cmd.py            + thin `fr run dispatch-model`
    journal/operator.py            + omp
    usage/{sources,capture,classify}.py, usage/readers/omp.py (NEW)  (R15)
    bindings/{__init__,probe}.py   + OmpProber                     (R16)
    commands/models_cmd.py         + omp form check
    commands/triage_batch_cmd.py   replace / --recover accept omp  (R18)
    artifacts/registry.py + migrations   run (+ R22 kinds) stamp-only; agents rerender
  fr-dispatch/src/fr_dispatch/launch.py   validate_model + omp
  fr-herdr/src/fr_herdr/
    runner.py managed.py           + omp harness, uuid in Descriptor.session (R17)
    restart.py replacement.py recovery.py   + omp --restore branch (R18)
plugins/super-fr/
  hooks/pre/fr-omp.js              GENERATED bundle (header digest; tripwire)
  skills/…, rules/…, agents/…      omp harness clauses (+ .opencode/.hermes mirrors, .claude/agents)
scripts/
  build-ts.sh                      NEW  pinned bun build, --check
  deliver-opencode-plugin.sh       builds instead of copying
  install.sh                       + omp marketplace add / plugin install   (R19)
  version_surfaces.py              + the two new package.json files
tests/                             path-pinning tests repointed, tripwires extended (§B)
docs/omp.md                        NEW                                       (R21)
```

```
omp session ──tool_call──▶ fr-omp.js ──▶ fr-harness-core decision ──▶ block | {input: 'pinned' prefix}
            ──session_stop─▶ fr run check --idle ──▶ {decision: block, reason}
            ──before_subagent_spawn─▶ fr run dispatch-model ──▶ {model: Attempt.bound}
```

## Verification

strategy: candidate
- omp-live-gates: client-live — only a real omp session shows a model's write and shell calls blocked with fr's reason and an idle run held at stop
- omp-live-subagents: client-live — only a real `task` dispatch shows the executor running on the tier's model and the rules reaching it
- herdr-omp-live: client-live — only a live herdr shows an omp batch dispatched, restarted, replaced and recovered without losing the run
- omp-operator-docs: none — `fr docs check` (CI `docs-check`) and the `docs-accuracy` lens verify the pages
settle.conflicts: report — the operator holds #2034 until #2028 converts the fr branch and forbids merging origin/main before then; main is merged once afterwards
settle.ci: report — CI cannot run while the hold keeps the PR conflicting; ci-ok was green on fa69dc8e6 before main moved

Candidate scenarios under `tests/scenarios/` install the candidate into a throwaway `HOME`,
run `omp plugin marketplace add` and `omp plugin install` against it, check what omp
discovers, and drive the bundled extension with captured events through a fake host.

## Test Plan

1. Unit: `HARNESSES`, `SUPPORTED_HARNESSES` and the vocabularies carry omp with the entries R1
   names; `parity.yaml` parses; no `omp` cell is `unsupported`; each is at least the `opencode`
   cell or carries a scope note; R2's five are `enforced`.
2. Unit: the omp observer reads the extension's markers; `fr harness parity --check` fails when
   one is removed.
3. Bun: the core's tests; the OpenCode plugin's tests unchanged in what they assert, green over
   the core.
4. Integration: `test_opencode_plugin_delivery.py` (delivered files equal a fresh build) and
   `test_opencode_plugin_live.py` (OpenCode 2.x loads the delivered server and TUI bundles).
5. Bun: the omp extension over a fake host, per surface: each path-writing tool's fixture
   blocked outside isolation and allowed inside; an unrecognised write input blocked; `bash`
   and `user_bash` gated; push guard; the pin prefix quoted, with an identity containing a
   space and one containing `'`; the sentinel armed from the captured skill-load fixture;
   bind on `session_start`, unbind on `session_shutdown`; status set; `session_stop` blocked
   once per position and never for a subagent; the nag once; each rule once; `task` with
   `isolated` blocked for the two agents; `before_subagent_spawn` returns `Attempt.bound` and
   nothing with zero or two open attempts; a hung `fr` (handler error and timeout) yields the
   surface's own verdict, never omp's block, except where that verdict is a block.
6. Tripwire: the bundle's digest matches its sources, `bun.lock` and `.bun-version`; CI's bun
   job rebuilds it byte-equal; the build script refuses another bun; `hooks.json` and the hook
   pairing are unchanged by the file.
7. Unit: `fr run dispatch-model` over cursors with zero, one and two open attempts, tiered and
   plain `agent_type`.
8. Unit: `fr.harness.detect` returns `omp` for `FR_HARNESS=omp`; telemetry reads the session id
   from `PI_SESSION_ID`.
9. Unit: the omp store readers over captured JSONL (root walk from a subagent, an operator
   answer, a log-writing command with the pin prefix, a dispatch holder); an unreadable store is
   unverified.
10. Unit: the omp usage reader sums a captured session and returns `unavailable` on a missing
    one; `fr usage` classifies omp's tool names.
11. Unit: `fr models` accepts `provider/id` for omp and refuses another form; `OmpProber`
    reports `live`, `dead` and `unknown` from captured probe outputs, and a model listed by
    `omp models` but erroring is not `live`.
12. Unit: `fr_herdr` over the stubbed `_run_herdr` seam: omp dispatch argv with `--session-id`
    and `--model`, the uuid in the descriptor, adopt/list kinds; restart, replacement and
    recovery argv with `--restore`; refusal with no recorded uuid. `fr triage batch replace` and
    `--recover` on an omp batch.
13. Migration: a run cursor with an `omp` attempt carries the new stamp; the chain reaches it hop
    by hop; an older stamp migrates; the agents kind re-renders.
14. Scenario (`candidate`): install.sh into a throwaway `HOME` with `omp` on `PATH` registers the
    marketplace and installs `super-fr`; omp discovers the skills, rules, agents and the
    extension; `--uninstall` removes exactly those; with no `omp`, nothing runs.
15. Prose: the neutrality scan passes with omp in `SUPPORTED_HARNESSES`; the mirror tripwires are
    green.
16. client-live walks: `omp-live-gates`, `omp-live-subagents`, `herdr-omp-live`.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-15-omp-harness | `derio-net/super-fr` | `2026-12-15-omp-harness` | — |
