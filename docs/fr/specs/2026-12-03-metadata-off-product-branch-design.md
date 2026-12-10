---
fr_schema: 3
epic: metadata-off-product-branch#S1
---
# fr metadata off the product branch: readers and close-out

Design for sub-feature S1 (derio-net/super-fr#1949) of the epic `metadata-off-product-branch`
(derio-net/super-fr#1934). Every read of fr's artifacts goes through one view, so a repo on
the `quiet` placement is read correctly by the wave driver, `fr debt`, `fr status`, gate
backfill, usage and CI; close-out under quiet is one write to the `fr` branch with no PR; and
the PR body renders the spec. This spec first held the whole design, with four plans; on
2026-12-09 it was split into the epic (its decision D35) and cut down to what S1 builds.
The requirement ids are those of the spec this one was split from, so the reviews and the plan name them correctly; an id this spec does not hold belongs to another spec of the epic. The epic holds the decisions this spec builds on.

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
  `features/<feature-id>/docs/…`, in one worktree per repo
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


**Decisions.** This spec builds on the epic's decisions, in particular D4 (the review view:
the spec's requirements and Test Plan in the PR body), D6 (#1887 is out of scope) and D24
(the move from `repo` to quiet is one-way). The spec journal holds every decision as it was
answered.

## Requirements

| ID | Requirement |
|---|---|
| R1 | One module, `fr.artifacts.view`, answers every read of an artifact that is not the caller's own working copy: by kind, feature and commit. Under `repo` it reads the default ref's tree; under quiet it reads `origin/fr` below the feature's root; under stealth the tracking ref. It reads git objects and needs no worktree. The two partial readers that exist (`placement.merged.files_at`, `ops.placement.ArtifactCheckout`) read through it. |
| R2 | No module outside `fr.artifacts` joins an artifact directory to a root that the resolver did not give it, or passes an artifact path to git. The existing tripwire (`test_tripwire_artifact_paths.py`) is extended to fail both, including a join through a loop over path constants and a path string built for a git command. Its list of modules still to convert may only shrink. |
| R3 | A reader that cannot reach the artifacts it was asked for refuses, naming the placement and the ref it read. It never returns an empty result that reads as "none exist". |
| R4 | The wave driver finds a batch's run, spec, plan, journals and fragments under quiet: the ledger's rows and close-out read, the open PR's cursor, plan overlap, version drift, the intent anchor and the close-out's run lookup. It maps a PR to its feature by the PR's head branch, not by files in the PR diff. Gated rows, the rows-walked pass, the release's owed rows and the close-out read work as under `repo`. |
| R5 | `fr debt`, `fr status`, gate backfill, `fr gate pass`, `fr usage compare` and `fr usage backfill` read every feature root, not the caller's own and not the product checkout. Journal-owed debt, owed specs, owed journals and owed runs are reported under quiet. |
| R6 | A status change recorded after a feature merged (a walk, a gate pass, an issue link) reaches the effective matrix that every view folds, under quiet and stealth. `fr acceptance set-status --feature <slug>` writes it for that feature, whatever branch the caller is on. |
| R7 | A gate pass records, as a field, whether its walks ran or are still owed, and the tracker issue when owed. Close-out records a Test Plan step as run, and moves a row to `walked`, only for a pass whose walks ran; an owed pass leaves the step open and the row `walk-owed`, linked to the tracker. |
| R8 | Under quiet, close-out is one idempotent write to the `fr` branch, made by the driver when a landed batch holds no gate, or by the gate walker when the last gate passes. It opens no PR and starts no session. A second close-out of the same feature changes nothing and says "already closed out". |
| R8a | Under quiet both gate walkers (`fr ops gate`, `fr tester gate`) record every outcome, for every gate instance (today `devops`, `tester` and their `@<env>` forms; after R29a `ops-pre`, `ops-post`, `tester`, `ops-post@<env>`, `tester@<env>`), in the feature's ledger root on `fr`. No branch or PR is made to carry evidence (`chore/archive-<slug>`, and `chore/ops-<slug>` when no op changed a product file). When an op did change product files, `chore/ops-<slug>` holds only those and is a code PR like any other. The walker that passes the last held instance runs R8's close-out. |
| R9 | A close-out whose archive is held exits non-zero, prints each held step and the command that records its outcome, and never prints "closed out". The driver records the hold and shows a Need; it does not try again until the hold's cause changes. |
| R10 | `deliver` records the outcome "not applicable" for a Test Plan step whose text declares nothing to walk. |
| R11 | Close-out under quiet and stealth files the run's out-of-scope findings as issues, as it does under `repo` (#1883). |
| R12 | Repricing a usage file writes only below the feature that owns the run. No close-out writes another feature's files. |
| R13 | `stealth.find_run` finds an archived stealth run, and its caller reads the cursor beside it (#1882). |
| R14 | A gate stage that dies between its push and recording the pushed head recovers on the next run: when the remote head equals the local head, it records it and continues (#1881). |
| R15 | fr recognises its own `fr` branch by structure that exists on both sides of the 9.2 transition, not by the old root `settings.yaml`. A quiet repo created after 9.2 can be moved, and its `fr` branch is never taken as foreign. |
| R16 | The per-wave triage export PR and the `export.path` copy are removed. A scope's durable state is its `fr-triage/<scope-id>` branch alone. The architecture and origins pages render from the state directory. Before the export directory leaves the product branch, the inputs kept below it (judgements, origins, subsystems, the architecture fragments' sources) are copied to the scope's state branch. |
| R17 | The PR body carries the spec's requirements table and its Test Plan in collapsed sections, the plan's phase list, and the journal sections it carries under `repo`. Each links to its file at the `fr` commit that `deliver` pushed. |
| R18 | When the rendered body would pass the forge's size limit, the requirements table stays whole and the other sections are cut to their link, each saying it was cut. `deliver` refuses a live PR whose body lacks the requirements section. |
| R19 | Every brief and skill that names a spec, plan or journal gives the path the placement resolves. `fr-spec-reviewer`, `fr-progress`, `fr-acceptance` and `fr-dispatch` name no literal `docs/superpowers/` or `docs/fr/` path as the place to read or write. |
| R20 | `fr spec show <slug>` prints a spec's file path and its forge URL under every placement, for a live or an archived spec. Pages and rules on the default branch cite a spec by slug, never by path. |
| R24 | Every fr command a CI job runs resolves a quiet repo from the fetched `origin/fr` and `origin/fr-config`, on a detached checkout, and creates no worktree on the runner. A read whose ref is not fetched refuses and names the fetch. |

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
| The close-out's run lookup (`triage/wave_driver_items._cursors`) and the intent anchor (`triage/collect._anchor_file`) | not aware | no run; no anchor |
| Readers of the caller's own feature root that answer a question about every feature (`run.cursors.all_cursors` behind gate backfill and `fr gate pass`, `usage/backfill`, `debt/engine._run_branches`) | aware of one root | one feature only |

The unaware readers share one mistake: each builds "kind directory at some root or ref"
itself. `fr.artifacts.view` replaces all of them. It offers three reads: the files of a
kind for one feature, for every feature, and one file at a commit. A caller names the
feature by branch (`checked_feature_id`, which exists), which is how the driver maps a PR to its run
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
comment marker and in the ledger root. Today nothing reads the note at all: whenever a gate
passed, close-out records every missing Test Plan step as run (#1932).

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
gate walker that passes the last held instance runs it then. Both call one function, which first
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

### F. CI reads the fr branches (R24)

- `fr` on a runner reads `origin/fr` and `origin/fr-config` through the view and the
  configuration space's ref reads. The jobs that need them already check out with full
  history.

The rest of CI off the product tree (the lane classifier, the site build, Pages, the
acceptance report and the release's migrate step) is spec `2026-12-09-quiet-cutover`'s.

### G. Order

This spec lands while this repo is still on `repo`, and is proven on quiet fixtures.
Today's queue keeps running: under quiet it already makes no bookkeeping PR. `docs/triage/`
stops being written with R16; the cut-over (spec `2026-12-09-quiet-cutover`) deletes it
after its inputs were copied to the state branch.

## Design shape

Who writes the `fr` branch once a feature merged:

```mermaid
flowchart LR
  S[session in a workspace] -- spec, plan, journals, run --> FR[(fr branch, feature root)]
  D[driver] -- close-out, one write, no PR --> FR
  W[gate walkers] -- outcomes in the ledger root --> L[(fr branch, ledger root)]
  V[every reader] -- fr.artifacts.view --> FR
  V -- fr.artifacts.view --> L
```

```
fr (one branch, no review)
  features/<feature-id>/docs/...      frozen once the feature merged
+ ledger/<feature-id>/                post-merge amendments, journal outcomes, gate passes (R6, R7)

packages/fr/src/fr/
  artifacts/view.py            + the one cross-feature / at-ref artifact reader (R1)
  spec_locate.py               + fr spec show <slug> (R20)
  triage/ledger.py, cursor.py, plan_overlap.py, drift.py, collect.py   ~ read through the view (R4)
  closeout.py, archive.py, debt/engine.py, gatebackfill/*, usage/compare.py   ~ same (R5)
  acceptance/fold.py           ~ applies ledger-root amendments (R6)
  closeout.py, triage/batch_closeout.py   ~ in-process, idempotent, no PR (R8-R12)
  ops/product_pr.py            + an op's product files as a code PR (R8a)
  record/pr_body.py            ~ Requirements / Test Plan / Plan sections with pinned links (R17, R18)
  artifacts/paths.py           ~ read_space: origin/fr on a detached CI checkout (R24)
```

## Verification

strategy: candidate
- artifact-view-one-reader: none — a tripwire test in CI fails any module outside `fr.artifacts` that joins an artifact directory to a root
- gate-pass-walks-owed: none — unit tests in CI parse the old and new pass marker and pin what close-out records for each
- triage-export-removed: none — unit tests in CI show the pass plans no export entry and the config reader refuses `export.path`
- placement-defects-fixed: none — unit tests in CI reproduce each of the three defects on a real git fixture and show the fix

## Out of scope

- #1887, stealth gate workspaces in a devcontainer. It is a stealth-only capability, not a
  quiet defect; it stays refused with its message.
- Review or protection of the `fr` branch.
- Everything the epic's other sub-features build: epics under quiet (S2), the cut-over (S3),
  the gates and the queue (S4), the clean-up and the default (S5).

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-07-readers-and-closeout | `derio-net/super-fr` | `2026-12-07-readers-and-closeout` | — |
