<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-push-settings-gate

<!-- fr:journal kind=decision scope=plan id=p1-gate-for-helper created=2026-12-01T18:16:40+00:00 phase=1 -->
### p1-gate-for-helper · decision · fr.git_policy.writer.gate_for is the one settings-to-gate construction move.py and drift.py share (phase 1)

`gate_for(root, *, force_ask, on_no_terminal, prompt)` loads the effective settings
once and builds the gate; move.py and drift.py each keep a `_prompt()` factory tests
replace. move() builds the gate when the move starts (fresh or resumed), keeps it on
`Ctx.gate`, and passes the ctx to `_push_branch`; `_push_branch(root, "fr"|"fr-config")`
never consults it. migrate-branch builds it only on its quiet and back-to-repo paths;
the stealth path pushes no product branch and never loads it.

<!-- fr:journal kind=discovery scope=plan id=p1-stealth-move-test-asks created=2026-12-01T18:16:40+00:00 phase=1 -->
### p1-stealth-move-test-asks · discovery · the repo-to-stealth move test now needs an approving prompt: its removal push asks (#1770) (phase 1)

tests/unit/test_placement_move.py::test_move_to_stealth_puts_every_feature_in_the_tracking_repo_and_nothing_fr_on_target
failed once the gate landed, as R3 intends: the removal branch is a product push and
stealth forces `ask`. The test now injects an approving prompt and asserts one question.
Two existing `_push_branch` mocks take the new ctx argument (`*ctx`).

<!-- fr:journal kind=finding scope=plan id=p1-resumed-move-reads-quiet-settings created=2026-12-01T18:16:40+00:00 phase=1 state=open review_scope=in -->
### p1-resumed-move-reads-quiet-settings · finding [open] (reviewer: in scope) · a repo-to-quiet move refused under git.push: ask resumes without asking: the re-run reads quiet's settings (phase 1)

The removal push is the move's last step, after the switch. So under `git.push: ask`
(set in the default branch's `.fr/settings.yaml`) with no terminal, the move switches the
repo to quiet and then refuses at the removal push. The re-run is a new invocation and
reads the effective settings afresh, which are now quiet's (`fr-config`'s switch, written
by `render_init("quiet")`, defaults `auto`; the default branch's file is ignored under
quiet). It then pushes the removal branch with no question, in any context. Stealth is
not affected (force_ask comes from the state file's source/destination). Options: persist
the gate's modes in the move state file when the move first starts, so every resume of
that move asks as it began (the scenario's "back to auto on main, re-run" step would then
need a terminal); or carry the repo's `git:` keys into the quiet switch at the switch
step. Plan T5.S1's scenario passes either way today, because quiet's settings are auto.
test_placement_move_push_gate.py::test_a_move_reads_the_settings_once_and_resumes_after_a_refusal
pins today's behaviour.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T18:16:40+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a smoke scenario and a change fragment: no production code to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-01T18:16:40+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

a scenario extension and an acceptance status move: no production code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T18:35:47+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A resumed repo-to-quiet move rebuilds its gate from post-switch quiet settings, so a declined ask stops asking (phase 1)

move.py resume path called _move_gate -> gate_for(load_settings) after the switch; the unit test and the scenario enshrined it.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T18:35:47+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · migrate-branch asked about a product-branch push when only quiet's fr was pending (phase 1)

drift.py _into_outside approved the gate before push_product_branch(code=False), which pushes only fr (never gated).

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T18:35:47+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The move passed no may=, so the one question named only the first of several asking pushes (phase 1)

A stealth-to-repo move pushes the copy branch and the removal branch.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T18:35:47+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · The scenario's resume step flipped to auto, so it proved nothing about ask surviving a re-run (phase 1)

push-settings-gate.sh passed with or without the gate on the re-run.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-01T18:35:47+00:00 phase=1 -->
### p1-review · review · phase 1 review: 4 findings, all in scope, all fixed (phase 1)

Independent reviewer over the phase diff (writer gate, placement move, migrate-branch, scenario). It confirmed the implementer's p1-resumed-move-reads-quiet-settings (= p1-r1) and found p1-r2..r4. No product push in move.py or drift.py escapes the gate; auto is unchanged; refusals leave the move resumable; writer.py imports no typer or fr.commands.

<!-- fr:journal kind=finding scope=plan id=p1-resumed-move-reads-quiet-settings-resolved created=2026-12-01T18:35:47+00:00 phase=1 state=fixed resolves=p1-resumed-move-reads-quiet-settings -->
### p1-resumed-move-reads-quiet-settings-resolved · finding [fixed] · resolves p1-resumed-move-reads-quiet-settings: a repo-to-quiet move refused under git.push: ask resumes without asking: the re-run reads quiet's settings (phase 1)

The move keeps the git modes it read at its start in its state file (ctx.state['git']); a resumed move rebuilds the gate from them, falling back to a fresh read only for a state file an older fr wrote. Tests: test_a_move_reads_the_settings_once_and_resumes_after_a_refusal, test_a_state_file_without_kept_modes_reads_the_settings.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T18:35:47+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A resumed repo-to-quiet move rebuilds its gate from post-switch quiet settings, so a declined ask stops asking (phase 1)

Same fix as p1-resumed-move-reads-quiet-settings (commit b0d3a02e5); the resume unit test now asserts the re-run is refused again with no terminal and asks once at one.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T18:35:47+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: migrate-branch asked about a product-branch push when only quiet's fr was pending (phase 1)

_into_outside approves only when code is true, as _into_repo does. Test: test_an_fr_only_push_into_quiet_never_asks.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T18:35:47+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The move passed no may=, so the one question named only the first of several asking pushes (phase 1)

_push_product passes may= with every product branch the move may push (_product_pushes). Test: test_the_one_question_names_every_product_push_of_the_move.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T18:35:47+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: The scenario's resume step flipped to auto, so it proved nothing about ask surviving a re-run (phase 1)

The scenario's re-run now stays under ask with no terminal and must be refused again, removal branch still off origin. Stealth and migrate-branch are covered by unit tests (they need a tracking repo or a drifted workspace and a tty respectively).

<!-- fr:journal kind=decision scope=plan id=p2-adopt-closeout-ask-before-any-write created=2026-12-01T19:15:52+00:00 phase=2 -->
### p2-adopt-closeout-ask-before-any-write · decision · adopt and closeout ask once before their first write, not inside the publish step (phase 2)

`adopt_batch` calls `gate.approve` with the planned publish and PR right after the
`--yes` check, before the rename and every other step, so a refusal is exit 2 with
nothing written (inside the step it would be the step runner's exit-1 stop report).
The gate reaches adopt as a new `DriverPorts.remote_gate` port
(`triage_batch_cmd._remote_gate`, which turns a SettingsError into the verb's refusal).
The closeout verb approves before it saves its marker or cuts its worktree, and also
hands the gate to `batch_closeout.execute(gate=...)`, which approves before
`tree.push`; the driver passes none. triage_batch_cmd.py is at 2969 of its 2972 budget.

<!-- fr:journal kind=decision scope=plan id=p2-debt-sweep-reads-pr-before-push created=2026-12-01T19:15:52+00:00 phase=2 -->
### p2-debt-sweep-reads-pr-before-push · decision · archive-pr reads the open PR before the push and hands it to _open_or_refresh (phase 2)

`_open_or_refresh` takes the `existing` PR read before the push (keyword), so the
gate's decision (ask about a PR creation only when none exists) and the create/refresh
choice read the same answer. Four direct calls in test_ci_request_call_sites.py pass it.

<!-- fr:journal kind=discovery scope=plan id=p2-click-exit-is-a-runtimeerror created=2026-12-01T19:15:52+00:00 phase=2 -->
### p2-click-exit-is-a-runtimeerror · discovery · typer.Exit is a RuntimeError, so archive-pr's except RuntimeError turned the gate's exit 2 into exit 1 (phase 2)

click's `Exit` subclasses RuntimeError. archive-pr's sweep body catches RuntimeError
for git failures, so a `typer.Exit(2)` raised inside it surfaced as exit 1. An
`except typer.Exit: raise` ahead of it keeps the declined answer's exit 2.

<!-- fr:journal kind=decision scope=plan id=p2-ops-gate-remote-field created=2026-12-01T19:15:52+00:00 phase=2 -->
### p2-ops-gate-remote-field · decision · the ops Gate carries an optional remote gate; its refusal is a code-2 StageFailed the publish wrappers let through (phase 2)

`Gate.remote: RemoteWriteGate | None = None` (None asks nothing, as before);
`Gate.approve_remote` declares the ops-branch push and the housekeeping PR. `publish`,
`push_branch`, `finish`, the refresh merge and `archive_and_publish` re-raise its
StageFailed instead of rewording it. `ops_gate_cmd._remote_gate(root, prompt)` builds
it from the base checkout's settings and the prompt the Gate already holds; tester_cmd
imports the same helper.

<!-- fr:journal kind=discovery scope=plan id=p2-docs-check-pages created=2026-12-01T19:15:52+00:00 phase=2 -->
### p2-docs-check-pages · discovery · fr docs check also flagged five pages beyond the two R10 names (phase 2)

fr-devops-gate.md, ops.md, tester-gate.md and fr-triage.md now say that the walkers and
adopt/closeout ask under git.push/git.pr ask; fr-wave-driver.md,
herdr-control-sessions.md and reference/cli.md got a reviewed stamp only. Phase 3
changes the driver and should revisit fr-wave-driver.md.

<!-- fr:journal kind=discovery scope=plan id=p2-fast-tier-not-finished created=2026-12-01T19:15:52+00:00 phase=2 -->
### p2-fast-tier-not-finished · discovery · the --fr-scope fast tier selects nearly the whole suite on this branch and was stopped at 3% (phase 2)

`uv run pytest --fr-scope origin/main -n 2 -q --no-cov` reached 3% in about 20 minutes
with no failure on a host at load ~37 (the settings model and the docs pages put most
tests in scope), so it was stopped. The targeted runs, all green after the last code
change: `-k "adopt or closeout or driver_ports or layering or module_budget or
forge_writes or product_push"` (824), the debt tests (325), `-k "ops_gate or tester or
ops_refresh or import_direction ..."` (496) and `-k settings` (263). CI is the suite
evidence (`tests: ci`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-01T19:15:52+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

one helper (_approve_sweep) and a pass-through existing PR read; ruff and mypy clean, nothing duplicated to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-01T19:15:52+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

approve_remote is the one approval helper the three publish sites share; the StageFailed pass-throughs are the minimal change

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-01T19:15:52+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

help text, docs and a status move: no production code to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-01T19:19:23+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · ops gate refusal says nothing was pushed or opened even when a git.pr-only decline follows the ops-branch pushes (phase 2)

ops/gate.py approve_remote appended a fixed suffix; under push auto and pr ask the first asking write is the housekeeping PR, after the pushes.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-01T19:19:23+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · closeout asks before it knows a push will happen (phase 2)

triage_batch_cmd.py approves before the worktree steps; when every member is held or squash_all returns None, the operator is asked about a push that does not happen.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-01T19:19:23+00:00 phase=3 state=open review_scope=out -->
### p2-r3 · finding [open] (reviewer: out of scope) · help text and explainers say the driver holds a repo under ask before the driver code does (phase 3)

settings/model.py, 01-fr-goal.md, fr-debugging.md state R8 behaviour; wave_driver_export.py and the queue are ungated until phase 3.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-01T19:19:23+00:00 phase=2 -->
### p2-review · review · phase 2 review: 3 findings (2 in, 1 out); 1 fixed, 2 refuted (phase 2)

Independent reviewer traced every push and PR creation of batch adopt, batch closeout, debt archive-pr, the ops gate (incl. refresh.py) and the tester gate: all pass the gate before the write; auto unchanged; the driver path (no gate) unchanged; fr/triage imports no command module or typer.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-01T19:19:23+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: ops gate refusal says nothing was pushed or opened even when a git.pr-only decline follows the ops-branch pushes (phase 2)

The refusal names what was done by the write kind: a PR refusal says the ops-branch pushes stand and no PR was opened; a push refusal says the branch was not pushed and no PR opened. Tests test_a_declined_pr_says_the_pushes_stand, test_a_declined_push_says_nothing_was_pushed.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-01T19:19:23+00:00 phase=2 state=refuted resolves=p2-r2 -->
### p2-r2-resolved · finding [refuted] · resolves p2-r2: closeout asks before it knows a push will happen (phase 2)

Deliberate: the closeout verb asks before its first side effect (the marker, the worktree), so a refusal or a missing terminal leaves nothing half-done; gating only inside execute would refuse after the marker is saved. The cost is one question in the rare case every member is held or nothing is committed. execute's own approve is a backstop for a caller that passes a gate without the early ask, and a no-op once approved.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-01T19:19:23+00:00 phase=2 state=refuted resolves=p2-r3 -->
### p2-r3-resolved · finding [refuted] · resolves p2-r3: help text and explainers say the driver holds a repo under ask before the driver code does (phase 2)

R8 (the driver holding a repo under ask) is phase 3 of this same plan and PR; the words ship only with the code. Phase 3's review re-reads them against the driver it builds.

<!-- fr:journal kind=decision scope=plan id=p3-unreadable-settings-hold created=2026-12-01T19:46:02+00:00 phase=3 -->
### p3-unreadable-settings-hold · decision · refuse_unattended_under_ask fails closed on settings fr cannot read (phase 3)

A SettingsError from `load_settings` is a reason, not None: settings fr cannot read may
say `ask`, and the driver cannot ask. Under auto (readable settings) nothing changes.
The driver reads it once per repo per pass (`WaveDriver.unattended_hold`, cache
`_under_ask`, reset with `_ctx_held`), from `self.checkout(repo).path`, the clone it
pushes from.

<!-- fr:journal kind=decision scope=plan id=p3-hold-sites created=2026-12-01T19:46:02+00:00 phase=3 -->
### p3-hold-sites · decision · the queue hold is the last check of _queue_refusal; close-outs and export hold before any write (phase 3)

`_queue_refusal` returns `queue_refusal(...) or self.unattended_hold(repo)`, so a repo
another rule already refuses opens no checkout it did not open before; `_queue_gate`
(drive and `batch merge`), the resume pass and operator entries all read it. The
collected close-out returns `close-out held: <reason>` before its fast-forward (left
owed); the single `_close_out` holds only its dispatch (a recorded live tab is no
write). `_export` counts the hold as an export refusal, so the pass prints it as a warn
and counts it blocked, and pushes nothing. The archive-conflict hand-back is a session
message, not a push, and is not held. No new DriverPorts field: wave_driver_* calls
`fr.git_policy.writer` directly (no command import), so triage_batch_cmd.py is untouched.

<!-- fr:journal kind=decision scope=plan id=p3-method-sites-calls-only created=2026-12-01T19:46:02+00:00 phase=3 -->
### p3-method-sites-calls-only · decision · the shared-site caller scan reads calls only for a method site (phase 3)

For a module-level function the tripwire counts every ast.Name or ast.Attribute
reference (so `open_pr = _forge_open_pr` counts). For a method site (`Class.method`)
it counts only calls of `.method(`: the bare-attribute reading of `push` matched 15
functions (`settings.git.push`, `git.push` help...). A method bound without a call is
the one reference this misses; the test docstring says so. `Gate.publish` is declared
a caller of `Worktree.push` (terminal-ask): it calls `.push` on its ops tree, which a
name reading cannot tell apart, and it approves first either way.

<!-- fr:journal kind=decision scope=plan id=p3-gitseam-primitives-shared created=2026-12-01T19:46:02+00:00 phase=3 -->
### p3-gitseam-primitives-shared · decision · the gitseam push primitives are shared sites even with one caller (phase 3)

`Checkout.publish_branch` (adopt only) and `Checkout.push_leased` (the queue only) are
`shared` with their callers listed, so a new caller of a primitive fails the tripwire
until its posture is declared. `push_product_branch`, `archive_and_publish` and
`Worktree.push` are shared as spec §G says. The old QUEUE_LEASED_PUSH_CALLERS pin stays.

<!-- fr:journal kind=finding scope=plan id=p3-board-does-not-show-ask-hold created=2026-12-01T19:46:02+00:00 phase=3 state=open review_scope=out -->
### p3-board-does-not-show-ask-hold · finding [open] (reviewer: out of scope) · the board's readiness verdict does not know a repo is held under ask (phase 3)

`fr.triage.wave_queue.queue_held_reason` (the board's and readiness's reading) reads
only `queue.ci`, another scope's hold and a halt. A repo the driver holds under
`git.push: ask` still shows its batches as merging next on the board; the driver's own
pass output says `queue-held` with the reason. R8 asks only the driver to report it.

<!-- fr:journal kind=discovery scope=plan id=p3-fast-tier-not-finished created=2026-12-01T19:46:02+00:00 phase=3 -->
### p3-fast-tier-not-finished · discovery · the --fr-scope fast tier reached 3% in about 17 minutes and was stopped (phase 3)

`uv run pytest --fr-scope origin/main -n 2 -q --no-cov` (host load ~26-42) reached 3%
with no failure after the last code commit and was stopped; CI is the suite evidence
(`tests: ci`). Targeted runs, green after the code changes: `-k "driver or queue or
settings_check or layering or module_budget or drive or export or closeout"` (2102
passed), and the driver push gate, posture tripwire, settings check/stealth, layering
and module budget files (86 passed, after the last code edit). ruff, ruff format and
mypy clean; `fr docs check` current.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-01T19:46:02+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

one reader (refuse_unattended_under_ask) and one per-pass driver method (unattended_hold) that the four sites share; ruff and mypy clean, nothing duplicated to fold

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · The tripwire never checks that a posture is true (phase 3)

No approval-reference check per site; a shared caller's declared kind was not matched to its own entry.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · The driver's first per-pass settings read preceded the fetch, so a flip to ask landed one pass late (phase 3)

wave_driver_queue.py _queue_refusal before _fetched_reader; _queue_resume; _collected_close_out held before fast_forward.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · Registry silent that Gate.publish/finish push the artifact branch ungated under quiet/stealth (phase 3)

sites.py Gate.publish entry; main's push_placement path.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · QUEUE_LEASED_PUSH_CALLERS duplicated the registry (phase 3)

Spec §G: one list.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · Help and docs said the driver pushes nothing; git.push help said configuration changes ask under it (phase 3)

The driver still pushes its lease and state ref; config changes ask only under git.pr.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · No test for the per-batch close-out hold or the foreground batch merge end to end (phase 3)

wave_driver_queue.py per-batch _close_out hold; WaveDriver.queue_only.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=out -->
### p3-r7 · finding [open] (reviewer: out of scope) · fr settings check's driven-triage conflict keys only on git.push, silent for git.pr: ask alone (phase 3)

settings/check.py _driven_triage returns () unless git.push is ask; the driver holds on either.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-12-01T20:24:10+00:00 phase=3 state=open review_scope=out -->
### p3-r8 · finding [open] (reviewer: out of scope) · batch_closeout.execute(gate=None) and Gate.remote=None default to no ask (phase 3)

Optional gate parameters fail open for a caller that passes none; the operator commands pass one and the driver is held by unattended_hold.

<!-- fr:journal kind=review scope=plan id=p3-review created=2026-12-01T20:24:10+00:00 phase=3 -->
### p3-review · review · phase 3 review: 8 findings (6 in, 2 out); 6 fixed (phase 3)

Independent reviewer traced every driver write path (queue resume, snapshot, _queue_gate incl. batch merge, executor, collected and per-batch close-outs, export at the merge resolution) and the registry against the code incl. main's push_placement. R8 held on every path; the registry was true as written. In-scope gaps were the tripwire's truth check, the pre-fetch settings read, a registry note, a duplicate list, two overclaims and missing tests; all fixed (068c43448, 4ca57576e, e30b15e9b, 4eb0f18f4, 9a05527d1, 1048cf352, 9121d5e51).

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: The tripwire never checks that a posture is true (phase 3)

Tripwire asserts each terminal-ask/run-ask/unattended-refused body names its approval call (or a same-module helper that does, or is reached only through a GUARDED_BY function), and a shared caller's kind equals its own entry; self-tests show each check failing. Commits 068c43448, 4ca57576e.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: The driver's first per-pass settings read preceded the fetch, so a flip to ask landed one pass late (phase 3)

unattended_hold makes the pass's one fetch of the repo before reading its settings; test_a_repo_switched_to_ask_between_passes_is_held_the_very_next_pass. Commit e30b15e9b.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: Registry silent that Gate.publish/finish push the artifact branch ungated under quiet/stealth (phase 3)

Registry notes on Gate.publish (and finish) and OpsWorkspace.push. Commit 4eb0f18f4.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: QUEUE_LEASED_PUSH_CALLERS duplicated the registry (phase 3)

push_leased callers derived from WRITE_SITES; atomic= checks kept. Commit 9a05527d1.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: Help and docs said the driver pushes nothing; git.push help said configuration changes ask under it (phase 3)

Help and the three explainers say the driver pushes no branch and opens no PR in that repo (its own lease and state ref still move); config changes ask under git.pr only. Commit 1048cf352.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: No test for the per-batch close-out hold or the foreground batch merge end to end (phase 3)

Per-batch close-out hold tests and test_batch_merge_holds_a_repo_under_ask_end_to_end (the real command). Commit 9121d5e51.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=open resolves=p3-r7 out_of_scope=true -->
### p3-r7-resolved · finding [out-of-scope] · resolves p3-r7: fr settings check's driven-triage conflict keys only on git.push, silent for git.pr: ask alone (phase 3)

The settings rule predates this change and the spec extends it only with queue; the driver itself now holds under either setting, so the rule is advisory. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=open resolves=p3-r8 out_of_scope=true -->
### p3-r8-resolved · finding [out-of-scope] · resolves p3-r8: batch_closeout.execute(gate=None) and Gate.remote=None default to no ask (phase 3)

Every operator-typed caller passes a gate and the driver is held by unattended_hold; making the parameters required is a type-level hardening beyond R5-R7. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=p3-board-does-not-show-ask-hold-resolved created=2026-12-01T20:24:10+00:00 phase=3 state=open resolves=p3-board-does-not-show-ask-hold out_of_scope=true -->
### p3-board-does-not-show-ask-hold-resolved · finding [out-of-scope] · resolves p3-board-does-not-show-ask-hold: the board's readiness verdict does not know a repo is held under ask (phase 3)

The board's readiness view predates this change; the driver reports the hold in its pass output. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · Pages said the ops/tester gate asks before its first push; under git.pr ask alone it asks at the PR, after the pushes

fr-devops-gate.md, ops.md, tester-gate.md, 01-fr-goal.md vs ops/gate.py publish/archive_and_publish.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-debugging.md said all seven commands refuse with no terminal; debt archive-pr skips and exits 0

debt_cmd.py _approve_sweep on_no_terminal=skip.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · git.pr help listed placement move and migrate-branch, which open no PR

settings/model.py Git.pr description.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr settings check flagged only git.push ask with driven triage, though the driver holds under git.pr ask too

settings/check.py _driven_triage.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · A resumed placement move trusted the git modes and from saved in the untracked move state file

Editing fr-placement-move.json could make a resumed move push unasked.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-01T20:50:30+00:00 state=open review_scope=out -->
### l-security-r2 · finding [open] (reviewer: out of scope) · Any process that supplies a pty can answer the terminal question

is_interactive plus /dev/tty stops a careless agent, not a determined one; TtyPrompt predates this change (fr ops apply uses it).

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-01T20:50:30+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · batch adopt --yes still deletes the old remote branch and supersedes PRs without asking under ask

Forge writes outside git.push/git.pr (same as s-r1-11).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The posture tripwire passed a write-before-approve, a conditional approval and an attribute-only reference

_true_in_body checked only that a name appears; the same-module helper rule widened it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Command tests' settings fakes ignored the path they were given

lambda _root: fakes in adopt, closeout, debt, ops/tester gate, migrate-branch tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · No test that an unreadable settings file refuses each typed command with nothing written

SettingsError paths in adopt, closeout, debt, ops/tester gate, move, migrate-branch.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The scenario header promised an auto completion the script does not run

tests/scenarios/push-settings-gate.sh.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · No adopt test with git.pr ask alone and a fresh publish

The case where adopt wrote nothing could become false.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-01T20:50:30+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · RemoteWriteGate's remembered skip and a second approve after a decline were untested

writer.py approve.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-01T20:50:30+00:00 -->
### lens-review · review · lens review (docs-accuracy, security, tests): 13 findings, 11 in scope (all fixed), 2 out of scope

One dispatched reviewer per lens over the whole feature diff and the shape file; no shape contradiction. Security confirmed settings come from committed refs, the question goes to /dev/tty and fails closed, every approval precedes its write, stealth paths push no product branch, and the driver holds fail-closed. Fixes: 564872936, 76ce98d6a, 00bc982bd, 57e8be868, 13de47e8e, deaa059c7, 0712c90e5, cfeae22ad, 637d74eb9, 7e97cb706, c56e9c5f5, 0e2fce7e8 (the last also fixed a real bug: a declined gate could be approved by a second question).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: Pages said the ops/tester gate asks before its first push; under git.pr ask alone it asks at the PR, after the pushes

Five pages say the gate asks before its first write whose setting is ask (the PR, after the pushes, under git.pr ask alone). 564872936.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-debugging.md said all seven commands refuse with no terminal; debt archive-pr skips and exits 0

fr-debugging.md: six refuse, debt archive-pr skips and exits 0. 564872936.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: git.pr help listed placement move and migrate-branch, which open no PR

Placement commands removed from the git.pr help; test_the_placement_commands_ask_under_git_push_only. 76ce98d6a.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr settings check flagged only git.push ask with driven triage, though the driver holds under git.pr ask too

The driven-triage rule fires on either setting and names it; test_either_asking_setting_with_a_driven_triage_scope_is_refused. 00bc982bd, 57e8be868, 13de47e8e.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: A resumed placement move trusted the git modes and from saved in the untracked move state file

A resume takes the stricter of saved and current modes (ask wins), forces ask when the saved from, the current placement or --to is stealth, and treats an unreadable placement as stealth. Four resume tests. deaa059c7.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-01T20:50:30+00:00 state=open resolves=l-security-r2 out_of_scope=true -->
### l-security-r2-resolved · finding [out-of-scope] · resolves l-security-r2: Any process that supplies a pty can answer the terminal question

TtyPrompt and its pty limit predate this change (fr ops apply relies on it); closing it needs an approval channel an agent cannot drive at all, a design of its own. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-01T20:50:30+00:00 state=open resolves=l-security-r3 out_of_scope=true -->
### l-security-r3-resolved · finding [out-of-scope] · resolves l-security-r3: batch adopt --yes still deletes the old remote branch and supersedes PRs without asking under ask

Branch deletes and PR supersede/close are forge writes git.push/git.pr do not govern; the spec's Out of scope names them. Filed at deliver.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The posture tripwire passed a write-before-approve, a conditional approval and an attribute-only reference

The tripwire requires an approval CALL before the first write; conditional approvals only via the CONDITIONAL_APPROVAL allowlist (batch_closeout.execute, whose callers always pass a gate: test_a_conditional_approval_is_always_given_its_gate); 8 synthetic self-test cases fail on the old checker. 0712c90e5, cfeae22ad.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Command tests' settings fakes ignored the path they were given

Fakes record the root; each command's asking test asserts the read root is the checkout it writes to. 637d74eb9, 7e97cb706.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: No test that an unreadable settings file refuses each typed command with nothing written

One unreadable-settings test per command, each exit 2 with nothing pushed or opened. 637d74eb9, 7e97cb706.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The scenario header promised an auto completion the script does not run

Header matches the script; the yes and auto paths are unit-tested. c56e9c5f5.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: No adopt test with git.pr ask alone and a fresh publish

test_pr_ask_alone_refuses_before_the_publish. 637d74eb9.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-01T20:50:30+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: RemoteWriteGate's remembered skip and a second approve after a decline were untested

Gate keeps its refusal: a second approve after a decline or a no-terminal refusal raises again without asking (both tests failed before); a second approve after a skip returns the same skip. 0e2fce7e8.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved-2 created=2026-12-01T20:56:25+00:00 state=fixed resolves=p3-r7 answered_by=operator -->
### p3-r7-resolved-2 · finding [fixed] · resolves p3-r7: fr settings check's driven-triage conflict keys only on git.push, silent for git.pr: ask alone

Operator decided to record it fixed: the lens review's l-docs-accuracy-r4 commits (00bc982bd, 57e8be868, 13de47e8e) make the driven-triage rule fire on either git.push or git.pr ask, with tests.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved-2 created=2026-12-01T20:56:58+00:00 phase=3 state=open resolves=p3-r8 tracked_by=https://github.com/derio-net/super-fr/issues/1899 -->
### p3-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1899] · resolves p3-r8: batch_closeout.execute(gate=None) and Gate.remote=None default to no ask (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1899.

<!-- fr:journal kind=finding scope=plan id=p3-board-does-not-show-ask-hold-resolved-2 created=2026-12-01T20:57:07+00:00 phase=3 state=open resolves=p3-board-does-not-show-ask-hold tracked_by=https://github.com/derio-net/super-fr/issues/1900 -->
### p3-board-does-not-show-ask-hold-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1900] · resolves p3-board-does-not-show-ask-hold: the board's readiness verdict does not know a repo is held under ask (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1900.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved-2 created=2026-12-01T20:57:15+00:00 state=open resolves=l-security-r2 tracked_by=https://github.com/derio-net/super-fr/issues/1901 -->
### l-security-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1901] · resolves l-security-r2: Any process that supplies a pty can answer the terminal question

Filed at deliver as https://github.com/derio-net/super-fr/issues/1901.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved-2 created=2026-12-01T20:57:17+00:00 state=open resolves=l-security-r3 tracked_by=https://github.com/derio-net/super-fr/issues/1898 -->
### l-security-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1898] · resolves l-security-r3: batch adopt --yes still deletes the old remote branch and supersedes PRs without asking under ask

Same gap as s-r1-11 (batch adopt's branch delete and PR supersede/close sit outside git.push/git.pr), tracked there.
