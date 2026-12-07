---
fr_schema: 3
---
# fr metadata off the product branch, and a continuous merge queue

Design for derio-net/super-fr#1934. Two changes that depend on each other: fr's artifacts
leave the product branch (the `quiet` placement becomes the default and `repo` is
deprecated), and the wave merge queue becomes a continuous queue of code PRs with releases
no longer tied to waves.

## Background

**The cost today.** On `main` between 2026-11-19 and 2026-12-03, 2,878 of 4,365 non-merge
commits (66%) were fr bookkeeping, 32 of 94 merged PRs (34%) were close-out, archive or
export PRs, and 2,730 of 5,890 tracked files (46%) sit under `docs/superpowers/` and
`docs/acceptance/`. Ten incidents trace to this design. Six come from bookkeeping PRs
passing through the queue (#1879, #1925, #1932, #1928, #1916, and the approvals #1873 and
#1929 needed). Two come from the queue acting as release gate and wave lifecycle (#1916,
#1923). The rest come from state the queue keeps to itself or never shows (#1912, #1933,
#1815; #1905 is fixed in the tree).

**What exists.** Quiet (specs `2026-11-04-repo-feature-settings`,
`2026-11-19-event-driven-a-la-carte`, `2026-11-28-s1-followups`) is built further than the
issue assumes:

- Artifacts live in one shared, append-only `fr` branch, under
  `features/<branch-slug>/docs/…`, in one worktree per repo
  (`~/.cache/fr/worktrees/<repo>/fr`). `.fr/` configuration lives on the orphan `fr-config`
  branch. `fr.artifacts.paths` is the only module with a path literal.
- `fr push` pushes the code branch and `fr` in one atomic push. A refused `fr` push is
  rebased and retried, never forced.
- "Merged" is derived from the code branch (`fr.placement.merged`): a feature is merged
  when its head is reachable from the default ref, or the forge says its PR merged. Archive
  moves nothing; it appends a `merged.yaml` record.
- `fr placement move --to quiet` copies, verifies, switches and removes;
  `fr placement migrate-branch` carries one in-flight branch.
- Under a non-`repo` placement the queue already carries no close-out, archive, export or
  housekeeping PR (`triage/batch_drive.py:1317-1321`). The bookkeeping itself does not stop:
  it is written to the `fr` branch. Today that filter only removes the entries; sections B
  and C make the writes complete.
- One driver per scope across hosts already holds: `triage/lease.py` keeps a lease on the
  scope's state branch, taken by a compare-and-swap push, and every slot push and landing
  push is leased on the commit the queue last recorded.

**What is missing.** An audit of every reader (section A lists it) found:

- About 25 `fr` modules join an artifact directory to a product checkout or a product git
  ref themselves. Under quiet they read nothing and say nothing. The worst is the wave
  driver's ledger (`triage/ledger.py`): it finds no run cursor at `origin/<default>`, so it
  sees no gated row, no rows-walked pass and no close-out.
- A merged feature's fragments are frozen at the last `fr` commit at or before its merge
  (`acceptance/fold.py:596-601`). A walk recorded after the merge is invisible to every
  other view: the driver, `fr debt`, the digest. (Read from the code, not run.)
- This repo's CI reads the product tree: `validate-artifacts`, `acceptance-report`,
  `pages.yml`, `scripts/ci_lane.py` (`.fr/ci.yaml`), `scripts/build-site.py`
  (`.fr/docs.yaml`), and the release's `fr migrate artifacts --yes`.
- Runner dispatch (`fr apply --to`) is refused under quiet, and
  `fr_dispatch.discover_plans` returns nothing without saying so.
- The PR body prints "Not applicable" where the journals were; nothing links or renders the
  spec or plan.
- Four open defects: #1883, #1882, #1881, #1887.

The exposure in tests is smaller than the issue's 304 modules. The `own_artifacts` mark
means "reads this checkout". The runtime-audited `reads_records` mark, 55 tests in 25
modules, is the set that opens fr artifacts; about 9 more modules read this repo's `.fr/`.

**Decisions the operator made** (spec journal, 2026-12-05):

- `d-queue-engine`: keep fr's own queue as the only engine, slimmed. GitLab must be
  supported; Gitea need not be.
- `d-config-home`: configuration moves to `fr-config`, as quiet does today.
- `d-config-rule`: an app identity opens configuration PRs, and the operator approves them.
- `d-review-view`: the spec's requirements and Test Plan are rendered into the PR body.
- `d-verification`: the `candidate` strategy plus a rehearsal on a throwaway clone; the
  devops gate holds the cut-over.

**Decisions from the operator's review** (2026-12-07):

- `d-no-final-per-merge`: a merge to `main` may cut a release candidate, never a final.
- `d-waves-stay-in-triage`: batches are still judged, planned and dispatched in waves; only
  the queue loses them.
- `d-docs-fr`: the artifact root `docs/superpowers/` is renamed `docs/fr/`, in the same move.
- `d-app-setup-is-deliberate`: one app serves many repos of an org, and installing it is a
  one-time act by a person. fr therefore never moves a repo to quiet by itself.
- `d-gates-before-merge-deferred`: walking tester gates before the merge on a pre-release
  build is not general (a client project or a running deployment has no staging to walk
  on). It waits for the separate work on gates at several points of a plan.
- `d-app-is-optional`: quiet needs no app. The app only lets a maintainer who works alone
  approve their own configuration PR; `fr init` never asks for it.
- `d-final-per-wave`: fr tries to cut one final per wave. A change with no post-merge gate
  may land from any wave; a gated change waits for the gates of the waves before it.
- `d-trains`: the queue drains into `main` one train at a time, in one push, and at most
  one release is cut per train. No PR is built or tested twice because `main` moved.
- `d-final-when-possible`: a release that can be a final is cut as a final.
- `d-ready-first`: a late gated batch of a lower wave does not hold a ready gated PR of a
  higher wave.
- `d-release-lands-first`: the release commit lands on `main` as part of the release, and
  the next train is built on top of it, so `main` always states its newest release. A
  release that is only a tag was considered and rejected for that reason.
- `d-fragments-on-fr`: change fragments move to the `fr` branch.
- `d-final-gates-by-environment`: a repo names the environments whose gates hold a final;
  mostly `staging`. A gate with no environment holds one.
- `d-release-app-separate`: the release app stays its own app per repo.
- `d-org-rollout-script`: a committed script moves every fr-enabled repo of the orgs the
  operator names when running it. It holds no org or repo name.

## Requirements

| ID | Requirement |
|---|---|
| R1 | One module, `fr.artifacts.view`, answers every read of an artifact that is not the caller's own working copy: by kind, feature and commit. Under `repo` it reads the default ref's tree; under quiet it reads `origin/fr` below the feature's root; under stealth the tracking ref. |
| R2 | No module outside `fr.artifacts` joins an artifact directory (`KIND_DIRS`, a `*_REL` constant, `below()`) to a checkout root or passes one to git. A tripwire test fails any that does. |
| R3 | A reader that cannot reach the artifacts it was asked for refuses, naming the placement and the ref it read. It never returns an empty result that reads as "none exist". |
| R4 | The wave driver's ledger finds a batch's run, spec, plan, journals and fragments under quiet. It maps a PR to its feature by the PR's head branch, not by files in the PR diff. Gated rows, the rows-walked pass and the close-out read work as under `repo`. |
| R5 | `fr debt`, `fr status`, gate backfill, `fr usage compare` and `fr usage backfill` read every feature root, not the caller's own. Journal-owed debt, owed specs, owed journals and owed runs are reported under quiet. |
| R6 | A status change recorded after a feature merged (a walk, a gate pass, an issue link) reaches the effective matrix that every view folds, under quiet and stealth. |
| R7 | A gate pass records, as a field, whether its walks ran or are still owed, and the tracker issue when owed. Close-out moves a row to `walked` only for a pass whose walks ran; an owed pass leaves the row `walk-owed`, linked to the tracker. |
| R8 | Under quiet, close-out is one idempotent write to the `fr` branch, made by the driver when a landed batch holds no gate, or by the gate walker when the last gate passes. It opens no PR and starts no session. A second close-out of the same feature changes nothing and says "already closed out". |
| R8a | Under quiet both gate walkers (`fr ops gate`, `fr tester gate`) record every outcome, for every gate instance (`devops`, `tester`, `devops@<env>`, `tester@<env>`), in the feature's ledger root on `fr`. The evidence branch (`chore/ops-<slug>`, `chore/archive-<slug>`) and its housekeeping PR are not created. The walker that passes the last held instance runs R8's close-out. |
| R9 | A close-out whose archive is held exits non-zero, prints each held step and the command that records its outcome, and never prints "closed out". The driver records the hold and shows a Need; it does not try again until the hold's cause changes. |
| R10 | `deliver` records the outcome "not applicable" for a Test Plan step whose text declares nothing to walk. |
| R11 | Close-out under quiet and stealth files the run's out-of-scope findings as issues, as it does under `repo` (#1883). |
| R12 | Repricing a usage file writes only below the feature that owns the run. No close-out writes another feature's files. |
| R13 | `stealth.find_run` finds an archived stealth run (#1882). |
| R14 | A gate stage that dies between its push and recording the pushed head recovers on the next run: when the remote head equals the local head, it records it and continues (#1881). |
| R15 | fr recognises its own `fr` branch by structure that exists on both sides of the 9.2 transition, not by the old root `settings.yaml`. A quiet repo created after 9.2 can be moved, and its `fr` branch is never taken as foreign. |
| R16 | The per-wave triage export PR and the `export.path` copy are removed. A scope's durable state is its `fr-triage/<scope-id>` branch alone. The architecture and origins pages render from the state directory. |
| R17 | The PR body carries the spec's requirements table and its Test Plan in collapsed sections, the plan's phase list, and the journal sections it carries under `repo`. Each links to its file at the `fr` commit that `deliver` pushed. |
| R18 | When the rendered body would pass the forge's size limit, the requirements table stays whole and the other sections are cut to their link, each saying it was cut. `deliver` refuses a live PR whose body lacks the requirements section. |
| R19 | Every brief and skill that names a spec, plan or journal gives the path the placement resolves. `fr-spec-reviewer`, `fr-progress`, `fr-acceptance` and `fr-dispatch` name no literal `docs/superpowers/` or `docs/fr/` path as the place to read or write. |
| R20 | `fr spec show <slug>` prints a spec's file path and its forge URL under every placement, for a live or an archived spec. Pages and rules on the default branch cite a spec by slug, never by path. |
| R21 | A configuration change under quiet is proposed by fr as a branch and opened as a PR against `fr-config` by an app identity, through a workflow fr dispatches. The app authors the PR's commit, so the operator's approval satisfies a one-review rule that a later push cannot keep. |
| R22 | The app's key never reaches the operator's host. A repo without the app keeps today's behaviour: fr opens the PR under the operator's credential, and executable configuration is degraded until the rule is enforced. |
| R23 | The configuration app is one app per org, installed on each repo that adopts quiet; its key is an org secret limited to those repos. One setup command per repo checks the installation and creates the environment, the workflow and the `fr-config` ruleset; without the app it creates the ruleset alone and says that a second reviewer must approve configuration PRs. No fr command requires the app. `docs/merge-protection.md` documents it for consumers. The release app stays a separate app per repo. |
| R24 | Every fr command a CI job runs resolves a quiet repo from the fetched `origin/fr` and `origin/fr-config`, with no `fr` worktree on the runner. |
| R25 | This repo's CI works with artifacts and configuration off `main`: `validate-artifacts`, `fr acceptance check`, `fr docs check`, the site build, the lane classifier's `request_label`, and the acceptance report and Pages deploy. The Pages deploy and the debt job run on a schedule and on pushes to `main`. |
| R26 | The `bookkeeping` CI lane and the `artifact-tests` job are removed. A test that reads this repo's fr artifacts fails when it cannot reach them; it never passes over an empty tree. |
| R27 | The release no longer migrates or commits fr artifacts. An artifact on `fr` is migrated by the first fr command in a context that may commit there, in a commit of its own. `validate-artifacts` on `main` accepts a stale artifact that a registered migration moves. |
| R28 | The queue has no waves, no open or drained phase and no hold. One queue per repo runs whenever the driver runs; an entry is admitted when it is ready. Batches are still judged and planned in waves. A batch is dispatched as soon as a session slot is free and every batch its `after` names has landed, lowest wave first; it does not wait for the wave before it. |
| R29 | The queue has one entry kind, a code PR, with one admission rule: open, approved at a recorded head, its own head green, not conflicting, no pre-merge gate pending, and R36a's rule for a PR with a post-merge gate. The close-out, archive, export and housekeeping kinds are removed; their old events are still read. |
| R30 | The batch engine refuses a repo on the `repo` placement, naming `fr placement move --to quiet`. |
| R31 | Every PR the queue knows (a batch's, or one the operator added) is on the queue line with exactly one state from a closed set, including `red at <sha>: <checks>`, `conflicts: <paths>`, `unapproved` and `gated: <gate>`. |
| R32 | A PR whose own head is red or conflicting is handed back to its session the way a failed combination is, and becomes a Need after a grace period. `fr triage queue add` on such a PR says so at once. |
| R33 | A first approval is recorded at the head the approver labelled. When the head moved after the label, the approval holds only if the change is a clean succession by patch-id; otherwise it is refused and shown as `unapproved` (#1815). |
| R34 | Every fact a queue decision reads (build conflicts, trial results, check waits, slot leases) is in the scope's durable state. A driver that runs one process per pass decides exactly as a long-lived one does (#1912). |
| R34a | The queue runs only under the scope's drive lease, and every queue write (slot push, landing push, state push) is conditional on the value the runner read. A second runner on another host is refused with the holder's name; a runner that resumes after its lease was taken changes nothing on the forge. |
| R35 | `release.py` reads no hold, and the `fr-hold/queue` ref, the `hold-relay` job and the hold writer are removed. A release run starts on every push to `main` and daily, as before the queue. |
| R35a | A release is cut once per train, after it lands: a final when no merged PR since the last final waits on a gate instance, otherwise a release candidate. A gate pass, the daily schedule and the operator also start a release run, under the same rule. No run cuts a final while a gate waits; the explicit `version` dispatch stays the one override. |
| R35b | The queue works in trains. A train is the set of admitted PRs that are ready when no other train is being tested or landed and the release of the train before it is finished (R53); fr closes it, builds one combination, tests it and lands its green prefix in one push. A PR that becomes ready later joins the next train, for which nothing is built until then. So a combination is built only on a `main` that will not move before it lands. A train holds at most the configured number of slots. |
| R35d | Two things move `main`: a train, and the release commit that follows it. Each is pushed only onto the tip it was built on, so a push that lost a race is refused and changes nothing. Nothing else pushes to `main`. |
| R36 | A gate pass on a merged PR starts a release run, so a final follows its last gate without waiting for the daily run (#1923). |
| R36a | A PR with a post-merge gate is admitted only when every merged PR that still waits on a gate belongs to its own wave. When none waits and several waves have gated PRs ready, the lowest wave goes first. A PR with no post-merge gate is admitted from any wave. A gated PR that is not admitted is on the waiting list, which is not the queue: fr builds no combination for it and runs no CI, shows it as `waiting: gates of wave <N>` with the PRs it waits on, and reports a conflict with `main` without handing it back until it joins. A gated PR the operator adds belongs to the wave whose gates are open, or to the lowest open wave. `fr release status` names every PR and gate instance a final waits on. |
| R36b | A repo names the environments whose gate instances hold a final, as `release.final_gates: [<env>, …]` in its configuration; the default is `[staging]`. The unscoped instances (`tester`, `devops`), which a spec with no environment has, always hold a final. An instance at an environment the list does not name (`tester@prod`) holds the feature's close-out but no final, and R36a does not count it. `fr release status` shows each waiting instance as holding the final or not. |
| R37 | The queue reaches the forge only through one port. GitHub (GraphQL and REST) and GitLab implement it; a Gitea repo stays held with the reason. |
| R38 | On GitLab the queue builds combinations, reads their pipeline results, lands by pushing the tested merge commit and sees the merge requests marked merged. It names the branch permission the driver's identity needs when the push is refused. |
| R39 | `fr settings init` writes `placement: quiet` unless told otherwise, and prints each setup step the repo still lacks (the app's installation, the `fr-config` rule). fr never changes a repo's placement by itself: a repo with no switch stays `repo`. |
| R40 | A repo on `repo` with an `origin` prints one deprecation notice per process naming the setup command and `fr placement move --to quiet`. Nothing is moved unasked. |
| R41 | R40's notice ships to consumers only after: three consecutive waves on super-fr with no open issue labelled as a placement defect, and runner dispatch works under quiet (R42). |
| R42 | Dispatch reachability under quiet is "the spec and plan are in a pushed feature root on `origin/fr`". `fr apply --to` and the bridge's plan discovery work under quiet across feature roots; the bridge refuses loudly when it cannot read them. |
| R43 | `fr placement move` carries every tracked file below the two artifact trees, including `docs/acceptance/evidence/`, and a row's evidence ref still resolves afterwards. |
| R44 | The move refuses while any queue entry is building or landing, any close-out is under way, or an archive or export PR is open. It names each blocker. |
| R45 | A rehearsal scenario moves a fixture repo of this repo's shape (live and archived artifacts, fragments with amendments, an in-flight branch, configuration) against a local remote, then checks: the fold is equal, `fr validate artifacts` passes, `migrate-branch` carries the in-flight branch, a stubbed-forge batch dispatches, lands, closes out with no PR, and the reverse move restores the tree. |
| R46 | After the move, no file on the default branch lies below `docs/superpowers/`, `docs/fr/`, `docs/acceptance/`, `docs/triage/` or `.changes/`, and a tripwire fails a PR that adds one. |
| R47 | fr's artifact root is `docs/fr/` under every placement (`features/<branch-slug>/docs/fr/…` on the `fr` branch). The name is one constant in `fr.artifacts.paths`; skills, rules, briefs and hooks take it from there or from `fr settings paths`. `docs/acceptance/` keeps its name. |
| R48 | `fr placement move` and `fr migrate artifacts --yes` rename `docs/superpowers/` to `docs/fr/`, the archive below `implemented/` included, as path moves that change no file's bytes. For one minor release a reader that finds only the old root refuses, naming `fr migrate artifacts --yes`; the fr-enabled test of the hooks, the OpenCode plugin and `validate-plans.sh` accepts either root for good, so an unmigrated repo's base clone stays gated. |
| R49 | A committed script, `scripts/fr-adopt-quiet.py`, takes org names as arguments and holds none. It lists each org's repos, keeps those that are fr-enabled by the hooks' test read from the default branch, and prints one line per repo with its state: `repo`, quiet, without the app (which is optional), missing the `fr-config` rule, blocked (with each blocker of R44 and each open branch that carries artifacts), or archived or unreadable. It writes nothing without `--yes`. |
| R50 | With `--yes` the script runs, for each repo the operator selects, the setup of R23, `fr settings init`, the configuration move and `fr placement move`, and opens the removal PR. It stops at the first refusal of a repo, says which step refused, and goes on to the next repo. A second run skips every step already done. Its plan and its log are written outside every repo, and no org or repo name reaches a committed file. The rollout is an op of the last plan: `fr ops apply` runs the script with the terminal attached, and the script asks for the org names there. |
| R51 | The release workflow pushes the release commit to `main` as the child of the tip it releases, and tags it there, as it does today. `main`'s tip therefore states the newest release from the moment that release exists. The release app stays the one bypass actor on `main`. |
| R52 | A release run started by a landing releases that landing. A release run started by a gate pass, the schedule or the operator cuts nothing while a train is in flight, and says so; the end of that train starts a release run, by its landing push or, when nothing landed, by a dispatch from the driver. A train is in flight from the push of its combination until it lands or is handed back; a combination older than the queue's train time limit does not count. A release push that finds `main` moved ends as superseded, as today. |
| R53 | The queue forms a train only when the release check on `main`'s tip is complete: one job of the release workflow, `release-ok`, that always runs and reports. Every combination is therefore built on a `main` that already holds the release of the train before it. A check still not complete after the configured limit is shown as a Need, and the queue goes on. A repo with `queue.release: none` has no release check and never waits. A PR still never edits a version file. |
| R54 | A change fragment is an fr artifact in the feature's root on the `fr` branch, written by `fr change add` (bump and summary, as now). The `change-fragment` CI job reads it there for the PR's head branch, the PR body shows the bump and the summary, and `.changes/` leaves `main`. For a PR with no feature root, such as one from a fork, a maintainer runs `fr change add --branch <head>`. |
| R55 | A release takes its bump and its notes from the fragments of the PRs merged since the last final tag, each read as it stood at its PR's merge. Nothing is deleted, and a later write to a merged feature's fragment changes no release. |

## Design

### A. The reader audit, and one view (R1–R5)

The audit's result, by subsystem. "Aware" means the reader gets its directory or ref from
`fr.artifacts.paths`, `fr.placement` or `fr.config.space`.

| Reader | Today | Under quiet today |
|---|---|---|
| Acceptance fold, stale-base rule, merged rows (`acceptance/fold.py`, `placement/merged.py`) | aware | works; post-merge changes are frozen out (R6) |
| Gate auto-pass, gated rows, close-out read (`triage/ledger.py`, `wave_driver_snapshot.py`, `pr_gates.py`, `commands/release_cmd.py`) | not aware | silent `NO_RUN` |
| Debt: plans (`closeout.plan_sweep`) | aware | works |
| Debt: journals (`debt/engine.read_journals`), owed specs, journals and runs (`closeout.owed_artifacts`) | not aware | zero, silently |
| Close-out selection (`batch_drive.is_archived`, `archive_allowed`, `gitseam.archive_moves`, `batch_closeout`) | not aware | nothing is ever collected |
| Gate holds (`verification/exit.py`, `ops/holds.py`, `ops/evidence.py`) | aware | works in a workspace |
| Gate backfill (`gatebackfill/candidates`, `trackers`, `delivery`, `forge.first_add`) | not aware | no spec, no origin commit |
| Batch run attribution (`triage/cursor.py`, `plan_overlap.py`, `drift.py`, `collect.py`) | not aware | every PR reads "no run" |
| Dispatch reachability (`workflow/reachability.py`, `fr_dispatch/reachability.py`, `discover_plans`) | not aware | refused, or empty |
| Proportionality, lens set, PR body, code tree, CI evidence | aware | works; the artifact exemption matches nothing |
| `fr archive`, `fr pickup`, `fr run adopt`, usage capture | aware | works |
| Hooks, OpenCode plugin, `validate-plans.sh` | aware | works |
| `scripts/ci_lane.py`, `scripts/release.py`, `scripts/build-site.py`, `scripts/fr-repair-sweep.sh`, `install.sh`'s plan hook | not aware | read nothing |
| Runner adapters (`fr_herdr`, `fr_cncd`, `fr_claude_cloud`) | no artifact reader | unaffected |

The unaware readers share one mistake: each builds "kind directory at some root or ref"
itself. `fr.artifacts.view` replaces all of them. It offers three reads: the files of a
kind for one feature, for every feature, and one file at a commit. A caller names the
feature by branch (`feature_of_branch`), which is how the driver maps a PR to its run
without a cursor in the PR diff. The tripwire of R2 is the same kind of guard as
`test_tripwire_config_space.py`.

Readers whose meaning changes, not only their path:

- "Archived" is a `merged.yaml` record, not a file below `implemented/`. Every test of
  `implemented/…` as "done" asks the view instead.
- Merge age in debt is the feature's merge commit, not the last commit on the plan path.
- "On `origin/HEAD`" in dispatch stood for "a runner's checkout can see it". Under quiet
  the test is R42's.

### B. Changes after a merge (R6, R7)

A merged feature's own fragments stay frozen at its merge: that is what keeps a later,
unmerged edit out of the fold. A post-merge change is therefore never an edit of those
files. It is an **amendment in a ledger root**, `ledger/<feature-id>/` on the `fr` branch,
written by `fr gate pass`, the gate walkers and `fr acceptance set-status --feature`.

The fold applies a ledger root's amendments after the feature's frozen fragments, in the
order of their `fr` commits. A ledger root needs no product commit to count, with one
condition for a status that claims a gate: the feature's merged PR carries the matching
`gate:<instance>-passed` label (an instance is a gate, or a gate at an environment). The forge label stays the gate ledger; the `fr` branch, which
has no review, cannot pass a gate by itself.

```mermaid
sequenceDiagram
  participant W as gate walker
  participant G as forge
  participant FR as fr branch
  participant V as any view of the matrix
  W->>G: add the passed label of the gate to the merged PR
  W->>FR: amendment in the ledger root of the feature, walks ran or owed
  V->>FR: read the frozen fragments, then the ledger root
  V->>G: does the merged PR carry the label
  G-->>V: yes, so the amendment counts
```

The gate-pass record gains `walks: ran | owed` and `tracker:`. It is written in the forge
comment marker and in the ledger root, so close-out reads a field where it read free text
(#1932).

### C. Close-out and archive with no PR (R8–R12)

Under quiet a close-out is: record the Test Plan outcomes, file the out-of-scope findings,
append the `merged.yaml` record, push `fr`. Each part is already a write to `fr`. The
collected close-out session, its branch, its PR, the one-per-repo rule and the walker's
archive PR all go away, and with them #1879, #1928 and the cycle of #1916.

```diff
  batch PR lands
- driver collects the close-outs, one per repo at a time
- close-out session starts on chore/archive-<slug>
- session records outcomes, files findings, moves files below implemented/
- close-out PR is opened, approved, queued and landed
- each gate walker: an evidence branch and a housekeeping PR
+ each gate walker: outcomes written to the ledger root on fr
+ close_out(feature): outcomes, findings as issues, merged.yaml record, one push to fr
+ a second call prints "already closed out"
```

The driver runs it in process after a landing whose batch holds no post-merge gate. The
walker runs it at stage 8 when the last gate passes. Both call one function, which first
reads the `merged.yaml` record and stops when the feature is closed out.

A held archive is a result with reasons, not an empty success. The verb prints them and
exits non-zero; the driver stores a `closeout_hold` event keyed on the reasons and shows
one Need (#1925).

### D. Review without the diff (R17–R20)

`deliver` renders three sections into the PR body from the feature root: `## Requirements`
(the spec's table, verbatim), `## Test Plan`, and `## Plan` (phase titles and states). Each
ends with a link to the file at the pushed `fr` commit, so the link shows what the reviewer
is asked to accept even after later writes. The journal sections that print
"Not applicable" under quiet are rendered from the `fr` branch instead.

The `fr` branch stays unreviewed. A spec is reviewed by the `spec-review` step and by
whoever reads the PR body. This is a stated limit: a spec changed on `fr` after the PR
opened shows in the body only at the next `deliver` or `fr pr settle`.

### E. Configuration PRs by an app (R21–R23)

`fr.config.change` today pushes `fr-config-change/<kind>-<hash>` and opens the PR under the
operator's credential, which the operator cannot approve. The new path:

1. fr pushes the change as `fr-config-proposal/<kind>-<hash>`.
2. fr dispatches a workflow on the default branch (`fr-config-change.yml`) with that branch
   name.
3. The workflow, in an environment limited to the default branch, mints the app's token,
   re-creates the proposal's tree as a commit of its own on
   `fr-config-change/<kind>-<hash>`, opens the PR and deletes the proposal branch.

```mermaid
sequenceDiagram
  participant O as fr on the operator host
  participant G as forge
  participant WF as fr-config-change.yml
  O->>G: push fr-config-proposal/kind-hash
  O->>G: dispatch the workflow with that branch name
  G->>WF: run in the environment limited to the default branch
  WF->>G: mint the app token
  WF->>G: commit the same tree as fr-config-change/kind-hash, open the PR, delete the proposal
  O->>G: the operator approves and merges
```

The workflow copies a tree; it runs nothing from the proposal. The app (`super-fr-config`
here) is a second app, with contents and pull-request write on this repo alone. The release
app is not widened: its token can push to `main`.

### F. CI off the product tree (R24–R27)

- `fr` on a runner reads `origin/fr` and `origin/fr-config` through the view and the
  configuration space's ref reads. The jobs that need them already check out with full
  history.
- `scripts/ci_lane.py` and `scripts/build-site.py` share no code with `fr`. Each reads its
  one file with `git show origin/fr-config:.fr/<file>`, and fails when the ref is missing.
- `pages.yml` and the acceptance report lose their path triggers on `docs/acceptance/**`
  and `.fr/docs.yaml`; a schedule replaces them. Their links point at the `fr` commit.
- The release's migrate step and its list of artifact paths a release commit may touch are
  removed. Migration of `fr`-branch artifacts follows the existing context table: a
  workspace or a terminal migrates and commits to `fr`; CI migrates in place and commits
  nothing.

### G. The continuous queue (R28–R36)

What stays: the pure planner and the executor, stacked combinations on `fr-queue/**`, CI on
those pushes, landing by an atomic leased push or by forge merge, overlap ordering,
resolution of generated-file conflicts, hand-back of a red or conflicting combination,
patch-id approvals, `post_merge` once per landing, and the `landed` CI lane.

What goes:

- **Waves in the queue.** No `QueueRecord.wave`, no open or drain, no "wave N+1 opens after
  N clears". The planner admits ready entries in readiness order, subject to overlap.
- **The hold.** `fr-hold/queue`, its writer, `release.py`'s `check_hold` and `clear_hold`,
  and `release.yml`'s `fr-hold/**` trigger and relay job. The hold did two jobs: it kept a
  release from being cut between two landings of one wave, and it made one release per
  drain. R35a and R53 replace both: a release is cut once per train, and the next train
  waits for it. Two reads of the forge (the release check on `main`'s tip, a train's
  combination branch) take the place of a ref that both sides wrote.
- **Entry kinds.** One kind remains (R29). The DevOps stage's `chore/ops-*` PR and an
  operator's PR are code PRs under the same rule.

What is added:

- A closed set of entry states, computed for every known PR on every pass, printed on the
  queue line and stored, so a PR that is not moving always says why (#1933).
- PR-head failures use the existing `handback_owed`, `red_handback` and `conflict` path.
- The executor keeps no decision state between passes. `conflicts`, `trials`, wait timers
  and slot leases become events and fields of the queue record. A test runs each queue
  scenario once with a long-lived executor and once with a new executor per pass, and
  compares the decisions.
- The label event's head for a first approval, read from the forge's timeline.

Polling stays. It is the known cost of `d-queue-engine`.

Every PR the queue knows has one state (R31). The waiting list is a state, not a queue:

```mermaid
stateDiagram-v2
  [*] --> unapproved
  unapproved --> ready: approved at a recorded head
  ready --> red: own head red
  ready --> conflicts: conflicts with main
  ready --> gated: pre-merge gate pending
  red --> ready: the session pushes a fix
  conflicts --> ready: the session resolves
  gated --> ready: the gate passes
  ready --> waiting: post-merge gate, gates of another wave are open
  waiting --> ready: those gates pass
  ready --> in_train: main is free
  in_train --> landed: in the green prefix
  in_train --> ready: combination red or conflicting, handed back
  landed --> [*]
```

**When a final is cut.** A gate that is walked after its merge is what separates "merged"
from "released". Three designs handle that, and each has a cost:

| Design | Cost |
|---|---|
| Freeze integration until the gates pass (the hold) | #1916, #1923: the queue becomes the release gate |
| Release a commit behind the integration head (`develop` and `main`, or release branches) | a second long-lived branch with its own rules and CI, a back-merge of every release commit, and every fr reader of "the default branch" split into "integrated" and "released" |
| Cut candidates freely, promote to final when no gate waits (R35a, R36, R36a) | under constant gated work a final needs R36a's request |

This spec takes the third, with one rule that keeps finals coming (R36a): the changes
that wait on a gate at any moment all belong to one wave. So when that wave's gates pass,
nothing waits, and a final is cut. Ungated changes of later waves land meanwhile and ride
in that final.

Which PRs may join a train (R29, R36a):

```mermaid
flowchart TD
  A[PR is open, approved, green, no conflict, no pre-merge gate] --> B{post-merge gate?}
  B -- no --> T[joins the next train, from any wave]
  B -- yes --> C{merged PRs that still wait on a gate?}
  C -- all of its own wave --> T
  C -- some of another wave --> W[waiting list, no combination and no CI]
  C -- none --> D{is it of the lowest wave with a gated PR ready?}
  D -- yes --> T
  D -- no --> W
  W -- those gates pass --> C
```

| Case | What happens |
|---|---|
| Wave 3 lands, no gate | each of its trains ends in a final; one may hold ungated changes of wave 4 |
| Wave 5 has two gated batches; wave 6 has one ungated and two gated | the ungated one lands as a release candidate; the two gated wait; wave 5's gates pass, a final is cut; wave 6's gated land |
| A wave 5 gate fails | the fix is a PR of wave 5; the final waits for it; ungated work keeps landing |
| A gated wave 5 batch is slow to deliver | a ready gated PR of wave 6 lands; the wave 5 batch then waits for wave 6's gates and the final. A batch named in `after` still lands first |
| A gate cannot be walked for days | every later gated PR waits; the exits are `fr gate pass` with the walks recorded as owed (R7), or the `version` dispatch |
| A gated change is reverted | its gate label still holds the final until someone passes or withdraws it; this spec adds no automatic withdrawal |

The cost is stated: gated work lands one wave at a time, and a gated PR that waits drifts
from `main` while ungated PRs land ahead of it, so it is handed back for conflicts more
often. Waves order the work to keep conflicts low; a final is not tied to a wave boundary.

Ungated PRs cannot starve a final. The queue forms no train while the release of the last
one runs (R53), so no landing cancels that run, and it cuts a final when no gate waits.

The same cases on a time line. `T` is a train, `R` a release commit on `main`:

```text
case 1   no gate anywhere: a final after every train
main     ──T1(a b)──R 9.3.0──T2(c)──R 9.3.1──

case 2   wave 5: g1 g2 gated.  wave 6: u ungated, h1 h2 gated
main     ──T1(g1 g2)──R rc.1──T2(u)──R rc.2───────────R 9.4.0──T3(h1 h2)──R next rc.1──
waiting               h1 h2 ──────────────────────────┘ admitted once nothing waits
gates                 g1 passed ......... g2 passed ──┘ the pass starts the release run

case 3   a gate passes while train T2 is in CI
release  run of the gate pass: a train is in flight, cut nothing
main     ──T2 lands──R 9.4.0   one final, and T2 rides in it (when T2 holds no gate)

case 4   a release run and a train both built on tip X (a race the two reads missed)
         release pushes first: the train's push is refused, it is rebuilt on R, one more CI run
         train pushes first:   the release push is refused (superseded), the landing starts a run
```

**The release and the next train (R35d, R51–R53).** The release commit is a second writer
of `main`. Three ways to live with that were weighed:

| Design | `main` states the newest release | Cost |
|---|---|---|
| Release is a tag only; the version files never reach `main` | never | fr reads its own version to switch behaviour, so a checkout of `main` acts as an older fr |
| Release is a tag; the next train carries the release commit into `main` | one train late | `main` is always behind; an idle repo spends a CI run to land the commit alone |
| **Release commit lands on `main`; the next train is built on it (chosen)** | always | the queue waits for the release run after each train |

The rejected second design and the chosen one, as history:

```mermaid
gitGraph
  commit id: "T1 lands"
  branch tag-only
  commit id: "release 9.3.0" tag: "v9.3.0"
  checkout main
  commit id: "main still says 9.2"
  merge tag-only id: "T2 carries the release"
```

```mermaid
gitGraph
  commit id: "T1 lands"
  commit id: "release 9.3.0" tag: "v9.3.0"
  commit id: "T2, built on the release"
  commit id: "release 9.3.1" tag: "v9.3.1"
```

One train and its release, in order:

```mermaid
sequenceDiagram
  participant D as driver, the queue
  participant F as main on the forge
  participant C as CI
  participant R as release workflow
  D->>F: read tip T0, its release check is complete
  D->>C: push one combination built on T0
  C-->>D: green prefix a, b, c
  D->>F: push the train onto T0, refused unless the tip is T0
  F->>R: the push starts a release run at T1
  Note over D: no train is formed while the release check on T1 runs
  R->>R: read the gates, bump, run the whole suite at the new number
  R->>F: push the release commit onto T1 and tag it
  F->>R: run at the release commit, nothing to cut, check complete
  D->>F: read tip, now the release commit
  D->>C: push the next combination, built on the release commit
```

What a release run decides:

```mermaid
flowchart TD
  S[release run starts] --> K{started by a landing?}
  K -- yes --> G{does a merged PR since the last final wait on a gate?}
  K -- no --> F{is a train in flight?}
  F -- yes --> X[cut nothing, the end of the train starts a run]
  F -- no --> G
  G -- no --> FIN[final, with the fragments since the last final]
  G -- yes or unknown --> I{anything installable since the newest tag?}
  I -- yes --> RC[release candidate]
  I -- no --> N[no release]
  FIN --> P[whole suite at the new number, push onto the tip, tag]
  RC --> P
```

The two reads are for economy, not for safety. `release-ok` on the tip tells the queue a
release run is still working; a combination branch tells a release run a train is in
flight. Neither is a lock, and a dead driver or a hung workflow blocks nothing for longer
than its time limit. Safety is R35d: both writers push only onto the tip they built on
(case 4 above).

The stated cost: after every train the queue waits for one release run, which runs the
whole suite when it cuts something. PRs that become ready meanwhile form the next train.

**Fragments on the `fr` branch (R54, R55).** The pending fragments were "the files in
`.changes/`", emptied by each release. On the `fr` branch a fragment belongs to its
feature, and "pending" is the PRs merged since the last final tag. The `fr` branch has no
review, so a fragment is read as it stood at its PR's merge, where the PR body showed it.

What fills a train is "everything admitted and ready when `main` is free", up to the slot
count. No size has to be reached and no wave has to finish, so a lone PR lands at once on an
idle repo, and under load the trains grow by themselves while the one before is tested. A train that must reach a size, or hold a whole wave, waits on its slowest member:
that was the drain deadlock (#1916).

Not every gate instance holds a final (R36b). Today each one does (spec
`2026-11-29-tester-gate-walker` R5), so a repo whose production takes only finals could
never pass `tester@prod`: the final it needs waits for that gate. The repo names the
environments that are walked before a final:

```text
release.final_gates: [staging]          the default

tester, devops        no environment    hold the final      hold the close-out
tester@staging        listed            holds the final     holds the close-out
tester@prod           not listed        walked on the final holds the close-out
```

**Two runners.** The drive lease already admits one driver per scope across hosts, and an
expired lease of another holder is taken only by the operator. R34a adds the fence: a
runner that was paused past its lease and resumes cannot write, because each write names
the value it read. The runner therefore needs no service to be correct. A container that
runs the same driver for several registered scopes is a deployment choice, left out of this
spec.

```mermaid
sequenceDiagram
  participant A as runner on host A
  participant S as scope state and forge
  participant B as runner on host B
  A->>S: take the drive lease
  B->>S: start
  S-->>B: refused, host A holds the lease
  Note over A: paused past its lease
  B->>S: the operator runs fr triage lease take --yes
  A->>S: resumes and pushes with the value it read
  S-->>A: refused, the value moved, nothing changes
```

### H. The forge port and GitLab (R37, R38)

The queue's forge calls (PR view, commit checks, required checks, labels, label events,
comments, merge, branch rules) become one protocol in `fr/triage`, as `collect.Forge` is
for collection. The GitHub clients implement it as they do now. The GitLab client
implements it over the REST API: merge requests, pipelines of a commit as checks, protected
branch settings as rules, label events from resource label events. GitLab marks a merge
request merged when its commits reach the target branch by push, which is what `land: push`
relies on. `forge_refusal` keeps holding Gitea.

### I. The move (R15, R39–R46)

```mermaid
flowchart TD
  P1[plan 1, readers through one view, ledger root] --> P2[plan 2, close-out with no PR]
  P2 --> P3[plan 3, trains, no hold, release before the next train]
  P3 --> RH[rehearsal, a fixture in CI and then a throwaway clone]
  RH --> CO{{plan 4, cut-over op between waves, devops gate}}
  CO --> BR[six branches in flight run migrate-branch]
  BR --> P5[plan 5, change fragments on fr]
  P5 --> W3[three clean waves on super-fr, dispatch under quiet]
  W3 --> P6[plan 6, GitLab port, quiet default, deprecation notice]
  P6 --> RO{{org rollout op, fr-adopt-quiet.py}}
```

Order:

1. **Readers first.** Sections A to F land while this repo is still on `repo`; each is
   proven on quiet fixtures.
2. **The queue.** Section G lands; the hold is removed while no release is waiting on it.
3. **Rehearsal.** R45's scenario runs in CI on a fixture. Once, before the cut-over, the
   same steps run on a throwaway clone of this repo against a local remote, as an op whose
   evidence is the fold comparison and the validation result.
4. **Cut-over, between waves.** An op held by the devops gate: the queue is empty, no
   close-out is under way, open archive and export PRs are closed. The configuration app
   and the `fr-config` rule exist. Then: create the switch, migrate configuration, move
   artifacts, land the removal PR through the queue as a code PR. The files arrive on the
   `fr` branch already below `docs/fr/` (R47, R48), so `main` never carries a rename commit.
5. **Branches in flight.** Six open draft PRs carry artifacts. Each runs
   `fr placement migrate-branch` in its workspace; fr already refuses every other command
   on a drifted branch and names that one. There is no period in which both forms are
   accepted.
6. **Consumers.** Adoption is a setup a person runs once per repo (R23), because the app
   must be installed first. R40's notice waits for R41.
7. **The org's other repos.** After R41's criteria hold, the operator runs R49's script with
   the org names: first with no `--yes`, to read the list and install the app where it is
   missing, then with `--yes` on the repos chosen. The run is an op of the last plan; its
   evidence is the script's final listing with every name redacted.

`docs/triage/` (42 files) leaves `main` with R16. Pages and rules that name a path below
`docs/superpowers/` are rewritten to slugs (R20) in the removal PR.

## Design shape

Who writes which branch after the change:

```mermaid
flowchart LR
  S[session in a workspace] -- code PR --> Q[queue, one train at a time]
  S -- spec, plan, journals, run, change fragment --> FR[(fr branch)]
  Q -- one push per train --> MAIN[(main)]
  MAIN -- landing --> REL[release workflow]
  REL -- release commit and tag --> MAIN
  Q -- close-out, one write --> FR
  W[gate walkers] -- outcomes in the ledger root --> FR
  W -- passed label on the merged PR --> REL
  CFG[fr configuration change] -- proposal branch --> APP[config workflow, app identity]
  APP -- PR the operator approves --> FC[(fr-config branch)]
  D[driver] -- queue and batch state --> TR[(fr-triage branch)]
```

The pictures of each part are beside its text: the ledger root (B), close-out (C), the
configuration PR (E), PR states, admission, the cases, the train and its release, two
runners (G) and the order of the move (I).

```
main (product branch)                         fr (one branch, no review)
  packages/ plugins/ scripts/ tests/            features/<branch-slug>/
  docs/explainers, docs/*.md, docs/reference      OWNER BASE HEADS merged.yaml
- docs/superpowers/**      (2,525 files)          docs/fr/{specs,plans,journals,runs,usage}    renamed from docs/superpowers (R47)
- docs/acceptance/**       (  205 files)          docs/acceptance/features/*.yaml
- docs/triage/**           (   42 files)  ──┐   + ledger/<feature-id>/        post-merge amendments (R6)
- .fr/*.yaml, candidate-install             │
  .fr/isolation-allow      (stays)          │ fr-config (PR rule, app-opened PRs)
+ .github/workflows/fr-config-change.yml    │   .fr/{ci,docs,lenses,triage,profiles,plan-config}.yaml
                                            │   .fr/candidate-install
                                            └─ fr-triage/<scope-id>   (already the durable state)

packages/fr/src/fr/
  artifacts/view.py            + the one cross-feature / at-ref artifact reader (R1)
  triage/ledger.py, cursor.py, plan_overlap.py, drift.py, collect.py   ~ read through the view
  closeout.py, archive.py, debt/engine.py, gatebackfill/*, usage/compare.py   ~ same
  workflow/reachability.py     ~ quiet: pushed feature root on origin/fr (R42)
  acceptance/fold.py           ~ applies ledger-root amendments (R6)
  record/pr_body.py            ~ Requirements / Test Plan / Plan sections with pinned links
  config/change.py             ~ proposal branch + workflow dispatch
  triage/wave_queue.py         - waves, phases, hold, closeout_landed, entry kinds
                               + entry states (closed set), durable trials/conflicts/waits
  triage/queue_exec.py         - hold writer; executor holds no decision state
  triage/batch_closeout.py     ~ in-process, idempotent, no PR
  triage/queue_forge.py        + the queue's forge port
  real_glabclient.py           ~ implements the port
scripts/
  release.py                   - check_hold, clear_hold, migrate step, LIVE_ARTIFACT_RE
                               ~ fragments from origin/fr by merged PR; yields to a train in flight
  changes.py, check-change-fragment.py   ~ read the feature root on origin/fr
  ci_lane.py, build-site.py    ~ read .fr/ files from origin/fr-config
.github/workflows/
  ci.yml                       - bookkeeping lane, artifact-tests
  release.yml                  - fr-hold/** trigger, hold-relay
                               + release-ok, the job that always reports
  pages.yml, acceptance-report.yml   ~ schedule; read origin/fr
```

Queue, before and after:

```
before   wave N opens ─ hold open ─ batch PRs ─ export PR ─ close-out PR ─ drain ─ hold drained ─ release ─ hold cleared ─ wave N+1
after    train of ready code PRs ─ one combination ─ CI ─ one push ─ release commit on main (final when no gate waits, else RC) ─ next train on top
         close-out: one write to fr        gate pass, daily or operator: a release run under the same rule
```

## Verification

strategy: candidate
- artifact-view-one-reader: none — a tripwire test in CI fails any module outside `fr.artifacts` that joins an artifact directory to a root
- cutover-live: live — only the real repository, its open branches and its forge rules can show the move; it is the op the devops gate holds
- queue-continuous-live: live — a real PR landing on this repo with no hold, and a release run that follows it, need the released driver and the forge
- queue-gitlab-live: live — a real GitLab project is the only proof the port's reads and the push landing match the forge
- config-change-by-app: live — the app token, the environment and the review rule exist only on the forge
- org-rollout-live: live — only the orgs' real repos, their app installations and their rules can show the rollout
gate: devops
gate: queue-gitlab-live=tester
gate: config-change-by-app=devops
gate: cutover-live=devops
gate: queue-continuous-live=devops
gate: org-rollout-live=devops

## Test Plan

1. After the cut-over op: the default branch holds no file below `docs/superpowers/`,
   `docs/acceptance/` or `docs/triage/`; `fr acceptance status` and `fr debt` report the
   same rows and counts as before the move; each of the six in-flight branches was carried
   by `migrate-branch` or closed. (row `cutover-live`)
2. One batch is dispatched, lands through the queue and is closed out on the migrated
   repo. No hold ref exists, no close-out or archive PR was opened, a release run
   started from the landing, and the next train was built on its release commit. (row `queue-continuous-live`)
3. A configuration change is proposed with fr, opened by the app, approved by the
   operator and merged; the next `fr verification walk` runs the new `candidate-install`.
   (row `config-change-by-app`)
4. On a GitLab project (host redacted in every record): two merge requests are added to
   the queue, a combination is built and tested, both land by one push and read as merged.
   (row `queue-gitlab-live`)
5. The rollout script is run with the org names (redacted in every record): its listing
   names every fr-enabled repo with a state, each selected repo ends quiet with the app and
   the rule in place, and a second run changes nothing. (row `org-rollout-live`)

## Out of scope

- #1887, stealth gate workspaces in a devcontainer. It is a stealth-only capability, not a
  quiet defect; it stays refused with its message.
- A native forge queue (GitHub merge queue, GitLab merge trains). `d-queue-engine` rejected
  it; fr still holds a repo whose base branch requires one.
- Event-driven queue input (webhooks). The driver keeps polling.
- A hosted queue service for several repos. R34a makes one unnecessary for correctness.
- A `develop` branch or release branches (section G gives the reason).
- Walking post-merge gates before the merge on a pre-release build
  (`d-gates-before-merge-deferred`).
- Renaming `docs/acceptance/`.
- Review or protection of the `fr` branch.
- Removing the `repo` placement. It stays for a repo with no `origin` and is only
  deprecated elsewhere.
- Shared `reviewed:` stamp conflicts on product docs (#1889, #1907). They are product
  files and stay in the PR diff.
- Gitea in the queue.

## Implementation Plans

One spec, six plans, in the order of section I:

1. `metadata-readers`: R1–R7, R13–R15, R19, R20, R24.
2. `closeout-without-prs`: R8–R12, R16, R17, R18.
3. `continuous-queue`: R28–R36b, R51–R53.
4. `cutover`: R21–R23, R25–R27, R43–R48, and the two ops.
5. `fragments-on-fr`: R54, R55.
6. `queue-forge-port` and `quiet-default`: R37, R38, then R39–R42, R49, R50 and the rollout op.
