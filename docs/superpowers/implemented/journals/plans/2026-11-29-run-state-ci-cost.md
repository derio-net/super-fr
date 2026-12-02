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

<!-- fr:journal kind=decision scope=plan id=p3-request-label-default-branch created=2026-11-30T07:08:52+00:00 phase=3 -->
### p3-request-label-default-branch · decision · request_label is read at the default branch, and fr's own labels are refused (security review, folded into phase 3) (phase 3)

An automated security review found that a branch could declare `request_label: approved-fr`
(or a `gate:`/`fr:` label) and have fr put it on its own PR. `declared_request_label` now
reads `.fr/ci.yaml` at `origin/<default>` only (a branch-only change waits for its merge),
and `fr.ci_request.reserved_label` refuses, before any forge write, every label `fr.labels`
defines, `fr.diff`'s managed prefixes and bare names, `gate:`, `verification:` and `fr-`,
case-insensitively. It stays out of `GUARDED_CI_KEYS`: those guard a configuration
branch's tip under quiet/stealth, where fr never reads the key. The spec's R6 and R7 say so.
Consequence: this repo's own `origin/main` does not declare `ci:run` yet, so fr requests
nothing on PR #1807 until this PR merges; the orchestrator adds the label by hand.

<!-- fr:journal kind=decision scope=plan id=p3-commit-checks-run-id created=2026-11-30T07:08:52+00:00 phase=3 -->
### p3-commit-checks-run-id · decision · commit_checks records carry run_id, the Actions run of the check run's suite (phase 3)

The re-run needs the Actions run id. `_commit_check_records` maps each check run's
`check_suite.id` to the workflow run's `id` (both already in the captured payloads); a
commit status gets 0. The captured green head pins it (ci-ok's run 37794967352 is the
id in its own URL). Two exact-dict assertions in test_commit_checks.py gained the key.

<!-- fr:journal kind=decision scope=plan id=p3-settle-request-in-poll created=2026-11-30T07:08:52+00:00 phase=3 -->
### p3-settle-request-in-poll · decision · settle's request lives in the poll layer; evaluate only rewords the cancelled hint (phase 3)

`fr.settle.poll.settle` takes an injected `request`, asks it at most once per call when the
read is the cancelled hint (`evaluate.stranded_cancelled`), and passes a `CiRequestNote` to
`evaluate`, which changes only the hint (`cancelled-requested` / `cancelled-request`), never
the state or exit code: settle's cancelled state was already pending (75) before this
change, so "refuse as today" there means today's pending-with-advice. With no declared
label the line is byte-for-byte today's. `read.ci_requester` builds the request, so the
deliver settle witness requests too.

<!-- fr:journal kind=discovery scope=plan id=p3-manual-labels-under-quiet created=2026-11-30T07:08:52+00:00 phase=3 -->
### p3-manual-labels-under-quiet · discovery · Under quiet and stealth the manual lines name the checkout's own request label (phase 3)

fr never reads `request_label` from a configuration branch, so under quiet/stealth
`request_ci` shows the label the checkout's `.fr/ci.yaml` names (the file `ci.yml` reads)
in its two manual lines, refusing a reserved one too, and writes nothing.

<!-- fr:journal kind=finding scope=plan id=p3-absent-ci-ok-not-requested created=2026-11-30T07:08:52+00:00 phase=3 state=open review_scope=out -->
### p3-absent-ci-ok-not-requested · finding [open] (reviewer: out of scope) · A deferred run whose ci-ok never reports makes the witness refuse as absent, without requesting CI (phase 3)

R9 covers a cancelled gate only. If the live row `ci-deferred-drafts` shows GitHub leaves
`ci-ok` unreported after `force-cancel`, `verify_ci` refuses "gate check ci-ok absent ...
CI finished without reporting it" and settle reads `gate-absent`, without requesting CI.
The normal flow is unaffected (`deliver`'s `fr push` and `fr pr create` request first), but
a phase using `tests: ci` as its own evidence before `deliver` would then need
`fr pr request-ci` by hand. Decide once the live row records which outcome GitHub shows.

<!-- fr:journal kind=discovery scope=plan id=p3-checks created=2026-11-30T07:08:52+00:00 phase=3 -->
### p3-checks · discovery · Phase 3 checks: focused suites, tripwires, ruff, mypy and fr docs check clean (phase 3)

Green: test_ci_request.py, test_ci_request_call_sites.py, test_settle_ci_request.py,
test_run_ci_evidence.py, test_commit_checks.py, the settle suites (394 with the neighbours),
the push/pr/debt neighbours, the forge-write tripwire (new site registered), the three
mirror tripwires plus hermes, skill validation, tool neutrality, README sync, module
budget, import direction, run-writes layering. `ruff check packages/ tests/ scripts/`,
`ruff format --check` on the touched files and `mypy packages/fr/src` are clean;
`fr docs check --base origin/main` reports 33 pages current. scripts/check-writing-standards.sh
was not run (no pinned blog-craft checkout here); CI's site-build runs it.

<!-- fr:journal kind=discovery scope=plan id=p3-fast-tier created=2026-11-30T07:08:52+00:00 phase=3 -->
### p3-fast-tier · discovery · Fast tier: 2 failed, 13955 passed, 118 skipped (82 min); both fixed, their files rerun green (phase 3)

`uv run pytest --fr-scope origin/main -n 2 -q --no-cov` failed two tripwires this phase
tripped: `test_archive_dry_run.py::test_every_protocol_method_is_in_exactly_one_set`
(the new `rerun_workflow_run` was in neither READS nor WRITES of `fr.archive_preview`; it
is a write) and `test_tripwire_config_space.py::test_no_fr_path_is_built_outside_the_resolver`
(`checkout_label` built `.fr/ci.yaml` by hand; it now uses `CI_CONFIG`). Both were fixed in
one commit and those files plus test_ci_request.py rerun green (76 passed, 1 skipped);
ruff, format and mypy clean after it. The whole fast tier was not rerun (82 min).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-30T07:08:52+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

declared_request_label reuses _pinned and git_answer as they stand; request_label_of became the one parser the agreement pin also reads, nothing else to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-30T07:08:52+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

verification/labels.py's helpers sync a managed label set (computing add and remove, _target from a run's state); request_ci only adds one label, so sharing _target or _is_managed would change their behaviour. The forge-failure tuple and stranded-run read live once in ci_request.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-30T07:08:52+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

the three call sites share request_at_call_site (one wrapper that warns and goes on); each site keeps only its own trigger (wants_ci), nothing left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-11-30T07:08:52+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

the witness reuses _unreplaced/_superseded through ci_request.stranded_runs; settle's hint key reuse of _ci_state (stranded_cancelled) avoided a second copy of the cancelled rule

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t5 created=2026-11-30T07:08:52+00:00 phase=3 -->
### no-refactor-p3-t5 · discovery · no-refactor-because P3.T5 (phase 3)

prose and generated mirrors only

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-30T07:57:33+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · ci.yml defers by the branch's request_label while fr writes the default branch's (phase 3)

On the PR that adopts the key, or one that renames it, fr either refused with a plain re-run hint or re-ran a run that deferred again, in a loop.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-30T07:57:33+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · A label added with no re-run counted as a change (phase 3)

labeled starts no run, yet the witness returned 75 and settle said a new run was on its way.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-11-30T07:57:33+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · fr push re-ran the old head's cancelled run just before replacing it (phase 3)

The push's synchronize run cancels the re-run: one wasted run start per deliver push.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-11-30T07:57:33+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · Label names were compared case-sensitively (phase 3)

GitHub matches labels case-insensitively; a CI:run label deferred forever and fr reported added in a loop.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-11-30T07:57:33+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · The branch could choose which cancelled runs fr's token re-ran (phase 3)

Gate names came partly from HEAD, and any workflow's run holding a gate-named check was re-run.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-11-30T07:57:33+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · No-run call sites promised a witness retry that never comes (phase 3)

fr pr create outside a run and the debt sweep have no later witness, and the sweep's refresh never requested again.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-11-30T07:57:33+00:00 phase=3 -->
### review-p3 · review · Phase 3 code review: six in-scope findings (p3-r1..r6) (phase 3)

An independent reviewer (shell, focused tests: 761 passed) checked the default-branch label read, reserved_label, the label-then-rerun order, settle's once-per-call request, protocol completeness, run_id persistence (none), the fragment and privacy. Live evidence from PR 1807 then settled p3-absent-ci-ok-not-requested: a deferred head carries no ci-ok check run at all.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: ci.yml defers by the branch's request_label while fr writes the default branch's (phase 3)

337bf3a20/77b56b8be: branch_request_label beside declared_request_label; request_ci refuses before any write on a mismatch the PR lacks, naming the branch label; witness, settle and fr pr request-ci say so. Doc sentence fixed. Tests in test_ci_request.py, test_run_ci_evidence.py, test_settle_ci_request.py, test_ci_request_call_sites.py.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: A label added with no re-run counted as a change (phase 3)

337bf3a20: RequestReport.changed is rerun is not None; label-only refuses in the witness and settle says started no run. R9 reworded. test_a_label_added_with_no_re_run_is_not_a_change and two more.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: fr push re-ran the old head's cancelled run just before replacing it (phase 3)

337bf3a20: request_ci(rerun=...); a push that moves the head adds only the label. test_a_push_that_moves_the_head_adds_only_the_label.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: Label names were compared case-sensitively (phase 3)

337bf3a20: casefolded presence and mismatch compares in ci_request.py and ci_lane.deferred_lane. test_the_label_is_present_whatever_its_case; two cases in test_anything_else_does_not_defer.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: The branch could choose which cancelled runs fr's token re-ran (phase 3)

337bf3a20: commit_checks records carry run_event/run_path; only pull_request runs of .github/workflows/ci.yml are re-run, with gate names from the base branch only. test_a_head_declared_gate_in_another_workflow_is_not_re_run.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: No-run call sites promised a witness retry that never comes (phase 3)

337bf3a20: request_at_call_site(witness=...) names fr pr request-ci --pr <n> where no witness follows; the debt sweep requests again on refresh. Three call-site tests.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: The ci-lane notice round trip has never been captured live (phase 3)

4f4a873b3: the live annotation list of ci-ok check run 141695978448 (CI run 46372706345, PR 1807) is the fixture annotations_ci_ok_notice.json; GitHub returned title ci-lane, level notice, message 'full <tree>' untouched. test_the_live_ci_lane_notice_reads_as_the_lane_and_tree reads it through _ci_ok_record.

<!-- fr:journal kind=finding scope=plan id=p3-absent-ci-ok-not-requested-resolved created=2026-11-30T07:57:33+00:00 phase=3 state=fixed resolves=p3-absent-ci-ok-not-requested -->
### p3-absent-ci-ok-not-requested-resolved · finding [fixed] · resolves p3-absent-ci-ok-not-requested: A deferred run whose ci-ok never reports makes the witness refuse as absent, without requesting CI (phase 3)

Live evidence (commit 8a5d0c746, run 46358251278): a deferred head has no ci-ok check run at all. 8ab9f0f27: commit_checks records carry run_conclusion; deferred_runs finds the head's cancelled pull_request ci.yml run; verify_ci's absent branch and settle request CI there; any other absent gate refuses as before. R9 amended. Captured fixture tests/fixtures/github_rest/commit_checks/deferred-head/ and ten tests.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-goal SKILL.md and merge-protection.md misdescribed fr pr settle on a stranded gate

fr-goal SKILL.md and merge-protection.md misdescribed fr pr settle on a stranded gate.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-debugging SKILL.md said fr pr create adds the request label

fr-debugging SKILL.md said fr pr create adds the request label.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · merge-protection.md said fr re-runs only on a cancelled ci-ok

merge-protection.md said fr re-runs only on a cancelled ci-ok.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · AGENTS.md's ci.yml job list omitted defer and artifact-tests

AGENTS.md's ci.yml job list omitted defer and artifact-tests.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · settle dropped a failed deferred-run request's cause and kept polling

settle dropped a failed deferred-run request's cause and kept polling.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · settle swallowed an unreadable request-label config

settle swallowed an unreadable request-label config.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · settle reported mismatch and failed-request states as pending

settle reported mismatch and failed-request states as pending.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · fr and ci.yml read the label from different commits; a rename could loop re-runs

fr and ci.yml read the label from different commits; a rename could loop re-runs.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · a deferred run whose cancel failed read as plain red CI

a deferred run whose cancel failed read as plain red CI.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · fr pr request-ci crashed on UnsupportedForgeOperation or HostRefusedError

fr pr request-ci crashed on UnsupportedForgeOperation or HostRefusedError.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · stranded_runs with no gates re-ran every cancelled ci.yml run

stranded_runs with no gates re-ran every cancelled ci.yml run.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · the absent-gate refusal hid the deferral when the run join missed

the absent-gate refusal hid the deferral when the run join missed.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · classify gave GH_TOKEN to a fork PR's own ci_lane.py

classify gave GH_TOKEN to a fork PR's own ci_lane.py.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · request_ci wrote labels and re-ran without checking the PR head is in this repo

request_ci wrote labels and re-ran without checking the PR head is in this repo.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-11-30T08:35:19+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · request-ci --pr N checked the local HEAD's label, not PR N's

request-ci --pr N checked the local HEAD's label, not PR N's.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-11-30T08:35:19+00:00 -->
### review-lenses · review · Lens review: docs-accuracy (4), errors (8), security (3), all in scope and fixed

Three independent reviewers, one per lens, read the whole feature diff and the shape file. The errors lens found no failure path ending in a pass or a test-skipping lane; the security lens found nothing above low severity.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-goal SKILL.md and merge-protection.md misdescribed fr pr settle on a stranded gate

f2b9820ca then 9abd7a5ad: settle now matches the witness (dfb67c495) and the skill, page, R9 and shape file say so.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-debugging SKILL.md said fr pr create adds the request label

f2b9820ca: the skill says the draft's CI waits until deliver, where fr push adds it; mirrors synced.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: merge-protection.md said fr re-runs only on a cancelled ci-ok

f2b9820ca: the page names the cancelled or absent ci-ok of a cancelled ci.yml run.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: AGENTS.md's ci.yml job list omitted defer and artifact-tests

f2b9820ca: both jobs listed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: settle dropped a failed deferred-run request's cause and kept polling

dfb67c495: _stranded_hint makes a stranded gate missing (exit 2 under fix) naming the cause, label and fr pr request-ci unless a re-run started. test_an_absent_gate_whose_request_started_nothing_fails_naming_why.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: settle swallowed an unreadable request-label config

dfb67c495: CiRequestNote(unreadable=True) carries it and settle refuses. test_an_unreadable_label_config_is_carried_and_refused.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: settle reported mismatch and failed-request states as pending

dfb67c495: request_refused raises SettleRefused (exit 2), as verify_ci does. test_the_poll_refuses_a_request_that_started_no_run.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: fr and ci.yml read the label from different commits; a rename could loop re-runs

9ee20680c: fresh_default_ref fetches the default (failure refuses); the mismatch counts only a label the branch changed; deferred_again refuses a second re-run of a run that deferred again (run_attempt on check records). Five tests in test_ci_request.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: a deferred run whose cancel failed read as plain red CI

9ee20680c/dfb67c495: fail-closed (never re-run), but the witness refusal and settle's red-deferred hint name the deferral, the label and the re-run. test_a_deferred_run_whose_cancel_failed_names_the_deferral.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: fr pr request-ci crashed on UnsupportedForgeOperation or HostRefusedError

9ee20680c: caught; prints the cause and manual lines, exit 2. test_request_ci_names_the_manual_steps_when_the_lookup_cannot_run.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: stranded_runs with no gates re-ran every cancelled ci.yml run

9ee20680c: no gates re-runs nothing. test_no_gate_re_runs_nothing.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: the absent-gate refusal hid the deferral when the run join missed

9ee20680c: it says possibly a deferred draft and names fr pr request-ci. test_an_absent_gate_beside_a_cancelled_check_of_no_known_run_names_the_deferral.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: classify gave GH_TOKEN to a fork PR's own ci_lane.py

2d061436c: the token needs head.repo.full_name == github.repository. test_classify_chooses_the_subcommand_by_event.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: request_ci wrote labels and re-ran without checking the PR head is in this repo

9ee20680c: open_pr_in_repo at the three lookups; request_ci writes nothing for a fork or unknown head repo (pr_view head_repo). test_a_fork_pr_gets_the_manual_lines_and_no_write and four more.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-11-30T08:35:19+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: request-ci --pr N checked the local HEAD's label, not PR N's

9ee20680c: _pr_rev reads .fr/ci.yaml at the PR's head_oid, or skips the check and says so. test_the_mismatch_reads_the_prs_own_head_not_the_local_one.
