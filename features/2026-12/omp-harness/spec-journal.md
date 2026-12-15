<!-- fr:journal-schema=5 -->
# Journal: 2026-12-15-omp-harness

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-15T05:52:44+00:00 input=true -->
### brief · discovery · Operator brief, verbatim

"support the omp harness (oh-my-pi) fully"

Invoked as `/super-fr:fr-brainstorming support the omp harness (oh-my-pi) fully`.

<!-- fr:journal kind=decision scope=spec id=d-scope created=2026-12-15T05:55:05+00:00 decided_by=operator -->
### d-scope · decision · omp only, at full parity

Asked whether to take omp alone, omp + Pi, or revive the November three-harness design (Copilot CLI, Pi, omp; branch feat/copilot-plugin, never past brainstorm). Operator chose omp only, at full parity. Pi and Copilot CLI stay later features.

<!-- fr:journal kind=decision scope=spec id=d-delivery created=2026-12-15T06:01:49+00:00 decided_by=operator -->
### d-delivery · decision · omp gets super-fr through the Claude marketplace

Measured 2026-12-15 on omp 19.6.1 (throwaway HOME): omp installs this repo's Claude marketplace and the super-fr plugin natively; its claude-plugins provider loads skills/, rules/, commands/, agents/ and .mcp.json, and loads only .ts/.js modules under hooks/pre|post/ as extension modules (hooks.json is never read; .sh files there are discovered but never run). Operator chose to ride the marketplace: install.sh runs omp plugin marketplace add + install super-fr; skills, rules and agents come from plugins/super-fr unchanged; the gates ship as one bun-bundled extension module generated into the plugin and guarded by a drift tripwire. No .omp/ mirror.

<!-- fr:journal kind=decision scope=spec id=d-core created=2026-12-15T06:02:21+00:00 decided_by=operator -->
### d-core · decision · Extract a shared TypeScript core from fr-opencode-plugin

Operator chose to move fr-opencode-plugin's harness-neutral modules (marker, git, fr, spawn, guard, push, nag, pin, rules, idle, bind, sentinel) into packages/fr-harness-core; OpenCode and omp become thin adapters, OpenCode's bun tests pass unchanged. Rejected importing the OpenCode plugin's modules in place.

<!-- fr:journal kind=decision scope=spec id=d-herdr created=2026-12-15T06:02:43+00:00 decided_by=operator -->
### d-herdr · decision · herdr runs omp sessions with the full lifecycle

Operator chose full herdr parity for omp: dispatch, status, focus, message, adopt, idle restart, model replacement and pane-loss recovery. fr assigns the session id at launch (omp --session-id <uuid>) and resumes by it (--restore). Rejected dispatch-only with a refusing lifecycle, and leaving herdr out.

<!-- fr:journal kind=decision scope=spec id=d-verify created=2026-12-15T06:03:53+00:00 decided_by=operator -->
### d-verify · decision · candidate by default, client-live walks before merge

Operator chose strategy candidate (scenarios install the candidate into a throwaway omp home and drive the bundled extension with captured events; fake-host bun tests per surface), with client-live operator walks before merge for the rows that need a real omp model turn or a live herdr. No post-merge gate is owed.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The 'harness-neutral' modules R4 moves depend on session.ts/tools.ts that stay in the OpenCode plugin, and several are OpenCode handler factories

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · OpenCode delivery layout, imports, the TUI and marker.ts's VERSION lookup are unspecified once code moves to fr-harness-core

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Python tests and tripwires pin fr-opencode-plugin/src paths; the move breaks them or drops coverage

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The pin prefix leaves the space-containing fr identity unquoted, and readers would see the rewritten command

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The byte-equal bundle check depends on an unpinned bun version in CI

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The Design shape leaves out modules that branch on harness (usage, visual, operator, long_commands, launch, pyproject exclude, run_cmd budget)

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R18 is blocked: fr triage batch replace and --recover hardcode claude/opencode

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The Test Plan leaves R9 bind/sentinel/status, R13, R15 classify, R16 health, R5 Claude-unchanged and the R4 live load untested

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R20's prose edits need the agents kind stamp, its migration, both mirror syncs and SUPPORTED_HARNESSES

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · An Attempt.harness of omp is unreadable by a released fr; the run kind stamp is not addressed

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R11 exactly-once ignores install.sh's ~/.claude/rules copy, and the RULES.md fallback is unmeasured

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · Arming the sentinel on omp (the skill invocation shape) is unmeasured, though the shell gate and push guard depend on it

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · omp blocks the tool on a handler error or timeout; the spec sets no time limit and no per-surface fail-open/closed rule

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · R6 gates only write/edit, while OpenCode's enforced cell gates every file-writing tool

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · R12 names a DispatchRecord that no longer exists; it should be Attempt.bound plus an agent_type matching rule

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · R16 takes the omp models catalogue as liveness, against the bindings rule

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · R2 fixes five surfaces at enforced while §A says cells land at measured strength, with no tie-break

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s18 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · omp's task tool collides with OpenCode's 'task tool' vocabulary entry; the spelling is a decision, not a measurement

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s19 created=2026-12-15T06:31:04+00:00 state=open review_scope=in -->
### s19 · finding [open] (reviewer: in scope) · The herdr session uuid's record is unnamed (managed.Descriptor.session, Literals are opencode/claude only)

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=finding scope=spec id=s20 created=2026-12-15T06:31:04+00:00 state=open review_scope=out -->
### s20 · finding [open] (reviewer: out of scope) · OpenCode's TOOL_VOCABULARY still names the 1.x 'task tool'; 2.x uses subagent

Raised by the independent spec review (fr-spec-reviewer); evidence and recommended fix in its return.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-15T06:31:04+00:00 -->
### spec-review · review · Independent spec review: 20 findings (19 in, 1 out)

fr-spec-reviewer checked the spec against d-scope, d-delivery, d-core, d-herdr, d-verify, the codebase (file:line for each named file) and itself. Raised s1-s20.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-15T06:31:04+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · The change rewrites model shell commands (quoting) and adds fail-closed path parsing and gate adapters whose errors block or allow tools

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-15T06:31:04+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · A byte-equal bundle drift check, fake-host fixtures captured from a live omp, and a large new Test Plan need a whole-feature look

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The 'harness-neutral' modules R4 moves depend on session.ts/tools.ts that stay in the OpenCode plugin, and several are OpenCode handler factories

R4 and §B restated: the core takes tools.ts and the session-directory helpers and types, marker/git/fr/spawn/guard/push/sentinel whole, and only the decision halves of idle/nag/pin/rules/bind; the OpenCode plugin keeps the event halves. Tests move or split with the half they cover.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: OpenCode delivery layout, imports, the TUI and marker.ts's VERSION lookup are unspecified once code moves to fr-harness-core

§C: deliver-opencode-plugin.sh now bun-builds the server and TUI entries into the delivered dir with the pinned bun; the delivery test compares against a fresh build; marker.ts takes its version from the adapter (VERSION beside the OpenCode bundle, plugin.json for omp); test_opencode_plugin_live.py is in the Test Plan and runs first as a baseline (§H.9).

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Python tests and tripwires pin fr-opencode-plugin/src paths; the move breaks them or drops coverage

§B names test_transition_gate MARKER_TS, test_tripwire_artifact_paths, test_sentinel_lifecycle, test_isolation_decision_core, test_vk_compat_removed and observe.py's OPENCODE_SRC_RELPATH, and extends the path-scanning tripwires to both new packages.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The pin prefix leaves the space-containing fr identity unquoted, and readers would see the rewritten command

R8 and §D: the identity is POSIX single-quoted; the gates and R14's readers strip exactly the fixed prefix; §H.4 measures whether omp's JSONL stores the original or the rewritten command; Test Plan 5 covers an identity with a space and with a quote.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The byte-equal bundle check depends on an unpinned bun version in CI

R5 and §C: a root .bun-version is read by build-ts.sh (which refuses another bun) and by CI's setup-bun; the header digest covers bun.lock and .bun-version.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The Design shape leaves out modules that branch on harness (usage, visual, operator, long_commands, launch, pyproject exclude, run_cmd budget)

§A/§E/§F and the Design shape add long_commands, __init__ vocabularies, prose, unobserved, visual, journal/operator, usage sources/capture/classify, bindings __init__, models_cmd, fr_dispatch launch, the pyproject excludes, and fr/run/dispatch_model.py with only a thin command in run_cmd.py.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R18 is blocked: fr triage batch replace and --recover hardcode claude/opencode

R18 and §G now cover fr triage batch replace and --recover accepting omp, and Descriptor Literals widened; Test Plan 12 covers both verbs on an omp batch.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The Test Plan leaves R9 bind/sentinel/status, R13, R15 classify, R16 health, R5 Claude-unchanged and the R4 live load untested

Test Plan items 4, 5, 6, 8, 10 and 11 cover R4's live load, R9's bind/sentinel/status, R5's Claude-unchanged, R13 detection and session id, R15 classification and R16 verdicts.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R20's prose edits need the agents kind stamp, its migration, both mirror syncs and SUPPORTED_HARNESSES

R20 and §A state the SUPPORTED_HARNESSES change, the agents kind stamp, sync-agents-data, the rerender migration and both mirror syncs; Test Plan 13 and 15 cover them.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: An Attempt.harness of omp is unreadable by a released fr; the run kind stamp is not addressed

New R22 and §A: the run kind (and every kind phase 1 finds validating a harness, §H.10) moves its current_version with a stamp-only migration; Test Plan 13.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R11 exactly-once ignores install.sh's ~/.claude/rules copy, and the RULES.md fallback is unmeasured

R11 restated (each rule once in what the model is sent, whatever else delivers it); §D measures the plugin rules/, ~/.claude/rules and subagent reach first, appends only missing texts, and the RULES.md fallback is a reference, never a copy (d-delivery); §H.3.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: Arming the sentinel on omp (the skill invocation shape) is unmeasured, though the shell gate and push guard depend on it

§D adds the sentinel on the captured skill-load shape, §H.6 measures it, Test Plan 5 arms the sentinel from that fixture.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: omp blocks the tool on a handler error or timeout; the spec sets no time limit and no per-surface fail-open/closed rule

§D: every handler catches its own errors and returns the surface's verdict (fail closed for write and shell gates, fail open where OpenCode is), and the spawned calls in one tool_call are bounded to 20 s; Test Plan 5 covers a hung fr.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: R6 gates only write/edit, while OpenCode's enforced cell gates every file-writing tool

R6 now covers every omp tool whose input names a path to write; §H.1 lists omp's whole tool set; paths.ts has one extractor per shape and blocks unrecognised write input.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: R12 names a DispatchRecord that no longer exists; it should be Attempt.bound plus an agent_type matching rule

R12 and §E name Attempt.bound, match agent_type minus its tier suffix, state the brief's plain agent_type on omp, and return nothing for zero or several open attempts; Test Plan 7.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: R16 takes the omp models catalogue as liveness, against the bindings rule

R16 and §F define OmpProber with one real omp call; live/dead/unknown per the bindings rule; a catalogue listing is never live; Test Plan 11.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: R2 fixes five surfaces at enforced while §A says cells land at measured strength, with no tie-break

R2 now says a measurement putting one of the five below enforced stops the run and goes to the operator as a spec defect; §A applies the measured-strength rule only to the other cells.

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: omp's task tool collides with OpenCode's 'task tool' vocabulary entry; the spelling is a decision, not a measurement

R1 and §A decide it: omp claims {before_subagent_spawn, session_stop} and argument {isolated}; omp's scoped clauses may still write 'the task tool'.

<!-- fr:journal kind=finding scope=spec id=s19-resolved created=2026-12-15T06:31:04+00:00 state=fixed resolves=s19 -->
### s19-resolved · finding [fixed] · resolves s19: The herdr session uuid's record is unnamed (managed.Descriptor.session, Literals are opencode/claude only)

§G: omp takes the managed path; the uuid lives in managed.Descriptor.session, harness Literals widened; restart/replacement/recovery read it there; §H.7 measures whether herdr's agent list reports omp's session id, which decides the adopted-session refusal.

<!-- fr:journal kind=finding scope=spec id=s20-resolved created=2026-12-15T06:31:04+00:00 state=open resolves=s20 out_of_scope=true -->
### s20-resolved · finding [out-of-scope] · resolves s20: OpenCode's TOOL_VOCABULARY still names the 1.x 'task tool'; 2.x uses subagent

Pre-existing: OpenCode's TOOL_VOCABULARY entry predates this change. This change only had to avoid colliding with it, which R1 does by giving omp names no harness claims (s18); retiring 'task tool' from OpenCode is separate work.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-15T06:31:23+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  herdr-omp-dispatch: none
  herdr-omp-lifecycle: none
  herdr-omp-live: none
  omp-artifact-stamps: none
  omp-extension-bundle: none
  omp-harness-vocabulary: none
  omp-install: none
  omp-live-gates: none
  omp-live-subagents: none
  omp-operator-docs: none
  omp-parity-floor: none
  omp-session-store-evidence: none
  omp-session-surfaces: none
  omp-subagent-dispatch: none
  omp-usage-and-bindings: none
  omp-write-shell-gates: none
  shared-ts-core: none
row_kinds:
  herdr-omp-dispatch: candidate
  herdr-omp-lifecycle: candidate
  herdr-omp-live: client-live
  omp-artifact-stamps: candidate
  omp-extension-bundle: candidate
  omp-harness-vocabulary: candidate
  omp-install: candidate
  omp-live-gates: client-live
  omp-live-subagents: client-live
  omp-operator-docs: none
  omp-parity-floor: candidate
  omp-session-store-evidence: candidate
  omp-session-surfaces: candidate
  omp-subagent-dispatch: candidate
  omp-usage-and-bindings: candidate
  omp-write-shell-gates: candidate
  shared-ts-core: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-15-omp-harness-p2 created=2026-12-15T06:34:21+00:00 -->
### phase-split-2026-12-15-omp-harness-p2 · decision · ask: R4 is its own reviewable ask (the shared core and the pinned build), and risk-first: it moves decisions every OpenCode user relies on

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-15-omp-harness-p3 created=2026-12-15T06:34:26+00:00 -->
### phase-split-2026-12-15-omp-harness-p3 · decision · ask: R5-R12's extension side, the omp gates and their bundle

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-15-omp-harness-p4 created=2026-12-15T06:34:30+00:00 -->
### phase-split-2026-12-15-omp-harness-p4 · decision · ask: R12's verb and R14-R16, fr's Python readers of omp

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-15-omp-harness-p5 created=2026-12-15T06:34:35+00:00 -->
### phase-split-2026-12-15-omp-harness-p5 · decision · ask: R17-R18, herdr running omp batches

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-15-omp-harness-p6 created=2026-12-15T06:34:40+00:00 -->
### phase-split-2026-12-15-omp-harness-p6 · decision · ask: R19-R21 and R1's SUPPORTED_HARNESSES, install, prose and docs

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-15-omp-harness-p2 created=2026-12-15T06:34:44+00:00 -->
### tier-2026-12-15-omp-harness-p2 · decision · hard: the edit and shell gate decisions every OpenCode session relies on move packages, and OpenCode delivery switches from copying to building

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-15-omp-harness-p3 created=2026-12-15T06:34:49+00:00 -->
### tier-2026-12-15-omp-harness-p3 · decision · hard: the omp gates themselves, with fail-closed path parsing and per-surface error verdicts in a host that blocks on handler errors

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-15-omp-harness-p5 created=2026-12-15T06:34:53+00:00 -->
### tier-2026-12-15-omp-harness-p5 · decision · hard: herdr restart, replacement and recovery paths where a wrong relaunch loses a run

<!-- fr:journal kind=decision scope=spec id=d-eval created=2026-12-15T07:27:20+00:00 -->
### d-eval · decision · eval and user_python are judged by the shell gate's rule and blocked in a base clone while the sentinel is armed

Phase 1 measured (plan journal omp-h1, finding omp-f1) that omp's eval writes files with no path in its input. Its code cannot be read for writes, so it follows the shell gate: armed by the pipeline sentinel, fail closed in an fr-enabled base clone. This matches the shell gate's coverage of bash on every harness, so R2's enforced cells hold. Spec R7 and §D amended; finding omp-f1 moved to phase 3, which builds the gate.

<!-- fr:journal kind=decision scope=spec id=d-omp-measured created=2026-12-15T07:27:22+00:00 -->
### d-omp-measured · decision · Spec amended from phase 1's measurements: rules via before_agent_start only, two sentinel shapes, main-only unbind, herdr's omp integration required

omp-h3: no rule file reaches omp (they lack alwaysApply) and RULES.md does not expand a reference, while before_agent_start reaches main and subagents, so the RULES.md fallback is dropped. omp-h6: a skill arrives as a read of skill://<name> or a slash-command prompt prefix, so the sentinel arms on both. omp-h4: session_shutdown fires for subagents, so unbind acts on the main session only. omp-h7: herdr reports omp's state and session file only with herdr integration install omp, so install.sh installs it when herdr is present and the runner refuses omp without it (R9, R17-R19, §D, §G amended).

<!-- fr:journal kind=decision scope=spec id=d-opencode-committed-bundle created=2026-12-15T08:22:43+00:00 -->
### d-opencode-committed-bundle · decision · OpenCode bundles are committed with a digest tripwire, so consumer installs need no bun (p2-r1)

Phase 2 built OpenCode's bundle at install time with an exact bun pin, so any consumer without that bun failed install.sh. Spec §C now commits the OpenCode bundles under a digest header, checked by a Python tripwire and a CI byte-diff, exactly as R5 does for omp; delivery copies files and never runs bun.

<!-- fr:journal kind=decision scope=spec id=d-omp-draft-and-hold created=2026-12-15T10:52:20+00:00 -->
### d-omp-draft-and-hold · decision · omp restart/replace need an explicit discard-draft flag and the driver skips omp; recovery HOLD is sent to a restored omp session (p5-r1, p5-r2)

fr cannot observe an omp draft and its restart keys erase one, so R18 is amended: restart_idle skips omp unless an explicit opt-in is passed (the driver never passes it), batch replace on omp refuses without an acknowledgement flag, and recovery sends the existing HOLD brief after the restore through the submission checkpoints. When the herdr-omp-live walk captures omp's draft state, a real input check replaces the flag.

<!-- fr:journal kind=finding scope=spec id=s20-resolved-2 created=2026-12-15T13:08:32+00:00 state=open resolves=s20 tracked_by=https://github.com/derio-net/super-fr/issues/2037 -->
### s20-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2037] · resolves s20: OpenCode's TOOL_VOCABULARY still names the 1.x 'task tool'; 2.x uses subagent

Filed at deliver as https://github.com/derio-net/super-fr/issues/2037.
