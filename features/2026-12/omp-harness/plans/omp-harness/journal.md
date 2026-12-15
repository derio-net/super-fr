<!-- fr:journal-schema=5 -->
# Journal: 2026-12-15-omp-harness

<!-- fr:journal kind=discovery scope=plan id=omp-h1 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h1 · discovery · omp 19.6.1's tools and the tool_call input of every path-writing one are captured; eval writes with no path (phase 1)

Measured 2026-12-15 on omp 19.6.1 (fixtures `tests/fixtures/omp/tool_call/`, `discovery/built-in-tools.txt`, `discovery/system-prompt-tool-inventory.txt`).
- Built-in tools (`omp --help`): read edit write bash grep glob find eval task wait todo ask web_search lsp ast_edit debug (on by default); optional ast_grep github gitlab checkpoint rewind context_notes new_context retain recall reflect memory_edit learn manage_skill security_scan. The model's Tool Inventory lists only read, bash, edit, eval, glob, grep, task, wait, todo, web_search, write; `ast_edit`, `debug`, `lsp` run INSIDE `bash` as tool commands.
- A tool command run inside `bash` produces its OWN `tool_call` event: `toolName` `ast_edit`, `toolCallId` `<bash id>:cmd:0`, `parentToolCallId` the bash call, `input` `{ops:[{pat,out}], paths:[...]}`. So path-writing tools reach the gate both as direct and as nested calls; `write` and `edit` are not available as nested commands (`write nested.txt` ran as a plain shell command and failed).
- `write` `{path, content}`. `edit` has five wire shapes, each captured: sloppy `{input: "@@:open <path>\n@@:find...@@:rep..."}`, hashline `{input: "[<path>#<tag>]\nPUT ...", path, paths}`, apply_patch `{input: "*** Begin Patch\n*** Update File: <path> | *** Add File: | *** Delete File: | *** Move to: <path>..."}`, replace `{path, old_string, new_string}`, patch `{path, edits: [{op, diff}]}`. PI_EDIT_VARIANT selects the mode. Derived `path`/`paths` appeared ONLY on hashline, never on sloppy, apply_patch, replace or patch: the extractor must not rely on them. `apply_patch` names a MOVE target on a `*** Move to:` line and an update path on `*** Update File:`.
- `bash` `{command}`. `user_bash` (rpc `{type: bash}`; `!cmd` in the TUI) `{command, excludeFromContext, cwd}`. `task` `{context, tasks: [{agent, task, isolated?}]}`; `isolated` appears only with `task.isolation.enabled` (set through `--config` overlay) and the model used it as asked.
- `eval` `{language: "py"|..., code}` WROTE A FILE from a python cell and its `tool_call` input carries no path at all. See finding omp-f1.
- Block works: a `tool_call` handler returning `{block: true, reason}` stopped `write` (the file was not created, the model saw the denial); `{input}` replacement works (omp-h4).

<!-- fr:journal kind=discovery scope=plan id=omp-h2 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h2 · discovery · A Claude plugin's hooks/pre/*.js loads once as an extension whatever its name; a .sh there never runs (phase 1)

Throwaway HOME, `omp plugin marketplace add <checkout>` then `omp plugin install super-fr@derio-net--super-fr`; two `.js` files (`fr-omp.js`, `zz-other-name.js`) and one `x.sh` dropped into the installed plugin's `hooks/pre/`: each .js emitted exactly one LOAD line in one omp process, the .sh never ran (fixture `discovery/hooks-pre-load.jsonl`, `discovery/plugin-tree.txt`). The install lands in `~/.omp/plugins/cache/plugins/derio-net--super-fr___super-fr___<ver>` and the plugin's agents/ (`fr-phase-executor`, `fr-spec-reviewer`), skills/ and rules/ are discovered. An extension file that throws at load (a missing env var in my probe) is reported as a warning and does not stop omp. The extension process does NOT see PI_SESSION_ID in its own env (only bash children do): take the session id from `ctx.sessionManager.getSessionId()`. `--no-tools` cannot be combined with `-e`.

<!-- fr:journal kind=discovery scope=plan id=omp-h3 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h3 · discovery · No rule file without front matter reaches any omp system prompt; a part appended by before_agent_start reaches the main session and every task subagent (phase 1)

Measured with the plugin installed (and with `--plugin-dir`) with and without the five rules in `~/.claude/rules` (throwaway HOME, apple/on-device model; real HOME with `--plugin-dir`): the main system prompt is byte-for-byte the same length either way and holds NONE of the rule texts. omp's rule buckets (`rule-buckets`) deliver only a rule that has `alwaysApply: true` or a `description`/condition; our rules carry neither, so `~/.claude/rules/*.md` and the plugin's `rules/*.md` reach nobody (the plugin's SKILLS are listed, `discovery/system-prompt-fr-skill-lines.txt`). A project `.omp/RULES.md` is `alwaysApply`: its literal text reached the main session AND a task subagent, but an `@<path>` reference inside it is NOT expanded (`discovery/rules-md-and-appended-marker.txt`), so the RULES.md-reference fallback of spec §D does not exist. `before_agent_start` FIRES for a task subagent (`ctx.agent.kind` `sub`, `parentId`) and an extension returning `{systemPrompt: [...event.systemPrompt, "<text>"]}` reached the model in BOTH (each answered with the marker). So the spec's mechanism holds: R11 is met by the extension appending all five rule texts in `before_agent_start` for every agent kind; nothing else delivers them, so there is nothing to deduplicate against on this host, but the duplicate test stays for an operator who adds alwaysApply front matter. `systemPrompt` is a string[] in both agents (6 parts for a subagent).

<!-- fr:journal kind=discovery scope=plan id=omp-h4 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h4 · discovery · A subagent's PI_SESSION_ID is its own, its JSONL names the parent, and the JSONL stores the REWRITTEN bash command (phase 1)

Run with `--session-dir <scratch>` and an extension that rewrites every bash command to `export FR_REWRITE=1; <command>` (fixtures `sessions/`, `events/`). `echo $PI_SESSION_ID` printed the main id in the main session and the CHILD's own id in the subagent's bash. The subagent transcript is `<parent session dir>/<AgentId>.jsonl` (the AgentId is the spawnKey, e.g. `NecessaryRattlesnake`) and its header is `{type: session, id: <child uuid>, parentSession: <parent jsonl path>, forkTrigger: "task"}`; `changes.jsonl` beside it records `{agent, parent, tool, path}` per written file. The JSONL stores the command AFTER a `tool_call` `{input}` rewrite: the assistant `toolCall.arguments.command` and the `tool_execution_start` args both hold `export FR_REWRITE=1; ...`, and `tool_result.input` shows the same, so every fr reader of an omp command must strip exactly the fixed prefix (spec R8, R14). Each assistant message carries `usage` and `model_usage` entries record side calls (e.g. purpose auto-thinking, role judge). Main-session events seen from the extension: the SAME extension instance receives session_start, before_agent_start, tool_* and session_shutdown for the subagent too (`ctx.agent.kind` sub), so unbind/bind must filter on kind main; `session_stop` fires for the main agent only and carries `session_id`, `session_file`, `stop_hook_active`.

<!-- fr:journal kind=discovery scope=plan id=omp-h5 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h5 · discovery · task does NOT block: it returns 'Spawned agent' at once, before_subagent_spawn fires after it, and the model collects with wait (phase 1)

Event order of one run (fixture `events/task-run-ordering.json`): tool_call task -> tool_result task (`Spawned agent \`X\` (job \`X\`)`) -> before_subagent_spawn -> the subagent's session_start / before_agent_start -> main's `wait` tool_call -> ... -> `wait` result carries the child's output. A `before_subagent_spawn` block `{block: true, reason}` does not fail the task call: the spawn error reaches the model only through `wait` ('Task execution failed: blocked by ...'). The dispatch-holder-identity cell therefore cannot treat the task tool_result as the child's return: the holder is open from the spawn until the `wait` result names the child completed. A `tool_call` block on `task` (the isolated refusal) IS synchronous. `before_subagent_spawn` carries `{agent, invocationKind: "task", patterns: ["<provider/model>"], spawnKey, parentToolCallId, itemIndex}` and the plugin's own agent name (`fr-phase-executor`) is discovered by `task` (`events/before_subagent_spawn-plugin-agent.json`); `patterns` is the model the child would use, which a returned `{model}` replaces.

<!-- fr:journal kind=discovery scope=plan id=omp-h6 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h6 · discovery · A pipeline skill reaches omp as a read of skill://<name>, or as the prompt text of a slash command with no tool_call (phase 1)

A model-initiated load is `tool_call` `read` `{path: "skill://fr-progress"}` (`tool_call/read-skill.json`). A user slash command `/skill:fr-progress` produces NO tool_call: `before_agent_start` carries `prompt` beginning `[IMPORTANT: User invoked the "fr-progress" skill; follow its instructions. Full skill below.]` (`events/before_agent_start-skill-slash-command.json`). The sentinel must therefore arm on both shapes: `read` of a `skill://<name>` path and a `before_agent_start` prompt with that prefix.

<!-- fr:journal kind=discovery scope=plan id=omp-h7 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h7 · discovery · herdr shows omp as always idle with no session id unless herdr's own omp integration is installed; with it, working/idle and the session JSONL path are reported; exit is C-c C-c; --restore reopens the same session (phase 1)

herdr 0.9.5, a scratch herdr session (`--session`), omp 19.6.1 in a throwaway HOME (fixtures `tests/fixtures/herdr/omp/`). WITHOUT the integration (`herdr integration status`: `omp: not installed`), `agent start --kind omp` succeeds and reports `interactive_ready`, but `agent_status` stayed `idle` through a 26 s turn with a 20 s bash tool call, a user `!sleep` and a failed model call (`agent explain`: `default_known_agent_idle_fallback`), and the agent list carries NO session id. WITH `herdr integration install omp` (writes `~/.omp/agent/extensions/herdr-omp-agent-state.ts`, version 10, an extension that reports lifecycle over the herdr socket), `agent_status` went idle -> working (0.26 s after the prompt) -> idle, and the agent list and `agent start` result carry `agent_session: {agent: omp, kind: path, source: herdr:omp, value: <session JSONL path>}`, from which the uuid in the file name is the session id. Exit: ONE `herdr agent send-keys <name> C-c C-c` call exits omp (a single C-c only clears the prompt); `agent list` is then empty and `pane process-info` shows only the shell. `agent start ... -- --restore <uuid> --model <m>` relaunches the same session file and printed `Restored: nothing was left unfinished.`; the process argv holds `--restore <uuid>`. `--session-id <uuid>` at start opened a session whose file name carries that uuid. Consequence for spec §G: the runner's restart/idle logic needs the integration installed (or must not trust herdr's idle for omp), and the uuid fr chose is recoverable from `agent_session` only with it; the descriptor stays the source of truth. The exit sequence and the `working` signal were measured under a throwaway HOME with the apple/on-device model because a real-model interactive run would persist a session in the operator's ~/.omp.

<!-- fr:journal kind=discovery scope=plan id=omp-h8 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h8 · discovery · The probe: a served model answers with exit 0; an unknown model or provider is refused locally with exit 1 before any provider call (phase 1)

`omp -p --no-session --no-tools --model claude-haiku-4-5 --max-time 60 "reply ok"` exited 0 and printed the model's answer on stdout (`Working...` on stderr). `--model anthropic/claude-nonexistent-9` and `--model nonexistentprov/model-x` both exited 1 with `Model "<id>" not found` / `Run \`omp models find <pattern>\`` on stderr and no provider call (`probe/`). That refusal is a CATALOGUE fact, not provider evidence, so it must read `unknown`, never `dead` (spec R16: `dead` only on a provider error naming the model unavailable). A provider-side retired-model error could not be reproduced without a model the provider no longer serves, so the `dead` branch is owed to a live walk; a listing in `omp models` alone is never `live`.

<!-- fr:journal kind=discovery scope=plan id=omp-h9 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h9 · discovery · R4's baseline: tests/integration/test_opencode_plugin_live.py passes 3 of 3 on this host before the move (phase 1)

`uv run pytest tests/integration/test_opencode_plugin_live.py -m "" -q --no-cov`: 3 passed in 40.9 s (2026-12-15, the feature branch at its first commit, before any plugin change).

<!-- fr:journal kind=discovery scope=plan id=omp-h10 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h10 · discovery · Only the `run` kind validates a harness against HARNESSES, so only `run` moves its version (phase 1)

`grep -rn HARNESSES packages/*/src` outside fr/harness: `fr.run.model.Attempt._check_harness` (a persisted model: the run cursor), `fr.run.provenance` and `fr.commands.run_cmd` (`--harness` options, checked at runtime, nothing stored), and `fr_herdr.runner.HARNESSES` / `fr_claude_cloud.runner.HARNESSES` (their own runner tables, unrelated to `fr.harness.model.HARNESSES`). The usage file's `harness`, the acceptance rows' `harnesses` and `models.yaml`'s keys are free strings or unvalidated. So the run kind moves 12 -> 13 with a stamp-only migration (`fr.artifacts.run_omp_harness`); no other kind changes.

<!-- fr:journal kind=decision scope=plan id=omp-h11 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h11 · decision · Applying the run 12 -> 13 stamp to this run's own cursor would strand the orchestrator's installed fr, so the live cursor was not migrated (phase 1)

`fr migrate artifacts` (dry run, in the workspace) plans exactly one migration: this feature's own live cursor under the quiet `fr` worktree, which the orchestrator's installed fr 9.2.8 still reads at version 12 and would refuse at 13 ('written by a newer fr'). The brief's `fr migrate artifacts --yes` step was therefore NOT applied; the workspace tracks no artifact of any kind that moved. Every `uv run fr` command after the registry bump ran with FR_SKIP_MIGRATION=1 for the same reason, and the CLI-entry gate will migrate the cursor (and commit it on the `fr` branch) the first time a non-exempt `uv run fr` runs in this workspace without that variable. Any later phase that runs `uv run fr run ...` here, and the orchestrator's own `fr run resolve` if it ever uses the workspace's fr, must expect that: decide deliberately, once, when the run is on the new fr.

<!-- fr:journal kind=discovery scope=plan id=omp-h12 created=2026-12-15T07:27:45+00:00 phase=1 -->
### omp-h12 · discovery · The shell gate does not see eval, and omp's session_shutdown fires for subagents: two facts the extension's design needs (phase 1)

See omp-h1 (`eval`) and omp-h4 (`session_shutdown` for kind sub). Also: omp's herdr integration and fr's own `hooks/pre/fr-omp.js` coexist as separate extension files; both load.

<!-- fr:journal kind=finding scope=plan id=omp-f1 created=2026-12-15T07:27:45+00:00 phase=3 state=open review_scope=in -->
### omp-f1 · finding [open] (reviewer: in scope) · eval cells write files with no path in the tool_call input, outside both the write gate and the shell gate (phase 3)

Captured: `eval` `{language: "py", code: "with open('evalout.txt','w')..."}` wrote evalout.txt (fixture `tool_call/eval-writes-a-file.json`). The write gate (R6) reads paths from the input and fails closed on an input it cannot read, but `eval` is not a write tool by name; and the shell gate judges `bash`/`user_bash` commands, not eval code. On OpenCode the same route exists only through its `shell` tool, which the shell gate does judge. R2 asks the five guards `enforced` on omp: unless the extension treats `eval` as a gated tool (block it while an fr pipeline sentinel is armed and the cwd is the base repo, or refuse every eval whose code it cannot prove path-free), fr-isolation-required is `partial` on omp. Phase 3 must decide and measure; this finding is in scope because the omp cell's strength rests on it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-15T07:27:45+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

Task 1 added one catalogue test and a fixture directory; nothing existed to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-15T07:27:45+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

Task 2 captured fixtures and recorded discoveries only; no production code was written, so nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-15T07:27:45+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

The 12 -> 13 hop is one stamp-only SchemaMigration that copies run_target's shape in a 30-line module; the only shared piece (the live-model readability test) was extended in place as _already_v12, so there was nothing left to fold.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-15T07:33:35+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · observe test skips omp registration-file existence check with no removal tied to phase 3, weakening an existing guard (phase 1)

tests/unit/test_harness_observe.py skipped omp whenever packages/fr-omp-extension/src was absent, with nothing removing the skip later.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-15T07:33:35+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · test_harness_omp asserts every real omp cell is absent, which breaks as soon as phase 3 raises a cell (phase 1)

tests/unit/test_harness_omp.py asserted all omp cells absent over the real repo.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-15T07:33:35+00:00 phase=1 -->
### p1-review · review · Phase 1 reviewed; two in-scope findings (p1-r1, p1-r2), both fixed (phase 1)

Independent reviewer checked parity cells, observer, vocabulary, detection, the run 12->13 stamp-only migration and chain test, fixture capture and redaction, scenarios and the change fragment. Two low findings, both fixed in the workspace; omp-f1 stays on phase 3.

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-12-15T07:33:35+00:00 phase=1 lens=security step=review-phase -->
### lens-security-1 · lens · harness-parity: omp gates must reach enforced, eval included (omp-f1) (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-15T07:33:35+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: observe test skips omp registration-file existence check with no removal tied to phase 3, weakening an existing guard (phase 1)

The skip now fires only while packages/fr-omp-extension does not exist at all, and plan step P3.T4.S2 removes it when phase 3 lands the package.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-15T07:33:35+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: test_harness_omp asserts every real omp cell is absent, which breaks as soon as phase 3 raises a cell (phase 1)

The real-repo all-absent assertion is gone; the test now proves absent on an empty tmp tree and present with a marker, so raising cells in phase 3 cannot break it.

<!-- fr:journal kind=decision scope=plan id=omp-h13 created=2026-12-15T08:17:02+00:00 phase=2 -->
### omp-h13 · decision · The OpenCode TUI entry is copied, not bundled; only tui/segment.ts is bundled (phase 2)

tui/index.tsx is Solid JSX that only OpenCode's runtime compiles, and bun build has no JSX preserve mode (it emits react/jsx-dev-runtime imports). build-ts.sh opencode therefore bundles index.ts to index.js and tui/segment.ts to tui/segment.js, and copies tui/index.tsx as-is; index.tsx imports ./segment, which resolves to the bundled segment.js. The spec's 'bundled TUI entry' holds for everything the entry imports from the core. The live TUI test passes 3/3 on the result.

<!-- fr:journal kind=decision scope=plan id=omp-h14 created=2026-12-15T08:17:02+00:00 phase=2 -->
### omp-h14 · decision · build-ts.sh omp refuses until phase 3 (phase 2)

The script takes the omp target and its --check/--out flags now, so phase 3 adds the build without changing the interface, but it refuses with 'the omp bundle is not built by this script yet' while packages/fr-omp-extension has no sources.

<!-- fr:journal kind=discovery scope=plan id=omp-h15 created=2026-12-15T08:17:02+00:00 phase=2 -->
### omp-h15 · discovery · The bun pin 1.3.11 is this host's bun; CI's bun version was not readable (phase 2)

.bun-version pins 1.3.11, the bun this host runs and the suites passed on. The CI log of the opencode-plugin-test job could not be read from here, so whether CI ran an older bun before the pin is unknown. Every setup-bun step now reads bun-version-file: .bun-version, and tests/unit/test_build_ts.py fails a workflow that names bun-version: directly.

<!-- fr:journal kind=decision scope=plan id=omp-h16 created=2026-12-15T08:17:02+00:00 phase=2 -->
### omp-h16 · decision · The core's marker takes its release through setReleaseSource(getter), read lazily at each decision (phase 2)

The core cannot know where a harness keeps its VERSION file, so S1's transition gate reads its release through a getter the adapter installs (OpenCode: src/release.ts, the VERSION beside the bundle, else package.json). Reading the getter at each decision, not at install, keeps transition.test.ts's assertions unchanged (they swap the VERSION dir between cases). A getter that throws or returns nothing counts as ended, the fail-closed side, as before.

<!-- fr:journal kind=discovery scope=plan id=omp-h17 created=2026-12-15T08:17:02+00:00 phase=2 -->
### omp-h17 · discovery · The core's stripCommandPrefix now strips the pin prefix exactly; the bash guard has no pin prefix to strip (phase 2)

Core guard.ts's stripCommandPrefix first removes exactly 'export FR_HARNESS_FR=<quoted id> FR_HARNESS=<name>; ' (or the no-identity form) through pin.ts's stripPinPrefix, so the omp extension's pinned command is judged as the command it wraps. Nothing looser is stripped (tested). The bash guard needs no counterpart: Claude Code pins through the SessionStart env, not a command prefix.

<!-- fr:journal kind=discovery scope=plan id=omp-h18 created=2026-12-15T08:17:02+00:00 phase=2 -->
### omp-h18 · discovery · Guard, push and sentinel parity markers moved to the OpenCode adapter (phase 2)

fr.harness.observe reads markers from each adapter's src only, so the three modules that moved whole into the core lost their markers there; index.ts, which registers their hooks, now carries fr-pipeline-sentinel.sh, fr-isolation-guard.sh and fr-merged-pr-push-guard.sh. fr harness parity --check agrees. The omp extension will carry its own markers on its own adapter lines.

<!-- fr:journal kind=discovery scope=plan id=omp-h19 created=2026-12-15T08:17:02+00:00 phase=2 -->
### omp-h19 · discovery · CI's test, scoped-tests and release test jobs now install bun (phase 2)

deliver-opencode-plugin.sh now builds, so every Python job that runs the delivery tests or install.sh scenarios needs bun: setup-bun (pinned file) was added to ci.yml's test and scoped-tests jobs and release.yml's test job; tests/unit/test_build_ts.py pins it.

<!-- fr:journal kind=finding scope=plan id=omp-h20 created=2026-12-15T08:17:02+00:00 phase=2 state=open review_scope=in -->
### omp-h20 · finding [open] (reviewer: in scope) · Consumer install now needs exactly the pinned bun to deliver the OpenCode plugin (phase 2)

install.sh delivers the OpenCode plugin through build-ts.sh, which refuses a missing bun or one that differs from .bun-version, and install.sh exits 1 when delivery fails (it already did for a cli.json refusal). A consumer with OpenCode and no bun, or another bun version, now gets a failed install where before the plugin was copied. The refusal names the version and docs/reference/install.md says so, but whether an exact pin (rather than a floor) is right for consumers, or whether a prebuilt bundle should ship in the release, is a review question.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-15T08:17:02+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

a package scaffold and a git mv of tools.ts, with its tests split by import; no logic was written, so nothing was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-15T08:17:02+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the build script is one bundle() helper called three times and the delivery script only gained a staged build; the delivery tests were rewritten against a fresh build in the same step, which was the cleanup

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-15T08:17:02+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the move itself is the refactor: decision halves into the core, event halves kept in the plugin; afterwards no re-export shim and no duplicate helper was left (the one duplicated test file, artifact-root.ts, was merged into the core's copy in S3)

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-15T08:38:18+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · consumer install.sh needed exactly the pinned bun to deliver the OpenCode plugin and exited 1 otherwise (phase 2)

scripts/build-ts.sh refused any other bun, deliver-opencode-plugin.sh built at install time, install.sh exited 1 on failure. Duplicates omp-h20.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-15T08:38:18+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · guard.ts stripped the pin prefix only after the anchored cd detection, so a pinned cd <worktree> && … lost every cd allowance (phase 2)

packages/fr-harness-core/src/guard.ts; the strip also made OpenCode diverge from the bash guard.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-15T08:38:18+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · core sentinel.ts took OpenCode's execute.after skill-call shape and printed 'OpenCode session'; not harness-neutral per R4 (phase 2)

packages/fr-harness-core/src/sentinel.ts

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-15T08:38:18+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · install.md covered only fr-opencode-plugin/src while the gates moved to fr-harness-core; build and delivery scripts uncovered; 'one module' wording wrong (phase 2)

docs/reference/install.md

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-15T08:38:18+00:00 phase=2 -->
### p2-review · review · Phase 2 reviewed; four in-scope findings (p2-r1..p2-r4), all fixed (phase 2)

Independent reviewer confirmed behaviour preservation (decision logic moved verbatim, tests moved not weakened, parity markers and tripwires repointed, CI pinned bun). Four findings fixed in a review fix round: committed OpenCode bundles with a digest tripwire and CI byte-diff (spec §C amended, decision d-opencode-committed-bundle), pin strip before cd detection behind ShellOptions.pinPrefixed, plain-value sentinel core with the OpenCode mapping in the adapter, install.md covers and wording. The dev plugin resolves the core without bun install (checked by import from a node_modules-free copy).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-15T08:38:18+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: consumer install.sh needed exactly the pinned bun to deliver the OpenCode plugin and exited 1 otherwise (phase 2)

build-ts.sh opencode writes committed dist/index.js and dist/tui/segment.js under a digest header (scripts/ts_bundle_digest.py, shared with omp); deliver-opencode-plugin.sh copies them and never runs bun; tests/unit/test_tripwire_opencode_bundle.py, test_opencode_plugin_delivery.py::test_install_needs_no_bun, test_build_ts.py CI pins; setup-bun removed from Python test jobs.

<!-- fr:journal kind=finding scope=plan id=omp-h20-resolved created=2026-12-15T08:38:18+00:00 phase=2 state=fixed resolves=omp-h20 -->
### omp-h20-resolved · finding [fixed] · resolves omp-h20: Consumer install now needs exactly the pinned bun to deliver the OpenCode plugin (phase 2)

Duplicate of p2-r1, fixed with it: consumer installs copy committed bundles and need no bun.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-15T08:38:18+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: guard.ts stripped the pin prefix only after the anchored cd detection, so a pinned cd <worktree> && … lost every cd allowance (phase 2)

ShellOptions.pinPrefixed strips the pin from the first line before the cd match, only for adapters that write it; guard-verdicts.test.ts runs every captured row pinned with the option and checks the unpinned-option denials; bind.test.ts pair.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-15T08:38:18+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: core sentinel.ts took OpenCode's execute.after skill-call shape and printed 'OpenCode session'; not harness-neutral per R4 (phase 2)

Core sentinel takes plain values (isPipelineSkill, writePipelineSentinel(sessionID, skill, cwd), announceWalkStop(harness, …)); OpenCode's event mapping moved to packages/fr-opencode-plugin/src/sentinel.ts; core test announces with label omp; plugin test covers the mapping.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-15T08:38:18+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: install.md covered only fr-opencode-plugin/src while the gates moved to fr-harness-core; build and delivery scripts uncovered; 'one module' wording wrong (phase 2)

install.md covers the core, build and delivery scripts, .bun-version and dist; names the three delivered files and says installs need no bun; reviewed stamp bumped; fr docs check current.

<!-- fr:journal kind=discovery scope=plan id=omp-h21 created=2026-12-15T09:17:13+00:00 phase=3 -->
### omp-h21 · discovery · omp's ctx carries cwd, agent, sessionManager and ui.setStatus; user_bash ignores {block} and is refused by returning {result} (phase 3)

Measured 2026-12-15 on omp 19.6.1 in a throwaway HOME (scratch extension, apple/on-device model, nothing installed into the operator's ~/.omp).
- The handler context exposes `cwd` (a getter, the session's directory), `agent`, `sessionManager.getSessionId()`, `ui.setStatus` (and many others: getSystemPrompt, skills, isIdle, ...). The extension judges in `ctx.cwd`.
- `user_bash` (rpc `{type: bash}`): a handler returning `{block: true, reason}` is IGNORED (the command ran and wrote its file). Returning `{result: {output, exitCode, cancelled, truncated}}` replaces the run: the command did not run and the rpc response carried our output and exit code. The extension refuses a user command that way.
- `user_python`: omp's rpc has no python command (`Unknown command: python`), so the event could not be triggered here; the extension registers the same `{result}` refusal for it, unmeasured. The measured code route is the `eval` tool_call, which `{block}` stops.

<!-- fr:journal kind=discovery scope=plan id=omp-h22 created=2026-12-15T09:17:13+00:00 phase=3 -->
### omp-h22 · discovery · Live: the installed fr-omp.js loads, a /skill:fr-goal prompt arms the sentinel, and a base-clone user command is refused (phase 3)

Throwaway HOME, `omp plugin marketplace add <this checkout>` + `omp plugin install super-fr@derio-net--super-fr` (installs hooks/pre/fr-omp.js), an fr-enabled scratch base clone, `omp --mode rpc --model apple/on-device`: a `/skill:fr-goal` prompt wrote `<HOME>/.cache/fr/sentinels/<session id>.json` (before_agent_start, omp-h6's shape), and a following rpc `{type: bash, command: "touch live-ran.txt"}` came back with the shell gate's `fr pipeline active ...` text as its output and the file was not created. Model-issued tool calls (write/edit/bash/eval/task), session_stop and the subagent surfaces were driven only through the fake host and the scenario's bundle drive; their live walk stays owed (omp-live-gates, omp-live-subagents).

<!-- fr:journal kind=decision scope=plan id=omp-h23 created=2026-12-15T09:17:13+00:00 phase=3 -->
### omp-h23 · decision · `fr run dispatch-model --agent <name> --json` is expected to print {"model": "<provider/id>"} or {"model": null} (phase 3)

before_subagent_spawn (src/spawn-model.ts) asks fr for fr-phase-executor and fr-spec-reviewer only (namespace prefix stripped), and returns `{model}` when exit 0 and the JSON's `model` is a non-empty string; any other answer, a timeout or no fr sets nothing. The verb itself is §E's `fr/run/dispatch_model.py`, built in a later phase: it must print that shape.

<!-- fr:journal kind=decision scope=plan id=omp-h24 created=2026-12-15T09:17:13+00:00 phase=3 -->
### omp-h24 · decision · The edit decision and the status text moved into the core; the OpenCode adapter reads both from there (phase 3)

`packages/fr-harness-core/src/edit.ts` (normalizeTarget with ~ expansion, decideEditPath, decideUnresolvableTarget) is the per-path edit decision both adapters call; OpenCode's index.ts keeps only its target extraction. `src/segment.ts` (readSegment, formatSegment, inGitRepo) moved out of the OpenCode TUI module, which re-exports it, so omp's `ctx.ui.setStatus` and the OpenCode TUI show one text. OpenCode's 282 bun tests pass unchanged and its committed bundles were rebuilt (`build-ts.sh opencode --check` clean).

<!-- fr:journal kind=decision scope=plan id=omp-h25 created=2026-12-15T09:17:13+00:00 phase=3 -->
### omp-h25 · decision · Session binding on omp: session_start in a valid workspace, and tool_result of a binding bash command; the main session only (phase 3)

omp has no PostToolUse hook, so bind runs on `tool_result` for `bash` (pin prefix stripped, core bindArgs), plus `session_start` of a main session whose cwd carries a valid marker. Subagents never bind or unbind (omp fires session_start and session_shutdown for them, omp-h4). Unbind is started detached on the main session_shutdown, inside omp's 2 s budget.

<!-- fr:journal kind=decision scope=plan id=omp-h26 created=2026-12-15T09:17:13+00:00 phase=3 -->
### omp-h26 · decision · The omp-extension scenario exits 3 (a pytest skip) without omp or bun; CI's Python jobs have neither (phase 3)

tests/scenarios/omp-extension.sh installs the candidate with the real omp into a throwaway HOME and drives the INSTALLED bundle with bun; it passed on this host. CI's scenario tier has no omp and no bun (test_python_test_jobs_need_no_bun), so there it reports `not run`; CI's bun job still byte-checks the bundle (`build-ts.sh omp --check`) and runs the extension's 84 bun tests over captured events.

<!-- fr:journal kind=finding scope=plan id=sec-1 created=2026-12-15T09:17:13+00:00 phase=3 state=open review_scope=in -->
### sec-1 · finding [open] (reviewer: in scope) · paths.ts skipped a loosely written second section header, so a gated path could ride along with an allowed one (phase 3)

Automated security review: the edit extractor kept only lines with a strict header and returned paths as soon as it found any, so a header a lenient parser would act on (leading whitespace, another case) was silently skipped.

<!-- fr:journal kind=finding scope=plan id=sec-2 created=2026-12-15T09:17:13+00:00 phase=3 state=open review_scope=in -->
### sec-2 · finding [open] (reviewer: in scope) · normalizeTarget resolved a leading ~/ under the cwd, judging the wrong file (phase 3)

Automated security review: `resolve(directory, "~/x")` names `<cwd>/~/x`, while the tools write `$HOME/x`. Both adapters reach this through the core's edit decision.

<!-- fr:journal kind=finding scope=plan id=sec-3 created=2026-12-15T09:17:13+00:00 phase=3 state=open review_scope=in -->
### sec-3 · finding [open] (reviewer: in scope) · An unreadable omp session id read as 'no pipeline', so the shell and code gates failed open (phase 3)

Automated security review: sessionOf returned "" when getSessionId was absent, not a string, or threw; the sentinel lookup then found nothing armed and bash/eval/user_bash/user_python were allowed.

<!-- fr:journal kind=finding scope=plan id=sec-4 created=2026-12-15T09:17:13+00:00 phase=3 state=open review_scope=in -->
### sec-4 · finding [open] (reviewer: in scope) · A known writer's unusable path-named value was dropped, and the call judged on its usable siblings (phase 3)

Automated security review of the built bundle: namedPaths/astEditPaths filtered out a `path`/`paths`/path-key value that was not a string, empty, multi-line or over-long (or one bad entry of an array) and still returned the other paths, so the gate judged only what it could read.

<!-- fr:journal kind=finding scope=plan id=omp-f1-resolved created=2026-12-15T09:17:13+00:00 phase=3 state=fixed resolves=omp-f1 -->
### omp-f1-resolved · finding [fixed] · resolves omp-f1: eval cells write files with no path in the tool_call input, outside both the write gate and the shell gate (phase 3)

`eval` (tool_call) and `user_python` are judged by the shell gate's rule as one command that is no fr allowance (index.ts `codeRefusal` over the core's decideShell): in an fr-enabled base clone with the session's (or its root's) pipeline sentinel armed they are refused, `eval` with `{block}` and `user_python` with a failed `{result}`; outside a pipeline or in a workspace they run. Tests: packages/fr-omp-extension/test/shell.test.ts "eval and user_python: code the gate cannot read for writes (omp-f1)" over the captured tool_call/eval-writes-a-file.json. fr-isolation-required is `enforced` on omp on that basis.

<!-- fr:journal kind=finding scope=plan id=sec-1-resolved created=2026-12-15T09:17:13+00:00 phase=3 state=fixed resolves=sec-1 -->
### sec-1-resolved · finding [fixed] · resolves sec-1: paths.ts skipped a loosely written second section header, so a gated path could ride along with an allowed one (phase 3)

paths.ts reads each edit text shape (sloppy, hashline, apply_patch) through one strict header reader plus a loose pattern; a line that matches a loose pattern but no strict header makes the whole input unreadable, which the gate blocks in any fr-enabled repo. Patch items' `diff` texts are read the same way and any other path-named key is judged too. Tests: test/gate.test.ts "a smuggled second header fails closed (sec-1)", one case per mode plus a replace with an extra path key.

<!-- fr:journal kind=finding scope=plan id=sec-2-resolved created=2026-12-15T09:17:13+00:00 phase=3 state=fixed resolves=sec-2 -->
### sec-2-resolved · finding [fixed] · resolves sec-2: normalizeTarget resolved a leading ~/ under the cwd, judging the wrong file (phase 3)

core edit.ts `expandHome` turns a leading `~` / `~/` into `$HOME` (else os.homedir()) before resolving; paths.ts treats `~/` strings as paths for unknown tools. Tests: fr-harness-core test/edit.test.ts (both directions) and fr-omp-extension test/gate.test.ts "a ~/ path is the home directory (sec-2)". OpenCode goes through the same function: its 282 bun tests pass and its bundles were rebuilt and committed.

<!-- fr:journal kind=finding scope=plan id=sec-3-resolved created=2026-12-15T09:17:13+00:00 phase=3 state=fixed resolves=sec-3 -->
### sec-3-resolved · finding [fixed] · resolves sec-3: An unreadable omp session id read as 'no pipeline', so the shell and code gates failed open (phase 3)

sessionOf falls back to PI_SESSION_ID and returns undefined when neither is a non-empty string; bash, eval, user_bash and user_python then refuse with a named reason whenever any pipeline sentinel is armed on the host, and run only when none is (no pipeline can apply). Tests: test/shell.test.ts "an unreadable session id fails closed on the gated surfaces (sec-3)" for getSessionId absent, non-string and throwing, plus the PI_SESSION_ID fallback.

<!-- fr:journal kind=finding scope=plan id=sec-4-resolved created=2026-12-15T09:17:13+00:00 phase=3 state=fixed resolves=sec-4 -->
### sec-4-resolved · finding [fixed] · resolves sec-4: A known writer's unusable path-named value was dropped, and the call judged on its usable siblings (phase 3)

paths.ts `keyedPaths` reads every value under a path-named key of a known writer (write, edit, ast_edit; content keys excepted) and returns undefined when any one is not a usable path, so the call is unreadable and blocked; the length cap is a refusal, never a filter. Tests: test/gate.test.ts "an unusable value under a path-named key fails closed (sec-4)", a non-string, an empty, a multi-line, an over-long value and a mixed array, for each of write, edit and ast_edit. The bundle was rebuilt and `build-ts.sh omp --check` is clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-15T09:17:13+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the write gate is one function over paths.ts and the core's new edit.ts, which was itself the cleanup (OpenCode's inline per-path decision moved there whole, so neither adapter keeps a copy); paths.ts was refactored per shape under P3.T4.S3

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-15T09:17:13+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

each surface is one branch of the tool_call handler over a core decision (decideShell, decidePush, pinPrefix, writePipelineSentinel); the one shared helper (gateFor, the session lookup) was extracted in the same task when sec-3 needed it on four surfaces

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-15T09:17:13+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

each surface is one handler over a core decision; the status text moved from the OpenCode TUI module into the core (segment.ts) in this task so both adapters read one copy, and the subagent model is its own module (spawn-model.ts)

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · an unreadable known-writer input was allowed when the session cwd was not fr-enabled, discarding strictly-read base-clone paths; R6 says blocked (phase 3)

packages/fr-omp-extension/src/index.ts sent unreadable inputs to decideUnresolvableTarget(cwd).

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · nested ast_edit relative paths were judged against ctx.cwd, not the parent bash's cwd/cd, and directory/glob roots were judged as single files (phase 3)

index.ts writeGate and core normalizeTarget.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · sec-3 siblings: PI_SESSION_ID env fallback named another session, arming was silently dropped with no session id, and cwdOf substituted process.cwd() (phase 3)

index.ts sessionOf, armFor, cwdOf.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · the 20 s tool_call budget did not cover synchronous git calls; resolveMarker ran per path, contrary to spec §D (phase 3)

index.ts writeGate, core git.ts.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · the bundle tripwire digest omitted tsconfig.json, so a bundle-changing edit passed the Python tripwire (phase 3)

scripts/ts_bundle_digest.py, tests/unit/test_tripwire_omp_bundle.py.

<!-- fr:journal kind=finding scope=plan id=sec-5 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### sec-5 · finding [open] (reviewer: in scope) · a glob could climb with .. hidden inside braces or classes (automated security review) (phase 3)

packages/fr-omp-extension/src/scope.ts

<!-- fr:journal kind=finding scope=plan id=sec-6 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### sec-6 · finding [open] (reviewer: in scope) · a directory/glob scope could contain a nested fr-enabled clone without a valid marker (automated security review) (phase 3)

scope.ts

<!-- fr:journal kind=finding scope=plan id=sec-7 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### sec-7 · finding [open] (reviewer: in scope) · parent cwd tracking missed directory changes other than bare cd/pushd/popd (automated security review) (phase 3)

scope.ts

<!-- fr:journal kind=finding scope=plan id=sec-8 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### sec-8 · finding [open] (reviewer: in scope) · parent cwd denylist missed $VAR, quoting and escapes (automated security review) (phase 3)

scope.ts

<!-- fr:journal kind=finding scope=plan id=sec-9 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### sec-9 · finding [open] (reviewer: in scope) · glob validator missed bracket ranges, escapes and leading-dot segments (automated security review) (phase 3)

scope.ts

<!-- fr:journal kind=finding scope=plan id=sec-10 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### sec-10 · finding [open] (reviewer: in scope) · option-word checks could not catch bundled/abbreviated options or wrapper programs (automated security review) (phase 3)

scope.ts

<!-- fr:journal kind=finding scope=plan id=sec-11 created=2026-12-15T09:58:24+00:00 phase=3 state=open review_scope=in -->
### sec-11 · finding [open] (reviewer: in scope) · omp tool option words and leading-glob words could relocate or expand into options (automated security review) (phase 3)

scope.ts

<!-- fr:journal kind=decision scope=plan id=omp-nested-allowlist created=2026-12-15T09:58:24+00:00 phase=3 -->
### omp-nested-allowlist · decision · A nested omp tool command is placed only under an allowlisted parent bash; anything else is blocked (phase 3)

After seven fail-open variants in denylist parsing (sec-5..sec-11), the parent shell's directory counts as known only when every simple command's program is in PLACED_PROGRAMS (omp's in-bash tool commands plus echo/printf/true/false/test/ls/cat/pwd/head/tail/wc), every word is plain characters, and no word is an option or a leading glob. Cost, stated: a nested ast_edit whose parent bash quotes its pattern or passes an option, or whose relative paths sit under an unplaceable parent, is blocked; absolute paths are judged directly; directory/glob scopes over 20,000 entries are refused. FR_BASE_OK=1 escapes. The omp-live-gates walk measures whether a common legitimate shape needs an explicit exception.

<!-- fr:journal kind=review scope=plan id=p3-review created=2026-12-15T09:58:24+00:00 phase=3 -->
### p3-review · review · Phase 3 reviewed; five in-scope findings (p3-r1..p3-r5) and seven automated-security findings (sec-5..sec-11), all fixed (phase 3)

Independent reviewer confirmed pin with pinPrefixed, both sentinel shapes, main-only bind/unbind, rules once per agent, idle and spawn guards, bounded async calls, fail-closed handler errors, sec-1..sec-4 fixes with tests, a scenario skip that cannot mask a failure, the registered version surface and an inert bundle for Claude Code. Its five findings and the security review's seven were fixed in one round: unreadable writes blocked everywhere, nested paths placed by an allowlisted parent bash, no session/cwd fallbacks, a per-call budget with a marker cache, a digest that covers tsconfig/bunfig. bun 323/282/202 pass, both bundles reproducible, fast tier 1227 passed.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: an unreadable known-writer input was allowed when the session cwd was not fr-enabled, discarding strictly-read base-clone paths; R6 says blocked (phase 3)

Unreadable known-writer input blocked everywhere (UNREADABLE_WRITE, FR_BASE_OK escapes); gate.test.ts inverted and reviewer's case added; OpenCode unchanged.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: nested ast_edit relative paths were judged against ctx.cwd, not the parent bash's cwd/cd, and directory/glob roots were judged as single files (phase 3)

scope.ts Shells keeps each bash call's cwd by toolCallId; nested relative paths resolve there, unknown or unplaceable parent blocks; directory/glob ast_edit allowed only in a valid workspace or non-fr repo; gate.test.ts cases.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: sec-3 siblings: PI_SESSION_ID env fallback named another session, arming was silently dropped with no session id, and cwdOf substituted process.cwd() (phase 3)

PI_SESSION_ID fallback removed; unarmable pipeline warns, sets the status line and refuses gated surfaces for the instance; unreadable cwd refuses write/shell/code gates (NO_CWD); shell.test.ts cases.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: the 20 s tool_call budget did not cover synchronous git calls; resolveMarker ran per path, contrary to spec §D (phase 3)

decideEditPath takes a resolver; omp caches resolveMarker per directory per call and blocks with BUDGET_SPENT past 20 s; budget tests with stub git.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: the bundle tripwire digest omitted tsconfig.json, so a bundle-changing edit passed the Python tripwire (phase 3)

Digest includes tsconfig.json and bunfig.toml of the core and the target in both implementations; test_the_digest_moves_with_any_input.

<!-- fr:journal kind=finding scope=plan id=sec-5-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=sec-5 -->
### sec-5-resolved · finding [fixed] · resolves sec-5: a glob could climb with .. hidden inside braces or classes (automated security review) (phase 3)

Glob part is an allowlist (no braces, brackets, backslash, !, leading-dot or .. segments); 15 refused shapes tested.

<!-- fr:journal kind=finding scope=plan id=sec-6-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=sec-6 -->
### sec-6-resolved · finding [fixed] · resolves sec-6: a directory/glob scope could contain a nested fr-enabled clone without a valid marker (automated security review) (phase 3)

Directory/glob scopes are walked (20,000 entries, no links followed, budgeted) and refused on a nested fr-enabled clone without a valid marker, an outward link, or an unfinished walk; tests.

<!-- fr:journal kind=finding scope=plan id=sec-7-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=sec-7 -->
### sec-7-resolved · finding [fixed] · resolves sec-7: parent cwd tracking missed directory changes other than bare cd/pushd/popd (automated security review) (phase 3)

Replaced by the sec-8/sec-10/sec-11 allowlists; 43 refused command shapes tested.

<!-- fr:journal kind=finding scope=plan id=sec-8-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=sec-8 -->
### sec-8-resolved · finding [fixed] · resolves sec-8: parent cwd denylist missed $VAR, quoting and escapes (automated security review) (phase 3)

Parent words must be plain characters; quotes, $, backticks, backslashes, newlines refused; tests.

<!-- fr:journal kind=finding scope=plan id=sec-9-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=sec-9 -->
### sec-9-resolved · finding [fixed] · resolves sec-9: glob validator missed bracket ranges, escapes and leading-dot segments (automated security review) (phase 3)

Same allowlist as sec-5; [.-/], {a,..}, .*/x, a/\.\./b/* refused; src/**/*.ts allowed.

<!-- fr:journal kind=finding scope=plan id=sec-10-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=sec-10 -->
### sec-10-resolved · finding [fixed] · resolves sec-10: option-word checks could not catch bundled/abbreviated options or wrapper programs (automated security review) (phase 3)

Each simple command's program must be in PLACED_PROGRAMS; env/sudo/make/git -xC wrappers refused; tests.

<!-- fr:journal kind=finding scope=plan id=sec-11-resolved created=2026-12-15T09:58:24+00:00 phase=3 state=fixed resolves=sec-11 -->
### sec-11-resolved · finding [fixed] · resolves sec-11: omp tool option words and leading-glob words could relocate or expand into options (automated security review) (phase 3)

No option words (PLACED_OPTIONS empty, -C/--chdir/--directory/--cwd prefix refusal kept), no word starting with *, ? or -; tests.

<!-- fr:journal kind=discovery scope=plan id=omp-h27 created=2026-12-15T10:18:21+00:00 phase=4 -->
### omp-h27 · discovery · omp's question tool `ask` is interactive-only and was never captured, so an operator answer on omp is a user-attributed message after the gate opened (phase 4)

omp-h1 lists `ask` ('interactive mode only'); -p and rpc runs cannot call it, and a capture needs an interactive session that would persist in the operator's ~/.omp. The session JSONL does carry `attribution: user` on the operator's message and `agent` on a task brief (captured main.jsonl and subagent.jsonl), so fr.run.omp_store reads one Round per run of user-attributed messages with no tool call between them. No question text, option or answer pairing is read, so a second-round announcement is never seen; the operator-gate and out-of-scope-operator-guard cells are `partial` with that scope note. The `ask` record is owed to the omp-live-gates walk.

<!-- fr:journal kind=discovery scope=plan id=omp-h28 created=2026-12-15T10:18:21+00:00 phase=4 -->
### omp-h28 · discovery · A bash result's exit status is trace.status; only an explicit integer counts (sec-12), and tool_execution_start gives a call's start (phase 4)

Measured on the captured session: a toolResult message carries isError and details.trace.status (0 for the captured bash call); the start is the custom record tool_execution_start data.startedAt, the end the result record's timestamp. A task child finishes when the parent's custom record job_result lists it with a status other than running (omp-h5). A subagent file is <main stem>/<AgentId>.jsonl; its parent is found only inside the sessions directory and only when the parent's header id equals the uuid in its file name.

<!-- fr:journal kind=discovery scope=plan id=omp-h29 created=2026-12-15T10:18:21+00:00 phase=4 -->
### omp-h29 · discovery · The omp prober's `dead` rule rests on transcribed provider phrasings, not a capture; omp's local refusal is unknown (phase 4)

omp-h8 could not reproduce a provider that retired a model, so classify_omp's dead phrases (not_found_error, does not exist, no longer available and the like) are transcribed from provider wording and counted only on a line that names the model and when omp's own `omp models find` refusal is absent. The test says so. `omp models` output was not captured, so OmpProber.catalogue returns [] and fr's autonomous binding substitution stays OpenCode-only.

<!-- fr:journal kind=decision scope=plan id=omp-h30 created=2026-12-15T10:18:21+00:00 phase=4 -->
### omp-h30 · decision · omp's long-command rule reaches the brief now; its sentence in the executor agent's own clause is phase 6's (phase 4)

harness/long_commands.py gains omp's rule (bash timeout in seconds, default 300, detach beyond). tests/unit/test_long_command_rule.py keeps omp in BRIEF_ONLY until phase 6 adds omp to every Harness clause and the agent file, which then moves it into LOAD_BEARING.

<!-- fr:journal kind=finding scope=plan id=sec-12 created=2026-12-15T10:18:21+00:00 phase=4 state=open review_scope=in -->
### sec-12 · finding [open] (reviewer: in scope) · omp_store defaulted a bash result with no integer status to exit 0 (or 1), inferring evidence (phase 4)

ToolItem.exit_code is None unless details.trace.status is an integer that is not a bool; a window counts only on an explicit 0. Tests: absent, string and bool status, and an explicit zero.

<!-- fr:journal kind=finding scope=plan id=sec-13 created=2026-12-15T10:18:21+00:00 phase=4 state=open review_scope=in -->
### sec-13 · finding [open] (reviewer: in scope) · PI_SESSION_FILE and parentSession were trusted whenever they named an existing file (phase 4)

find_session_file accepts PI_SESSION_FILE only when its header id is the requested session; root_file follows parentSession (and the directory-beside fallback) only inside sessions_dir(env) and only when that file's header id is the uuid in its name. Tests: mismatched header, parent outside the directory, parent header mismatch.

<!-- fr:journal kind=finding scope=plan id=sec-14 created=2026-12-15T10:18:21+00:00 phase=4 state=open review_scope=in -->
### sec-14 · finding [open] (reviewer: in scope) · The session id went into glob patterns with only / and * stripped (phase 4)

The id must fullmatch [0-9A-Za-z][0-9A-Za-z-]*, is glob.escape'd, and the matched file's header id must equal it. Tests: ?, [ab] and * ids match nothing; a near-match file that sorts first is skipped.

<!-- fr:journal kind=finding scope=plan id=sec-12-resolved created=2026-12-15T10:18:21+00:00 phase=4 state=fixed resolves=sec-12 -->
### sec-12-resolved · finding [fixed] · resolves sec-12: omp_store defaulted a bash result with no integer status to exit 0 (or 1), inferring evidence (phase 4)

exit_code is None without an explicit integer status; a window needs an explicit 0 (commit fix(run): omp store never infers an exit status...)

<!-- fr:journal kind=finding scope=plan id=sec-13-resolved created=2026-12-15T10:18:21+00:00 phase=4 state=fixed resolves=sec-13 -->
### sec-13-resolved · finding [fixed] · resolves sec-13: PI_SESSION_FILE and parentSession were trusted whenever they named an existing file (phase 4)

PI_SESSION_FILE and parentSession are trusted only on a matching header id and inside the sessions directory

<!-- fr:journal kind=finding scope=plan id=sec-14-resolved created=2026-12-15T10:18:21+00:00 phase=4 state=fixed resolves=sec-14 -->
### sec-14-resolved · finding [fixed] · resolves sec-14: The session id went into glob patterns with only / and * stripped (phase 4)

ids are fullmatched, escaped and verified against the header id

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-15T10:18:21+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

one 25-line pure function and a 10-line command; nothing existed to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-12-15T10:18:21+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

the only shared piece, the windows loop of observed._ran_windows, was extracted into _call_windows and is used by both stores (the refactor itself)

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-15T10:28:51+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · job_result status defaulted to completed with a denylist, so failed/cancelled children counted as finished with partial text as reviewer evidence (phase 4)

job_result status defaulted to completed with a denylist, so failed/cancelled children counted as finished with partial text as reviewer evidence

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-15T10:28:51+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · child_file/OmpSession.child accepted <stem>/<AgentId>.jsonl without checking the child's header or parentSession (phase 4)

child_file/OmpSession.child accepted <stem>/<AgentId>.jsonl without checking the child's header or parentSession

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-15T10:28:51+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · omp usage reader labelled a partly priced session cost exact and skipped unpriced calls and undiscovered nested subagents silently (phase 4)

omp usage reader labelled a partly priced session cost exact and skipped unpriced calls and undiscovered nested subagents silently

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-15T10:28:51+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · session header lookups and root walks parsed whole JSONL files (up to 5000 in the fallback scan) to read the first line (phase 4)

session header lookups and root walks parsed whole JSONL files (up to 5000 in the fallback scan) to read the first line

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-15T10:28:51+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · classify_omp dead phrases were broad, so a non-retirement error could read as dead and block a good binding for 6 h (phase 4)

classify_omp dead phrases were broad, so a non-retirement error could read as dead and block a good binding for 6 h

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-15T10:28:51+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · operator-gate parity notes omitted that git-ask and leftovers always refuse on omp, that any user message counts as an answer, and that other user-attributed sources are unknown (phase 4)

operator-gate parity notes omitted that git-ask and leftovers always refuse on omp, that any user message counts as an answer, and that other user-attributed sources are unknown

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-15T10:28:51+00:00 phase=4 state=open review_scope=out -->
### p4-r7 · finding [open] (reviewer: out of scope) · test_set_names_the_file_it_changed fails under -n on a long temp path (rich path wrap); the branch only changed a help string and message wording (phase 4)

test_set_names_the_file_it_changed fails under -n on a long temp path (rich path wrap); the branch only changed a help string and message wording

<!-- fr:journal kind=review scope=plan id=p4-review created=2026-12-15T10:28:51+00:00 phase=4 -->
### p4-review · review · Phase 4 reviewed; six in-scope findings fixed, one out of scope (phase 4)

Independent reviewer confirmed fail-closed readers (sec-12..sec-14 hold), the pin strip matches the extension, task is open until job_result, dispatch-model names a model only for exactly one matching open attempt, and usage never zero-fills. Six in-scope findings fixed in one round with tests; p4-r7 is a pre-existing -n path-wrap flake.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-15T10:28:51+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: job_result status defaulted to completed with a denylist, so failed/cancelled children counted as finished with partial text as reviewer evidence (phase 4)

Only an explicit completed status is finished; others leave returned None; test_p4_r1_* in test_run_observed_omp.py.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-15T10:28:51+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: child_file/OmpSession.child accepted <stem>/<AgentId>.jsonl without checking the child's header or parentSession (phase 4)

child_file loads the header and requires a non-empty id distinct from the parent's and a parentSession resolving to this file (the captured child id is a uuid, not the AgentId); test_p4_r2_*.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-15T10:28:51+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: omp usage reader labelled a partly priced session cost exact and skipped unpriced calls and undiscovered nested subagents silently (phase 4)

exact only when every entry is priced and every dispatched child has a reachable file, walked recursively; otherwise Cost() source none, tokens kept; test_p4_r3_* in test_usage_omp.py.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-15T10:28:51+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: session header lookups and root walks parsed whole JSONL files (up to 5000 in the fallback scan) to read the first line (phase 4)

header_of reads at most 8 lines of 64 KiB and tolerates bad lines; used by _id_of, find_session_file and root_file; test_p4_r4_a_header_lookup_does_not_parse_past_the_header.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-15T10:28:51+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: classify_omp dead phrases were broad, so a non-retirement error could read as dead and block a good binding for 6 h (phase 4)

dead only on stderr with the model as a whole token and a 404 / not_found_error / model_not_found marker; test_p4_r5_* cases.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-15T10:28:51+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: operator-gate parity notes omitted that git-ask and leftovers always refuse on omp, that any user message counts as an answer, and that other user-attributed sources are unknown (phase 4)

omp scope notes of operator-gate and out-of-scope-operator-guard state the three limits; cells stay partial; parity check passes.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-15T10:28:51+00:00 phase=4 state=open resolves=p4-r7 out_of_scope=true -->
### p4-r7-resolved · finding [out-of-scope] · resolves p4-r7: test_set_names_the_file_it_changed fails under -n on a long temp path (rich path wrap); the branch only changed a help string and message wording (phase 4)

Not caused by this change: the branch's diff to models_cmd.py and its test touches only a help string, the omp model-id shape and the not-probed wording; the failure is rich wrapping a long xdist temp path in pre-existing output.

<!-- fr:journal kind=discovery scope=plan id=omp-h31 created=2026-12-15T10:47:47+00:00 phase=5 -->
### omp-h31 · discovery · `herdr integration status` is plain text, one `<agent>: <state> (<path>)` line each; omp reads current, outdated or not installed (phase 5)

Captured 2026-12-15 with herdr 0.9.5 under a throwaway HOME (no herdr session read or started; fixtures `tests/fixtures/herdr/omp/integration-status-{not-installed,current,outdated}.txt`, paths redacted to /home/user). The command prints no JSON, so `_run_herdr` returns it as `{"raw": ...}`. `herdr integration install omp` refuses until `~/.omp/agent/extensions` exists ("install omp first"); after it the line reads `omp: current (v10)`; with the installed file's `HERDR_INTEGRATION_VERSION` lowered it reads `omp: outdated (v9 < v10)`, and `--outdated-only` then prints `run herdr integration install omp`. fr reads this before every omp dispatch, restart, replacement and recovery (spec §G, omp-h7).

<!-- fr:journal kind=decision scope=plan id=omp-h32 created=2026-12-15T10:47:47+00:00 phase=5 -->
### omp-h32 · decision · The omp integration gate admits only `current`; outdated, not installed, an unreadable status and a status with no omp line all refuse, naming `herdr integration install omp` (phase 5)

Fail-closed: the spec requires refusing when the integration is not installed; an outdated integration is installed but herdr itself says to rerun the same command, and nothing captured shows an older integration reports omp's working state and session path. One message names the fix for every refusal (`fr_herdr.omp.integration_refusal`).

<!-- fr:journal kind=decision scope=plan id=omp-h33 created=2026-12-15T10:47:47+00:00 phase=5 -->
### omp-h33 · decision · omp restart, replacement and recovery reopen the recorded session with --restore and submit no brief; the restore is the uptake (phase 5)

R18 says each path reopens the session "so the run's turn and its subagents carry on"; omp-h7 measured that `--restore` reopens the same session file. So no reconstruction brief (and no HOLD brief on recovery) is typed into a restored omp: replacement and recovery checkpoint `uptake-confirmed` once herdr reports the recorded uuid idle and ready in the pane (`fr_herdr.omp.wait_ready`), and restart goes `prepared -> source-exited -> launch-started -> target-ready -> active`. `managed.reconstruct` is not called for an omp target. Recovery keeps `recovery_hold` and its intent bookkeeping unchanged. The one relaunch argv is `omp.restore_args`, reached by all three through `omp.relaunch`.

<!-- fr:journal kind=decision scope=plan id=omp-h34 created=2026-12-15T10:47:47+00:00 phase=5 -->
### omp-h34 · decision · An omp session is replaced on omp only; claude/opencode to or from omp is refused (phase 5)

R18 defines replacement as reopening the recorded session on a new model, which only an omp source has. A cross-harness replacement into omp would need a fresh omp session plus a brief, and out of omp a fresh session of the other harness; neither is in the spec, so `replacement.Operation` refuses both by name before any herdr call. `fr triage batch replace --harness omp` and `--recover --harness omp` are accepted by the command (triage_batch_cmd.py), which keeps its line count (2968, budget 2972).

<!-- fr:journal kind=decision scope=plan id=omp-h35 created=2026-12-15T10:47:47+00:00 phase=5 -->
### omp-h35 · decision · A stalled omp brief is never retried with Enter, and no omp screen is read (phase 5)

No omp screen was captured (phase 1 captured herdr's lists and process info only), so nothing proves a stalled brief sits in omp's input box: `_submit` refuses an Enter retry for omp as it does for OpenCode. Readiness and idleness come from herdr's `agent_status`/`interactive_ready` (truthful only with the integration) plus the agent session uuid, the foreground argv and cwd; the replacement observer skips its screen check for omp.

<!-- fr:journal kind=discovery scope=plan id=omp-h36 created=2026-12-15T10:47:47+00:00 phase=5 -->
### omp-h36 · discovery · No persisted artifact shape moved in phase 5; the managed descriptor is a host-local cache file, not a registered kind (phase 5)

`managed.Descriptor.harness`/`old_harness` widened to include "omp"; the descriptor is JSON under `FR_HERDR_CACHE_DIR` (~/.cache/fr/herdr), not in `fr.artifacts.registry`. Judgements' `Launch.harness` and the replacement events' harness fields are free strings, so no stamp bump, migration or validator was owed. An older fr-herdr reading an omp descriptor would refuse it as unreadable, which its fail-closed load already treats as "do not touch".

<!-- fr:journal kind=discovery scope=plan id=omp-h37 created=2026-12-15T10:47:47+00:00 phase=5 -->
### omp-h37 · discovery · Acceptance rows herdr-omp-dispatch and herdr-omp-lifecycle now have evidence that this step record cannot write (phase 5)

Both rows stay `not-implemented` with empty levels, like every row of this feature so far. Evidence for them: unit `tests/unit/test_herdr_omp.py` (dispatch, status/focus/message/close/adopt, restart, replacement, recovery, refusals) and `tests/unit/test_triage_replace_omp.py`, and the candidate scenario `tests/scenarios/herdr-omp.sh` (`tests/integration/test_scenarios.py::test_herdr_omp`). The implement-phase record has no `acceptance:` section, so the move to `ci` is the orchestrator's.

<!-- fr:journal kind=finding scope=plan id=omp-f2 created=2026-12-15T10:47:47+00:00 phase=5 state=open review_scope=out -->
### omp-f2 · finding [open] (reviewer: out of scope) · An omp restart cannot see a draft in omp's input box, and C-c C-c discards it (phase 5)

Claude's restart refuses a pane with a draft (`restart.has_draft`) and OpenCode's reads its captured textarea; omp has no screen capture, so `fr_herdr.omp.eligible` judges only herdr's idle/ready state, the session uuid, argv and cwd. The first C-c clears omp's prompt (omp-h7), so an operator's half-typed text in an omp batch pane is lost on a driver restart. docs/herdr-control-sessions.md says so. Closing it needs a capture of omp's idle screen with and without a draft (the herdr-omp-live walk, or a scratch-herdr capture), which this phase could not take inside its confinement. Out of this phase's scope: owed to the live walk or a follow-up.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-12-15T10:47:47+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

Task 1 built fr_herdr/omp.py as the one home of omp's argv, identity and integration gate from the start; runner.py gained only the dispatch branch and table rows that call into it, so there was nothing duplicated to fold.

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-12-15T11:01:47+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · omp restart (automatic via the driver's restart_idle) and replacement sent C-c C-c with no draft check, so an operator's draft was lost (phase 5)

omp restart (automatic via the driver's restart_idle) and replacement sent C-c C-c with no draft check, so an operator's draft was lost

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-12-15T11:01:47+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · omp recovery sent no HOLD brief and wait_ready required idle, so a pane lost mid-turn read as failed or resumed without the HOLD (phase 5)

omp recovery sent no HOLD brief and wait_ready required idle, so a pane lost mid-turn read as failed or resumed without the HOLD

<!-- fr:journal kind=finding scope=plan id=p5-r3 created=2026-12-15T11:01:47+00:00 phase=5 state=open review_scope=in -->
### p5-r3 · finding [open] (reviewer: in scope) · omp dispatch never saved the submission-started checkpoint before _submit, unlike OpenCode (phase 5)

omp dispatch never saved the submission-started checkpoint before _submit, unlike OpenCode

<!-- fr:journal kind=finding scope=plan id=p5-r4 created=2026-12-15T11:01:47+00:00 phase=5 state=open review_scope=in -->
### p5-r4 · finding [open] (reviewer: in scope) · adopt of an omp session did not check herdr's omp integration, so its status could read idle forever (phase 5)

adopt of an omp session did not check herdr's omp integration, so its status could read idle forever

<!-- fr:journal kind=review scope=plan id=p5-review created=2026-12-15T11:01:47+00:00 phase=5 -->
### p5-review · review · Phase 5 reviewed; four in-scope findings fixed; omp-f2 re-tagged as p5-r1 (phase 5)

Independent reviewer compared omp against fr_herdr's Claude and OpenCode lifecycles: integration gate on dispatch/restart/replace/recover, fr-chosen uuid recorded before start, refusal before any herdr call without a uuid, omp-to-omp replacement, import direction, module budget, descriptor not an artifact kind. Four findings fixed (spec R18 amended, decision d-omp-draft-and-hold): driver skips omp restarts and operator restart/replace need explicit discard flags; recovery HOLD sent through submission checkpoints and a resumed session is not a failure; submission-started saved for every managed dispatch; adopt checks the integration.

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-12-15T11:01:47+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: omp restart (automatic via the driver's restart_idle) and replacement sent C-c C-c with no draft check, so an operator's draft was lost (phase 5)

restart_idle skips omp panes without omp_discard_drafts (driver never passes it); fr-herdr restart-idle --omp-discard-drafts; batch replace refuses an omp source without --discard-omp-draft; docs updated; tests incl. test_the_drivers_restart_leaves_omp_panes_untouched.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-12-15T11:01:47+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: omp recovery sent no HOLD brief and wait_ready required idle, so a pane lost mid-turn read as failed or resumed without the HOLD (phase 5)

omp.brief sends the reconstruct HOLD when recovery_hold is set, via submission-started/submission-uncertain after wait_input; relaunch accepts working; tests incl. test_a_recovered_session_that_resumes_its_turn_gets_the_hold_once_it_takes_input.

<!-- fr:journal kind=finding scope=plan id=p5-r3-resolved created=2026-12-15T11:01:47+00:00 phase=5 state=fixed resolves=p5-r3 -->
### p5-r3-resolved · finding [fixed] · resolves p5-r3: omp dispatch never saved the submission-started checkpoint before _submit, unlike OpenCode (phase 5)

runner.dispatch saves submission-started after wait_ready for every managed descriptor; test_dispatch_saves_submission_started_before_the_brief_is_sent.

<!-- fr:journal kind=finding scope=plan id=p5-r4-resolved created=2026-12-15T11:01:47+00:00 phase=5 state=fixed resolves=p5-r4 -->
### p5-r4-resolved · finding [fixed] · resolves p5-r4: adopt of an omp session did not check herdr's omp integration, so its status could read idle forever (phase 5)

HerdrRunner.adopt calls omp.require_integration before any rename for omp; parametrised adopt test.

<!-- fr:journal kind=finding scope=plan id=omp-f2-resolved created=2026-12-15T11:01:47+00:00 phase=5 state=refuted resolves=omp-f2 -->
### omp-f2-resolved · finding [refuted] · resolves omp-f2: An omp restart cannot see a draft in omp's input box, and C-c C-c discards it (phase 5)

Its out-of-scope tag was wrong: the omp restart that loses the draft is new in this change. The defect it describes is p5-r1 (in scope), fixed by the discard-draft flags and the driver skip.

<!-- fr:journal kind=decision scope=plan id=omp-h38 created=2026-12-15T11:24:30+00:00 phase=6 -->
### omp-h38 · decision · install.sh delivers omp through the marketplace copy it already makes, and owns the herdr integration only when it added it (phase 6)

The omp block runs only when omp is on PATH. It lists omp's marketplaces and updates derio-net--super-fr when present, else adds the installed marketplace directory; it upgrades when super-fr@derio-net--super-fr is in `omp plugin list --json`, else installs. omp exits 0 on a refused add or install (measured with the real omp in a throwaway HOME), so each step is chosen from the list output, never from the exit code, and a failure warns without failing the Claude Code install. With herdr on PATH it runs `herdr integration install omp`; a marker file under ~/.cache/fr/install is written only when `herdr integration status` read `omp: not installed` first, and --uninstall runs `herdr integration uninstall omp` only with that marker. --uninstall runs `omp plugin uninstall` and `omp plugin marketplace remove`, nothing else. No RULES.md (omp-h3).

<!-- fr:journal kind=decision scope=plan id=omp-h39 created=2026-12-15T11:24:30+00:00 phase=6 -->
### omp-h39 · decision · The agents kind moves to 11 for fr-phase-executor's omp sentences; fr-spec-reviewer has no harness clause (phase 6)

fr-phase-executor gained omp sentences in its dispatch-isolation, no-dispatch and long-command clauses, so registry current_version is 11, rerender_migration(10, 11) is registered, CANONICAL_SHA256 and PINNED_AT_VERSION moved, and the chain test asserts every hop's from and to version. `fr migrate artifacts --yes` re-rendered this repo's two .claude/agents files. omp-h30 is closed: omp is in LOAD_BEARING with the token `timeout in seconds`, BRIEF_ONLY is gone.

<!-- fr:journal kind=discovery scope=plan id=omp-h40 created=2026-12-15T11:24:30+00:00 phase=6 -->
### omp-h40 · discovery · Two omp parity rows still read 'pending: the omp extension is not built yet' (phase 6)

phase-sequence and subagent-dispatch were declared absent with that note since phase 2. phase-sequence is a check inside `fr run` that every harness drives the same way, so it is now enforced; subagent-dispatch is partial, from what phase 3 built (`task`, one item, model from `fr run dispatch-model`, the isolated flag blocked), with the live walk owed (omp-live-subagents). `fr harness parity --check` still agrees.

<!-- fr:journal kind=discovery scope=plan id=omp-h41 created=2026-12-15T11:24:30+00:00 phase=6 -->
### omp-h41 · discovery · scripts/check-change-fragment.py origin/main errors on a version surface the base lacks (packages/fr-harness-core/package.json) (phase 6)

The package is new on this branch (phase 2), so the base has no such surface and the checker reports it missing. Not caused by this phase and not changed here; the fragment .changes/feat-omp-harness.yaml (minor) is added. The reviewer or deliver should confirm CI's change-fragment job accepts a new version-bearing package.

<!-- fr:journal kind=discovery scope=plan id=omp-h42 created=2026-12-15T11:24:30+00:00 phase=6 -->
### omp-h42 · discovery · docs/omp.md is written from the parity notes and the journal, not from a live omp session (phase 6)

The page says so in its reviewed stamp and in 'What is not proven yet'. It names the nested-ast_edit allowlist trade-off, the herdr integration and discard-draft flags, and the user_python, ask and provider-dead gaps. It passes blog-craft's ste standard (the pinned checkout, no FAIL) and `fr docs check`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t1 created=2026-12-15T11:24:30+00:00 phase=6 -->
### no-refactor-p6-t1 · discovery · no-refactor-because P6.T1 (phase 6)

one new guarded block beside the OpenCode block and its mirror in the uninstall path; nothing existed to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t2 created=2026-12-15T11:24:30+00:00 phase=6 -->
### no-refactor-p6-t2 · discovery · no-refactor-because P6.T2 (phase 6)

prose edits to existing clauses plus a mechanical re-render; the long-command test lost its BRIEF_ONLY special case, which was the cleanup

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t3 created=2026-12-15T11:24:30+00:00 phase=6 -->
### no-refactor-p6-t3 · discovery · no-refactor-because P6.T3 (phase 6)

a new page and one-line edits; nothing to restructure

<!-- fr:journal kind=finding scope=plan id=p6-r1 created=2026-12-15T11:40:22+00:00 phase=6 state=open review_scope=in -->
### p6-r1 · finding [open] (reviewer: in scope) · version_surfaces() hard-required the new fr-harness-core and fr-omp-extension package.json at the merge-base, so check-change-fragment.py exited before its added-surface rule (phase 6)

version_surfaces() hard-required the new fr-harness-core and fr-omp-extension package.json at the merge-base, so check-change-fragment.py exited before its added-surface rule

<!-- fr:journal kind=finding scope=plan id=p6-r2 created=2026-12-15T11:40:22+00:00 phase=6 state=open review_scope=in -->
### p6-r2 · finding [open] (reviewer: in scope) · a stray product-tree .changes/feat-omp-harness.yaml under the quiet placement, inert for the gate and release and never consumed (phase 6)

a stray product-tree .changes/feat-omp-harness.yaml under the quiet placement, inert for the gate and release and never consumed

<!-- fr:journal kind=finding scope=plan id=p6-r3 created=2026-12-15T11:40:22+00:00 phase=6 state=open review_scope=in -->
### p6-r3 · finding [open] (reviewer: in scope) · install.sh ran a bare omp plugin upgrade, which could upgrade every installed omp plugin (phase 6)

install.sh ran a bare omp plugin upgrade, which could upgrade every installed omp plugin

<!-- fr:journal kind=finding scope=plan id=p6-r4 created=2026-12-15T11:40:22+00:00 phase=6 state=open review_scope=in -->
### p6-r4 · finding [open] (reviewer: in scope) · install.sh warned only on non-zero exit while omp exits 0 on a refused add or install, and matched by substring (phase 6)

install.sh warned only on non-zero exit while omp exits 0 on a refused add or install, and matched by substring

<!-- fr:journal kind=review scope=plan id=p6-review created=2026-12-15T11:40:22+00:00 phase=6 -->
### p6-review · review · Phase 6 reviewed; four in-scope findings fixed (phase 6)

Independent reviewer confirmed sync --check modes, parity, docs check, version-sync, a 372-test targeted run, the agents kind 10->11 checklist, harness-neutral omp clauses, docs/omp.md against parity.yaml, and the owned-only uninstall. Four findings fixed: tolerant base read in the change-fragment gate, stray fragment removed, targeted omp plugin upgrade, post-install re-list with anchored matches.

<!-- fr:journal kind=finding scope=plan id=p6-r1-resolved created=2026-12-15T11:40:22+00:00 phase=6 state=fixed resolves=p6-r1 -->
### p6-r1-resolved · finding [fixed] · resolves p6-r1: version_surfaces() hard-required the new fr-harness-core and fr-omp-extension package.json at the merge-base, so check-change-fragment.py exited before its added-surface rule (phase 6)

version_surfaces/surfaces_at take tolerate_missing, passed for the merge-base read only; HEAD strict; test_surfaces_this_pr_adds_at_the_base_version_pass_though_absent_at_base and ..._at_another_version_are_refused; the gate passes locally.

<!-- fr:journal kind=finding scope=plan id=p6-r2-resolved created=2026-12-15T11:40:22+00:00 phase=6 state=fixed resolves=p6-r2 -->
### p6-r2-resolved · finding [fixed] · resolves p6-r2: a stray product-tree .changes/feat-omp-harness.yaml under the quiet placement, inert for the gate and release and never consumed (phase 6)

Deleted .changes/feat-omp-harness.yaml; the feature-root fragment docs/fr/changes/feat__omp-harness.yaml is the one fragment.

<!-- fr:journal kind=finding scope=plan id=p6-r3-resolved created=2026-12-15T11:40:22+00:00 phase=6 state=fixed resolves=p6-r3 -->
### p6-r3-resolved · finding [fixed] · resolves p6-r3: install.sh ran a bare omp plugin upgrade, which could upgrade every installed omp plugin (phase 6)

omp plugin upgrade --help takes targets, so install.sh runs omp plugin upgrade "$OMP_PLUGIN_ID"; test_the_upgrade_names_only_this_plugin.

<!-- fr:journal kind=finding scope=plan id=p6-r4-resolved created=2026-12-15T11:40:22+00:00 phase=6 state=fixed resolves=p6-r4 -->
### p6-r4-resolved · finding [fixed] · resolves p6-r4: install.sh warned only on non-zero exit while omp exits 0 on a refused add or install, and matched by substring (phase 6)

install.sh re-lists after add/update and install/upgrade and warns by name; exact marketplace name and quoted JSON id matches; three new tests in test_install_omp.py.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · herdr omp restart/replacement had no test for an omp that never exits, a failing restore, or a restore landing in a shell

herdr omp restart/replacement had no test for an omp that never exits, a failing restore, or a restore landing in a shell

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · omp-extension.sh and omp-install.sh skip in CI, so the installed bundle was never checked there

omp-extension.sh and omp-install.sh skip in CI, so the installed bundle was never checked there

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · the Python bundle tripwire checked the header digest only, so a body edit with an intact header passed

the Python bundle tripwire checked the header digest only, so a body edit with an intact header passed

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · the hooks.json unchanged check skipped when origin/main was unreadable

the hooks.json unchanged check skipped when origin/main was unreadable

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-15T12:06:32+00:00 state=open review_scope=out -->
### l-tests-r5 · finding [open] (reviewer: out of scope) · the bun fake host runs handlers sequentially with no timeout or error isolation, so omp's real dispatch semantics rest on the live walks

the bun fake host runs handlers sequentially with no timeout or error isolation, so omp's real dispatch semantics rest on the live walks

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · the omp bash gate judged a model-supplied input.cwd that omp's bash tool does not take

the omp bash gate judged a model-supplied input.cwd that omp's bash tool does not take

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · find_session_file accepted PI_SESSION_FILE outside the sessions directory

find_session_file accepted PI_SESSION_FILE outside the sessions directory

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-15T12:06:32+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · transcript evidence readers trust model-controlled env and model-writable stores (as on OpenCode), so observed evidence defends against a sloppy agent, not a hostile one

transcript evidence readers trust model-controlled env and model-writable stores (as on OpenCode), so observed evidence defends against a sloppy agent, not a hostile one

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · OmpFile.dispatches mapped children to tasks by position, so a partial spawn could mislabel the agent type

OmpFile.dispatches mapped children to tasks by position, so a partial spawn could mislabel the agent type

<!-- fr:journal kind=finding scope=plan id=l-security-r5 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-security-r5 · finding [open] (reviewer: in scope) · core decideShell allowed on an internal error while the omp gates claim fail-closed

core decideShell allowed on an internal error while the omp gates claim fail-closed

<!-- fr:journal kind=finding scope=plan id=l-security-r6 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-security-r6 · finding [open] (reviewer: in scope) · whether omp's bash keeps cd across calls was never settled, and the gate assumes ctx.cwd

whether omp's bash keeps cd across calls was never settled, and the gate assumes ctx.cwd

<!-- fr:journal kind=finding scope=plan id=l-security-r7 created=2026-12-15T12:06:32+00:00 state=open review_scope=in -->
### l-security-r7 · finding [open] (reviewer: in scope) · before_subagent_spawn ran fr run dispatch-model, which can migrate and commit mid-run

before_subagent_spawn ran fr run dispatch-model, which can migrate and commit mid-run

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-15T12:06:32+00:00 -->
### lens-review-1 · review · Lens review: docs-accuracy none; security 6 in + 1 out; tests 4 in + 1 out; all in-scope fixed

Three lens reviewers over 8c46e1a5e..HEAD with the shape file. docs-accuracy found every touched claim true. Security and tests in-scope findings fixed in one round with tests; omp's bash schema and cwd semantics measured from the installed omp binary (no cwd field; cd does not carry over).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: herdr omp restart/replacement had no test for an omp that never exits, a failing restore, or a restore landing in a shell

FailingHerdr: never-exit, restore failure, restore in a shell, missing pane, for restart and replacement execute; 8 cases asserting failed verdict, non-active checkpoint, no second start, no close.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: omp-extension.sh and omp-install.sh skip in CI, so the installed bundle was never checked there

test_the_marketplace_copy_of_the_omp_bundle_is_the_committed_one (no omp needed) and bundle.test.ts drives the committed fr-omp.js in the bun CI job.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: the Python bundle tripwire checked the header digest only, so a body edit with an intact header passed

ts_bundle_digest writes and check_bundle verifies a body digest in every bundle header; tests that a body edit under an intact header fails; ci-ok requires the bun job.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: the hooks.json unchanged check skipped when origin/main was unreadable

test_hooks_json_is_the_pinned_bytes compares against a committed sha256; no git ref, no skip.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-15T12:06:32+00:00 state=open resolves=l-tests-r5 out_of_scope=true -->
### l-tests-r5-resolved · finding [out-of-scope] · resolves l-tests-r5: the bun fake host runs handlers sequentially with no timeout or error isolation, so omp's real dispatch semantics rest on the live walks

Not caused by this change's correctness: the fake host replays captured shapes faithfully; omp's concurrency and timeout behaviour is owed to the omp-live-gates and omp-live-subagents walks before merge.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: the omp bash gate judged a model-supplied input.cwd that omp's bash tool does not take

bash judged at ctx.cwd, input.cwd ignored (omp's bash schema has no cwd, measured from the installed binary); shell.test.ts and bundle.test.ts cases.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: find_session_file accepted PI_SESSION_FILE outside the sessions directory

PI_SESSION_FILE accepted only inside sessions_dir; test_l_security_r2_pi_session_file_outside_the_sessions_directory_is_refused.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-15T12:06:32+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: transcript evidence readers trust model-controlled env and model-writable stores (as on OpenCode), so observed evidence defends against a sloppy agent, not a hostile one

Pre-existing trust model shared with OpenCode's FR_OPENCODE_DB reader: harness stores live outside any repo, so any transcript evidence is model-writable; this change follows the existing model rather than creating it.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: OmpFile.dispatches mapped children to tasks by position, so a partial spawn could mislabel the agent type

children labelled from job_result progress by child id and index; unlabelled on missing, conflicting or disagreeing entries; four tests.

<!-- fr:journal kind=finding scope=plan id=l-security-r5-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-security-r5 -->
### l-security-r5-resolved · finding [fixed] · resolves l-security-r5: core decideShell allowed on an internal error while the omp gates claim fail-closed

decideShell failClosed option returns shellGateFailed; omp passes it for bash, eval, user_bash, user_python; OpenCode unchanged per its parity cell; tests in both packages; bundles rebuilt.

<!-- fr:journal kind=finding scope=plan id=l-security-r6-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-security-r6 -->
### l-security-r6-resolved · finding [fixed] · resolves l-security-r6: whether omp's bash keeps cd across calls was never settled, and the gate assumes ctx.cwd

Measured from omp's binary: cd does not carry over (explicit cwd per call); recorded in code and docs/omp.md; gate test pins it.

<!-- fr:journal kind=finding scope=plan id=l-security-r7-resolved created=2026-12-15T12:06:32+00:00 state=fixed resolves=l-security-r7 -->
### l-security-r7-resolved · finding [fixed] · resolves l-security-r7: before_subagent_spawn ran fr run dispatch-model, which can migrate and commit mid-run

dispatch-model runs with FR_NON_INTERACTIVE=1; refusal leaves omp on its own model; two session tests.

<!-- fr:journal kind=finding scope=plan id=omp-ci-acceptance-fold created=2026-12-15T12:43:37+00:00 state=open review_scope=out -->
### omp-ci-acceptance-fold · finding [open] (reviewer: out of scope) · CI's acceptance check under quiet does not fold the PR's own feature root, so an in-flight amendment re-pointing moved test refs stays red until merge

acceptance-report on PR #2034 reports 'ref does not resolve' for 9 merged rows whose refs this branch re-pointed by amendment under features/feat__omp-harness (packages/fr-opencode-plugin/test -> packages/fr-harness-core/test); a local fr acceptance check folds them and reports 0 errors. On a detached CI checkout fr materialises origin/fr as a feature-less snapshot (read_space), so the PR's own fragment and its amendments are not folded. Not caused by this change: any quiet PR that moves a cited test file hits it. acceptance-report is not a gate check (gate_checks: [ci-ok]).

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved-2 created=2026-12-15T13:08:44+00:00 phase=4 state=open resolves=p4-r7 tracked_by=https://github.com/derio-net/super-fr/issues/2038 -->
### p4-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2038] · resolves p4-r7: test_set_names_the_file_it_changed fails under -n on a long temp path (rich path wrap); the branch only changed a help string and message wording (phase 4)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2038.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved-2 created=2026-12-15T13:08:56+00:00 state=open resolves=l-tests-r5 tracked_by=https://github.com/derio-net/super-fr/issues/2039 -->
### l-tests-r5-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2039] · resolves l-tests-r5: the bun fake host runs handlers sequentially with no timeout or error isolation, so omp's real dispatch semantics rest on the live walks

Filed at deliver as https://github.com/derio-net/super-fr/issues/2039.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2026-12-15T13:09:07+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/2040 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2040] · resolves l-security-r3: transcript evidence readers trust model-controlled env and model-writable stores (as on OpenCode), so observed evidence defends against a sloppy agent, not a hostile one

Filed at deliver as https://github.com/derio-net/super-fr/issues/2040.

<!-- fr:journal kind=finding scope=plan id=omp-ci-acceptance-fold-resolved created=2026-12-15T13:13:25+00:00 state=open resolves=omp-ci-acceptance-fold out_of_scope=true -->
### omp-ci-acceptance-fold-resolved · finding [out-of-scope] · resolves omp-ci-acceptance-fold: CI's acceptance check under quiet does not fold the PR's own feature root, so an in-flight amendment re-pointing moved test refs stays red until merge

Not caused by this change: CI's quiet snapshot read (read_space) folds no in-flight feature root, so any quiet PR that moves a cited test file stays red in acceptance-report until merge; acceptance-report is not a gate check.

<!-- fr:journal kind=finding scope=plan id=omp-ci-acceptance-fold-resolved-2 created=2026-12-15T13:25:08+00:00 state=open resolves=omp-ci-acceptance-fold out_of_scope=true answered_by=operator -->
### omp-ci-acceptance-fold-resolved-2 · finding [out-of-scope] · resolves omp-ci-acceptance-fold: CI's acceptance check under quiet does not fold the PR's own feature root, so an in-flight amendment re-pointing moved test refs stays red until merge

Operator: let it stand, tracked by derio-net/super-fr#2042 (CI's quiet acceptance check never folds the PR's own feature root; fixed after #2028 rewrites read_space).

<!-- fr:journal kind=finding scope=plan id=omp-ci-acceptance-fold-resolved-3 created=2026-12-15T13:25:11+00:00 state=open resolves=omp-ci-acceptance-fold tracked_by=derio-net/super-fr#2042 -->
### omp-ci-acceptance-fold-resolved-3 · finding [deferred → derio-net/super-fr#2042] · resolves omp-ci-acceptance-fold: CI's acceptance check under quiet does not fold the PR's own feature root, so an in-flight amendment re-pointing moved test refs stays red until merge

tracked by #2042
