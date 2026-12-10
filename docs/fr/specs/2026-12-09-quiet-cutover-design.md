---
fr_schema: 3
epic: metadata-off-product-branch#S3
---
# The cut-over to quiet: the docs/fr root, the whole-repo move, and CI off main

Design for sub-feature S3 (derio-net/super-fr#1951) of the epic `metadata-off-product-branch`
(derio-net/super-fr#1934). It renames fr's artifact root to `docs/fr/`, makes
`fr placement move --to quiet` carry a whole repo, moves change fragments and configuration
PRs off the product branch, moves this repo's CI off `main`, and ends with the cut-over of
this repo. Split on 2026-12-09 from spec `2026-12-03-metadata-off-product-branch`, which
was reviewed as a whole (its journal holds the reviews and decisions). The requirement ids are those of the spec this one was split from, so the reviews and the plan name them correctly; an id this spec does not hold belongs to another spec of the epic.

## Background

The cost of keeping fr's artifacts on `main`, and the readers that already work under quiet,
are in the S1 spec (`2026-12-03-metadata-off-product-branch`). This spec builds on the
epic's decisions D2 (configuration on `fr-config`), D3 and D10 (configuration PRs by an
optional app), D5 (a rehearsal on a throwaway clone; the devops gate holds the cut-over),
D9 (`docs/fr/`), D16 (change fragments on `fr`), D24 (one-way), D25 (the app's key is an org
secret), D29 (the plan's ops) and D30 to D32 (the move's switch, removal and adopt).

## Requirements

| ID | Requirement |
|---|---|
| R21 | A configuration change under quiet is proposed by fr as a branch and opened as a PR against `fr-config` by an app identity, through a workflow fr dispatches. The app authors the PR's commit, so the operator's approval satisfies a one-review rule that a later push cannot keep. |
| R22 | The app's key never reaches the operator's host. A repo without the app keeps today's behaviour: fr opens the PR under the operator's credential, and executable configuration is degraded until the rule is enforced. |
| R23 | The configuration app is one app per org, installed on each repo that adopts quiet; its key is an environment secret of each such repo, in an environment `fr-config-app` whose branch policy allows the default branch alone with no admin bypass (as the release app's `release` environment), and `fr-config-change.yml` names that environment, so a workflow on any other branch cannot read the key (operator decision `d-config-app-env-secret`). The app holds contents and pull-request write there and is a bypass actor of no rule, so its token pushes nowhere a person with write access cannot push. It is a second identity, though: one person with write access can have it open a PR against any branch and approve that PR alone, so on a repo whose default branch requires an approving review the app would remove the two-person guarantee for product code. The setup command is `scripts/setup-config-app.sh <owner>/<repo>`, shipped in the marketplace clone beside `scripts/setup-release-app.sh`. It checks the installation, opens a PR that adds the workflow `fr-config-change.yml` to the default branch, and creates the `fr-config` ruleset; it refuses to add the workflow to a repo whose default branch requires an approving review unless `--accept-single-approver` is given, and R49's listing names such repos; without the app it creates the ruleset alone and says that a second reviewer must approve configuration PRs. No fr command requires the app. `docs/merge-protection.md` documents it for consumers. The release app stays a separate app per repo. |
| R25 | This repo's CI works with artifacts and configuration off `main`: `validate-artifacts`, `fr acceptance check`, `fr docs check`, the site build, the lane classifier's `request_label`, and the acceptance report and Pages deploy. The Pages deploy and the debt job run on a schedule and on pushes to `main`. |
| R26 | The `bookkeeping` CI lane and the `artifact-tests` job are removed. A test that reads this repo's fr artifacts fails when it cannot reach them; it never passes over an empty tree. |
| R27 | The release no longer migrates or commits fr artifacts. On the `fr` branch an fr writes a migration only to the feature root of its own branch, in a commit of its own; a merged feature's root is frozen and never migrated. A read across features applies the registered migrations in memory to a root with an older stamp, and names, without failing the other roots, a root whose stamp is newer than this fr. So a PR that moves a kind's version changes no other session's artifacts before its release. `validate-artifacts` on `main` accepts a stale artifact that a registered migration moves. |
| R30 | The release of this spec makes every `fr triage batch` and `fr triage queue` command on a `repo` repo print that the next major release will refuse it. The refusal itself is spec `2026-12-09-gates-and-queue` R30. |
| R43 | `fr placement move` carries every tracked file below the two artifact trees, including `docs/acceptance/evidence/`. A row's ref to a file below either tree is resolved through the artifact view (R1) after the move, under the old root's name too (R48), so `fr acceptance check` still passes. The move's last step removes from the product branch the two artifact trees and the product copies of the configuration files it carried to `fr-config` (R43a), and no other path: R16 retired the key that named an export directory, so the move cannot know one. This repo's removal PR also deletes `docs/triage/` and what is left below `.changes/` (its README), as a step of its cut-over op. |
| R43a | `fr placement move --to quiet` creates `fr-config` at its switch step, after the copy and its verification (a move that stops earlier leaves the placement `repo`), in one commit that holds the switch and every configuration file, `.fr/plan-config.yaml` and `.fr/profiles.yaml` included. That step needs no switch on the `fr` branch and runs before the branch's rule exists, so it opens no PR; the setup of R23 creates the rule afterwards. When `fr-config` already exists, a file that differs goes through R21. |
| R44 | The move refuses while any queue entry is building or landing, any close-out is under way, or an archive or export PR is open, or a change fragment on the product branch has not been released. It names each blocker. |
| R45 | A rehearsal scenario moves a fixture repo of this repo's shape (live and archived artifacts, fragments with amendments, an in-flight branch, configuration) against a local remote, then checks: the fold is equal, `fr validate artifacts` passes, `migrate-branch` carries the in-flight branch, a stubbed-forge batch dispatches, lands, closes out with no PR, and `fr run adopt <plan slug>` takes a plan that no run has started on the moved clone: it moves the plan and its journal from the `moved/<spec slug>` feature root into the caller's feature root in one commit on `fr`. After the move it also checks spec `2026-12-09-epics-off-repo`'s layout: the fixture's epic is in the epic root with its journal, every archived feature is at live paths and closed out (`closeout: true`), `fr validate artifacts` skips those features, and the README is at the top of `fr`. The rehearsal checks no reverse move: the move is one-way (epic decisions D24, D31; spec `2026-12-09-epics-off-repo` R12). |
| R46 | After the move, no file on the default branch lies below `docs/superpowers/`, `docs/fr/`, `docs/acceptance/` or `docs/triage/`, and a tripwire fails a PR that adds one. `.changes/` joins that list when the fragments move (R54). |
| R47 | fr's artifact root is `docs/fr/` under every placement (`features/<feature-id>/docs/fr/…` on the `fr` branch). The name is one constant in `fr.artifacts.paths`; skills, rules, briefs and hooks take it from there or from `fr settings paths`. `docs/acceptance/` keeps its name. |
| R48 | `fr migrate artifacts --yes` renames `docs/superpowers/` to `docs/fr/` under `repo`, the archive below `implemented/` included, as path moves that change no file's bytes. `fr placement move` carries the tree as spec `2026-12-09-epics-off-repo` designs it (its R11, R12): every archived artifact lands at its live path in a feature root whose `merged:` record carries `closeout: true`, every epic and epic journal lands in the epic root (`paths.EPIC_ROOT_DIR`), and the placement README (`paths.README_FILE`) is written at the top of `fr`; no `implemented/` path exists under quiet, and this spec adds no reader of one there. Code names the epic root and the README through those constants, never a literal. For one minor release a reader that finds only the old root refuses, naming `fr migrate artifacts --yes`; the fr-enabled test of the hooks, the OpenCode plugin and `validate-plans.sh` accepts either root for good, so an unmigrated repo's base clone stays gated. |
| R54 | A change fragment is an fr artifact in the feature's root on the `fr` branch, written by `fr change add` (bump and summary, as now). The `change-fragment` CI job reads it there for the PR's head branch, the PR body shows the bump and the summary, and `.changes/` leaves `main`. For a PR with no feature root, such as one from a fork, a maintainer runs `fr change add --branch <head>`. Under the `repo` placement nothing changes: fragments stay in `.changes/` and a release deletes the ones it consumed. |
| R55 | A release takes its bump and its notes from the fragments of the PRs merged since the last final tag, plus the PRs of the slot when a train makes it (R35a), each read at one `fr` commit. The release commit records that commit in an `fr-commit:` trailer, whether today's workflow or a train (R51) made it. Nothing is deleted, and a later write to a fragment changes no release that was made. Known limit (operator decision `d-fragment-trust`): `fr` is unprotected, so a person with push access can change another PR's fragment (its bump or summary) after that PR's review; only a fork cannot. The release reads the fragment as of the PR's merge and renders the summary as literal text, and product code is never affected; a stronger binding is a tracked follow-up. |
| R57 | Every shape this spec changes ships its stamp bump, its registered migration and its validator in the PR that changes it, as the artifact-versioning rule asks: the new `change-fragment` kind and the locators moved by the `docs/fr/` rename. |

## Design

### E. Configuration PRs by an app (R21–R23)

`fr.config.change` today pushes `fr-config-change/<kind>-<hash>` and opens the PR under the
operator's credential, which the operator cannot approve. The new path:

1. fr pushes the change as `fr-config-proposal/<kind>-<hash>`.
2. fr dispatches a workflow on the default branch (`fr-config-change.yml`) with that branch
   name.
3. The workflow mints the app's token from the `fr-config-app` environment's secret (R23),
   re-creates the proposal's tree as a commit of its own on
   `fr-config-change/<kind>-<hash>`, opens the PR and deletes the proposal branch.

```mermaid
sequenceDiagram
  participant O as fr on the operator host
  participant G as forge
  participant WF as fr-config-change.yml
  O->>G: push fr-config-proposal/kind-hash
  O->>G: dispatch the workflow with that branch name
  G->>WF: run on the default branch
  WF->>G: mint the app token
  WF->>G: commit the same tree as fr-config-change/kind-hash, open the PR, delete the proposal
  O->>G: the operator approves and merges
```

The workflow copies a tree; it runs nothing from the proposal. The app is a second app, one per org, with contents and pull-request write on the repos it is
installed on. Its key is an environment secret of each repo, in `fr-config-app`, which only a
workflow of the default branch can read; a branch's workflow cannot (decision
`d-config-app-env-secret`, review p6-r4). An admin, or whoever can change the default branch's
workflows, can still reach it. The app bypasses no rule: its token pushes nowhere a
collaborator cannot push, and a configuration PR it opens still needs the operator's
approval, though the token itself could approve a PR. The limit: the app is a second identity, so one person can have it open
a PR against any branch and approve it alone. That costs nothing where the default branch
has no review rule (this repo), and the setup command refuses a repo that has one unless
the operator accepts it by flag (R23). The release app is different (it bypasses a rule on `main` until the
switch), so its key stays in an environment and it is not widened.


### F. CI off the product tree (R25–R27)

- `scripts/ci_lane.py` and `scripts/build-site.py` share no code with `fr`. Each reads its
  one file with `git show origin/fr-config:.fr/<file>`, and fails when the ref is missing.
- `pages.yml` and the acceptance report lose their path triggers on `docs/acceptance/**`
  and `.fr/docs.yaml`; a schedule replaces them. Their links point at the `fr` commit.
- The release's migrate step and its list of artifact paths a release commit may touch are
  removed. Migration of `fr`-branch artifacts follows the existing context table: a
  workspace or a terminal migrates and commits to `fr`; CI migrates in place and commits
  nothing.

A CI job's own reads of a quiet repo through the view (S1's R24) are already built.

### G. Fragments on the `fr` branch (R54, R55)

The pending fragments were "the files in
`.changes/`", emptied by each release. On the `fr` branch a fragment belongs to its
feature, and "pending" is the PRs merged since the last final tag. The `fr` branch has no
review: the PR body shows the fragment when the PR is reviewed, and a release reads it at
the one `fr` commit its release commit records (R55). A later edit is visible in the `fr`
history and changes no release already made.

### H. The move (R43–R48)

**Rehearsal and cut-over.** R45's scenario runs in CI on
a fixture. Once, before the cut-over, the same steps run on a throwaway clone of this
repo against a local remote, as an op whose evidence is the fold comparison and the
validation result. The cut-over is an op held by the devops gate, between waves: the
queue is empty, no close-out is under way, open archive and export PRs are closed. Its
steps: cut a final release by hand with an explicit version, so that no change fragment is pending (R44; this plan's own gate holds the automatic final); copy the inputs below
`docs/triage/` to the scope's state branch (R16); run `fr
placement move --to quiet`, which copies and verifies the artifacts and then creates
`fr-config` with the switch and the configuration in one commit (R43a); create the `fr-config`
rule (and the app, when used) with the setup of R23; run `fr placement
migrate-branch` in the workspace of each open branch that carries artifacts (the move
lists them; 13 at the last count); land the removal PR through today's queue. Plan 2's PR itself renames the root on
`main` (`docs/superpowers/` to `docs/fr/`, by `fr migrate artifacts --yes`, R47, R57),
before the op. Each open branch takes the rename by merging `main` and running the same
command, which R48's refusal names. The move then carries `docs/fr/` to the `fr` branch. The plan's code reads change fragments by placement, so today's release
workflow reads them from `.changes/` before the op and from `origin/fr` after it, and
deletes nothing there. A release commit then changes only version files, which the
train needs.

`docs/triage/` (42 files) stopped being written with S1's R16 and is deleted by this repo's
removal PR (R43), after its inputs were copied to the state branch. Pages and rules that name
a path below `docs/superpowers/` are rewritten to slugs in the removal PR.

## Design shape

```
main (product branch)                         fr (one branch, no review)
  packages/ plugins/ scripts/ tests/            features/<feature-id>/
  docs/explainers, docs/*.md, docs/reference      docs/fr/{specs,plans,journals,runs,usage,changes}    renamed from docs/superpowers (R47); changes/ holds the change fragment (R54)
- docs/superpowers/**      (2,538 files)          docs/acceptance/features/*.yaml
- docs/acceptance/**       (  206 files)        ledger/<feature-id>/
- docs/triage/**           (   42 files)  ──┐
- .fr/*.yaml, candidate-install             │ fr-config (PR rule, app-opened PRs)
  .fr/isolation-allow      (stays)          │   .fr/{ci,docs,lenses,triage,profiles,plan-config}.yaml
+ .github/workflows/fr-config-change.yml    │   .fr/candidate-install
                                            └─ fr-triage/<scope-id>   (already the durable state)

packages/fr/src/fr/
  artifacts/paths.py           ~ the root is one constant, docs/fr (R47)
  config/change.py             ~ proposal branch + workflow dispatch (R21)
  commands/                    + fr change add (R54)
scripts/
  changes.py, check-change-fragment.py   ~ read the feature root on origin/fr (R54, R55)
  ci_lane.py, build-site.py    ~ read .fr/ files from origin/fr-config (R25)
  release.py                   - migrate step, LIVE_ARTIFACT_RE (R27)
  setup-config-app.sh          + the app check, the workflow PR and the fr-config ruleset (R23)
.github/workflows/
  ci.yml                       - bookkeeping lane, artifact-tests (R26)
  pages.yml, acceptance-report.yml   ~ schedule; read origin/fr (R25)
```

```mermaid
flowchart LR
  S[session in a workspace] -- spec, plan, journals, run, change fragment --> FR[(fr branch)]
  CFG[fr configuration change] -- proposal branch --> APP[config workflow, app identity]
  APP -- PR the operator approves --> FC[(fr-config branch)]
```

## Verification

strategy: candidate
- cutover-live: live — only the real repository, its open branches and its forge rules can show the move; it is the op the devops gate holds
- config-change-by-app: live — the app token, the environment secret and the review rule exist only on the forge
gate: config-change-by-app=devops
gate: cutover-live=devops

## Test Plan

1. (rows: cutover-live) After the cut-over op: the default branch holds no file below `docs/superpowers/`,
   `docs/fr/`, `docs/acceptance/`, `docs/triage/` or `.changes/`; `fr acceptance status` and `fr debt` report the
   same rows and counts as before the move; on `fr`, the epic `metadata-off-product-branch` is in the epic root with
   its journal, every archived feature is at live paths and closed out, `fr validate artifacts` skips those features,
   and the README is at the top of the branch; each in-flight branch that carried artifacts was carried
   by `migrate-branch` or closed.
2. (rows: config-change-by-app) A configuration change is proposed with fr, opened by the app, approved by the
   operator and merged; the next `fr verification walk` runs the new `candidate-install`.

## Out of scope

- Renaming `docs/acceptance/`.
- Shared `reviewed:` stamp conflicts on product docs (#1889, #1907). They are product
  files and stay in the PR diff.
- A move back from quiet to `repo` (D24).

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-07-cutover | `derio-net/super-fr` | `2026-12-07-cutover` | `2026-12-07-readers-and-closeout`, released; the epic's S2 |
