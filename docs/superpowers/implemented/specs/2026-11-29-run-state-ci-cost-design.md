---
fr_schema: 3
---
# Run-state pushes without a CI run each: CI on demand for drafts, a bookkeeping lane after

derio-net/super-fr#1748. Epic #1652 heads toward "a step boundary is a commit, pushed per
placement" (D0, S3 #1655), and the Batches page wants a fresh cursor once the state is
distributed (#1731). Under the `repo` placement fr's run state lives on the PR branch, so
each such push is a CI run. This spec makes those pushes cheap without moving the state.

## Background

**What a push costs today.** `ci.yml` runs on every `pull_request` event (`opened`,
`synchronize`, `reopened`) and on pushes to `main` and `fr-queue/**`. Its first job,
`classify` (`scripts/ci_lane.py`, spec `2026-11-24-ci-economy`), picks one lane:

- `landed`: a push to `main` whose sha already passed on an `fr-queue/**` push (R5);
- `light`: a pull request whose whole diff against its merge base touches nothing
  installable, nothing under `tests/` and nothing under `.github/` (R15, R16);
- `full`: everything else, 21 jobs and about 37 job-minutes.

The lane comes from the PR's **whole diff** against its base, not from what one push changed.
A batch PR that touches code is always `full`, so a push that changes only the run cursor
runs the full CI. A newer push cancels an older run (R1), but fr-goal steps are tens of
minutes apart, so each step push would run to the end. A run of about 10 steps would cost
about 370 job-minutes, against the 2 to 4 pushes a run makes today.

**What already holds.**

- **A draft cannot merge.** GitHub refuses to merge a draft PR. Marking a draft ready is the
  operator's act, never fr's (fr-goal §8).
- **A skipped required check counts as passing** on GitHub and in fr (ci-economy R2). So a
  run that defers CI must never leave `ci-ok` skipped or successful.
- **Cancelling a run does not stop an `if: always()` job.** GitHub re-evaluates each job's
  condition on cancellation, and `always()` keeps the job running. That is why a superseded
  run's `ci-ok` *fails* today (`ci.yml`, the comment above `ci-ok`). Only the
  `force-cancel` endpoint (`POST /repos/{o}/{r}/actions/runs/{id}/force-cancel`) skips
  `always()` conditions.
- **A cancelled check reads as pending** in every fr reader, never as passing or failing
  (ci-economy R3, `fr.checkstate`). `deliver`'s `tests: ci` witness
  (`fr.run.ci_evidence.verify_ci`) waits (exit 75) while a check on the sha still runs. When
  nothing runs, it refuses, naming the gate and the re-run. `fr pr settle`
  (`fr.settle.evaluate`) gives the same "re-run the workflow" advice.
- **What guards a merge.** The wave merge queue lands only a combination whose checks passed on
  its `fr-queue/**` branch (wave-merge-queue R7, R21), and those pushes always run `full`. The
  ruleset `require ci-ok` makes `ci-ok` a required check on `main` only once
  `scripts/setup-release-app.sh` has created it, after an app-pushed release. Until then
  `main`'s ruleset forbids only force-push and deletion, so a person can hand-merge a red PR
  today. Deferral (below) opens no hole that does not already exist: a deferred head is a
  draft, and marking it ready starts a real run (R2).
- **fr already defines "code".** `fr.run.code_tree.code_tree` covers every path except fr's
  artifact trees (`docs/superpowers/`, `docs/acceptance/`) and the `.fr-isolation` marker.
  Under quiet nothing is excluded. `verify_ci` walks first-parent ancestors whose code tree
  equals HEAD's, so a `chore(fr):` bookkeeping commit already needs no new CI for `deliver`.
  #1785 (wave-28 batch `queue-followups-2`, not specified here) applies the same idea to the
  queue: a tested **tree** proves what a tested sha proves.
- **The whole suite already runs only in CI.** Phase executors run the fast tier
  (`--fr-scope`), and `deliver` takes CI as its evidence (`.fr/ci.yaml`: `tests: ci`,
  `gate_checks: [ci-ok]`).

**The placements.** Under `quiet` a run's state lives on the orphan branch `fr`, and its
configuration on `fr-config` (`fr.placement.quiet`). Under `stealth` both live in a separate
tracking repository. No workflow of this repo triggers on a push to `fr`, `fr-config` or
`fr-triage/**`. So quiet and stealth already push state at no CI cost. Only `repo` needs a
change, and the state stays where it is: the board, `lanes.lane_of`, `deliver`, close-out
and archive read it at the PR head, and none of them moves. Deferral is therefore a `repo`
feature. Under quiet `.fr/ci.yaml` lives on `fr-config`, which the product's `ci.yml` does
not read (R6).

**Why CI on demand is sound.** Before `deliver`, nobody reads a draft PR's CI. An executor
proves its phase with the fast tier, and a draft cannot merge. CI is needed at `deliver`
(its `tests: ci` evidence), at a phase that takes `tests: ci` as its own evidence
(fr-goal R22), and once the PR is ready.

**Decisions (this brainstorm).** The operator asked whether GitHub Actions can start CI only
on demand while still requiring a green CI before merge. The answer: yes, as long as the
deferred run leaves the required check cancelled or missing, never skipped. The operator then
chose deferred drafts plus a bookkeeping lane over four alternatives:

- a bookkeeping lane alone;
- a `fr-state/<branch>` ref beside the PR branch, which every reader would have to know;
- moving run state off the product branch under `repo`;
- pushing per step only under quiet and stealth.

Verification: `strategy: none` with live post-merge rows, gate `tester`.

## Requirements

| ID | Requirement |
|---|---|
| R1 | Under `quiet` and `stealth`, fr's run-state pushes reach only refs that no workflow of this repository triggers on (`fr`, `fr-config`, `fr-triage/**`), or another repository (stealth). A tripwire test reads every `.github/workflows/*.yml` of this repository and fails when the `push` trigger of a workflow would start on a branch push to `fr`, `fr-config` or a branch under `fr-triage/`. It decides by GitHub's rule: an unscoped `push`, or `push` with `branches` or `branches-ignore` that admits the branch, starts; `push` with only `tags`, or with `branches` none of which match, does not. A `paths` filter is ignored, since a state push may touch any path. |
| R2 | `ci.yml`'s `pull_request` trigger names its types: `opened`, `synchronize`, `reopened` and `ready_for_review`. It does not take `labeled`. Adding a label starts no run, so a label added for any other reason (`gate:*`, `verification:*`) never replaces a finished `ci-ok` on the head. |
| R3 | `classify` chooses a fourth lane, `deferred`, for a `pull_request` run when four things hold. The PR's head repository is the base repository. The PR is a draft. The checkout's `.fr/ci.yaml` declares a request label (R6). The PR does not carry that label. `classify` reads the draft flag, the labels and the head repository from the forge when the run starts (`GET /repos/{o}/{r}/pulls/{n}`), not from the event payload, so a re-run sees the current values. A failed read, a fork PR, or a checkout with no request label never defers. Such a run falls through to the other lane rules (`bookkeeping`, `light`, `full`). |
| R4 | In the `deferred` lane, every job except `classify`, a new `defer` job and `ci-ok` is skipped. `defer` runs only in that lane. It checks out nothing, holds `actions: write`, and makes one `force-cancel` request for its own run. `ci-ok` lists `defer` in its `needs`, so it has not started when the cancel arrives, and it ends `cancelled` or never reports. When the request fails, or the run is not cancelled 3 minutes later, `defer` exits 1 within its 5-minute job timeout, and `ci-ok` then fails. In the `deferred` lane `ci-ok` never concludes `success` or `skipped`. |
| R5 | A deferred head therefore stays a draft with a `ci-ok` that has not passed. No fr reader changes how it reads a cancelled check (ci-economy R3 stays the one rule). |
| R6 | Under the `repo` placement, `.fr/ci.yaml` takes an optional key `request_label: <label>`, a non-empty string. fr reads it at the default branch (`origin/<default>`), never at HEAD: fr writes this label onto the PR itself, so a branch that set it to one of fr's own labels would have fr approve its own PR, and a branch's change takes effect once it merged (security review of phase 3). It is the label that lifts deferral. Under quiet and stealth fr ignores the key (`declared_request_label` returns none), and `request_label` is not a guarded key (`GUARDED_CI_KEYS`), because fr never reads it from a configuration branch's tip. Without the key fr never requests CI. super-fr declares `request_label: "ci:run"`, and its `ci.yml` reads the same key from the checkout's file, which only decides whether the PR's own run defers and writes nothing; a test pins that the two parse it alike. The two readers can disagree: the default branch may declare no label (as on the PR that adopts the key), or a branch may rename it. fr reads the default branch's label after a fresh fetch of `origin/<default>`, once per process; a failed fetch refuses, never a stale read (lens finding l-errors-r4). `ci.yml` reads the PR's merge result, which keeps the default's label unless the branch changed it since their merge base, so only a branch that changed it is judged. When the PR head's `.fr/ci.yaml` (fetched when the clone lacks it; when it cannot be read, the check is skipped and the report says so, l-security-r3) declares a label the default branch does not, the branch changed it, and the PR does not carry it, no caller re-runs a run that would only defer again: R7, R9 and R10 refuse with "this branch's .fr/ci.yaml defers on `<label>`, which the default branch does not declare: add `<label>` to the PR by hand and run `fr pr request-ci`, mark the PR ready, or merge the default branch if it renamed the label" (review p3-r1). Both readers compare label names case-insensitively, as GitHub does (review p3-r4). |
| R7 | **Requesting CI on a PR** is one fr operation. It adds the request label to the PR through the repo's forge adapter, creating the label when the repository has none. Then, when the head's latest gate check (`gate_checks`) is cancelled and no other check of its workflow and name replaces it, it re-runs the workflow run that holds that check (`POST /actions/runs/{id}/rerun`), whatever lane that run took. It re-runs only a `pull_request` run of `.github/workflows/ci.yml` (the run's `event` and `path`), for a gate the PR's base declares, never one HEAD alone adds, so a branch never chooses which runs fr re-runs (review p3-r5). It reports what it did: label `added` or `present`, and the re-run id or `none`. It never removes the label. It refuses, before any write, a declared label that is one of fr's own (every label `fr.labels` defines, such as `approved-fr` and `ready-fr`, and the `fr:`, `fr-`, `gate:`, `verification:`, `runner:`, `spec:`, `plan:` and `phase:` prefixes and `manual`). It writes nothing under `forge.labels: off`, under stealth, off the `repo` placement, or on a forge other than GitHub. In those cases it prints the label to add and the re-run command for a person to run, and so it does for a PR whose head repository is not this one: fr writes only on a same-repo PR, and every caller finds the branch's PR with the same-repo lookup (lens finding l-security-r2). It refuses to re-run a run whose latest attempt is above 1 and still deferred (its `defer` job ran), naming the label, so a request cannot loop (l-errors-r4). A run whose `defer` job failed (its cancel failed, so `ci-ok` fails) is never re-run: it is red CI, and the witness and settle name the deferral and the label instead (l-errors-r5). |
| R8 | fr requests CI at these points. `fr push`, for a branch whose run cursor is at `deliver` or a later step: after the push refusals and the `git.push` approval, and before the push, so the push's own run is not deferred. When the push moves the head, `fr push` adds only the label: the push's own `synchronize` run would cancel a re-run of the old head (review p3-r3); it re-runs only when nothing is pushed. `fr pr create`, for such a run or for a branch with no run (a PR fr opens outside a run, such as a debt-sweep or housekeeping PR, is labelled at creation). The debt sweep's own PR opener (`fr debt`), likewise, and again each time the sweep refreshes its PR. At the call sites above, a failed request warns and the command goes on. The warning says who asks again: the CI witness, for a run at `deliver`; otherwise (`fr pr create` outside a run, the debt sweep) no witness follows, and it names `fr pr request-ci --pr <n>` (review p3-r6). |
| R9 | **The CI witness and settle request too.** `verify_ci` (for a phase's `tests: ci` and for `deliver`'s) and `fr pr settle`, finding the head's gate check cancelled or, on a deferred run, absent, with nothing running on the CI sha, run R7 when the repo declares a request label. A deferred run cancels itself before `ci-ok` starts, so its head carries no gate check at all: the gate counts as absent-but-stranded when the head's `ci.yml` `pull_request` run ended cancelled (its conclusion, or its cancelled `defer` check), and R7 re-runs that run (journal finding `p3-absent-ci-ok-not-requested`, captured on PR 1807). An absent gate with no cancelled `ci.yml` run keeps today's absent refusal. The witness returns pending (exit 75) only when R7 started a re-run: a label alone starts no run, because `ci.yml` does not take `labeled` (review p3-r2); otherwise it refuses as today. Settle reads such a gate as the witness does (lens findings l-errors-r1, l-errors-r3): pending (exit 75), saying a new run is on its way, only when R7 started a re-run; otherwise a refusal (exit 2) whose message names the cause, the label and `fr pr request-ci`. A mismatch, a failed request, a label-only request and an unreadable `.fr/ci.yaml` all refuse (l-errors-r2). With no request label declared, settle keeps ci-economy's rule: a cancelled check reads as pending. Wherever R7 cannot act, their refusal names the label and `fr pr request-ci` instead of a plain re-run, because a plain re-run of a deferred run on an unlabelled draft defers again. |
| R10 | A new command `fr pr request-ci [--pr <n>]` runs R7 for the current branch's PR, or for PR `<n>`, and prints R7's report. It is for a person or an agent outside a run, and for a person's own drafts: a same-repo draft nobody requests CI for stays deferred until it is marked ready or this command runs. That is intended. |
| R11 | `classify` chooses a fifth lane, `bookkeeping`, for a `pull_request` run that is not `deferred`. It applies when the code tree of the commit the run tests (the PR merge commit, by fr's code-tree definition) equals the tested code tree an earlier run recorded (R12). The earlier run must be of `ci.yml` (`path`), triggered by `pull_request` for this PR (`pull_requests[].number`), from the base repository (`head_repository`), and its latest attempt's `ci-ok` must have succeeded in the `full` or `light` lane. The code tree of the earlier run's PR head (its `head_sha`, as GitHub reports it) must also equal the code tree of this run's PR head. The recorded tree comes from the earlier run's own code, so this check is what makes it believable: equal head code trees mean that run used this same `ci.yml` and `ci_lane.py`. `classify` reads at most the 50 newest `ci.yml` runs of this PR's branch. The code-tree definition in `ci_lane.py` (stdlib) excludes the same prefixes as `fr.run.code_tree.FR_ARTIFACT_PREFIXES` plus the marker, and hashes the same way; a test pins the two equal over a fixture repo. A commit with a path that holds a carriage return or is not UTF-8 has no code tree in `ci_lane.py`, because fr reads such a path differently. Any failed read, any recorded tree that cannot be read, and either PR head that cannot be read give no `bookkeeping` lane. |
| R12 | Every `ci.yml` run of a pull request that is not deferred records `<lane> <tested code tree> <tested merge tree>` as a `notice` annotation (the third token, the merge commit's full tree `git rev-parse <sha>^{tree}`, added 2026-11-30 for R23; a two-token notice from before stays readable and is trusted for `bookkeeping` only) on its `ci-ok` check run, written before the verdict. A later run reads it with `checks: read`. A `bookkeeping` run records its lane too and is never trusted itself, so every chain of trust ends at one `full` or `light` run. |
| R13 | In the `bookkeeping` lane, CI runs `classify`, `validate-artifacts`, `docs-check`, `site-build`, a new `artifact-tests` job (`timeout-minutes: 10`, amended 2026-11-30 from 20) and `ci-ok`. `artifact-tests` runs every test marked `reads_records` (R19), the tests that read this checkout's own records, with `uv run pytest -o addopts="--strict-markers" -m reads_records --no-cov -n 4 --timeout=120`: the repo's `addopts` coverage floor does not apply to a subset, and the per-test timeout is R22's. Every other job is skipped, because each one reads only the code tree, which equals the trusted run's: `lint`, `typecheck`, `plan`, `collect`, `test`, `split-check`, `coverage`, `scoped-tests`, `opencode-plugin-test`, `version-sync` and `change-fragment`. `docs-check` and `site-build` stay, because a page may link to an artifact path that this push deleted. `ci-ok`'s log names the run it trusts. (Amended 2026-11-30: the job first ran every `own_artifacts` test, about 7,600 tests and 2,400 worker-seconds on one 4-worker job; on PR 1807 it hung near 97% and was cancelled at its 20-minute limit, failing `ci-ok`.) |
| R14 | `ci_lane.py verdict` reads all six lanes (`reused`, R23, added 2026-11-30). `deferred`: never passes. `bookkeeping`: `classify`, `validate-artifacts`, `docs-check`, `site-build` and `artifact-tests` must have succeeded. In every lane, a needed job that failed or was cancelled fails `ci-ok`. `full`, `light` and `landed` keep their current rules (ci-economy R17). |
| R15 | A green `ci-ok` in the `bookkeeping` lane is valid `tests: ci` evidence for `deliver` and for a phase. The run it trusts tested an equal code tree, so `verify_ci` does not read the lane. The stated limit in `fr.run.code_tree`'s docstring ("CI still runs the suite on the PR") is reworded: the PR runs only the `reads_records` tests (R19; `own_artifacts` before the 2026-11-30 amendment) over an artifact-only change, and the queue's full run on the combination is what runs the whole suite before a landing. |
| R16 | `merge_group` runs and pushes to `main` and `fr-queue/**` never take `deferred` or `bookkeeping`. `landed` and `full` keep their rules, so the queue's landing gate and the release are unchanged. |
| R17 | Token scope. `classify` holds `contents`, `actions`, `checks` and `pull-requests` read, and on a same-repo `pull_request` run it now gets a token (`GH_TOKEN`). That reverses ci-economy's "a pull request's own `ci_lane.py` gets no token" for reads only, and only where the checkout is this repository's code: a fork PR's `ci_lane.py` is the fork's, so it gets none (`github.event.pull_request.head.repo.full_name == github.repository`, lens finding l-security-r1); its reads fail, so it never defers. No PR-run job but `defer` holds a write scope, and `defer` runs no checked-out code. |
| R18 | The fr-goal and fr-debugging skills say that a draft's CI is deferred until `deliver` under a declared request label. A cancelled `ci-ok` on a draft is expected, not red, and nobody waits on it. `docs/merge-protection.md` describes CI on demand for any repo: the safety rule (cancelled or missing, never skipped; `force-cancel`, never `cancel`), the request label, `fr pr request-ci`, and the bookkeeping lane. Its `covers:` gains `scripts/ci_lane.py` and `.github/workflows/ci.yml`. Amended 2026-11-30: `docs/merge-protection.md` also states the `reads_records` selection and its runtime audit (R19, R20), the job's per-test timeout (R22), and the `reused` lane with its trust rule (R23); `ci.yml`'s comments on the lanes and on `artifact-tests` say the same. |
| R19 | **A narrow marker for the bookkeeping lane** (amendment 2026-11-30). A test that reads a file or lists a directory under this checkout's `docs/superpowers/` or `docs/acceptance/` carries the marker `reads_records` (registered in `pyproject.toml`), on the test, its class or its module. These are the only paths a `bookkeeping` push changes (R11), so they are the only tests whose result such a push can move. `own_artifacts` keeps its meaning and its own tripwire: it selects tests for the `--fr-scope` fast tier when any checkout file changes, and the lane no longer reads it. A test that builds those paths inside a temporary fixture repository does not read this checkout and does not carry the marker. |
| R20 | **The marker's tripwire is a runtime audit.** `tests/conftest.py` installs one audit hook (`sys.addaudithook`) per process, guarded at module level, because a hook cannot be removed. It acts on `open`, `os.listdir` and `os.scandir` and returns after one membership test for every other event; on those three it returns, before any `os.getcwd` or `os.path.realpath`, unless the path's text names `superpowers` or `acceptance` (amended 2026-12-01, lens l-tests-r5). Both the event's path (resolved against the working directory) and the checkout root are made real paths (`os.path.realpath`) before comparing against the checkout's `docs/superpowers/` and `docs/acceptance/`. A read while a test runs (setup, call, teardown) is charged to that test; a read while a module is collected (a module-level read, a parametrize list built at import) is charged to every item of that module. A charged item without `reads_records` fails, at teardown for a test's own read and at collection for a module's, with an error that names the path and the marker, also when the test's teardown raised (amended 2026-12-01). What a read is charged to is process-wide, so a read from a test's own worker thread is charged to it; the hook's guard against its own calls is per thread, so one thread inside the hook never blinds another (amended 2026-12-01). The audit runs in every session, so the full lane's shards and a local run both enforce it. Its stated limits: a read made by a subprocess (fr reads merged records through `git`); a check that only stats a path (`Path.exists`, `is_file`, `is_dir`), since `os.stat` raises no audit event; a record reached by a path whose text names neither `superpowers` nor `acceptance` (a symlink of another name, a relative path opened from inside a record tree); a read made once and cached by a module- or session-scoped fixture or a process cache, which is charged only to the first test that triggered it in that worker (so the failing test can differ between shards); and a read by a thread an earlier test left running, which is charged to the test running then (the last four amended 2026-12-01). A test that reads records only in those ways is marked by hand. The hook's own tests run their inner sessions in a subprocess (`pytester.runpytest_subprocess`), so no test stacks a second hook into a worker. |
| R21 | **A budget guard.** A unit test reads `artifact-tests`' job-level `timeout-minutes` from `.github/workflows/ci.yml` (never a copy of the number) and lists the lane's tests the way the lane selects them: a `pytest --collect-only -q -o addopts="--strict-markers" -m reads_records` subprocess, which replaces `addopts` so a `scenario`-marked reader is counted, and in which the audit module writes `{node id: timeout or null}` for every `reads_records` item to the file `FR_RECORDS_LIST` names (amended 2026-12-01). It sums their durations from `.test_durations` (a test missing from the file counts as the file's median) and fails when the sum is above half of `timeout-minutes × 60 × 4` worker-seconds (four workers), naming the sum, the budget and the five slowest tests. The half allows for runner speed and contention: the two slowest readers ran 2.8 to 4 times their recorded durations on a busy shard. At `timeout-minutes: 10` the budget is 1,200 worker-seconds against about 136 for the selection's 53 tests (measured 2026-12-01; the test prints the sum, which leaves out the lane's own collection time), and the old `own_artifacts` selection (about 2,390) would fail it. |
| R22 | **A per-test timeout.** `pytest-timeout` is a dev dependency. `artifact-tests` passes `--timeout=120`, so a test that hangs fails with its own name and a stack dump, instead of the job being cancelled with no name. A `reads_records` test that needs longer says so in its marker, `@pytest.mark.reads_records(timeout=<seconds>)`, and `tests/conftest.py` adds `pytest.mark.timeout(<seconds>)` to it only in a session that passes `--timeout`, so no other job, the release suite and no local run gets a per-test limit. `tests/unit/test_validate_artifacts.py::test_this_repos_own_artifacts_are_structurally_valid` (66 s recorded, 188 s on a busy shard) and `tests/unit/test_dispatch_lint_corpus.py::test_the_dispatch_gate_scores_zero_on_this_repos_own_plans` (38 s recorded, 155 s) carry `timeout=300`, inside the job's 10 minutes. R21 counts them at their recorded durations. Amended 2026-12-01 (lens l-tests-r4): the timeout is a rule over R21's list, not a pin of those two ids: every `reads_records` test whose `.test_durations` value times 4 (the measured contention factor) exceeds the job's `--timeout` carries a `timeout` at least that large and below the job's limit in seconds, or the budget test fails naming it. |
| R23 | **A sixth lane, `reused`.** `classify` chooses it for a `pull_request` run that is not `deferred` when an earlier run qualifies as R11's trusted run and, in addition, ran on the identical PR head sha (`head_sha`) that this run tests and recorded the identical full merge tree (R12's third token) that this run's merge commit has. The full tree includes the records, so a base that moved, by code or by records alone, gives no `reused`; R11 and the diff lanes apply as before. The newest completed `ci.yml` `pull_request` run of this PR on that head sha whose notice records that merge tree must be the green one: a newer red run on identical inputs is never masked by an older green one. Any event qualifies, such as `ready_for_review` and `reopened`. A deferred draft has no green run of its head, so marking it ready still starts its real run. In the `reused` lane every job except `classify` and `ci-ok` is skipped, `validate-artifacts` included. `ci-ok` records the lane (R12), is never trusted itself (like `bookkeeping`), and names the run it reuses. `verdict` passes `reused` when `classify` succeeded and no job failed or was cancelled. `reused` is chosen before `bookkeeping`, and on any failed read (a git read, the forge, a `ci-ok` record, whose cause the log names) neither is chosen. Amended 2026-12-01 (lens l-security-r1): a re-run (`GITHUB_RUN_ATTEMPT` above 1) never takes `reused`, since "Re-run all jobs" keeps the run's id and the walk, which skips this run, would reach an older green run while this one's earlier attempt was red; and a cancelled or skipped candidate is passed over only when its `run_attempt` is 1, otherwise it blocks reuse (its earlier attempt may have been red). `merge_group` runs and pushes to `main` and `fr-queue/**` never take it (R16). |

## Design shape

```
.github/workflows/ci.yml
  ~ on.pull_request.types: [opened, synchronize, reopened, ready_for_review]       (R2)
  ~ classify: permissions contents/actions/checks/pull-requests: read; GH_TOKEN on same-repo PRs (R3, R17)
  + defer: if lane == deferred; actions: write; no checkout; force-cancel own run,
           wait ≤3 min, else exit 1; timeout-minutes 5                             (R4)
  ~ ci-ok: needs + defer, artifact-tests; contents read only (a workflow command
           needs no scope); records "<lane> <tree>" before the verdict          (R12, R17)
  ~ heavy jobs: lane conditions gain deferred / bookkeeping                        (R13)
  + artifact-tests: if lane == bookkeeping → pytest -o addopts=… -m own_artifacts  (R13)
scripts/ci_lane.py
  + DEFERRED, BOOKKEEPING
  + deferred_lane(pr_json, request_label) -> bool                                  (R3)
  + request_label(checkout) -> str | None   (stdlib read of .fr/ci.yaml)           (R6)
  + code_tree(rev) / ARTIFACT_PREFIXES      (mirror of fr.run.code_tree)           (R11)
  + bookkeeping_run(runs_json, annotations, pr, tree, head_tree, head_tree_of)
      -> trusted run id | None                                                     (R11, R12)
  ~ verdict: six lanes (reused: amendment 2026-11-30)                               (R14, R23)
.fr/ci.yaml                + request_label: "ci:run"                               (R6)
packages/fr/src/fr/
  run/ci_evidence.py       + declared_request_label(repo_root)  (repo placement only) (R6)
                           ~ verify_ci: stranded gate (cancelled, or absent on a cancelled deferred run) → request_ci → 75 | refuse (R9)
  run/code_tree.py         ~ docstring: the stated limit                           (R15)
  ci_request.py            + request_ci(repo_root, pr, client) -> RequestReport    (R7)
  ghclient.py              + rerun_workflow_run(repo, run_id)   (Protocol + fakes)  (R7)
  real_ghclient.py, real_ghrestclient.py  + rerun_workflow_run                     (R7)
  settle/evaluate.py       ~ stranded gate (cancelled, or absent beside a cancelled check) → request_ci → pending | refuse (R9)
  commands/push_cmd.py     ~ cursor at deliver+ → request_ci after refusals, before push (R8)
  commands/pr_cmd.py       ~ create: same, and for no run;  + request-ci [--pr N]   (R8, R10)
  commands/debt_cmd.py     ~ the sweep's draft PR is labelled at creation           (R8)
plugins/super-fr/skills/{fr-goal,fr-debugging}/SKILL.md  ~ deferred drafts        (R18)
  (+ the OpenCode and Hermes mirrors, regenerated)
docs/merge-protection.md   ~ CI on demand section; covers + ci_lane.py, ci.yml     (R18)
docs/reference/cli.md, README.md  (generated CLI tree: fr pr request-ci)          (R10)
tests/unit/
  + test_ci_lane_deferred.py, test_ci_lane_bookkeeping.py   (classify, verdict, shape)
  + test_tripwire_state_refs_untriggered.py                                        (R1)
  + test_ci_request.py   (fake GhClient: label, re-run, warn, off, stealth, quiet, GitLab)
```

```
draft PR, step push ──► classify: same repo ∧ draft ∧ label declared ∧ ¬ci:run
                          └─► deferred ──► defer: force-cancel ──► ci-ok cancelled / absent
                                                                   (pending; a draft; unmergeable)
deliver opens ──► fr adds ci:run ──► fr push ──► classify: not deferred
                                                   ├─ tested code tree == a green full/light
                                                   │  run's recorded tree (same PR)
                                                   │      ──► bookkeeping: validate-artifacts,
                                                   │          docs-check, site-build,
                                                   │          artifact-tests; ci-ok trusts run N
                                                   └─ else ──► light | full (unchanged)
nothing pushed, head deferred ──► verify_ci / settle ──► request_ci (label + re-run) ──► 75
queue combination (fr-queue/**) ──► full (unchanged) ──► main push ──► landed (unchanged)
```

Amendment 2026-11-30 (R19-R23):

```
.github/workflows/ci.yml
  ~ artifact-tests: timeout-minutes 10; pytest -m reads_records -n 4 --timeout=120 (was -m own_artifacts) (R13, R22)
  ~ the lane comments (classify's header, artifact-tests)                          (R18)
  ~ every job's `if`: skipped in the reused lane                                   (R23)
scripts/ci_lane.py
  + REUSED lane: R11's trusted run AND same head sha AND same full merge tree,
                 the newest such run green                         (before bookkeeping) (R23)
  ~ record: notice `<lane> <code tree> <merge tree>`; parse_notice reads 2 or 3 tokens (R12)
  ~ verdict: reused passes on classify alone; ci-ok names the reused run          (R14, R23)
pyproject.toml, uv.lock    + marker reads_records; + dev dep pytest-timeout          (R19, R22)
docs/merge-protection.md   ~ reads_records + audit, per-test timeout, reused lane   (R18)
packages/fr/src/fr/run/code_tree.py  ~ docstring names reads_records              (R15)
tests/conftest.py          + audit hook (once per process): open/listdir/scandir under
                             docs/superpowers|acceptance by an unmarked test -> error (R20)
                           + reads_records(timeout=N) -> mark.timeout only under --timeout (R22)
tests/unit/
  + test_records_budget.py     sum(.test_durations of -m reads_records) <= timeout*60*4/2 (R21)
  ~ test_ci_lane_bookkeeping.py   reused lane, verdict, workflow shape             (R23)
  + test_records_audit.py      the hook, over runpytest_subprocess fixtures        (R20)
  ~ the record readers the audit names: + reads_records (two with timeout=300)    (R19, R22)
```

```
PR run ──► classify ──► deferred? ──► (unchanged)
                         └─ a green full/light run of this PR
                              ├─ same head sha ∧ same full merge tree ∧ newest such run green
                              │                                   ──► reused: classify, ci-ok (names it)
                              ├─ same code trees, new head       ──► bookkeeping: + reads_records tests
                              └─ none                            ──► light | full
```

## Design

### A. Deferred drafts (R2-R5, R17)

The safety rule decides the shape. A deferred run must leave the head's `ci-ok` **not
passed**. A skipped `ci-ok` passes on GitHub and in fr. A failing `ci-ok` reads as failing in
every reader, the board included. A cancelled `ci-ok` reads as pending everywhere, which is the
truth: nobody has asked for CI yet.

The plain cancel endpoint does not give that outcome. `ci-ok` is `if: always()` (ci-economy
R2, kept), and a cancelled run keeps running `always()` jobs, which is why a superseded run's
`ci-ok` fails. So the deferred lane does not cancel from inside `ci-ok`. A separate `defer`
job, which runs only in that lane, calls `force-cancel` on its own run. `force-cancel` skips
`always()` conditions. `ci-ok` waits on `defer` through `needs`, so it is still queued when the
run ends, and ends cancelled or never reports. Either outcome blocks a merge and reads as
pending, or as "no CI ran" (verify_ci's existing message once 15 minutes have passed). The
live row `ci-deferred-drafts` records which conclusion GitHub actually shows, and fr's readers
already handle both. If `force-cancel` fails, or the run is still alive 3 minutes later,
`defer` exits 1 inside its 5-minute timeout, and `ci-ok` runs its verdict, which never passes
`deferred`, and fails.

`defer` holds `actions: write` and runs no code from the checkout: one `gh api` call and a
bounded poll, written in the workflow file. Every other PR-run job stays read-only (R17).
`classify` gains read scopes and a token so it can read the PR live. It must read live
because a re-run keeps its original event payload: after fr adds the label and re-runs a
deferred run, only a live read sees the label. A same-repo PR can already change `ci.yml`
itself, so these reads give its author no new power. A fork PR never defers, and its token is
read-only anyway. A failed read does not defer, because a skip needs proof (ci-economy's rule
for `landed`).

`ready_for_review` (R2) starts a run when a person marks the PR ready. That run is not
deferred, because the PR is no longer a draft. `labeled` stays out of the types: a `gate:*` or
`verification:*` label added at brainstorm would otherwise start a run that cancels or replaces
an earlier green `ci-ok` on the same head.

### B. Requesting CI (R6-R10)

`fr/ci_request.py` holds the one operation. `declared_request_label` sits beside
`declared_tests_mode` and reads the default branch under `repo` only (R6);
`branch_request_label` beside it reads HEAD, only to tell when the two differ. `.fr/ci.yaml`'s unknown keys are
already ignored, so an older `fr` reading the new key is unaffected. The operation adds the
label through `GhClient` (`ensure_labels`, the same lazy path the `gate:` and `verification:`
labels use). It then reads the head's gate checks (`commit_checks`, latest per name). If the
latest one is cancelled and unreplaced, it re-runs the run that holds it. It does not check
which lane that run took: whatever cancelled it, a re-run on a labelled PR is the run CI owes.
This needs no lane record for a deferred run, which never writes one.

The call sites (R8, R9):

- `fr push`: after `refuse_closed_pr`, the commit-template refusal and the `git.push: ask`
  approval, and before the push, so the push's own `synchronize` run sees the label.
- `fr pr create`: for a run at `deliver` or later, and for a branch with no run. The debt
  sweep's opener in `debt_cmd.py` does the same. `fr triage batch dispatch` opens its draft for
  a run that has not reached `deliver`, so it does not label it.
- `verify_ci` and `fr pr settle`. Today a stranded cancelled gate check is a refusal ("re-run
  the workflow"). A deferred run is stranded too, with its gate absent rather than cancelled:
  it cancels itself before `ci-ok` starts. With a request label, they run R7 first. They return pending (75) only when
  R7 started a re-run (a label alone starts none), so fr-goal's wait loop (§5/§8: re-run the resolve every 2 minutes, at
  most 45) never waits on a run nobody started. This also covers fr-goal R22's phases that use
  `tests: ci` as their own evidence, with no special case: the first such resolve requests CI,
  and the label then stays for every later push.

A failed request at `fr push` or `fr pr create` warns and does not block (the errors lens).
For a run at `deliver` the witness retries it, and refuses only when it can neither request
nor find a run; where no witness follows, the warning names `fr pr request-ci --pr <n>`.

### C. The bookkeeping lane (R11-R15)

After CI is requested, each later step push (`deliver`'s resolve, `done`, a journal-only fix)
changes only fr's artifacts. The bookkeeping lane runs only what those changes can break.

**What is compared.** The code tree of the commit CI tests, not of the PR head. On a
`pull_request` run that commit is GitHub's merge of the head into the current base. Equal code
trees of the tested commits mean equal code under test, whether the base moved or not. This is
the same rule #1785 applies to queue combinations: compare trees, and fall back to a run on
any doubt. `ci_lane.py` computes the tree with `git ls-tree -r` over the merge commit, leaving
out the artifact prefixes, and hashes it the way `fr.run.code_tree` does. `ci.yml` and
`ci_lane.py` are themselves in the code tree.

**Why the recorded tree can be believed.** The tree an earlier run recorded comes from that
run's own `ci_lane.py`, which is the PR's code at that commit. On its own it proves nothing: an
interim commit with a changed `ci_lane.py` could record any tree, and a later honest run would
then trust it. So `classify` also compares the PR heads. It computes the code tree of the
earlier run's `head_sha`, which GitHub reports, and of this run's PR head
(`pull_request.head.sha`). They must be equal. Equal head code trees mean the earlier run used
this same `ci.yml` and `ci_lane.py`, so its recorded tree is true. `classify`'s checkout has
every branch's full history; a head that a force-push left behind is fetched by its sha, and a
head that cannot be read gives no `bookkeeping` lane.

**What is trusted.** Each PR run that is not deferred writes `<lane> <tree>` as a `notice`
annotation on its `ci-ok` check run before the verdict (R12). `classify` lists this PR's
earlier `ci.yml` runs (`actions/workflows/ci.yml/runs?event=pull_request&branch=<head ref>`, newest first, at
most 50). It keeps those whose `path`, `pull_requests[].number` and `head_repository` match,
reads each one's latest-attempt `ci-ok` and its annotation, and stops at the first that
succeeded in `full` or `light` with an equal tree and an equal head code tree.

**What still runs, and why the rest may skip.** `validate-artifacts` checks the structure of
every artifact. `artifact-tests` runs the `reads_records` tests, the ones that read this
checkout's records, which R20's runtime audit keeps marked (amended 2026-11-30; it first ran
every `own_artifacts` test, see E). A test that reaches the records only through a subprocess
is the audit's stated limit; here the queue's full run on the
combination still runs it before anything lands. `docs-check` and `site-build` read
documentation that may link into the artifact trees. Every other job reads only the code tree
(R13). `acceptance-report.yml` is a separate workflow and runs as today.

`verify_ci` does not read the lane (R15). It already accepts a green gate check on HEAD, and a
`bookkeeping` `ci-ok` is that check. Its record `ci:<sha>+<base>;tree=<code tree>` stays
true, because the code tree is the one the trusted run tested.

### D. Cost

These figures are estimates from #1748's measurements. The plan measures them on a real run.

| Push | Today | After |
|---|---|---|
| a step push on a draft before `deliver` | `full` (~37 job-min), or `light` | `deferred`: `classify` and `defer` (well under 1 job-min) |
| `deliver`'s open (code since the last run) | `full` | `full` (or `light`) |
| `deliver`'s resolve, `done`, journal-only fixes | `full` | `bookkeeping`: five small jobs and `ci-ok` |
| a queue combination, a push to `main` | `full`, `landed` | unchanged |

A 10-step run would cost about one `full` run and a few `bookkeeping` runs, against about ten
`full` runs if every step pushed to the PR branch.

### E. Amendment 2026-11-30: a narrow selection and a reused lane (R19-R23)

**What went wrong.** R13 ran every `own_artifacts` test. That mark means "reads any file of
this checkout" (ci-economy R19): 293 modules, about 7,600 tests and 2,400 worker-seconds by
`.test_durations`, including the whole `scenario` tier. On one 4-worker job that left no
margin. On PR 1807's `ready_for_review` run the job stalled near 97%: for its last five
minutes fewer than 72 tests finished, one worker held a `bash` → `bash` → `fr` chain (a scenario
script), and the job was cancelled at 20 minutes with no test named, failing `ci-ok`. A local
re-run of the same selection with a 600 s per-test limit named the cause: the
`placement-quiet` and `placement-stealth` scenarios (`test_scenarios.py::test_placement_quiet`,
`::test_placement_stealth`), which take 92 to 136 s on a full-lane shard, ran past 600 s each
under four busy workers. They were not deadlocked: each was waiting on its scenario's
subprocess, and they slow down under contention far more than any other test. A path-mention
rule is no better: 92 modules name `docs/superpowers` or `docs/acceptance`, about 2,976 tests,
mostly inside temporary fixture repositories, and it misses tests that read records through an
fr API given only the root.

**The selection is what a test reads, measured at run time (R19, R20).** An audit of that same
run (`open`, `os.listdir`, `os.scandir` under the two trees, per test) found 25 tests in 14
modules that read this checkout's records, about 120 worker-seconds by `.test_durations`: under
half a minute on four workers. No scenario test is among them, so the two placement scenarios
leave the lane. A bookkeeping push changes only files under the checkout's `docs/superpowers/` and `docs/acceptance/`, so the
only tests it can move are those that read those files in this checkout. The audit hook sees
exactly that, including reads through fr's own loaders, and the full lane's shards run it on
every pull request, so a new unmarked reader fails the PR that adds it. A subprocess's reads
are invisible to it, as to `own_artifacts`' tripwire.

**A budget, guarded structurally (R21, R22).** The lane's cost is a sum over a list the repo
already keeps (`.test_durations`), so a test can hold it to half of the job's limit at authoring
time. The job's limit drops from 20 to 10 minutes, so the guard binds: the old selection would
fail it. The per-test timeout turns the remaining failure mode, a hang, into a named failure, and
it stays out of every other session, because a loaded local host runs these tests several
times slower than CI.

**The audit's cost.** One membership test per audit event, plus two `realpath` calls per
`open` while a test runs. The implementing phase compares the full lane's shard durations with
and without the hook and records them in the PR; a slowdown above 5% is a finding.

**Marking a green draft ready costs nothing (R23).** A `ready_for_review` run re-tests a head
that already passed. When the head sha and the full merge tree (records included) both equal a green full or light
run's, and no newer run on those inputs failed, nothing a job could check has changed, so no job runs: `ci-ok`
passes on `classify`'s proof and names the run. A deferred draft never had such a run, so its
first real run still happens when it is marked ready, as R2 promised.

## Out of scope

- #1785, the queue's tree match against a green PR merge ref. It is batch
  `queue-followups-2`'s. This spec uses the same comparison rule (tested trees) and changes
  nothing in the queue.
- Moving run state off the PR branch under `repo`, and a state ref beside it. The operator
  chose deferral instead, so every reader of the cursor at the PR head stays as it is.
- Making step boundaries push. That is S3's (#1655). This spec only makes such pushes cheap
  wherever they land.
- `acceptance-report.yml` and `pinned-clis.yml` on drafts, and configuration-change PRs into
  `fr-config` (`fr.config.change`), which still run `ci.yml` in full on an orphan base. None of
  them is a run-state push. Cheaper CI per full cycle (#1555, #1340).
- Consumer repositories' own CI. fr's request (R6-R10) works for any GitHub repo under `repo`
  that declares a request label, and `docs/merge-protection.md` describes the pattern. Each
  repo's `ci.yml` is its own.
- Turning on `require ci-ok` (`scripts/setup-release-app.sh`'s require step).
- The board naming a deferred head ("CI deferred" rather than pending). That belongs with
  #1731's session states.

## Verification

strategy: none
gate: tester

- state-pushes-untriggered: none — the R1 tripwire reads this repo's workflow files in CI, and fixture workflows (unscoped push, `branches: ['**']`, a `branches-ignore` that admits `fr`, a tags-only push that must pass) prove its rule
- ci-deferred-drafts: live — only GitHub shows a real draft's step push ending with `ci-ok` cancelled or absent (never failed, skipped or green) after `force-cancel`; `ci_lane.py` classify/verdict for `deferred`, the `defer` job and the workflow shape are unit-tested
- ci-request-on-demand: none — CI unit tests of `request_ci` and its call sites (`fr push`, `fr pr create`, `fr debt`'s opener, `verify_ci`, `fr pr settle`, `fr pr request-ci`) over a fake GhClient
- records-marker-audit: none — CI unit tests of the audit hook over fixture tests (an unmarked reader errors at teardown naming the path; a marked one and a fixture-repo reader pass), and the audit itself runs in every full-lane shard
- bookkeeping-lane-budget: none — the budget guard runs in CI and reads the timeout from `ci.yml`
- bookkeeping-test-timeout: none — workflow-shape tests pin `--timeout=120` and the two overrides; a fixture test proves a hang fails with its name
- ci-ready-reuse: live — only GitHub shows a real PR marked ready after a green full run taking the `reused` lane with `ci-ok` green and naming that run; classify's choice, the verdict and the workflow shape are unit-tested
- ci-bookkeeping-lane: live — only a real PR shows a post-`deliver` state-only push running the bookkeeping jobs, green, naming the run it trusts; the tree comparison, the trusted-run search over recorded payloads, the verdict and the workflow shape are unit-tested

## Test Plan

- pre-merge — CI: the R1 tripwire passes over `.github/workflows/` and fails fixtures with an unscoped `push:`, a `branches: ['**']` and a `branches-ignore` that admits `fr`; a tags-only push fixture passes (row `state-pushes-untriggered`).
- pre-merge — CI: `ci_lane.py` picks `deferred` for a same-repo draft without the label when `.fr/ci.yaml` declares one, and not for a fork, a labelled draft, a ready PR, a checkout with no request label or a failed forge read; `classify` never picks `deferred` or `bookkeeping` for a push to `main` or `fr-queue/**` or a merge group; `verdict` never passes `deferred`; workflow-shape tests pin the `pull_request` types, every job's permissions (only `defer` writes, and it checks nothing out), `defer`'s `force-cancel` call, its 3-minute wait inside a 5-minute timeout, and `ci-ok`'s `needs` on `defer` (row `ci-deferred-drafts`).
- pre-merge — CI: `request_ci` over a fake GhClient adds the label (creating it) and re-runs the run holding an unreplaced cancelled gate check; it leaves a labelled PR with a live gate check alone; it writes nothing under `forge.labels: off`, stealth, quiet or a GitLab remote, printing the label and re-run; `fr push` at `deliver` adds the label after its refusals and before it pushes, and warns and pushes when the label write fails; `fr pr create` labels at `deliver` and for no run, and not for a run before `deliver`; `fr debt`'s sweep PR is labelled; `verify_ci` and `fr pr settle` return pending only when the request changed something, and otherwise refuse, naming the label and `fr pr request-ci`; `fr pr request-ci` prints its report; `.fr/ci.yaml`'s `request_label` and `ci.yml`'s read agree (row `ci-request-on-demand`).
- pre-merge — CI: `ci_lane.py`'s code tree equals `fr.run.code_tree`'s over a fixture repo; `bookkeeping_run` trusts the newest successful `full`/`light` run of the same PR with an equal recorded tree, and never a `bookkeeping` run, another PR's run, a fork's run, an unreadable annotation or a failed list; `verdict` for `bookkeeping`; workflow shape of `artifact-tests` (its command) and of the annotation written before the verdict (row `ci-bookkeeping-lane`).
- pre-merge — CI: the skill-sync tripwires pass after the fr-goal and fr-debugging edits, and `fr docs check` passes with `docs/merge-protection.md` covering `ci_lane.py` and `ci.yml` (R18; prose checked by review, not by a row).
- pre-merge — CI: the audit hook, over fixture sessions run in a subprocess, errors an unmarked test that opens or lists a path under the checkout's `docs/superpowers/` or `docs/acceptance/` (through a symlinked root too), errors every item of a module that reads one at collection, and passes a marked test and a fixture-repo reader; every `reads_records` test passes in the full lane (row `records-marker-audit`).
- pre-merge — CI: the budget guard reads `artifact-tests`' `timeout-minutes` from `ci.yml` and holds the `reads_records` durations under half of it on 4 workers; over a fixture durations file and a fixture workflow it fails naming the sum, the budget and the five slowest tests (row `bookkeeping-lane-budget`).
- pre-merge — CI: `artifact-tests` runs `-m reads_records` with `--timeout=120` and `timeout-minutes: 10`; a fixture test that sleeps past a short timeout fails naming itself; the two slow readers carry `reads_records(timeout=300)`, which becomes a `timeout` mark only in a session that passes `--timeout` (row `bookkeeping-test-timeout`).
- pre-merge — CI: `classify` picks `reused` for a run whose head sha and merge tree equal a green full/light run's, `bookkeeping` for an equal tree on a new head, and neither on a failed read, a deferred run, a push or a merge group; not `reused` when only the code tree is equal (a base moved by records), nor when a newer run on the same head and merge tree failed; a two-token notice is trusted for `bookkeeping` and never for `reused`; `verdict` passes `reused` on `classify` alone and `ci-ok` names the reused run; every job but `classify` and `ci-ok`, `validate-artifacts` included, is skipped in `reused` (row `ci-ready-reuse`).
- [tester] (rows: ci-ready-reuse) post-merge — operator-driven: mark a draft ready whose head already has a green full run; the new run takes `reused`, runs only `classify` and `ci-ok`, and `ci-ok` is green naming the full run.
- [tester] (rows: ci-deferred-drafts) post-merge — operator-driven: on the next batch draft PR, a step push before `deliver` shows `classify` and `defer` and nothing else, `ci-ok` cancelled or absent, and GitHub refuses the merge; record which conclusion GitHub shows.
- [tester] (rows: ci-bookkeeping-lane) post-merge — operator-driven: on the same PR, after `deliver`'s open ran a full CI, the `done` push shows the bookkeeping jobs and a green `ci-ok` naming the full run it trusts.

## Implementation Plans

| Plan | Repo | File | Depends on |
|---|---|---|---|
| 2026-11-29-run-state-ci-cost | `derio-net/super-fr` | `2026-11-29-run-state-ci-cost` | — |
| 2026-11-30-bookkeeping-lane-cost | `derio-net/super-fr` | `2026-11-30-bookkeeping-lane-cost` | — |
