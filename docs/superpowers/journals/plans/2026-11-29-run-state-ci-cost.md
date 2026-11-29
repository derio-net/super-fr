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
