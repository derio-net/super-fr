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
