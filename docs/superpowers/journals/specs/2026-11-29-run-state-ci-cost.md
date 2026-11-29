<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-run-state-ci-cost

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T00:57:47+00:00 input=true -->
### operator-brief · discovery · Operator brief: #1748 and the goal text

# CI cost of per-step pushes: keep run state off the PR branch, or a bookkeeping lane

Pushing a run's state after every step is where the epic is heading (#1655, D0: "a step boundary is a commit, pushed per placement"). It is also what the Batches page needs for a fresh cursor once the state is distributed (#1731). On a PR branch, every such push is a CI run. Left alone, that multiplies forge CI cost by the number of steps.

## What already exists (#1647, spec `2026-11-24-ci-economy`)
- **Superseded runs:** a newer push to a PR cancels its older run. The spec measured fr's bookkeeping commits as 45% of PR CI runs.
- **Light lane:** a PR that changes nothing installable, nothing under `tests/` and nothing under `.github/` runs `scoped-tests` instead of the full suite.
- **Landed lane:** `main` does not re-run CI on a sha the queue already passed on `fr-queue/**`.
- **Generated files:** the queue regenerates generated files instead of handing back their conflicts.

## What it does not cover
- **The lane is decided by the PR's whole diff against its base** (`ci_lane.py` `pull_request_lane`: merge-base…head), not by what a push changed. A batch PR that touches code is always `full`. So a push that changes only the run cursor runs the full CI: 21 jobs, about 37 job-minutes.
- **Cancellation helps only for quick successions.** fr-goal steps are tens of minutes apart, so every step push would run to completion. A run of about 10 steps would cost about 370 job-minutes, against the 2–4 pushes a run makes today.
- **Cheaper CI per cycle was out of the spec's scope** (#1555, #1340).
- **Local cost is not the issue.** Phase executors run the fast tier (`--fr-scope`), and `deliver` takes CI as its evidence (`tests: ci`). The whole suite already runs only in CI.

## Options
1. **Run state off the PR branch (target).** Push the cursor, step records and journals to a state ref that `ci.yml` does not trigger on. It runs on pushes only to `main` and `fr-queue/**`, and on PRs. This is what the epic's "space" implies; quiet placement already keeps state on the `fr` branch. It costs no CI, and the cursor becomes cheap to read from anywhere (#1731's port).
2. **A bookkeeping lane (interim, if state stays on the PR branch).** Classify a push by its diff from the last head that passed CI. If it changes only run-state paths (`fr.workflow.artifacts.REPO_TRACKED_ARTIFACTS` kinds), run only `validate-artifacts`, and let `ci-ok` trust the prior head's full run. This mirrors how the landed lane trusts the queue's `fr-queue/**` run, and it is sound because nothing installable changed.
3. **Skip draft PRs; run full CI at `deliver` or when the queue marks the PR ready.** Weaker: a phase's regression surfaces only at `deliver`.

Recommendation: 1 as the target, under S3/S4. 2 if per-step pushes land on PR branches before that.

Related: #1652, #1655 (S3), #1656 (S4), #1731 (the board's cursor source), #1647 (CI economy), #1555, #1340.


---
Operator's goal text (as typed):

Specify derio-net/super-fr#1748: the CI cost of per-step run-state pushes. Keep run state off the PR branch, or give bookkeeping commits a lane of their own. Read the issue on the forge first.

Context:
- Epic #1652 (D0 in #1655) heads toward "a step boundary is a commit, pushed per placement", and the Batches page needs a fresh cursor once the state is distributed (#1731). On a PR branch, every such push is a CI run.
- What already exists comes from the ci-economy spec (#1647, `docs/superpowers/implemented/specs/2026-11-24-ci-economy-design.md`, or its live path):
  - superseded runs are cancelled;
  - the light lane runs scoped tests only;
  - the landed lane trusts a sha the queue already tested.
  `scripts/ci_lane.py` and `.github/workflows/ci.yml` are the code.
- Related: #1785 (the queue re-tests a combination whose tree equals its green merge ref) is in wave-28 batch `queue-followups-2`. Don't specify it here, but don't contradict it.
- Weigh the placements (repo, quiet, stealth): quiet and stealth already keep fr's artifacts off the product branch.

Scope: write the spec only. Do not plan or implement.
- Work in the fr-isolation workspace that fr-brainstorming opens (branch `feat/run-state-ci-cost`).
- Deliver the spec as a draft PR and report its number.
- Put your question round to the operator with your question tool.
- Redact third-party identities.

<!-- fr:journal kind=decision scope=spec id=approach created=2026-11-29T16:14:30+00:00 decided_by=operator -->
### approach · decision · Defer draft PR CI until deliver (request label ci:run), plus a bookkeeping lane after

The operator asked whether GitHub Actions can start CI only on demand while still
requiring green CI before merge. Answered: yes, provided a deferred run leaves the
required check cancelled or missing, never skipped (ci-economy R2). The operator then chose
"Deferred drafts + lane" over: bookkeeping lane only; a state ref beside the PR branch;
run state off the product branch under repo; per-step push off under repo.
Consequence: run state stays on the PR branch; no reader of the cursor moves.

<!-- fr:journal kind=decision scope=spec id=state-ref-namespace created=2026-11-29T16:14:30+00:00 decided_by=operator -->
### state-ref-namespace · decision · No state ref: the namespace question is moot

The operator answered "Not applicable" once deferral was chosen over a state ref.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-11-29T16:14:30+00:00 decided_by=operator -->
### verification · decision · strategy none, live post-merge rows for the GitHub-only behaviour, gate tester

The operator chose the recommended option, the same shape as ci-economy.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-29T16:14:30+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · ci-ok gains actions: write and classify reads the forge from PR code; check token scope and fork handling

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-29T16:14:30+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · every forge read in classify and request_ci must fail toward running CI, never toward a pass
