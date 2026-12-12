<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-quiet-tests-ci

<!-- fr:journal kind=repro scope=debug id=repro-batch created=2026-12-12T21:13:22+00:00 -->
### repro-batch · repro · What each of the four issues still does on main at v9.2.1

Checked on ba91a34ec (9.2.1).
- #1993: both named tests pass, on the host whose quiet worktrees exist (234 passed over the five files of this batch).
- #1965: the idle guard's child fr, started with no FR_* variable at all, reads version 9.2.1 and transition.refusing() True.
- #1966: true. The validator test asserts exit 0 and the absence of a branch and a worktree; a child fr that crashes gives the same three answers.
- #1974: true. PR #1754 is red on docs-check and two test shards; no hand edit has been pushed to it.

<!-- fr:journal kind=ruled-out scope=debug id=ro-1993-subprocess created=2026-12-12T21:13:35+00:00 -->
### ro-1993-subprocess · ruled-out · #1993: a test that starts fr as a subprocess in this checkout still makes the fr worktree

Refuted. c108738ae moved the 13 in-process tests out of the checkout and tests/conftest.py refuses any other that tries. That guard does not reach a subprocess, so the two tests that start the real fr in the checkout were run in a fresh clone with no fr worktree: 'fr skills' and 'fr --help' leave 'git worktree list' at one entry and no local fr branch. Nothing is left of #1993.

<!-- fr:journal kind=ruled-out scope=debug id=ro-1965 created=2026-12-12T21:13:46+00:00 -->
### ro-1965 · ruled-out · #1965: the idle-guard tests still run the pre-9.2 side

Refuted. fr.config.transition.refusing() ends the transition by fr's own version from 9.2 on, so the stripped FR_OLD_PATHS changes nothing: the child is past the gate with an empty environment. The issue predicted this (the blind spot closes once fr itself is 9.2). No change is needed; gh#1796 removes the flag.

<!-- fr:journal kind=root-cause scope=debug id=rc-1974 created=2026-12-12T21:13:59+00:00 -->
### rc-1974 · root-cause · #1974: a pin sits in places Dependabot does not update

Dependabot updates .github/workflows only (directory: /). The same pin is also held by: ACTION_PINS in fr/acceptance/scaffold.py, scripts/workflows/fr-config-change.yml, the two github-actions goldens of the scaffold, and a CHECKOUT constant in tests/unit/test_pages_workflow.py. The issue does not name the goldens (they fail once the scaffold pin is fixed) or the constant (it fails on the next actions/checkout bump). Apart from the copies, docs-check reads a pin bump of a covered workflow as a change its page must describe, and a pin moved inside packages/fr/src would owe a change fragment, which Dependabot cannot write.

<!-- fr:journal kind=root-cause scope=debug id=rc-1966 created=2026-12-12T21:14:15+00:00 -->
### rc-1966 · root-cause · #1966: the validator hides a failed fr, and the test reads only the validator

validate-plans.sh falls back to the repo literals on every fr failure that is not a placement refusal, and exits 0. The test asserts what did not happen (no branch, no worktree), which a child that never answered satisfies too.

<!-- fr:journal kind=finding scope=debug id=fix-1974 created=2026-12-12T21:27:36+00:00 state=fixed review_scope=in -->
### fix-1974 · finding [fixed] (reviewer: in scope) · #1974: a Dependabot pin bump passes CI with no hand edit

- `.github/dependabot.yml` names three directories in one group: the workflows, `scripts/workflows` and the new `fr/acceptance/action-pins`. Dependabot's source (`compile_all_dependency_changes_for_directories`) merges a group's directories into one pull request.
- The scaffold's GitHub pins moved from `scaffold.py` to a workflow-shaped file there; `ACTION_PINS` reads it. The goldens say `@<own pin>` and the pages test names no SHA.
- `fr docs check` drops a YAML file where only action pins moved (same action, full SHA before and after). `check-change-fragment.py` exempts that one pin file.
- Tripwire: `test_a_pin_of_our_own_ci_sits_only_where_dependabot_updates_it` fails a copy anywhere else.
- Proof: in a clone, all 89 pins of the three directories were bumped in one commit on top of the fix: `fr docs check` 0, the fragment gate 0, 3098 nearest tests passed. Not proven here: Dependabot itself opening such a pull request, which needs the config on main.

<!-- fr:journal kind=finding scope=debug id=fix-1966 created=2026-12-12T21:27:36+00:00 state=fixed review_scope=in -->
### fix-1966 · finding [fixed] (reviewer: in scope) · #1966: the quiet validator test reads fr's own answer

The test asks fr through a recorder and asserts that it ran once, exited 0, said FR_PLACEMENT=quiet and gave the feature root's plans directory. With fr replaced by `false` the test fails on the exit code; before, it passed.

<!-- fr:journal kind=root-cause scope=debug id=rc-1993 created=2026-12-12T21:49:42+00:00 -->
### rc-1993 · root-cause · #1993 was not solved: four more tests run fr in this checkout, and only main shows it

Corrects ro-1993-subprocess, which wrongly said nothing was left: it looked only at the two named tests and two subprocess calls. CI on main is red at ba91a34ec (run 49025982034) on four tests that invoke fr in process from this repo's checkout. A pull request's CI checks out a detached HEAD, where commands.common._layout_space reads a copy of origin/fr instead of making the worktree, so the tests pass there and the conftest guard never fires.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · #1993 is not solved: four more tests run fr in this checkout and fail on main only

Main's last three CI runs were red on them; a pull request's detached HEAD hid it.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-12T22:23:34+00:00 state=open review_scope=out -->
### d-r2 · finding [open] (reviewer: out of scope) · Under quiet, CI's docs-check finds no .fr/docs.yaml and passes with nothing to check

load_config read only the fr-config worktree, which a CI checkout does not have. Every run since the cut-over printed `no .fr/docs.yaml, nothing to check`. Fixed on this branch, because the #1974 fix means nothing while the job checks nothing.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · The pin rule accepts a called workflow's new SHA as a mere pin bump

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Common pin spellings (quotes, tool comments, pre-releases) are not recognised

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · The pin tripwire fails a Gitea pin set by hand when it equals one of our CI's

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · A changed submodule named *.yml makes fr docs check exit 2

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · A called workflow under .gitea or .forgejo still passes as a pin bump

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · A shallow checkout of a quiet repo still passes with nothing to check, and the page says it cannot

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-12T22:23:34+00:00 state=open review_scope=out -->
### d-r9 · finding [open] (reviewer: out of scope) · fr reads .fr/lenses.yaml and .fr/debt.yaml as absent when the fr-config worktree is missing

lenses/resolve.py load_config and debt/engine.py load_stale_days read the worktree path only, so a fresh clone or CI silently uses the shipped defaults: in a clone with origin/fr-config fetched, `fr lenses list` shows the four shipped lenses and not this repo's docs-accuracy. A lens a path rule requires still fails closed. Fix: move the read docs/load.py now does (the worktree when present, else the fetched branch) into ConfigSpace and use it in all three readers.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · A full clone of one branch of a quiet repo still passes with nothing to check, and the page and error say full history is enough

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-12T22:23:34+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · The page says a repo with no .fr/docs.yaml always exits 0, but a shallow clone now exits 2

<!-- fr:journal kind=review scope=debug id=review-batch created=2026-12-12T22:23:34+00:00 -->
### review-batch · review · Adversarial review of the batch, three passes: eleven findings, nine in scope

One reviewer. Pass 1 raised d-r1 to d-r6 and refuted this session's claim that #1996 had solved #1993. Pass 2 confirmed those fixes and raised d-r7 to d-r9. Pass 3 confirmed the fixes of d-r7 and d-r8 and raised d-r10 and d-r11, both low, fixed by wording and not read again by the reviewer.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: #1993 is not solved: four more tests run fr in this checkout and fail on main only

The four tests run in a tmp directory, and the conftest guard also fires on a command's layout read, so a detached checkout fails them too (shown: 4 failed there with the old tests).

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: The pin rule accepts a called workflow's new SHA as a mere pin bump

A target that names a workflow file is never a pin bump (test_the_spellings_that_are_not_only_a_pin).

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Common pin spellings (quotes, tool comments, pre-releases) are not recognised

Matching quotes are accepted and comments are compared with versions masked (test_the_spellings_pin_tools_write_are_pins).

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: The pin tripwire fails a Gitea pin set by hand when it equals one of our CI's

The hand-set Gitea pins of ACTION_PINS are left out of the searched set.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: A changed submodule named *.yml makes fr docs check exit 2

No text to compare is a change, not an error (test_a_moved_submodule_named_like_yaml_is_a_change).

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: A called workflow under .gitea or .forgejo still passes as a pin bump

Any target ending in .yml or .yaml is a called workflow, whatever its directory.

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: A shallow checkout of a quiet repo still passes with nothing to check, and the page says it cannot

With no config found, an explicit --base is resolved first and a shallow clone without the configuration branch exits 2; the page says what the checkout must hold.

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: A full clone of one branch of a quiet repo still passes with nothing to check, and the page and error say full history is enough

Wording, not behaviour: the page and the error now name the branch to fetch and say a one-branch clone passes without it. fr cannot tell such a clone from a repo with no pages.

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-12T22:23:34+00:00 state=fixed resolves=d-r11 -->
### d-r11-resolved · finding [fixed] · resolves d-r11: The page says a repo with no .fr/docs.yaml always exits 0, but a shallow clone now exits 2

The page says a shallow clone exits 2 because it cannot tell.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-12T22:23:34+00:00 state=open resolves=d-r2 out_of_scope=true -->
### d-r2-resolved · finding [out-of-scope] · resolves d-r2: Under quiet, CI's docs-check finds no .fr/docs.yaml and passes with nothing to check

True, and caused by the move to quiet, not by this change. Fixed here all the same (load_config reads the fetched branch, tests/unit/test_docs_quiet_config.py); the filed issue is closed by this PR.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-12T22:23:34+00:00 state=open resolves=d-r9 out_of_scope=true -->
### d-r9-resolved · finding [out-of-scope] · resolves d-r9: fr reads .fr/lenses.yaml and .fr/debt.yaml as absent when the fr-config worktree is missing

True, and older than this change. Not fixed here: filed as its own issue.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved-2 created=2026-12-12T22:24:20+00:00 state=open resolves=d-r2 tracked_by=https://github.com/derio-net/super-fr/issues/2009 -->
### d-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2009] · resolves d-r2: Under quiet, CI's docs-check finds no .fr/docs.yaml and passes with nothing to check

Filed at deliver as https://github.com/derio-net/super-fr/issues/2009.

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved-2 created=2026-12-12T22:24:20+00:00 state=open resolves=d-r9 tracked_by=https://github.com/derio-net/super-fr/issues/2010 -->
### d-r9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2010] · resolves d-r9: fr reads .fr/lenses.yaml and .fr/debt.yaml as absent when the fr-config worktree is missing

Filed at deliver as https://github.com/derio-net/super-fr/issues/2010.
