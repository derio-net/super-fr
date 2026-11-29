---
fr_schema: 2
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

- The merge is gated twice. The ruleset `require ci-ok` makes `ci-ok` a required check on
  `main` (`scripts/setup-release-app.sh`). The wave merge queue lands only a combination whose
  checks passed on its `fr-queue/**` branch (wave-merge-queue R7, R21), and `fr-queue/**`
  pushes always run `full`.
- **A skipped required check counts as passing** on GitHub and in fr (ci-economy R2). So a
  run that defers CI may never leave `ci-ok` skipped or successful.
- **A cancelled check reads as pending** in every fr reader, never as passing or failing
  (ci-economy R3, `fr.checkstate`). GitHub does not count a cancelled required check as
  passing either. `deliver`'s `tests: ci` witness (`fr.run.ci_evidence.verify_ci`) waits
  (exit 75) while a check on the sha still runs. When nothing runs, it refuses, naming the gate
  and the re-run.
- fr already has a definition of "code": `fr.run.code_tree.code_tree`, every path except fr's
  artifact trees (`docs/superpowers/`, `docs/acceptance/`) and the `.fr-isolation` marker.
  Under quiet nothing is excluded. `verify_ci` walks first-parent ancestors whose code tree
  equals HEAD's, so a `chore(fr):` bookkeeping commit already needs no new CI for `deliver`.
  #1785 (wave-28 batch `queue-followups-2`, not specified here) applies the same idea to the
  queue: a tested **tree** proves what a tested sha proves.
- Locally the whole suite already runs only in CI. Phase executors run the fast tier
  (`--fr-scope`), and `deliver` takes CI as its evidence (`.fr/ci.yaml`: `tests: ci`,
  `gate_checks: [ci-ok]`).

**The placements.** Under `quiet` a run's state lives on the orphan branch `fr`, and its
configuration on `fr-config` (`fr.placement.quiet`). Under `stealth` both live in a separate
tracking repository. No workflow of this repo triggers on a push to `fr`, `fr-config` or
`fr-triage/**`. So quiet and stealth already push state at no CI cost. Only `repo` needs a
change, and the state stays where it is: the board, `lanes.lane_of`, `deliver`, close-out
and archive read it at the PR head, and none of them moves.

**Why CI on demand is sound.** Before `deliver`, nobody reads a draft PR's CI. An executor
proves its phase with the fast tier, and a draft cannot merge. CI is needed at `deliver`
(its `tests: ci` evidence), at a phase that takes `tests: ci` as its own evidence
(fr-goal R22), and once the PR is ready. A draft with a deferred run keeps `ci-ok` cancelled
at its head. That blocks a merge and reads as pending, until fr or a person asks for a
run.

**Decisions (this brainstorm).** The operator asked whether GitHub Actions can start CI only
on demand while still requiring a green CI before merge. The answer: yes, as long as the
deferred run leaves the required check missing or cancelled, never skipped. The operator then
chose deferred drafts plus a bookkeeping lane over three alternatives:

- a bookkeeping lane alone;
- a `fr-state/<branch>` ref beside the PR branch that every reader would have to know;
- moving run state off the product branch under `repo`.

Verification: `strategy: none` with live post-merge rows, gate `tester`.

## Requirements

| ID | Requirement |
|---|---|
| R1 | Under `quiet` and `stealth`, fr's run-state pushes reach only refs that no workflow of this repository triggers on: `fr`, `fr-config`, `fr-triage/**` and the stealth tracking repository. A tripwire test reads every `.github/workflows/*.yml` and fails when a `push` trigger of any workflow matches `fr`, `fr-config` or a branch under `fr-triage/`. That covers an unscoped `push:` and a `branches` or `branches-ignore` filter that admits one of them. |
| R2 | `ci.yml`'s `pull_request` trigger names its types: `opened`, `synchronize`, `reopened` and `ready_for_review`. It does not take `labeled`. Adding a label starts no run, so a label added for any other reason never replaces a finished `ci-ok` on the head with a new one. |
| R3 | `classify` chooses a fourth lane, `deferred`, for a `pull_request` run when three things hold. The PR's head repository is the base repository. The PR is a draft. The PR does not carry the repo's request label (R6). It reads the draft flag and the labels from the forge when the run starts, not from the event payload, so a re-run sees the current values. Its job token has `pull-requests: read`. A failed read, a fork PR, or a checkout whose `.fr/ci.yaml` declares no request label never defers. Such a run falls through to the other lane rules (`bookkeeping`, `light`, `full`). |
| R4 | In the `deferred` lane, every job except `classify` and `ci-ok` is skipped. `ci-ok` asks the forge to cancel its own run and waits for the cancellation, so `ci-ok` concludes `cancelled`. When the cancel request fails or the run is not cancelled within 5 minutes, `ci-ok` fails. In the `deferred` lane `ci-ok` never concludes `success` or `skipped`. Its log says the run was deferred and names the request label. |
| R5 | A deferred head therefore cannot merge: `ci-ok` is required and not passed, and the queue tests every combination it lands (unchanged). No fr reader changes how it reads a cancelled check (ci-economy R3 stays the one rule). |
| R6 | `.fr/ci.yaml` takes an optional key `request_label: <label>`, a non-empty string. It is the label that lifts deferral, and fr reads it at HEAD, like `tests`. Without the key fr never requests CI, and the repo's `ci.yml` must not defer. super-fr declares `request_label: "ci:run"`, and its `ci.yml` reads the same name from that file. A test pins that the two agree. |
| R7 | **Requesting CI on a PR** is one fr operation. It adds the request label to the PR through the repo's forge adapter, creating the label when the repository has none. Then, when the head's latest gate check (`gate_checks`) is cancelled and its run's lane was `deferred`, it re-runs that run. A PR that already carries the label and has a gate check that is not cancelled is left alone. The operation never removes the label. It does nothing under `forge.labels: off`, under stealth, or on a forge other than GitHub. In those cases it prints the label to add and the re-run command for a person to run. |
| R8 | fr requests CI at these points: when `fr push` pushes a branch whose run cursor is at `deliver` or a later step (the label is added before the push, so the push's own run is not deferred); when `fr pr create` opens a PR for such a run; and from the CI witness. When `verify_ci` (a phase's `tests: ci` or `deliver`'s) finds the gate check cancelled with nothing running on the CI sha, and the repo declares a request label, it requests CI and exits 75 (pending) instead of refusing. Without a request label, or where R7 does nothing, it refuses as today. The refusal names the label and the re-run. |
| R9 | A new command `fr pr request-ci [--pr <n>]` runs R7 for the current branch's PR, or for PR `<n>`. It is for a person or an agent outside a run. It prints what it did: label added or already present, the run re-run or none needed. |
| R10 | `classify` chooses a fifth lane, `bookkeeping`, for a `pull_request` run that is not `deferred`. It applies when the code tree of the commit the run tests (the PR merge commit, with fr's code-tree definition) equals the tested code tree an earlier run of `ci.yml` recorded for the same PR (R11), and that earlier run's `ci-ok` succeeded in the `full` or `light` lane. The code-tree definition in `ci_lane.py` (stdlib) is the same set of excluded prefixes as `fr.run.code_tree.FR_ARTIFACT_PREFIXES` plus the marker; a test pins the two equal. Any read that fails, and any recorded tree that cannot be read, gives no `bookkeeping` lane. |
| R11 | Every `ci.yml` run of a pull request records the code tree of the commit it tested where a later run can read it through the forge API with `actions: read` (an annotation on its `ci-ok` check run, or the plan's equivalent). The record names the lane. |
| R12 | In the `bookkeeping` lane, CI runs `classify`, `validate-artifacts`, a new `artifact-tests` job and `ci-ok`. `artifact-tests` runs every test marked `own_artifacts` (`pytest -m own_artifacts`): the tests whose result can change when only fr's artifact trees change (ci-economy R19, R20). `ci-ok` passes when those three succeeded and every other job was skipped, and its log names the run it trusts. |
| R13 | `ci_lane.py verdict` reads all five lanes. In `deferred` it never passes (R4). In `bookkeeping`, `classify`, `validate-artifacts` and `artifact-tests` must have succeeded. In every lane, a needed job that failed or was cancelled fails `ci-ok`. `full`, `light` and `landed` keep their current rules (ci-economy R17). |
| R14 | A green `ci-ok` in the `bookkeeping` lane is valid `tests: ci` evidence for `deliver` and for a phase. The commit it trusts was tested on an equal code tree, merged with the same code, so `verify_ci` does not read the lane. |
| R15 | `merge_group` runs and pushes to `main` and `fr-queue/**` never take `deferred` or `bookkeeping`. `landed` and `full` keep their rules, so the queue's landing gate and the release are unchanged. |
| R16 | The fr-goal and fr-debugging skills say that a draft's CI is deferred until `deliver` under a declared request label: a cancelled `ci-ok` on a draft is expected, not red, and is not waited on. `docs/merge-protection.md` describes CI on demand for any repo: the deferred lane's safety rule (cancelled or missing, never skipped), the request label, `fr pr request-ci`, and the bookkeeping lane. Its `covers:` gains `scripts/ci_lane.py` and `.github/workflows/ci.yml`. |

## Design shape

```
.github/workflows/ci.yml
  ~ on.pull_request.types: [opened, synchronize, reopened, ready_for_review]     (R2)
  ~ classify: permissions + pull-requests: read; passes PR number, head repo     (R3)
  ~ every heavy job: if lane in (full) / (light) / not in (landed, deferred, bookkeeping)
  + artifact-tests: if lane == bookkeeping → pytest -m own_artifacts            (R12)
  ~ validate-artifacts: runs in every lane but deferred                         (R12)
  ~ ci-ok: permissions + actions: write; deferred → cancel own run, wait, else fail (R4)
           every PR lane → record tested code tree (annotation)                 (R11)
scripts/ci_lane.py
  + DEFERRED, BOOKKEEPING lanes
  + deferred_lane(pr, draft, labels, request_label, same_repo) -> bool          (R3)
  + code_tree(rev) / ARTIFACT_PREFIXES  (mirror of fr.run.code_tree)            (R10)
  + bookkeeping_run(runs_json, annotations, tree) -> trusted run id | None      (R10, R11)
  ~ verdict: five lanes                                                         (R13)
.fr/ci.yaml
  + request_label: "ci:run"                                                     (R6)
packages/fr/src/fr/
  run/ci_evidence.py   + declared_request_label(repo_root) -> str | None        (R6)
                       ~ verify_ci: deferred gate + label → request, exit 75    (R8)
  ci_request.py        + request_ci(repo_root, pr, client) -> RequestOutcome    (R7)
  ghclient.py          + rerun_workflow_run(repo, run_id)                       (R7)
  commands/push_cmd    ~ cursor at deliver+ → request_ci before the push         (R8)
  commands/pr_cmd      ~ create: same;  + request-ci [--pr N]                   (R8, R9)
tests/unit/
  + test_ci_lane_deferred.py, test_ci_lane_bookkeeping.py    (classify, verdict, shape)
  + test_tripwire_state_refs_untriggered.py                                     (R1)
  + test_ci_request.py                         (fake GhClient: label, re-run, off, stealth)
```

```
draft PR, step push ──► classify: draft ∧ ¬ci:run ∧ same repo ──► deferred ──► ci-ok cancels run
                                                                              (pending, unmergeable)
deliver opens ──► fr adds ci:run ──► fr push ──► classify: not deferred
                                                   ├─ tested code tree == a green full/light run's
                                                   │      ──► bookkeeping (validate-artifacts,
                                                   │          artifact-tests, ci-ok trusts run N)
                                                   └─ else ──► light | full (unchanged)
queue combination (fr-queue/**) ──► full (unchanged) ──► main push ──► landed (unchanged)
```

## Design

### A. Deferred drafts (R2-R5)

The safety rule decides the shape. A deferred run must leave the head's `ci-ok` **not
passed**. A skipped `ci-ok` passes on GitHub and in fr, and a `ci-ok` that fails reads as
failing in every reader, including the board. A cancelled one reads as pending everywhere,
which is the truth: CI has not been asked for yet.

`classify` gets a token with `pull-requests: read` and reads the PR (`gh api
repos/{repo}/pulls/{n}`) for `draft`, `labels` and `head.repo.full_name`. It reads them at run
time because a re-run keeps its original event payload: after fr adds the label and re-runs a
deferred run, only a live read sees the label. The request label comes from `.fr/ci.yaml` in
the checkout, and the run reads it with `yaml`-free parsing of that one key (stdlib, like the
rest of `ci_lane.py`). If the read fails, the run does not defer, because a skip needs proof
(ci-economy's rule for `landed`).

`ci-ok` stays `if: always()` (ci-economy R2). In the deferred lane its step calls `gh run
cancel "$GITHUB_RUN_ID"` and then waits, polling at most 5 minutes. A run's cancellation
cancels its running steps, `always()` jobs included, so `ci-ok` concludes `cancelled`. A
failed cancel request, or a wait that runs out, exits 1. `ci-ok` therefore needs `actions:
write`. A same-repo PR can already change `ci.yml` itself, so the token adds no power its
author lacks. A fork PR never defers (R3), and its token is read-only anyway.

`ready_for_review` (R2) starts a run when a person marks the PR ready. That run is not
deferred, because the PR is no longer a draft. `labeled` stays out of the types: a `gate:*` or
`verification:*` label added at brainstorm would otherwise start a run whose lane must not
cancel or replace an earlier green `ci-ok` on the same head.

### B. Requesting CI (R6-R9)

`fr/ci_request.py` holds the one operation. It reads `request_label` at HEAD
(`declared_request_label`, beside `declared_tests_mode`; unknown keys of `.fr/ci.yaml` are
already ignored, so an older `fr` reading the new key is unaffected). It adds the label
through `GhClient` (the same write path the `gate:` and `verification:` labels use, and it
creates the label lazily). It then reads the head's gate checks (`commit_checks`). When the
latest one is cancelled and its run recorded lane `deferred` (R11's record, or the run's
`ci-ok` log), it re-runs that run (`POST /actions/runs/{id}/rerun`). The outcome is a small
value (`label: added|present`, `rerun: <id>|none`, or `skipped: <reason>`), and the
commands print it.

The three call sites:

- `fr push`: the cursor's current step is `deliver` or later in the run's shape. The label
  goes on before the push, so the push's own `synchronize` run sees it, and nothing needs a
  re-run.
- `fr pr create`: the same condition, for a run whose PR is opened at `deliver`.
- `verify_ci`: today, a cancelled gate check with nothing running is a refusal. With a request
  label declared, it requests CI and returns pending (exit 75), the same exit the "a gate has
  not finished" path uses. The caller's existing wait loop (fr-goal §5/§8: re-run the resolve
  every 2 minutes, at most 45) then sees the new run. This also covers fr-goal R22's phases
  that use `tests: ci` as their own evidence, with no special case. The first such resolve
  requests CI, and the label then stays for every later push.

Under `forge.labels: off`, under stealth (whose `forge.*` writes are off and whose target's
forge fr never writes), and on GitLab or Gitea (gh#611), the operation writes nothing. It
prints the label and the re-run for a person to run. `verify_ci` keeps refusing there, naming
both.

### C. The bookkeeping lane (R10-R14)

After CI is requested, each later step push (`deliver`'s resolve, `done`, a review fix to the
journal) changes only fr's artifacts. The bookkeeping lane runs only what those changes can
break.

**What is compared.** The code tree of the commit CI tests, not of the PR head. On a
`pull_request` run that commit is GitHub's merge of the head into the current base. Equal code
trees of the tested commits mean equal code under test, whether the base moved or not. This is
the same rule #1785 applies to queue combinations: compare trees, and fall back to a run on
any doubt. `ci_lane.py` computes the tree with `git ls-tree -r` over the merge commit, leaving
out the artifact prefixes, and hashes it the way `fr.run.code_tree` does. A test imports both
and pins the prefix sets and the hash equal over a fixture repo.

**What is trusted.** Each PR run records `<lane> <tested code tree>` as a `notice` annotation
on its `ci-ok` check run (R11). `classify` lists this PR's earlier `ci.yml` runs (`gh api
.../actions/runs?event=pull_request&branch=<head ref>`, newest first, at most 50). For each run
whose `ci-ok` succeeded, it reads the annotation and stops at the first one whose lane is
`full` or `light` and whose tree equals this run's tree. A bookkeeping run is never trusted
itself, so a chain of trust always ends at one real run. Reading the list needs `actions:
read` and `checks: read`, which `classify` already has or gains.

**What still runs.** `validate-artifacts` (the structure of every artifact the push changed)
and `artifact-tests`: the `own_artifacts`-marked tests, the ones that read this checkout.
ci-economy's R20 tripwire keeps every such test marked. Tests that reach the checkout only
through a subprocess are its stated limit, and this lane inherits that limit. `acceptance-report.yml`
is a separate workflow and runs as today.

`verify_ci` does not read the lane (R14). It already accepts a green gate check on HEAD, and a
`bookkeeping` `ci-ok` is that check. Its record `ci:<sha>+<base>;tree=<code tree>` stays
true, because the code tree is the one the trusted run tested.

### D. Cost

These figures are estimates from #1748's measurements. The plan measures them on a real run.

| Push | Today | After |
|---|---|---|
| a step push on a draft before `deliver` | `full` (~37 job-min), or `light` | `deferred`: `classify` and a cancelled `ci-ok` (well under 1 job-min) |
| `deliver`'s open (code since the last run) | `full` | `full` (or `light`) |
| `deliver`'s resolve, `done`, journal-only fixes | `full` | `bookkeeping`: `classify`, `validate-artifacts`, `artifact-tests`, `ci-ok` |
| a queue combination, a push to `main` | `full`, `landed` | unchanged |

A 10-step run would cost about one `full` run and a few `bookkeeping` runs, against about ten
`full` runs if every step pushed to the PR branch.

## Out of scope

- #1785, the queue's tree match against a green PR merge ref. It is batch
  `queue-followups-2`'s. This spec uses the same comparison rule (tested trees) and changes
  nothing in the queue.
- Moving run state off the PR branch under `repo`, and a state ref beside it. The operator chose
  deferral instead, so every reader of the cursor at the PR head stays as it is.
- Making step boundaries push. That is S3's (#1655). This spec only makes such pushes cheap
  wherever they land.
- `acceptance-report.yml` on drafts (one job per push), and cheaper CI per full cycle
  (#1555, #1340).
- Consumer repositories' own CI. fr's request (R6-R9) works for any GitHub repo that declares
  a request label, and `docs/merge-protection.md` describes the pattern. Each repo's
  `ci.yml` is its own.
- The board naming a deferred head ("CI deferred" rather than pending). That belongs with
  #1731's session states.

## Verification

strategy: none
gate: tester

- state-pushes-untriggered: none — the R1 tripwire reads this repo's workflow files in CI, and a fixture workflow with an unscoped push or a `branches-ignore` that admits `fr` fails it
- ci-deferred-drafts: live — only GitHub shows a real draft's step push ending with `ci-ok` cancelled and the PR unmergeable; `ci_lane.py` classify/verdict for `deferred`, the cancel step and the workflow shape are unit-tested
- ci-request-on-demand: none — CI unit tests of `request_ci` and its call sites (`fr push`, `fr pr create`, `verify_ci`, `fr pr request-ci`) over a fake GhClient: label added before the push, re-run of a deferred run, nothing done under labels off, stealth or a non-GitHub forge, `verify_ci` exit 75 with a label and its refusal without one
- ci-bookkeeping-lane: live — only a real PR shows a post-`deliver` state-only push running the four bookkeeping jobs, green, naming the run it trusts; the tree comparison, the trusted-run search over recorded payloads, the verdict and the workflow shape are unit-tested

## Test Plan

- pre-merge — CI: the R1 tripwire passes over `.github/workflows/` and fails fixtures with an unscoped `push:`, a `branches: ['**']` and a `branches-ignore` that admits `fr` (row `state-pushes-untriggered`).
- pre-merge — CI: `ci_lane.py` picks `deferred` for a same-repo draft without the label, and not for a fork, a labelled draft, a ready PR or a failed forge read; `verdict` never passes `deferred`; workflow-shape tests pin the `pull_request` types, `classify`'s and `ci-ok`'s permissions, and the cancel-and-wait step (row `ci-deferred-drafts`).
- pre-merge — CI: `request_ci` over a fake GhClient adds the label (creating it), re-runs a run whose cancelled gate check came from a deferred lane, leaves a labelled PR with a live gate check alone, and writes nothing under `forge.labels: off`, stealth or a GitLab remote; `fr push` at `deliver` adds the label before it pushes; `verify_ci` returns 75 with a request label and refuses, naming the label, without one; `.fr/ci.yaml`'s `request_label` and `ci.yml`'s read agree (row `ci-request-on-demand`).
- pre-merge — CI: `ci_lane.py`'s code tree equals `fr.run.code_tree`'s over a fixture repo; `bookkeeping_run` trusts the newest successful `full`/`light` run with an equal recorded tree and never a `bookkeeping` run, an unreadable annotation or a failed list; `verdict` for `bookkeeping`; workflow shape of `artifact-tests` and the recorded annotation (row `ci-bookkeeping-lane`).
- post-merge — operator-driven: on the next batch draft PR, a step push before `deliver` shows `classify` and a cancelled `ci-ok` and nothing else, and GitHub shows the PR unmergeable for want of `ci-ok` (row `ci-deferred-drafts`).
- post-merge — operator-driven: on the same PR, after `deliver`'s open ran a full CI, the `done` push shows `classify`, `validate-artifacts`, `artifact-tests` and a green `ci-ok` naming the full run it trusts (row `ci-bookkeeping-lane`).

## Implementation Plans

| Plan | Repo | File | Depends on |
|---|---|---|---|
| 2026-11-29-run-state-ci-cost | `derio-net/super-fr` | `2026-11-29-run-state-ci-cost` | — |
