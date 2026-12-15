<!-- fr:journal-schema=5 -->
# Journal: 2026-09-23-scaffold-batch-574-576-569

<!-- fr:journal kind=discovery scope=plan id=74b0ec513d92 created=2026-09-23T01:08:42 phase=6 -->
### 74b0ec513d92 · discovery · no-refactor-because P6.T1 (phase 6)

Live-proof task: it runs the shipped code against real containers and records output; it writes no production code, so there is nothing to refactor.

<!-- fr:journal kind=discovery scope=plan id=05c3d9e07eea created=2026-09-23T01:08:42 phase=6 -->
### 05c3d9e07eea · discovery · no-refactor-because P6.T2 (phase 6)

Housekeeping task (matrix flips via fr acceptance set-status, prose currency, version bump, final gate): generated/manifest edits made by tools, no hand-written code to refactor.

<!-- fr:journal kind=discovery scope=plan id=798fb7ab0483 created=2026-09-23T01:12:38 phase=1 -->
### 798fb7ab0483 · discovery · no-refactor-because P1.T1 (phase 1)

REFACTOR step was lint-only: ruff fixed one import-order issue in the new test; types.py additions were already minimal (one Literal alias, one defaulted field, one 10-line pure function). mypy clean.

<!-- fr:journal kind=discovery scope=plan id=2209e37d63e0 created=2026-09-23T01:12:39 phase=1 -->
### 2209e37d63e0 · discovery · IsolationState.target rejects values outside IsolationMode (phase 1)

target is typed IsolationMode | None, so pydantic refuses e.g. target='host' at load. Pinned by test_unknown_target_value_is_rejected. Phases writing target from a target's up must pass the mode literal (devcontainer|worktree|external), never the legacy profile sentinel. Note: the model is not extra=forbid, so older fr loads new files; a state file WITHOUT target loads as None (pinned).

<!-- fr:journal kind=finding scope=plan id=p1-f1-list-states-blast created=2026-09-23T01:14:18 phase=1 state=open -->
### p1-f1-list-states-blast · finding [open] · list_states: one unparseable state (e.g. a future fr's 4th mode) breaks status/gc for every workspace (phase 1)

Reviewer: types.py list_states is a bare comprehension; a ValidationError on one file propagates. Fix: skip + warn on stderr per bad file; load_state stays strict (fail closed for the addressed workspace).

<!-- fr:journal kind=finding scope=plan id=p1-f2-extra-tolerance-unpinned created=2026-09-23T01:14:18 phase=1 state=open -->
### p1-f2-extra-tolerance-unpinned · finding [open] · Nothing pins that an older fr tolerates the new key (IsolationState not extra=forbid) (phase 1)

Add a test: a state file with an unknown key validates.

<!-- fr:journal kind=finding scope=plan id=p1-f1-list-states-blast-resolved created=2026-09-23T01:16:40 phase=1 state=fixed resolves=p1-f1-list-states-blast -->
### p1-f1-list-states-blast-resolved · finding [fixed] · resolves p1-f1-list-states-blast: list_states: one unparseable state (e.g. a future fr's 4th mode) breaks status/gc for every workspace (phase 1)

247676ff: list_states skips+warns per unreadable file; load_state strict; test_list_states_skips_an_unparseable_state_and_names_it.

<!-- fr:journal kind=finding scope=plan id=p1-f2-extra-tolerance-unpinned-resolved created=2026-09-23T01:16:41 phase=1 state=fixed resolves=p1-f2-extra-tolerance-unpinned -->
### p1-f2-extra-tolerance-unpinned-resolved · finding [fixed] · resolves p1-f2-extra-tolerance-unpinned: Nothing pins that an older fr tolerates the new key (IsolationState not extra=forbid) (phase 1)

247676ff: test_an_unknown_key_is_tolerated_so_an_older_fr_can_read_a_newer_file pins it.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-09-23T01:16:41 phase=1 -->
### p1-review · review · Phase 1 review (independent reviewer a131bea6b86512dff) (phase 1)

requesting-code-review by a dispatched reviewer over spec §3.C + 01.yaml + 18128e40: no blockers/majors; compat older/newer fr verified by code reading. Findings: p1-f1-list-states-blast (minor, fixed 247676ff), p1-f2-extra-tolerance-unpinned (minor, fixed 247676ff). Informational: no up writes target yet — scheduled in P2.T1, not a finding.

<!-- fr:journal kind=discovery scope=plan id=p2-stub-lines created=2026-09-23T01:27:31 phase=2 -->
### p2-stub-lines · discovery · P2.T2: the plan's stub line refs (~798/~869/~1264) are the ones that correctly STAY on _target (phase 2)

Those stubs cover verify-merge on a REAPED branch (_invoke_reaped), up, and gc — exactly the three env-selected commands the spec keeps on _target. The stubs that had to move to _target_for were the verify-merge-with-live-state ones (test_verify_merge_cmd_verified / _not_verified_exits_1, ~727/~752). Also: test_status_bogus_target_exits_2 / test_down_all_bogus_target_exits_2 rewritten as *_is_ignored; test_up_bogus_target_exits_2 added so the fail-closed contract stays pinned for up (gc's was already).

<!-- fr:journal kind=discovery scope=plan id=p2-t4-not-characterization created=2026-09-23T01:32:51 phase=2 -->
### p2-t4-not-characterization · discovery · P2.T4.S1 integration test is a real red, not a characterization test (phase 2)

test_later_commands_follow_the_recorded_mode_without_the_env was run against the pre-phase-2 source (phase-2 src diff reverse-applied, then re-applied; HEAD source verified unchanged afterwards): it fails — the state records no target and exec without the env would route to devcontainer. Green only with the phase-2 code.

<!-- fr:journal kind=finding scope=plan id=p2-stash-pop-foreign created=2026-09-23T01:32:52 phase=2 state=fixed -->
### p2-stash-pop-foreign · finding [fixed] · Executor side effect: a no-op 'git stash push' + 'stash pop' applied ANOTHER branch's stash in this worktree (phase 2)

While checking the T4 test against old code, 'git stash push -- packages/fr/src' had nothing to save (the code was committed), so the following 'git stash pop' popped the repo-shared stash@{0} ('On fix/opencode-edit-gate-closed: wip: issue-550-opencode-edit-gate') and conflicted. Undone: exactly the 18 files that stash changes were restored to HEAD and its one untracked file removed; the stash entry was KEPT (pop conflicted, so git did not drop it) and is still stash@{0}. No commit contains any of it. Lesson: stashes are shared across linked worktrees — never stash-pop in a shared workspace; use a patch file + git apply -R instead.

<!-- fr:journal kind=discovery scope=plan id=p2-t4s3-no-prose-fix created=2026-09-23T01:33:59 phase=2 -->
### p2-t4s3-no-prose-fix · discovery · no-refactor-because: P2.T4 — no other prose claims the env picks the backend for every command (phase 2)

Grepped AGENTS.md, plugins/super-fr/rules/, .claude/rules/, every shipped SKILL.md and docs/explainers/ for FR_ISOLATION_TARGET / host-level. The remaining mentions (rules fr-isolation-required host-worktree bullet, .claude/rules mirror 'fr isolation up selects the mode', AGENTS.md mode list, fr-brainstorming's 'up succeeds without a profile') all describe selection at up and stay true; only fr-isolation SKILL.md said 'host-level declaration', now corrected. Explainers carry no mention. SKILL.md edit was held to net-zero lines by the 120-line skill-validation cap.

<!-- fr:journal kind=finding scope=plan id=p2-f1-stale-state-sweeper-mode created=2026-09-23T01:44:19 phase=2 state=open -->
### p2-f1-stale-state-sweeper-mode · finding [open] · gc _gc_stale_state asks the SWEEPER's _stale_state_reapable (host=True) — host sweep drops a devcontainer state whose container may live (phase 2)

local.py:1108 + hostworktree.py:109-115. Fix: skip external; ask target_for_state(state)._stale_state_reapable(). Test: host gc, devcontainer state, worktree gone, docker ps failing → skipped/docker unavailable.

<!-- fr:journal kind=finding scope=plan id=p2-f2-spawner-identity-check created=2026-09-23T01:44:19 phase=2 state=open -->
### p2-f2-spawner-identity-check · finding [open] · _spawn_gc passes the mode only when spawner IS _detached_gc_spawn — a wrapper silently drops it (phase 2)

local.py:919. Fix: GcSpawner = Callable[[Path, str], None]; mode is part of the contract; update doubles + _noop_gc_spawn; test through isolation_cmd._target_for(...)._spawn_gc().

<!-- fr:journal kind=finding scope=plan id=p2-f3-external-missing-checkout-traceback created=2026-09-23T01:44:20 phase=2 state=open -->
### p2-f3-external-missing-checkout-traceback · finding [open] · routing: external state with no checkout → FileNotFoundError traceback; aborts down --all (phase 2)

routing.py:35 → external.py:84 runs git with nonexistent cwd. Fix: raise IsolationError when neither path exists; _down_all keeps an unroutable row instead of aborting.

<!-- fr:journal kind=finding scope=plan id=p3-f1-reserve-external-profile created=2026-09-23T01:44:20 phase=3 state=open -->
### p3-f1-reserve-external-profile · finding [open] · Reserve profile name 'external' too (legacy inference maps it to external mode) (phase 3)

types.py:74 infers external from profile; same argument as host (spec §3.C). Phase 3's RESERVED_PROFILES = {host, external}; test --profile external refused.

<!-- fr:journal kind=finding scope=plan id=p2-f1-stale-state-sweeper-mode-resolved created=2026-09-23T01:50:04 phase=2 state=fixed resolves=p2-f1-stale-state-sweeper-mode -->
### p2-f1-stale-state-sweeper-mode-resolved · finding [fixed] · resolves p2-f1-stale-state-sweeper-mode: gc _gc_stale_state asks the SWEEPER's _stale_state_reapable (host=True) — host sweep drops a devcontainer state whose container may live (phase 2)

5d483bbe: _gc_stale_state asks a routing.target_for_state sibling for _stale_state_reapable (external skipped). Tests: test_host_worktree_sweep_defers_a_devcontainer_stale_state_when_docker_fails, test_host_worktree_sweep_still_retires_its_own_stale_state

<!-- fr:journal kind=finding scope=plan id=p2-f2-spawner-identity-check-resolved created=2026-09-23T01:50:04 phase=2 state=fixed resolves=p2-f2-spawner-identity-check -->
### p2-f2-spawner-identity-check-resolved · finding [fixed] · resolves p2-f2-spawner-identity-check: _spawn_gc passes the mode only when spawner IS _detached_gc_spawn — a wrapper silently drops it (phase 2)

5d483bbe: GcSpawner = Callable[[Path, str], None]; _spawn_gc always passes self._MODE; _detached_gc_spawn(repo_root, mode) always pins FR_ISOLATION_TARGET; every test double updated. Tests: test_routed_target_hands_its_mode_to_any_spawner, test_detached_gc_spawn_always_pins_the_mode

<!-- fr:journal kind=finding scope=plan id=p2-f3-external-missing-checkout-traceback-resolved created=2026-09-23T01:50:04 phase=2 state=fixed resolves=p2-f3-external-missing-checkout-traceback -->
### p2-f3-external-missing-checkout-traceback-resolved · finding [fixed] · resolves p2-f3-external-missing-checkout-traceback: routing: external state with no checkout → FileNotFoundError traceback; aborts down --all (phase 2)

5d483bbe: routing raises IsolationError (branch + 'checkout is gone') when no probe path exists; _target_for raises, new _target_for_or_exit exits 2 for single-workspace commands; _down_all keeps an unroutable row. Tests: test_external_state_whose_checkout_is_gone_fails_closed_not_traceback, test_down_all_keeps_an_unroutable_row_and_tears_down_the_rest

<!-- fr:journal kind=discovery scope=plan id=p2-f3-seam-split created=2026-09-23T01:50:05 phase=2 -->
### p2-f3-seam-split · discovery · p2-f3: _target_for now RAISES; _target_for_or_exit is the exit-2 wrapper (phase 2)

To let down --all keep an unroutable row while tests keep a single monkeypatchable seam, _target_for returns target_for_state's result or raises IsolationError, and _target_for_or_exit (mirroring the file's existing _target/_target_or_exit pair) maps it to exit 2 for exec, status and live verify-merge. restart and down --branch/--worktree already wrap their call in except IsolationError -> _fail. Stubs over _target_for keep intercepting every addressing command.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-09-23T01:58:05 phase=2 -->
### p2-review · review · Phase 2 review (independent reviewer a7f8e3251f9ccf794) (phase 2)

Reviewed routing.py, _target_for seam, up writes target, gc reap sibling, background gc mode, SKILL.md + mirrors against spec §3.C / 02.yaml. Findings: p2-f1-stale-state-sweeper-mode (major, fixed 5d483bbe), p2-f2-spawner-identity-check (minor, fixed 5d483bbe), p2-f3-external-missing-checkout-traceback (minor, fixed 5d483bbe), p3-f1-reserve-external-profile (filed against phase 3). Confirmed clean: no env routing remains where a state exists; legacy external handled; tests fail against old type(self)/env routing.

<!-- fr:journal kind=discovery scope=plan id=p3-t2-no-refactor created=2026-09-23T02:02:19 phase=3 -->
### p3-t2-no-refactor · discovery · no-refactor-because P3.T2 (phase 3)

REFACTOR was lint/type-only: ruff format + check and mypy (129 files) clean with no changes; resolve_tools already isolates the logic and scaffold_profile only gained a reserved-name guard plus one call. T1.S3 (grep+rename) was a real refactor.

<!-- fr:journal kind=discovery scope=plan id=p3-skill-text-left-for-p4 created=2026-09-23T02:02:20 phase=3 -->
### p3-skill-text-left-for-p4 · discovery · fr-init SKILL.md still says unknown tools land in notes (line ~97) — owned by P4.T2 (phase 3)

Phase 3 makes that sentence false. Left for P4.T2, which the plan assigns the skill-text update (known set, @version, --feature) and the mirror regeneration. Also: --feature equal to a tool's ref merges (keeps the tool's options) rather than conflicting; a bare feature adds no options.

<!-- fr:journal kind=finding scope=plan id=p3-f1-reserve-external-profile-resolved created=2026-09-23T02:09:07 phase=3 state=fixed resolves=p3-f1-reserve-external-profile -->
### p3-f1-reserve-external-profile-resolved · finding [fixed] · resolves p3-f1-reserve-external-profile: Reserve profile name 'external' too (legacy inference maps it to external mode) (phase 3)

ab6509e7: tests/unit/test_init_scaffold.py::test_a_reserved_profile_name_is_refused[external] (and [host]); RESERVED_PROFILES = frozenset({host, external})

<!-- fr:journal kind=finding scope=plan id=p3r-f1-version-unvalidated created=2026-09-23T02:10:55 phase=3 state=open -->
### p3r-f1-version-unvalidated · finding [open] · @version not validated: 'java@ 17' / 'java@17@x' accepted, fail late at up (phase 3)

scaffold.py:95-98. Refuse whitespace or a second @ in the version.

<!-- fr:journal kind=finding scope=plan id=p3r-f2-feature-shadows-tool created=2026-09-23T02:10:55 phase=3 state=open -->
### p3r-f2-feature-shadows-tool · finding [open] · --feature with a known tool's ref at another tag yields two java features (phase 3)

Refuse a --feature whose untagged ref equals a KNOWN_TOOLS untagged ref (unless identical ref), pointing at --tool.

<!-- fr:journal kind=finding scope=plan id=p3r-f3-case-hint created=2026-09-23T02:10:56 phase=3 state=open -->
### p3r-f3-case-hint · finding [open] · 'Java' refused with no did-you-mean hint (phase 3)

Add a lowercase did-you-mean to the unknown-tool error.

<!-- fr:journal kind=finding scope=plan id=p3r-f4-ordering-unpinned created=2026-09-23T02:10:56 phase=3 state=open -->
### p3r-f4-ordering-unpinned · finding [open] · Nothing pins resolve_tools-before-exists-check ordering (phase 3)

Test: scaffold dev, rerun with --tool nosuchtool (no --force) → exit 2, nosuchtool in stderr, --force not in stderr, fr-profiles.yaml byte-identical.

<!-- fr:journal kind=finding scope=plan id=p3r-f5-parse-tool-sad-paths created=2026-09-23T02:10:57 phase=3 state=open -->
### p3r-f5-parse-tool-sad-paths · finding [open] · test_parse_tool covers happy paths only (phase 3)

Add multi-@ and whitespace cases.

<!-- fr:journal kind=finding scope=plan id=p3r-f6-help-lists-tools created=2026-09-23T02:10:57 phase=3 state=open -->
### p3r-f6-help-lists-tools · finding [open] · --tool help doesn't list the known set (phase 3)

init_cmd.py:27: include sorted KNOWN_TOOLS.

<!-- fr:journal kind=finding scope=plan id=p3r-f1-version-unvalidated-resolved created=2026-09-23T02:12:45 phase=3 state=fixed resolves=p3r-f1-version-unvalidated -->
### p3r-f1-version-unvalidated-resolved · finding [fixed] · resolves p3r-f1-version-unvalidated: @version not validated: 'java@ 17' / 'java@17@x' accepted, fail late at up (phase 3)

95d43213: test_scaffold_tools.py::test_a_malformed_tool_arg_is_refused_naming_it[java@ 17|java@17@x|...]

<!-- fr:journal kind=finding scope=plan id=p3r-f2-feature-shadows-tool-resolved created=2026-09-23T02:12:45 phase=3 state=fixed resolves=p3r-f2-feature-shadows-tool -->
### p3r-f2-feature-shadows-tool-resolved · finding [fixed] · resolves p3r-f2-feature-shadows-tool: --feature with a known tool's ref at another tag yields two java features (phase 3)

95d43213: test_scaffold_tools.py::test_a_feature_shadowing_a_known_tool_at_another_tag_is_refused (identical ref still merges: test_a_raw_feature_equal_to_a_tools_ref_keeps_the_tools_options)

<!-- fr:journal kind=finding scope=plan id=p3r-f3-case-hint-resolved created=2026-09-23T02:12:46 phase=3 state=fixed resolves=p3r-f3-case-hint -->
### p3r-f3-case-hint-resolved · finding [fixed] · resolves p3r-f3-case-hint: 'Java' refused with no did-you-mean hint (phase 3)

95d43213: test_scaffold_tools.py::test_an_unknown_tool_differing_only_in_case_gets_a_hint + test_a_truly_unknown_tool_gets_no_hint

<!-- fr:journal kind=finding scope=plan id=p3r-f4-ordering-unpinned-resolved created=2026-09-23T02:12:46 phase=3 state=fixed resolves=p3r-f4-ordering-unpinned -->
### p3r-f4-ordering-unpinned-resolved · finding [fixed] · resolves p3r-f4-ordering-unpinned: Nothing pins resolve_tools-before-exists-check ordering (phase 3)

95d43213: test_init_scaffold.py::test_an_unknown_tool_is_refused_before_the_exists_check (green on first run: the order was already right; the test pins it)

<!-- fr:journal kind=finding scope=plan id=p3r-f5-parse-tool-sad-paths-resolved created=2026-09-23T02:12:47 phase=3 state=fixed resolves=p3r-f5-parse-tool-sad-paths -->
### p3r-f5-parse-tool-sad-paths-resolved · finding [fixed] · resolves p3r-f5-parse-tool-sad-paths: test_parse_tool covers happy paths only (phase 3)

95d43213: test_scaffold_tools.py::test_parse_tool + test_a_malformed_tool_arg_is_refused_naming_it

<!-- fr:journal kind=finding scope=plan id=p3r-f6-help-lists-tools-resolved created=2026-09-23T02:12:47 phase=3 state=fixed resolves=p3r-f6-help-lists-tools -->
### p3r-f6-help-lists-tools-resolved · finding [fixed] · resolves p3r-f6-help-lists-tools: --tool help doesn't list the known set (phase 3)

95d43213: test_init_scaffold.py::test_tool_help_lists_the_known_tools

<!-- fr:journal kind=review scope=plan id=p3-review created=2026-09-23T02:19:42 phase=3 -->
### p3-review · review · Phase 3 review (independent reviewer a91535b05372f8b5b) (phase 3)

Reviewed scaffold.py/init_cmd.py tool resolution against spec §3.A/§3.C, 03.yaml, gh#574. No blockers/majors; writes-nothing ordering, bool serialisation, merge semantics, consumers verified. Findings p3r-f1..f6 (all minor) fixed in 95d43213; p3-f1-reserve-external-profile fixed ab6509e7.

<!-- fr:journal kind=discovery scope=plan id=p4-stdlib-xml created=2026-09-23T02:21:56 phase=4 -->
### p4-stdlib-xml · discovery · detect_java_version parses pom.xml with stdlib ElementTree, not defusedxml (phase 4)

A security hook flagged stdlib XML (XXE / billion laughs). Kept stdlib per plan (no new dependency): CPython's expat never fetches external entities, and bundled expat >=2.4.1 has billion-laughs amplification protection; the input is the operator's own repo pom.xml. ParseError/OSError -> None, never raises.

<!-- fr:journal kind=discovery scope=plan id=p4-java-major-rule created=2026-09-23T02:21:56 phase=4 -->
### p4-java-major-rule · discovery · _java_major: '1.N' -> N, else first integer anywhere (vendor prefixes like temurin- tolerated) (phase 4)

First-integer search (not strictly leading) so .tool-versions 'java temurin-17.0.9+9' yields 17; a value with no digit (e.g. 'temurin-latest') is a miss and falls through to the next source. Two-level ${a}->${b} indirection is deliberately NOT followed (pinned by a test).

<!-- fr:journal kind=discovery scope=plan id=p4-t2-no-refactor created=2026-09-23T02:22:46 phase=4 -->
### p4-t2-no-refactor · discovery · no-refactor-because: P4.T2 (phase 4)

GREEN already factored the behaviour into _apply_detected_java_version (one guarded call in scaffold_profile, placed after the exists check so a refused rerun prints no java line); ruff/mypy clean with no changes. T1.S3's constant tables were the real refactor.

<!-- fr:journal kind=discovery scope=plan id=p4-skill-line-budget created=2026-09-23T02:23:48 phase=4 -->
### p4-skill-line-budget · discovery · fr-init SKILL.md was at the 120-line cap; edit kept it at exactly 120 (phase 4)

Paid for the JVM confirmation step and the refusal/--feature paragraph by dropping the (now false) 'notes for tools without a feature mapping' from the fr-profiles.yaml bullet and rewrapping it to 2 lines; also dropped 'notes' from the working-patterns item (scaffold writes no notes since P3). No hyphen breaks. Known set is referenced via 'fr init scaffold --help' rather than listed, so the skill cannot drift from KNOWN_TOOLS.

<!-- fr:journal kind=discovery scope=plan id=p4-acceptance-flip-deferred created=2026-09-23T02:30:46 phase=4 -->
### p4-acceptance-flip-deferred · discovery · scaffold-jvm-toolchain left not-implemented at P4 completion — flip is owned by P6 (phase 4)

fr plan edit --complete-phase 4 warned the row is still not-implemented. 06.yaml's housekeeping step flips it via fr acceptance set-status (-> skipped with unit refs test_scaffold_java_version.py / test_init_scaffold.py; live mvn -v owed). Not flipped here to avoid pre-empting P6's single set-status pass.

<!-- fr:journal kind=finding scope=plan id=p4r-f1-vendor-digits created=2026-09-23T02:33:04 phase=4 state=open -->
### p4r-f1-vendor-digits · finding [open] · _java_major reads digits inside vendor names: openjdk64-11.0.2 → 64, openj9 → 9, graalvm-22.3.0+java17 → 22 (phase 4)

scaffold.py:169-175. Fix: number not preceded by [A-Za-z0-9]; prefer +javaN; reject majors outside 6..40 (fall through). Parametrised real-world tests.

<!-- fr:journal kind=finding scope=plan id=p4r-f2-implausible-major created=2026-09-23T02:33:04 phase=4 state=open -->
### p4r-f2-implausible-major · finding [open] · bare '1' accepted as a major (phase 4)

Covered by the 6..40 plausibility range.

<!-- fr:journal kind=finding scope=plan id=p4r-f3-pom-precedence created=2026-09-23T02:33:05 phase=4 state=open -->
### p4r-f3-pom-precedence · finding [open] · pom: plugin <release>/<target> must beat maven.compiler.* properties (Maven semantics); pluginManagement unread; profile/comment behaviour unpinned (phase 4)

Reverse order to plugin config (build/plugins then build/pluginManagement/plugins) before properties; tests for profile-ignored and comments. Spec §3.A updated by orchestrator.

<!-- fr:journal kind=finding scope=plan id=p4r-f4-feature-triggers-detection created=2026-09-23T02:33:05 phase=4 state=open -->
### p4r-f4-feature-triggers-detection · finding [open] · --feature java:1 alone triggers detection and adds a version option (phase 4)

Gate detection on tool names ∩ {java, maven}; --feature stays option-free.

<!-- fr:journal kind=finding scope=plan id=p4r-f1-vendor-digits-resolved created=2026-09-23T02:35:05 phase=4 state=fixed resolves=p4r-f1-vendor-digits -->
### p4r-f1-vendor-digits-resolved · finding [fixed] · resolves p4r-f1-vendor-digits: _java_major reads digits inside vendor names: openjdk64-11.0.2 → 64, openj9 → 9, graalvm-22.3.0+java17 → 22 (phase 4)

4b828860: tests/unit/test_scaffold_java_version.py::test_java_major_ignores_vendor_digits (17 cases: 6 misreads + 11 regressions)

<!-- fr:journal kind=finding scope=plan id=p4r-f2-implausible-major-resolved created=2026-09-23T02:35:06 phase=4 state=fixed resolves=p4r-f2-implausible-major -->
### p4r-f2-implausible-major-resolved · finding [fixed] · resolves p4r-f2-implausible-major: bare '1' accepted as a major (phase 4)

4b828860: tests/unit/test_scaffold_java_version.py::test_java_major_outside_plausible_range_is_a_miss, ::test_implausible_version_file_falls_through_to_pom

<!-- fr:journal kind=finding scope=plan id=p4r-f3-pom-precedence-resolved created=2026-09-23T02:35:06 phase=4 state=fixed resolves=p4r-f3-pom-precedence -->
### p4r-f3-pom-precedence-resolved · finding [fixed] · resolves p4r-f3-pom-precedence: pom: plugin <release>/<target> must beat maven.compiler.* properties (Maven semantics); pluginManagement unread; profile/comment behaviour unpinned (phase 4)

4b828860: tests/unit/test_scaffold_java_version.py::test_pom_compiler_plugin_wins_over_properties, ::test_pom_plugin_management_is_read, ::test_pom_profile_properties_are_ignored, ::test_pom_xml_comment_is_ignored (the last two were green before the fix — pins, not reds)

<!-- fr:journal kind=finding scope=plan id=p4r-f4-feature-triggers-detection-resolved created=2026-09-23T02:35:07 phase=4 state=fixed resolves=p4r-f4-feature-triggers-detection -->
### p4r-f4-feature-triggers-detection-resolved · finding [fixed] · resolves p4r-f4-feature-triggers-detection: --feature java:1 alone triggers detection and adds a version option (phase 4)

4b828860: tests/unit/test_init_scaffold.py::test_a_raw_java_feature_does_not_trigger_detection

<!-- fr:journal kind=review scope=plan id=p4-review created=2026-09-23T02:42:11 phase=4 -->
### p4-review · review · Phase 4 review (independent reviewer ad78ac42d930700cd) (phase 4)

Reviewed detect_java_version, scaffold wiring, fr-init SKILL.md + mirrors against spec §3.A / 04.yaml. Findings: p4r-f1-vendor-digits (MAJOR: openjdk64-11 → 64), p4r-f2-implausible-major, p4r-f3-pom-precedence (Maven semantics: plugin beats properties; pluginManagement), p4r-f4-feature-triggers-detection — all fixed 4b828860; spec §3.A updated. Orchestrator spot-checked _java_major on the misread inputs.

<!-- fr:journal kind=discovery scope=plan id=p5-pinned-clis-live created=2026-09-23T02:46:41 phase=5 -->
### p5-pinned-clis-live · discovery · check-pinned-clis.py run live: all four assets OK (exit 0) (phase 5)

Run 2026-09-23 via `uv run python scripts/check-pinned-clis.py` from the worktree, real downloads: OK glab 1.107.0 amd64 / OK glab 1.107.0 arm64 / OK tea 0.14.2 amd64 / OK tea 0.14.2 arm64; exit 0. The four full sums were taken by curl from the published checksums.txt (gitlab generic package + gitea release); both amd64 sums equal the pre-change source (pinned by test_the_amd64_pins_are_unchanged_from_the_previous_release). Spec Test Plan item 8.

<!-- fr:journal kind=discovery scope=plan id=p5-dash-parse created=2026-09-23T02:46:42 phase=5 -->
### p5-dash-parse · discovery · Snippet also parse-checked and run under real /bin/dash (phase 5)

Beyond the suite (which uses `sh` — bash-posix on macOS, dash on ubuntu CI), rendered both snippets and ran `/bin/dash -n -c` (rc 0) and `/bin/dash -c` with an empty PATH: fails closed with "<cli> <ver>: unsupported architecture '' (supported: amd64 arm64)" when neither dpkg nor uname exists. Test stubs: curl only logs (does not write the -o file) to keep the real /tmp untouched — sha256sum is stubbed, so no file is needed.

<!-- fr:journal kind=discovery scope=plan id=p5-no-tripwire created=2026-09-23T02:46:42 phase=5 -->
### p5-no-tripwire · discovery · No tripwire enumerates scripts/ or .github/workflows/; no parity row needed (phase 5)

grep of tests/unit for workflows/ and scripts/ found only point references (version-bump guard, acceptance-init, explainers). test_tripwire_harness_parity's shipped_scripts() globs hooks/*.sh only; a CI script is not a harness surface. Nothing to register. Lint note: CI's ruff runs over packages/ tests/ only, so scripts/check-pinned-clis.py was ruff+mypy-checked by hand (clean).

<!-- fr:journal kind=discovery scope=plan id=p5-matrix-note-stale created=2026-09-23T02:46:42 phase=5 -->
### p5-matrix-note-stale · discovery · matrix.yaml note still names HOST_CLI_POST_CREATE (for P6) (phase 5)

docs/acceptance/matrix.yaml's multi-backend scaffold row note says scaffold_profile picks HOST_CLI_FEATURE/HOST_CLI_POST_CREATE. Left untouched in P5 (acceptance flips/notes are P6's, and it must go through fr acceptance set-status, not a hand edit). P6 may refresh it when it moves the gh#576 rows.

<!-- fr:journal kind=discovery scope=plan id=p5-no-refactor created=2026-09-23T02:46:43 phase=5 -->
### p5-no-refactor · discovery · no-refactor-because: P5.T1, P5.T2 (phase 5)

Both REFACTOR steps were lint-only: ruff fixed import order in the two new tests and reformatted one; mypy clean on packages/fr/src and the script. Renderer is one pure function over frozen data.

<!-- fr:journal kind=discovery scope=plan id=p5-acceptance-flip-deferred created=2026-09-23T02:54:07 phase=5 -->
### p5-acceptance-flip-deferred · discovery · scaffold-host-cli-arch, pinned-host-cli-assets-resolve left not-implemented at P5 completion — flip is owned by P6 (phase 5)

Same as p4-acceptance-flip-deferred. Evidence for the flip: scaffold-host-cli-arch → unit tests/unit/test_scaffold_host_cli_snippet.py (+ P6's live arm64 glab/tea runs); pinned-host-cli-assets-resolve → unit tests/unit/test_check_pinned_clis.py, the live run in journal p5-pinned-clis-live, and .github/workflows/pinned-clis.yml (scheduled once merged — first run is post-merge Test Plan item 10).

<!-- fr:journal kind=finding scope=plan id=p5r-f1-workflow-perms-timeout created=2026-09-23T02:56:20 phase=5 state=open -->
### p5r-f1-workflow-perms-timeout · finding [open] · pinned-clis.yml: no permissions block, no job timeout (phase 5)

Add permissions: {contents: read} + timeout-minutes: 10.

<!-- fr:journal kind=finding scope=plan id=p5r-f2-glab-find-shared-tmp created=2026-09-23T02:56:20 phase=5 state=open -->
### p5r-f2-glab-find-shared-tmp · finding [open] · glab install finds the binary anywhere under shared /tmp (phase 5)

Extract into a dedicated dir and install that exact path; test asserts the source path.

<!-- fr:journal kind=finding scope=plan id=p5r-f3-exit-propagation-string-only created=2026-09-23T02:56:21 phase=5 state=open -->
### p5r-f3-exit-propagation-string-only · finding [open] · postCreateCommand exit propagation only string-compared (phase 5)

Execute the full postCreateCommand under sh with pipx/uv stubbed, STUB_ARCH=s390x → non-zero.

<!-- fr:journal kind=finding scope=plan id=p5r-f4-curl-failure-untested created=2026-09-23T02:56:21 phase=5 state=open -->
### p5r-f4-curl-failure-untested · finding [open] · no test for failing curl (phase 5)

STUB_CURL_RC; assert sha256sum and sudo never run.

<!-- fr:journal kind=finding scope=plan id=p5r-f5-check-reads-whole-asset created=2026-09-23T02:56:22 phase=5 state=open -->
### p5r-f5-check-reads-whole-asset · finding [open] · check script reads each asset fully into memory (phase 5)

Stream into hashlib in chunks.

<!-- fr:journal kind=finding scope=plan id=p5r-f1-workflow-perms-timeout-resolved created=2026-09-23T03:00:20 phase=5 state=fixed resolves=p5r-f1-workflow-perms-timeout -->
### p5r-f1-workflow-perms-timeout-resolved · finding [fixed] · resolves p5r-f1-workflow-perms-timeout: pinned-clis.yml: no permissions block, no job timeout (phase 5)

8262ffb2: tests/unit/test_workflow_pinned_clis.py::test_the_workflow_token_is_read_only, ::test_every_job_has_a_timeout (top-level permissions contents: read; timeout-minutes: 10)

<!-- fr:journal kind=finding scope=plan id=p5r-f2-glab-find-shared-tmp-resolved created=2026-09-23T03:00:20 phase=5 state=fixed resolves=p5r-f2-glab-find-shared-tmp -->
### p5r-f2-glab-find-shared-tmp-resolved · finding [fixed] · resolves p5r-f2-glab-find-shared-tmp: glab install finds the binary anywhere under shared /tmp (phase 5)

8262ffb2: test_scaffold_host_cli_snippet.py::test_the_glab_tarball_installs_its_exact_path_from_a_dedicated_dir — rm -rf/mkdir -p /tmp/glab-x, tar -C /tmp/glab-x, sudo install /tmp/glab-x/bin/glab; no find; rm/mkdir/find stubbed so the host /tmp is never touched. bin/glab read from the real arm64 asset via tar -tzf. HostCliPin.tarball_member added, guarded by test_a_tarball_pin_must_name_its_member_and_only_a_tarball_may

<!-- fr:journal kind=finding scope=plan id=p5r-f3-exit-propagation-string-only-resolved created=2026-09-23T03:00:21 phase=5 state=fixed resolves=p5r-f3-exit-propagation-string-only -->
### p5r-f3-exit-propagation-string-only-resolved · finding [fixed] · resolves p5r-f3-exit-propagation-string-only: postCreateCommand exit propagation only string-compared (phase 5)

8262ffb2: test_scaffold_host_cli_snippet.py::test_the_whole_post_create_command_carries_the_snippets_status[s390x-False|arm64-True] executes scaffold_profile(backend=gitlab)'s full postCreateCommand under sh with pipx/uv stubbed. Coverage-only finding (behavior was correct, so test was green on arrival); teeth proven by mutation: appending '|| true' to post_create turns it red

<!-- fr:journal kind=finding scope=plan id=p5r-f4-curl-failure-untested-resolved created=2026-09-23T03:00:21 phase=5 state=fixed resolves=p5r-f4-curl-failure-untested -->
### p5r-f4-curl-failure-untested-resolved · finding [fixed] · resolves p5r-f4-curl-failure-untested: no test for failing curl (phase 5)

8262ffb2: test_scaffold_host_cli_snippet.py::test_a_failing_download_fails_the_snippet_before_verify_or_install[gitea|gitlab] via STUB_CURL_RC=22. Coverage-only (green on arrival); mutation proven: replacing the post-curl && with ; turns both red

<!-- fr:journal kind=finding scope=plan id=p5r-f5-check-reads-whole-asset-resolved created=2026-09-23T03:00:22 phase=5 state=fixed resolves=p5r-f5-check-reads-whole-asset -->
### p5r-f5-check-reads-whole-asset-resolved · finding [fixed] · resolves p5r-f5-check-reads-whole-asset: check script reads each asset fully into memory (phase 5)

8262ffb2: test_check_pinned_clis.py::test_the_default_fetch_reads_in_bounded_chunks, ::test_a_failure_mid_stream_is_a_fetch_failure; fetch is now str -> Iterable[bytes], fetch_url reads CHUNK_BYTES (1 MiB) at a time into sha256().update. Re-run live after the change: OK x4 (glab 1.107.0 amd64/arm64, tea 0.14.2 amd64/arm64), exit 0

<!-- fr:journal kind=review scope=plan id=p5-review created=2026-09-23T03:07:52 phase=5 -->
### p5-review · review · Phase 5 review (independent reviewer a6ef5799e2154ab04) (phase 5)

Reviewed HostCliPin/renderer/postCreate join, check script, workflow, tests against spec §3.B, 05.yaml, gh#576. Reviewer independently re-fetched upstream checksums.txt: all four sums match. Dash semantics, quoting, && chains, JSON/devcontainer substitution safety verified. Findings p5r-f1..f5 (all minor) fixed in 8262ffb2.

<!-- fr:journal kind=discovery scope=plan id=p6-live-569 created=2026-09-23T03:09:48 phase=6 -->
### p6-live-569 · discovery · live #569 proof: worktree mode recorded at up, followed by exec/status/down with FR_ISOLATION_TARGET unset (all exit 0) (phase 6)

Run 2026-09-23 on the arm64 macOS host, from a fictional scratch repo `hw-demo` (git init + one commit, no origin, no devcontainer profile), driving this worktree's fr with `uv run --project <worktree> fr …`. Verbatim:

```
$ FR_ISOLATION_TARGET=worktree fr isolation up --branch demo/hw
WARNING: no origin remote — basing demo/hw on local HEAD
isolation up: worktree=~/.cache/fr/worktrees/hw-demo/demo__hw profile=host branch=demo/hw
tip: register the worktree as a Claude Code working directory so the shell cwd persists there (no more `cd <worktree> && …` for host git/gh):
    /add-dir ~/.cache/fr/worktrees/hw-demo/demo__hw
exit=0
$ env -u FR_ISOLATION_TARGET fr isolation exec --branch demo/hw -- pwd
~/.cache/fr/worktrees/hw-demo/demo__hw
exit=0
$ env -u FR_ISOLATION_TARGET fr isolation status
demo/hw: profile=host container=n/a (host) worktree=~/.cache/fr/worktrees/hw-demo/demo__hw pr=none sessions=<session-id>
exit=0
$ env -u FR_ISOLATION_TARGET fr isolation down --branch demo/hw
isolation down: demo/hw cleaned up.
exit=0
$ env -u FR_ISOLATION_TARGET fr isolation status
no isolation workspaces.
exit=0
```

(Only edits: the home directory is abbreviated to `~` and the session id is replaced.) With the variable unset, every later command followed the mode recorded in the state at `up` and exited 0. Before this batch, exec/status/down without the env routed to devcontainer and failed. gh#569 Acceptance, spec Test Plan item 9.

<!-- fr:journal kind=discovery scope=plan id=p6-live-574 created=2026-09-23T03:12:10 phase=6 -->
### p6-live-574 · discovery · live #574 proof: unknown --tool refused (exit 2, nothing written); java 17 detected from pom.xml; mvn -v and java -version report 17 in the container (phase 6)

Run 2026-09-23 on the arm64 macOS host (docker via colima), in a fictional scratch repo `jvm-demo`: git init, one commit, and a pom.xml whose `<properties>` pins `<maven.compiler.release>17</maven.compiler.release>`. The scaffold and exec commands are this worktree's fr (`uv run --project <worktree> fr …`). Verbatim:

```
$ fr init scaffold --profile dev --purpose "jvm demo" --tool nosuchtool
Error: unknown --tool 'nosuchtool' — known tools: docker-in-docker, go, java, kubectl, maven, node, python, rust, terraform, uv. For anything else pass the devcontainer feature ref directly with --feature <ref>.
exit=2
$ ls .devcontainer
ls: .devcontainer: No such file or directory
$ fr init scaffold --profile dev --purpose "jvm demo" --tool java --tool maven
java 17 (from pom.xml maven.compiler.release)
scaffolded: <scratch>/jvm-demo/.devcontainer/dev/devcontainer.json
exit=0
   # devcontainer.json: "ghcr.io/devcontainers/features/java:1": {"installMaven": true, "version": "17"}
$ fr isolation up --branch demo/jvm
WARNING: no origin remote — basing demo/jvm on local HEAD
isolation up: worktree=~/.cache/fr/worktrees/jvm-demo/demo__jvm profile=dev branch=demo/jvm
exit=0
$ fr isolation exec --branch demo/jvm -- mvn -v
Apache Maven 3.9.16 (2bdd9fddda4b155ebf8000e807eb73fd829a51d5)
Maven home: /usr/local/sdkman/candidates/maven/current
Java version: 17.0.20.1, vendor: Microsoft, runtime: /usr/local/sdkman/candidates/java/17.0.20+1-ms
Default locale: en_US, platform encoding: ANSI_X3.4-1968
OS name: "linux", version: "6.8.0-100-generic", arch: "aarch64", family: "unix"
exit=0
$ fr isolation exec --branch demo/jvm -- java -version
openjdk version "17.0.20.1" 2026-08-18 LTS
OpenJDK Runtime Environment Microsoft-14940700 (build 17.0.20.1+1-LTS)
OpenJDK 64-Bit Server VM Microsoft-14940700 (build 17.0.20.1+1-LTS, mixed mode, sharing)
exit=0
```

Two environment notes, both recorded in p6-live-env:
- `up` was run with the globally installed fr 4.17.1, because the bash guard admits only the literal `cd <repo> && fr isolation up` shape into a foreign fr-enabled repo. `up` is not what #574 changed. The profile it built was scaffolded by this branch's fr, and exec ran with this branch's fr from the demo worktree.
- The repo lives under `~/.cache/fr-live-demos/`, not the session scratchpad, because colima does not mount `/private/tmp`.

gh#574 Acceptance, spec Test Plan item 7.

<!-- fr:journal kind=discovery scope=plan id=p6-live-576 created=2026-09-23T03:12:41 phase=6 -->
### p6-live-576 · discovery · live #576 proof: arm64 container gets arm64 glab 1.107.0 (gitlab) and tea 0.14.2 (gitea) (phase 6)

Run 2026-09-23 on the arm64 macOS host (docker via colima; the container is linux/arm64). Fictional scratch repos `gl-demo` and `gt-demo` were each scaffolded by this worktree's fr: `fr init scaffold --profile dev --purpose "… demo" --backend gitlab|gitea --tool uv` (exit 0, the profile committed by scaffold itself). `up` was then run from each repo, and exec with this worktree's fr from each demo worktree. Verbatim:

```
$ fr isolation up --branch demo/gl
WARNING: no origin remote — basing demo/gl on local HEAD
isolation up: worktree=~/.cache/fr/worktrees/gl-demo/demo__gl profile=dev branch=demo/gl
exit=0
$ fr isolation exec --branch demo/gl -- sh -c 'dpkg --print-architecture; glab --version'
arm64
glab 1.107.0 (85b59ceb)
exit=0

$ fr isolation up --branch demo/gt
WARNING: no origin remote — basing demo/gt on local HEAD
isolation up: worktree=~/.cache/fr/worktrees/gt-demo/demo__gt profile=dev branch=demo/gt
exit=0
$ fr isolation exec --branch demo/gt -- sh -c 'dpkg --print-architecture; tea --version'
arm64
Version: 0.14.2	golang: 1.26.0	go-sdk: v1.1.0
exit=0
```

(The ANSI bold around tea's version number is stripped.) On an arm64 container, postCreate installed the arm64 glab 1.107.0 and tea 0.14.2 and verified their checksums. Before this batch it always fetched the amd64 asset, and the binary could not execute. Same `up` and colima environment notes as p6-live-574 (see p6-live-env). gh#576 Acceptance, spec Test Plan item 8 (live half).

<!-- fr:journal kind=discovery scope=plan id=p6-live-env created=2026-09-23T03:14:02 phase=6 -->
### p6-live-env · discovery · live-proof environment: colima does not mount /private/tmp; the bash guard admits only literal 'cd <repo> && fr isolation …' into a foreign fr-enabled repo (phase 6)

1. **colima does not mount /private/tmp.** The first container ups ran from the session scratchpad (`/private/tmp/...`). Each build succeeded and then `docker run` failed:
   `docker: Error response from daemon: invalid mount config for type "bind": bind source path does not exist: /private/tmp/.../scratchpad/live/gl-demo/.git`
   The same happened for jvm-demo and gt-demo. fr bind-mounts the MAIN repo's common `.git` dir, and colima (`mounts: []`, so only its default of `$HOME`) cannot see `/private/tmp`. This is an environment limit, not a defect in the branch. The demo repos were moved to `~/.cache/fr-live-demos/` and re-run there. hw-demo (worktree mode, no docker) stayed in the scratchpad.
2. **The bash guard admits a foreign fr-enabled repo only through the literal `cd <repo> && fr isolation …` form.** Once a demo repo had a devcontainer profile, it counted as fr-enabled. `cd <demo> && uv run --project <worktree> fr isolation up …` was then refused with:
   ``fr-isolation: `<demo>` is not an fr isolation workspace (no valid `.fr-isolation` marker), so a live pipeline elsewhere does not open it for general work — reaching another repo is for entering ITS isolation, not for running anything there. Do: `cd <demo> && fr isolation up --branch <branch>` (allowed from here; …), then run the command from the worktree it reports. See plugins/super-fr/rules/fr-isolation-required.md (#421).``
   The guard was not bypassed. `up` and `down` used that literal form, which runs the globally installed fr 4.17.1. `exec` used this branch's fr, run from inside each demo worktree, which the guard admits. The #574/#576 behaviour under test comes from this branch's fr either way: the scaffold output and the toolchain inside the container. #569's full lifecycle used hw-demo, which has no profile and so is not fr-enabled, and it ran entirely on this branch's fr.

Teardown: all three container workspaces were brought down with `fr isolation down --branch <b> --force` (exit 0). `docker ps -a | grep -c demo__` returns 0. The fr-created `~/.config/fr/secrets/{jvm,gl,gt}-demo` placeholders and `~/.cache/fr-live-demos` were removed.

<!-- fr:journal kind=finding scope=plan id=p6-failed-up-orphans-worktree created=2026-09-23T03:14:02 phase=6 state=open -->
### p6-failed-up-orphans-worktree · finding [open] · pre-existing: a failed devcontainer up leaves the git worktree + branch but no state, so fr isolation down --force refuses (phase 6)

Seen live during the first attempts, which hit the colima mount limit (p6-live-env). `fr isolation up` failed with `devcontainer up failed: …` (exit 2), yet the worktree `~/.cache/fr/worktrees/<repo>/demo__<x>` and the branch `demo/<x>` both remained. After that:

```
$ fr isolation status
no isolation workspaces.
$ fr isolation down --branch demo/gl --force
error: no isolation workspace for branch 'demo/gl' — run `fr isolation up` first.
exit=2
```

They had to be removed by hand (`git worktree remove --force` + `git branch -D`). Cause: `LocalIsolation.up` (packages/fr/src/fr/isolation/local.py) calls `_git_worktree_add` BEFORE `devcontainer up` and writes `IsolationState` only on success. This branch did not change that ordering, so the defect is pre-existing and outside this batch's scope. Recommend filing a follow-up issue and resolving this entry `deferred --tracked-by <issue>`.

<!-- fr:journal kind=discovery scope=plan id=p6-prose-checked created=2026-09-23T03:15:59 phase=6 -->
### p6-prose-checked · discovery · explainers checked: no stale prose; AGENTS.md needs no change (phase 6)

Ran git grep over AGENTS.md, README.md and docs/explainers/*.md for --tool, FR_ISOLATION_TARGET, scaffold and HOST_CLI_POST_CREATE. Also searched the rendered prose of the three pages (01-fr-goal.html, and the hand-authored fr-isolation.html and index.html) for FR_ISOLATION_TARGET, glab, --tool, host-worktree, init scaffold, profile, mode and devcontainer. None of these pages mentions --tool, the unknown-tool behaviour, per-architecture host CLIs, or how FR_ISOLATION_TARGET routes. fr-isolation.html's remaining claims are unaffected by this batch: a committed profile, scaffold committing by default, and the marker mode check. AGENTS.md:226 describes host-worktree as FR_ISOLATION_TARGET=worktree, which is the selection made at up, and that stays true (see also p2-t4s3-no-prose-fix). This is a minor bump, but no page describes the changed surface, so no explainer regeneration is owed. The one stale mention outside history was the multibackend-scaffold matrix note, refreshed in P6.T2.S1.

<!-- fr:journal kind=finding scope=plan id=p6-failed-up-orphans-worktree-resolved created=2026-09-23T03:24:55 phase=6 state=open resolves=p6-failed-up-orphans-worktree tracked_by=#578 -->
### p6-failed-up-orphans-worktree-resolved · finding [deferred → #578] · resolves p6-failed-up-orphans-worktree: pre-existing: a failed devcontainer up leaves the git worktree + branch but no state, so fr isolation down --force refuses (phase 6)

Pre-existing (local.py up writes state only after devcontainer up succeeds); already filed as gh#578 during spec review (spec §4). Reproduced live in phase 6 when colima could not bind-mount the scratchpad.

<!-- fr:journal kind=finding scope=plan id=p6r-f1-test-plan-numbers created=2026-09-23T03:28:04 phase=6 state=open -->
### p6r-f1-test-plan-numbers · finding [open] · Journal cites wrong spec Test Plan items (p6-live-576 says 8, p6-live-569 says 9) (phase 6)

Live glab/tea proof is item 7; #569 live is item 7, integration half item 6.

<!-- fr:journal kind=finding scope=plan id=p6r-f2-transcript-location created=2026-09-23T03:28:04 phase=6 state=open -->
### p6r-f2-transcript-location · finding [open] · p6-live-574 transcript spans scratchpad and ~/.cache/fr-live-demos without saying which command ran where (phase 6)

Evidence-hygiene: state location per command.

<!-- fr:journal kind=finding scope=plan id=p6r-f3-matrix-note-overclaims created=2026-09-23T03:28:05 phase=6 state=open -->
### p6r-f3-matrix-note-overclaims · finding [open] · multibackend-scaffold note cites pinned-host-cli-assets-resolve as a container install proof (phase 6)

That row is a download+checksum check.

<!-- fr:journal kind=finding scope=plan id=p6r-f4-no-write-partly-live created=2026-09-23T03:28:05 phase=6 state=open -->
### p6r-f4-no-write-partly-live · finding [open] · 'writes nothing' shown live only for .devcontainer (phase 6)

fr-profiles.yaml/env file/commit absence pinned by unit tests (Test Plan item 2).

<!-- fr:journal kind=discovery scope=plan id=p6-live-correction created=2026-09-23T03:28:05 phase=6 -->
### p6-live-correction · discovery · Correction to p6-live-574/576/569: Test Plan item numbers and where each live command ran (phase 6)

Test Plan numbering: the live glab/tea proof (p6-live-576) and the live #569 lifecycle (p6-live-569) are both spec Test Plan item 7 (not 8 / 9); item 6 is #569's integration half, item 8 the local check-pinned-clis run (p5-pinned-clis-live).
Locations (confirmed by the phase-6 executor): for jvm-demo, gl-demo, gt-demo, `fr init scaffold` ran ONCE per repo in the session scratchpad using this branch's fr, and scaffold committed the profile (jvm-demo: 'chore(fr): scaffold dev devcontainer profile'). The refused `--tool nosuchtool` run and its `ls .devcontainer` also ran there, before the successful scaffold. The first container `up` failed there (colima cannot mount /private/tmp); its orphan worktrees/branches were removed by hand (gh#578), and the three repos were then moved WITH their .git via a single `mv` to ~/.cache/fr-live-demos/. Scaffold was not re-run; `up` (global fr 4.17.1, guard-permitted form) built from the moved, committed devcontainer.json that this branch generated; `exec` ran this branch's fr. The transcript is therefore one continuous sequence per repo across a move, not a splice of separate runs.
'Writes nothing': shown live for .devcontainer only; the absence of fr-profiles.yaml, the secrets env file and a commit is pinned by tests/unit/test_init_scaffold.py::test_an_unknown_tool_is_refused_and_writes_nothing and test_an_unknown_tool_is_refused_before_the_exists_check.

<!-- fr:journal kind=finding scope=plan id=p6r-f1-test-plan-numbers-resolved created=2026-09-23T03:28:06 phase=6 state=fixed resolves=p6r-f1-test-plan-numbers -->
### p6r-f1-test-plan-numbers-resolved · finding [fixed] · resolves p6r-f1-test-plan-numbers: Journal cites wrong spec Test Plan items (p6-live-576 says 8, p6-live-569 says 9) (phase 6)

Corrected in p6-live-correction (journal is append-only).

<!-- fr:journal kind=finding scope=plan id=p6r-f2-transcript-location-resolved created=2026-09-23T03:28:06 phase=6 state=fixed resolves=p6r-f2-transcript-location -->
### p6r-f2-transcript-location-resolved · finding [fixed] · resolves p6r-f2-transcript-location: p6-live-574 transcript spans scratchpad and ~/.cache/fr-live-demos without saying which command ran where (phase 6)

p6-live-correction states each command's location; executor confirmed a single scaffold per repo, moved with .git — one continuous sequence, not a splice.

<!-- fr:journal kind=finding scope=plan id=p6r-f3-matrix-note-overclaims-resolved created=2026-09-23T03:28:07 phase=6 state=fixed resolves=p6r-f3-matrix-note-overclaims -->
### p6r-f3-matrix-note-overclaims-resolved · finding [fixed] · resolves p6r-f3-matrix-note-overclaims: multibackend-scaffold note cites pinned-host-cli-assets-resolve as a container install proof (phase 6)

fr acceptance set-status multibackend-scaffold: note now cites only scaffold-host-cli-arch and says what pinned-host-cli-assets-resolve checks; reports regenerated; fr acceptance check green.

<!-- fr:journal kind=finding scope=plan id=p6r-f4-no-write-partly-live-resolved created=2026-09-23T03:28:07 phase=6 state=fixed resolves=p6r-f4-no-write-partly-live -->
### p6r-f4-no-write-partly-live-resolved · finding [fixed] · resolves p6r-f4-no-write-partly-live: 'writes nothing' shown live only for .devcontainer (phase 6)

p6-live-correction + PR body name the unit tests that pin the full no-write set.

<!-- fr:journal kind=review scope=plan id=p6-review created=2026-09-23T03:28:08 phase=6 -->
### p6-review · review · Phase 6 review (independent reviewer ae54bd0a6309d2887) (phase 6)

Reviewed live-proof evidence vs each issue's Acceptance, matrix rows/statuses/refs/reports, privacy, 4.18.0 lockstep, prose-currency claim. No blockers/majors; global-fr up judged valid (up only hands the branch-generated devcontainer.json to the CLI). Findings p6r-f1..f4 (minor) fixed; p6-failed-up-orphans-worktree deferred → #578.
