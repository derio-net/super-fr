---
fr_schema: 4
epic: metadata-off-product-branch#S5
---
# The clean-up, quiet by default, and the org rollout

Design for sub-feature S5 (derio-net/super-fr#1953) of the epic `metadata-off-product-branch`
(derio-net/super-fr#1934). The old release path and the hold's readers are removed, runner
dispatch works under quiet, `fr settings init` sets up quiet by default, a repo on `repo`
is told once, and a committed script moves the fr-enabled repos of the orgs the operator
names. Split on 2026-12-09 from spec `2026-12-03-metadata-off-product-branch`, which was
reviewed as a whole (its journal holds the reviews and decisions). The requirement ids are those of the spec this one was split from, so the reviews and the plan name them correctly; an id this spec does not hold belongs to another spec of the epic.

## Background

After the switch op of S4 and three clean waves on this repo, nothing writes the hold and
quiet has carried this repo's work. Runner dispatch (`fr apply --to`) is still refused under
quiet, and `fr_dispatch.discover_plans` returns nothing without saying so (the S1 spec,
`2026-12-03-metadata-off-product-branch`, lists the audit). This spec builds on the epic's
decisions D10 (the app is optional), D19 (the org rollout script), D24 (one-way) and D27
(`queue.release: workflow` refused after the clean-up).

## Requirements

| ID | Requirement |
|---|---|
| R35 | In the clean-up `release.py` reads no hold and the `hold-relay` job is removed (the hold writer and its ref went with spec `2026-12-09-gates-and-queue` R35); until then a missing hold reads as not held. |
| R39 | `fr settings init` with no flag creates the quiet switch on `fr-config` when the repo has an `origin` and its default branch holds no fr artifact and no `.fr/settings.yaml`, and prints each setup step the repo still lacks (the app's installation, the `fr-config` rule). `--repo` writes the product file. A repo with no `origin` gets the product file, with a line that says why. A repo whose default branch already holds artifacts is refused, naming `fr placement move --to quiet`. fr never changes a repo's placement by itself: a repo with no switch stays `repo`, and the model's default does not change. |
| R40 | A repo on `repo` with an `origin` prints one deprecation notice per process naming the setup command and `fr placement move --to quiet`. Nothing is moved unasked. |
| R41 | R40's notice is in the code from this spec's last plan but is printed only when one constant says so. A later PR sets it, after: three consecutive waves on super-fr with no open issue labelled `placement-defect`, and runner dispatch works under quiet (R42). |
| R42 | Dispatch reachability under quiet is "the spec and plan are in a pushed feature root on `origin/fr`". `fr apply --to` and the bridge's plan discovery work under quiet across feature roots, read through the view (R1) with no worktree made in the bridge's checkout; the bridge refuses loudly when it cannot read them, and never reports no plans. A work item's refs name the feature root. The cncd runner's payload carries the spec file with the plan folder. |
| R49 | A committed script, `scripts/fr-adopt-quiet.py`, takes org names as arguments and holds none. It lists each org's repos, keeps those that are fr-enabled by the hooks' test, read from the default branch and from the placement switch on `fr-config`, and prints one line per repo with its state: `repo`, quiet, without the app (which is optional), missing the `fr-config` rule, blocked (with each blocker of R44 and each open branch that carries artifacts), or archived or unreadable. It writes nothing without `--yes`. |
| R50 | With `--yes` the script runs, for each repo the operator selects, in a clone it keeps between runs: `fr placement move --to quiet` (R43a) for a repo that holds artifacts, or `fr settings init` for one that holds none; the setup of R23; and it opens the removal PR itself. When the move pauses on a configuration PR, the script says so and goes on to the next repo. It stops at the first refusal of a repo, says which step refused, and goes on to the next repo. A second run skips every step already done. Its clones, its plan and its log are written outside every repo, and no org or repo name reaches a committed file. The rollout is an op of the last plan: `fr ops apply` runs the script with the terminal attached, and the script asks for the org names there. |

## Design

**Clean-up and consumers**, after three clean waves. Its first phase removes
the workflow's old release path and the hold's readers (R35).
Dispatch under quiet (R42) is built next. Adoption is a setup a person runs once per
repo (spec `2026-12-09-quiet-cutover` R23). R40's notice waits for R41. Last, the operator runs R49's script with the
org names, as an op of this plan. Its steps: a run with no `--yes` to read the list;
installing the app on the repos that should have it; a run with `--yes` on the repos
chosen. Its evidence is the final listing with every name redacted.

## Design shape

```
packages/fr/src/fr/
  workflow/reachability.py     ~ quiet: pushed feature root on origin/fr (R42)
  settings                     ~ fr settings init: quiet by default (R39); one deprecation notice behind one constant (R40, R41)
packages/fr-dispatch/src/fr_dispatch/
  __init__.py (discover_plans), reachability.py   ~ feature roots on origin/fr (R42)
scripts/
  release.py                   - the hold's readers and the old release path (R35)
  fr-adopt-quiet.py            + lists and moves the fr-enabled repos of the orgs named at run time (R49, R50)
.github/workflows/
  release.yml                  - hold-relay (R35)
```

## Verification

strategy: candidate
- hold-readers-removed: none — unit tests in CI pin release.yml's jobs and show that release.py and `fr release status` read no hold
- org-rollout-live: live — only the orgs' real repos, their app installations and their rules can show the rollout
gate: org-rollout-live=ops-post

## Test Plan

1. (rows: org-rollout-live) The rollout script is run with the org names (redacted in every record): its listing
   names every fr-enabled repo with a state, each selected repo ends quiet with the rule in
   place, and the app where the operator chose it, and a second run changes nothing.

## Out of scope

- Removing the `repo` placement. It stays for a repo with no `origin` and is only
  deprecated elsewhere.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-07-cleanup-and-default | `derio-net/super-fr` | `2026-12-07-cleanup-and-default` | `2026-12-07-gates-and-queue`, its switch op and three clean waves |
