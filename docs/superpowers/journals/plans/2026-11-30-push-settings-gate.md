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
