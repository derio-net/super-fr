<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-run-state-ci-cost

<!-- fr:journal kind=discovery scope=plan id=p1-smoke-baseline created=2026-11-29T23:37:45+00:00 phase=1 -->
### p1-smoke-baseline · discovery · Baseline CI on PR #1807 was green before any ci.yml change (phase 1)

`gh pr checks 1807` before phase 1: every check passed or was skipped by its lane
(light), ci-ok passed in run https://github.com/derio-net/super-fr/actions/runs/46284349276/job/141418856432 .
`tests/unit/test_ci_lane.py` passed locally (100 tests).

<!-- fr:journal kind=discovery scope=plan id=p1-ruff-strips-except-tuple created=2026-11-29T23:37:45+00:00 phase=1 -->
### p1-ruff-strips-except-tuple · discovery · ruff format (target py314) unparenthesises `except A, B:`, which the runner's python3 cannot parse (phase 1)

`scripts/ci_lane.py` must parse as Python 3.10 (`test_the_script_parses_on_the_runners_older_python`),
but ruff's py314 target rewrites `except (A, B):` to the 3.14-only `except A, B:`. Each
except clause in the new code takes one class, as the existing `landed_lane` already does.

<!-- fr:journal kind=discovery scope=plan id=p1-pr-payload-captured created=2026-11-29T23:37:45+00:00 phase=1 -->
### p1-pr-payload-captured · discovery · The deferred-lane PR fixture is a capture of this repo's own draft PR (phase 1)

`tests/fixtures/ci_lane/pull_request_draft.json` is `gh api repos/derio-net/super-fr/pulls/1807`
projected with jq (2026-11-29, a same-repo draft with no labels); the labelled, fork and
ready cases derive from it by changing one field (fixture README says so).

<!-- fr:journal kind=discovery scope=plan id=p1-deferred-from-next-push created=2026-11-29T23:37:45+00:00 phase=1 -->
### p1-deferred-from-next-push · discovery · From the next push, PR #1807's own CI defers until it carries ci:run (phase 1)

PR #1807 is a same-repo draft without the `ci:run` label, so once this branch is pushed
its runs take the deferred lane and ci-ok does not pass. Expected: the phases use the
fast tier, and fr's request (phase 2/3) or the label lifts it. actionlint is not on PATH
here, so it was not run; the workflow-shape and hygiene tests pass.

<!-- fr:journal kind=discovery scope=plan id=p1-fast-tier created=2026-11-29T23:37:45+00:00 phase=1 -->
### p1-fast-tier · discovery · Fast tier: 3 failed, 10225 passed, 118 skipped (76 min on a loaded host); the 3 were exact pins, fixed (phase 1)

`uv run pytest --fr-scope origin/main -n 2 -q --no-cov` selected ~10k tests (the `.fr/`
change selects every own_artifacts test). Its three failures were exact-value pins this
phase moves on purpose: docs-check's and site-build's `if` (now also skip `deferred`) in
`test_docs_currency_flows.py` / `test_pages_workflow.py`, and `.fr/ci.yaml`'s whole
mapping in `test_run_ci_evidence.py` (now holds `request_label`). The pins were updated
in one test-only commit and those three files rerun green (68 passed); the whole fast
tier was not rerun after that commit (76 min). ruff check and ruff format over
packages/, tests/, scripts/ are clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-29T23:37:45+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

the fixture cases were already one parametrised (fixture, branch, expected) table; nothing else to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-29T23:37:45+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the lane constants already sit together (FULL, LIGHT, LANDED, DEFERRED); nothing moved

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-29T23:37:45+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the repeated `!= 'landed' && != 'deferred'` job conditions stay: GitHub expressions have no reuse, and the workflow-shape tests pin each one

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-29T23:40:01+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · LIGHT_SKIPPABLE omits defer, so ci-ok fails every light-lane run (phase 1)

`scripts/ci_lane.py` `LIGHT_SKIPPABLE` was `{plan, collect, test, split-check, coverage}`.
Phase 1 added `defer` to ci-ok's `needs`, and `defer` is skipped on every lane but
deferred, so the light verdict reported `did not run: defer` on every docs-only PR.
The verdict tests' `JOBS` lacked `defer`, so no test built that shape.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-29T23:40:01+00:00 phase=1 -->
### review-p1 · review · Phase 1 code review: one in-scope finding (p1-r1) (phase 1)

An independent reviewer read the spec (R1-R5, R16, R17), plan phase 1 and the changed
code. It confirmed the lane classification, the defer job, the deferred verdict, every
heavy job's deferred skip, Python 3.10 compatibility and the R1 tripwire. It raised
p1-r1. The orchestrator checked the fixture capture holds only derio-net names.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-29T23:40:01+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: LIGHT_SKIPPABLE omits defer, so ci-ok fails every light-lane run (phase 1)

`defer` added to `LIGHT_SKIPPABLE`; `JOBS` in tests/unit/test_ci_lane.py gains `defer`
(skipped in the full and light fixtures), plus
`test_the_light_lane_passes_with_defer_skipped` and
`test_the_verdict_fixtures_name_exactly_ci_oks_needs`, which reads ci-ok's needs from
ci.yml so the two cannot drift again.

<!-- fr:journal kind=decision scope=plan id=p2-bookkeeping-run-prefilter created=2026-11-30T04:59:27+00:00 phase=2 -->
### p2-bookkeeping-run-prefilter · decision · bookkeeping_run also requires the candidate run's own conclusion to be success (phase 2)

Beyond the plan's filters (path, PR number, head repository, not this run, ci-ok
success, full/light lane, equal tree), a candidate whose workflow run did not conclude
`success` is skipped before any jobs or annotations read. It is stricter (a run whose
ci-ok succeeded concludes success anyway) and saves two forge reads per deferred,
cancelled or failed run. The notices mapping is read lazily with `.get`, newest first,
so classify stops reading at the first trusted run.

<!-- fr:journal kind=decision scope=plan id=p2-record-warns-not-fails created=2026-11-30T04:59:27+00:00 phase=2 -->
### p2-record-warns-not-fails · decision · ci_lane.py record never fails ci-ok (phase 2)

An unknown lane or an unreadable commit prints a `::warning title=ci-lane::` line and
exits 0 instead of a notice. A run that records nothing is never trusted, so the next
push falls back to its diff lane; failing ci-ok over a missing record would turn a
bookkeeping gap into a red check. A record's notice is only ever trusted together with
a successful ci-ok, so a recorded lane whose verdict then fails is not trusted either.
A ci-lane annotation list with more than one notice, or none, is untrusted.

<!-- fr:journal kind=decision scope=plan id=p2-artifact-tests-in-other-lanes created=2026-11-30T04:59:27+00:00 phase=2 -->
### p2-artifact-tests-in-other-lanes · decision · how each lane treats artifact-tests (phase 2)

artifact-tests runs only in the bookkeeping lane (pinned for every lane x event).
full and landed accept it skipped or succeeded (any job may skip by its own
condition); light adds it to LIGHT_SKIPPABLE; deferred never passes; bookkeeping
requires it to succeed with classify, validate-artifacts, docs-check and site-build.
test_ci_lanes_workflow.py evaluates each job's `if` per lane and pins that full,
light, landed and deferred run exactly the jobs they ran before.

<!-- fr:journal kind=discovery scope=plan id=p2-fr-reads-the-marker-in-the-worktree created=2026-11-30T04:59:27+00:00 phase=2 -->
### p2-fr-reads-the-marker-in-the-worktree · discovery · fr.run.code_tree refuses a repo whose working tree holds an invalid .fr-isolation marker (phase 2)

`code_tree` calls `_artifact_prefixes` -> `outside_repo`, which reads a `.fr-isolation`
found at the toplevel for the placement and raises SettingsError on one it cannot
parse. The agreement test therefore commits the marker (so ls-tree sees it) and then
deletes it from the working tree. ci_lane.py mirrors the repo placement only (under
quiet fr leaves no prefix out); a repo whose CI runs ci_lane.py keeps its artifacts in
the product, which the module comment states.

<!-- fr:journal kind=discovery scope=plan id=p2-pull-requests-empty-after-merge created=2026-11-30T04:59:27+00:00 phase=2 -->
### p2-pull-requests-empty-after-merge · discovery · actions/runs lists a run's pull_requests only while the PR is open (phase 2)

Captured 2026-11-30: the runs of a merged PR (feat/batch-release-app-hardening-2) carry
`pull_requests: []`, while an open PR's (1811) carry its number. The bookkeeping lane
only ever looks up an open PR's own runs, so this does not bite, and an empty list
trusts nothing. The fixtures are captured from open PR 1811 (derio-net only); no
ci-lane notice existed yet, so the notice is derived from a captured ci-ok annotation
by changing level, title and message (README says so).

<!-- fr:journal kind=discovery scope=plan id=p2-acceptance-row-left-for-later created=2026-11-30T04:59:27+00:00 phase=2 -->
### p2-acceptance-row-left-for-later · discovery · row ci-bookkeeping-lane still reads not-implemented (phase 2)

The row is `verify: live`, and this step's record allows no `acceptance:` section, so
its unit levels (tests/unit/test_ci_lane_bookkeeping.py, test_ci_lanes_workflow.py)
and its move to walk-owed are left to the orchestrator or phase 3, like phase 1's rows.
The change fragment for the packages/fr docstring edit is phase 3's (03.yaml).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-30T04:59:27+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

code_tree is one ls-tree read, a filter and a hash that must stay byte-for-byte fr's; there was no second shape to merge

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-30T04:59:27+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

refactored: verdict's per-lane branches became one LANE_RULES table (lane -> required jobs, skippable set or any), which the fifth lane joined as a row

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-30T05:14:28+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · The trusted code tree was self-reported by the candidate run's own ci_lane.py (phase 2)

A doctored interim commit could print a later commit's tree in its ci-lane notice, so a later honest run trusted it and skipped the suite.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-30T05:14:28+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · ci-ok held checks: write, which a ::notice does not need and R17 forbids (phase 2)

The grant also reached setup-uv's default github-token.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-30T05:14:28+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · The 50-run cap counted every workflow's runs, not ci.yml's (phase 2)

actions/runs mixed acceptance-report runs in; R11 names the 50 newest ci.yml runs.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-30T05:14:28+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · head_ref went into the runs query unencoded (phase 2)

+, &, # and % in a branch name changed the query.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-11-30T05:14:28+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · ci_lane.code_tree and fr.run.code_tree differ for \r and non-UTF-8 paths (phase 2)

fr reads ls-tree with text=True (universal newlines, UTF-8); ci_lane hashed raw bytes.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-11-30T05:14:28+00:00 phase=3 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · The ci-lane notice round trip has never been captured live (phase 3)

The fixture notice is derived from a real annotation. A shape mismatch would silently disable the lane. Closed once phase 3's push (which adds ci:run) gives the PR a full run whose ci-ok notice can be captured.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-11-30T05:14:28+00:00 phase=2 -->
### review-p2 · review · Phase 2 code review: six in-scope findings (p2-r1..r6) (phase 2)

An independent reviewer (shell access, focused tests run) read the spec R11-R15, plan phase 2, the diff and fr.run.code_tree. It confirmed LANE_RULES leaves the other lanes unchanged, the if: expressions, the candidate filters, merge-tree consistency and 3.10 compatibility. p2-r6 needs a live run and is carried to phase 3.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-30T05:14:28+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: The trusted code tree was self-reported by the candidate run's own ci_lane.py (phase 2)

412cd0c7a: bookkeeping_run also requires code_tree(candidate head_sha) == code_tree(this PR head), both computed locally from shas GitHub reports (--head-sha from the event; missing commit fetched by sha; unreadable means no lane). Spec R11 and Design C amended. Test: test_a_notice_from_a_doctored_interim_commit_is_not_trusted and siblings.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-30T05:14:28+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: ci-ok held checks: write, which a ::notice does not need and R17 forbids (phase 2)

412cd0c7a: ci-ok is contents: read only; classify already held checks: read. test_only_defer_holds_a_write_permission.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-30T05:14:28+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: The 50-run cap counted every workflow's runs, not ci.yml's (phase 2)

412cd0c7a: reads repos/<r>/actions/workflows/ci.yml/runs; path filter kept. test_the_run_list_names_ci_yml_and_encodes_the_branch.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-30T05:14:28+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: head_ref went into the runs query unencoded (phase 2)

412cd0c7a: urllib.parse.quote(head_ref, safe=''). Same test, branch a+b&x#y.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-11-30T05:14:28+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: ci_lane.code_tree and fr.run.code_tree differ for \r and non-UTF-8 paths (phase 2)

412cd0c7a: ci_lane.code_tree returns None for a tree with a \r or a non-UTF-8 path, so every tree it hashes matches fr and the rest fall back to the diff lane; record emits no notice. test_code_tree_has_no_tree_for_a_path_fr_reads_differently and two more.
