# ci_lane fixtures

Captured 2026-11-24 from this repo's own `GET repos/derio-net/super-fr/actions/runs`
with `gh api`, projected with `jq` to the fields `scripts/ci_lane.py` reads (`id`, `name`,
`path`, `head_branch`, `head_sha`, `event`, `status`, `conclusion`, `run_attempt`):

- `runs_main_push.json` — `?head_sha=d52f788…&event=push&per_page=100`: the CI,
  Release and acceptance-report runs of one push to `main`.
- `run_pull_request.json` — `actions/runs/45430010148`: one CI run of a pull request.

No `fr-queue/**` run existed yet when these were taken, so the tests derive one from the
captured CI run by changing `head_branch` only (and `conclusion` or `id` where a case says).

Captured 2026-11-29 with `gh api repos/derio-net/super-fr/pulls/1807`, projected with
`jq` to the fields `deferred_lane` reads and a few that name the PR (`number`, `state`,
`draft`, `labels[].name`, `head.ref`, `head.repo.full_name`, `base.ref`,
`base.repo.full_name`):

- `pull_request_draft.json` — this repo's own draft PR, with no labels, before its CI
  deferred (spec 2026-11-29-run-state-ci-cost R3).

`test_ci_lane_deferred.py` derives the labelled, fork and ready cases from it by changing
`labels`, `head.repo.full_name` or `draft` only.

Captured 2026-11-30 from this repo's own open PR 1811 with `gh api`, projected with `jq`
to the fields the bookkeeping lane reads (spec 2026-11-29-run-state-ci-cost R11):

- `runs_pull_request.json` — `actions/runs?event=pull_request&branch=feat/batch-ci-evidence-truth&per_page=50`,
  its six newest runs (`id`, `name`, `path`, `head_branch`, `head_sha`, `event`, `status`,
  `conclusion`, `run_attempt`, `pull_requests[].number`, `head_repository.full_name`):
  two successful CI runs, one failed, and the acceptance-report runs between them.
- `jobs_pull_request.json` — `actions/runs/46318842489/jobs?per_page=100` (`id`, `run_id`,
  `run_attempt`, `name`, `status`, `conclusion`, `check_run_url`): a full-lane run whose
  workflow predates the `defer` job.
- `annotations_ci_ok.json` — `check-runs/141513126640/annotations`: a failed ci-ok's one
  annotation, unprojected.

No `ci-lane` notice existed yet when these were taken, so `test_ci_lane_bookkeeping.py`
derives one from the captured annotation by changing `annotation_level`, `title` and
`message` only, and derives the other cases from the runs and jobs by changing the fields
each case names. The forge-level cases also set each run's `head_sha` to a commit of the
test's fixture repo, so its code tree can be read (review p2-r1).

`ci_lane.py` now lists `actions/workflows/ci.yml/runs` (review p2-r3), which returns
`ci.yml`'s runs only. The capture is from the wider `actions/runs` list and keeps the
acceptance-report runs, which exercise the `path` filter `ci_lane.py` still applies.

`annotations_ci_ok_notice.json` — `check-runs/141695978448/annotations`, unprojected: the ci-ok
of CI run 46372706345 on this repo's PR 1807, the first run whose ci-ok printed a `ci-lane`
notice (review p2-r6). It holds that notice, `annotation_level: notice`, `title: ci-lane`,
`message: full <tree>`, beside the failure annotation of that run's red ci-ok (its site-build
job failed). The test that reads it changes only the job list's ci-ok conclusion.
