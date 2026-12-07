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

**Decisions the operator made** (spec journal, 2026-12-05):

- `d-queue-engine`: keep fr's own queue as the only engine, slimmed. GitLab must be
  supported; Gitea need not be.
- `d-config-home`: configuration moves to `fr-config`, as quiet does today.
- `d-config-rule`: an app identity opens configuration PRs, and the operator approves them.
- `d-review-view`: the spec's requirements and Test Plan are rendered into the PR body.
- `d-verification`: the `candidate` strategy plus a rehearsal on a throwaway clone; the
  devops gate holds the cut-over.
- `d-settled-by-brief`: the brief itself settled three points: no hold, a hard cut-over with
  no period of two forms, and #1887 out of scope.

**Decisions from the operator's review** (2026-12-07):

- `d-waves-stay-in-triage`: batches are still judged and planned in waves; only the queue
  loses them.
- `d-dispatch-ahead`: a batch of a later wave is dispatched as soon as a session slot is
  free. Waves order the dispatch; they do not gate it.
- `d-docs-fr`: the artifact root `docs/superpowers/` is renamed `docs/fr/`, in the same move.
- `d-gates-before-merge-deferred`: walking tester gates before the merge on a pre-release
  build is not general (a client project or a running deployment has no staging to walk
  on). It waits for the separate work on gates at several points of a plan.
- `d-app-is-optional`: quiet needs no app. The app only lets a maintainer who works alone
  approve their own configuration PR; `fr init` never asks for it. When it is used, one
  app serves many repos of an org and installing it is a one-time act by a person, so fr
  never moves a repo to quiet by itself. The release app stays its own app per repo.
- `d-trains`: the queue drains into `main` one train at a time, in one push, and at most
  one release is cut per train. fr itself never moves `main` under a train.
- `d-final-when-possible`: a release that can be a final is cut as a final. It supersedes
  two earlier answers (a merge cuts a candidate at most; finals per wave). What stays of
  them: a change with no post-merge gate may land from any wave.
- `d-ready-first`: a late gated batch of a lower wave does not hold a ready gated PR of a
  higher wave.
- `d-release-in-train`: the release commit is the last commit of the train that it releases.
  CI tests it with the train, `main` always states its newest release, and only a train moves
  `main`. A release that is only a tag, and a release run between two trains, were both
  considered and rejected.
- `d-recoveries-are-designed`: every way a train can fail has a stated recovery, and the
  driver is tested against being stopped at every step.
- `d-fragments-on-fr`: change fragments move to the `fr` branch.
- `d-final-gates-by-environment`: a repo lists its environments and which of them hold a
  final. fr asks; it assumes no name. A gate with no environment holds one.
- `d-devops-gate-split`: the devops gate becomes two gates, `ops-pre` before the merge
  and `ops-post` after it. The names say what each gate holds: ops, as in `fr ops`. The post-merge gate is owed work like the tester gate and
  never stops the queue. Each gate can be run by its own session in its own ops profile,
  which the stations of #1656 need. Keeping one gate and deriving its two halves from its
  ops was considered and rejected for that reason.
- `d-driver-off-host-deferred`: a driver that needs no operator host is its own issue
  (#1937).
- `d-org-rollout-script`: a committed script moves every fr-enabled repo of the orgs the
  operator names when running it. It holds no org or repo name.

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
| R21 | A configuration change under quiet is proposed by fr as a branch and opened as a PR against `fr-config` by an app identity, through a workflow fr dispatches. The app authors the PR's commit, so the operator's approval satisfies a one-review rule that a later push cannot keep. |
| R22 | The app's key never reaches the operator's host. A repo without the app keeps today's behaviour: fr opens the PR under the operator's credential, and executable configuration is degraded until the rule is enforced. |
| R23 | The configuration app is one app per org, installed on each repo that adopts quiet; its key is an org secret limited to those repos. The app holds contents and pull-request write there and is a bypass actor of no rule, so its token pushes nowhere a person with write access cannot push. It is a second identity, though: one person with write access can have it open a PR against any branch and approve that PR alone, so on a repo whose default branch requires an approving review the app would remove the two-person guarantee for product code. The setup command is `scripts/setup-config-app.sh <owner>/<repo>`, shipped in the marketplace clone beside `scripts/setup-release-app.sh`. It checks the installation, opens a PR that adds the workflow `fr-config-change.yml` to the default branch, and creates the `fr-config` ruleset; it refuses to add the workflow to a repo whose default branch requires an approving review unless `--accept-single-approver` is given, and R49's listing names such repos; without the app it creates the ruleset alone and says that a second reviewer must approve configuration PRs. No fr command requires the app. `docs/merge-protection.md` documents it for consumers. The release app stays a separate app per repo. |
| R24 | Every fr command a CI job runs resolves a quiet repo from the fetched `origin/fr` and `origin/fr-config`, on a detached checkout, and creates no worktree on the runner. A read whose ref is not fetched refuses and names the fetch. |
| R25 | This repo's CI works with artifacts and configuration off `main`: `validate-artifacts`, `fr acceptance check`, `fr docs check`, the site build, the lane classifier's `request_label`, and the acceptance report and Pages deploy. The Pages deploy and the debt job run on a schedule and on pushes to `main`. |
| R26 | The `bookkeeping` CI lane and the `artifact-tests` job are removed. A test that reads this repo's fr artifacts fails when it cannot reach them; it never passes over an empty tree. |
| R27 | The release no longer migrates or commits fr artifacts. On the `fr` branch an fr writes a migration only to the feature root of its own branch, in a commit of its own; a merged feature's root is frozen and never migrated. A read across features applies the registered migrations in memory to a root with an older stamp, and names, without failing the other roots, a root whose stamp is newer than this fr. So a PR that moves a kind's version changes no other session's artifacts before its release. `validate-artifacts` on `main` accepts a stale artifact that a registered migration moves. |
| R28 | The queue has no waves, no open or drained phase and no hold. One queue per repo runs whenever the driver runs; an entry is admitted when it is ready. Batches are still judged and planned in waves. A batch is dispatched as soon as a session slot is free and every `after` it names is met (the named batch has landed, and R29e), lowest wave first; it does not wait for the wave before it (`d-dispatch-ahead`). |
| R29 | The queue has one entry kind, a code PR, with one admission rule: open, approved at a recorded head, its own head green, not conflicting, no pre-merge gate pending, and R36a's rule for a PR with a post-merge gate. The close-out, archive, export and housekeeping kinds are removed; their old events are still read. |
| R29a | The devops gate is two gates. `ops-pre` holds the merge and takes no environment. `ops-post` is a post-merge gate with one instance per environment (`ops-post@<env>`); it holds the close-out and, under R36b, a final. A run carries `ops-pre` exactly when its plan has an op of `phase: pre-merge`, and `ops-post` when its plan has an op of `phase: post-merge` or its spec names the gate; a plan whose ops cannot be read carries both. A PR whose plan has no pre-merge op is therefore not held before its merge. A PR that was merged while its `ops-pre` was not passed holds a final like an unscoped instance, and `fr release status` names it. An environment name has at most 29 characters for every gate, so that `gate:ops-post@<env>-passed` fits the forge's limit of 50; fr refuses a longer one where it is written (a spec's `environments:` line, an op's `env`, the repo's list of R36b), and R29b's migration refuses a live artifact that has one, naming it. |
| R29b | The name `devops` is no longer written. One function reads it, for every carrier. It is `ops-post` in a spec's `gate:` lines, in a spec journal's exit baseline and `gate=` tokens, in a strategy manifest, a Test Plan tag, an ops tag, a triage remap, a gate-backfill plan file, a ledger-root record (R8a), and a tracker or gate-pass marker comment. On a PR label, `gate:devops` is `ops-post`, and also `ops-pre` while the PR is open and its plan has a pre-merge op or cannot be read; `gate:devops-passed` and `gate:devops@<env>-passed` are the pass of the matching `ops-post` instance, so an old held label and a new passed label cancel. `fr migrate artifacts` rewrites the live artifacts (R57); labels and comments on the forge are not rewritten. A DevOps stage in flight at the upgrade keeps its host-side state, which is read under the old instance names. `ops-pre` is never written by hand as a gate line: it comes from the ops alone. |
| R29c | A PR with `ops-pre` not passed is not admitted to the queue (state `gated`). The pre-merge unit passes the gate as stage 2 releases a PR today: no pre-merge op is open, the required checks are green, the operator confirms, a marker comment names the verified head and patch-id, and the label `gate:ops-pre-passed` counts only when an actor with write access added it. A change of the PR's diff after the pass voids it, as it voids an approval (R33), and fr removes the label. `fr-queue:release` is still read, with its marker, as that pass. |
| R29d | Post-merge ops are run in landing order. The post-merge unit refuses to start the ops of a PR at an environment while a PR of the same repo that landed earlier has its `ops-post` instance at that environment open, and names that PR. An instance with no environment orders against every instance of a later PR. The exit for an earlier PR whose ops cannot be run is a recorded skip of the order, `fr ops gate --gate ops-post[@<env>] --before <PR> --why <reason>`: it is written to the later feature's ledger root and closes no op of the earlier PR. The unit reads each op's status live on the default branch's tip, never the state at the PR's own landing. |
| R29e | A batch's `after` on a batch whose PR carries `ops-post` is met when every instance of that gate has passed, not at the merge. An epic's `needs` waits at least that long, because the issue of a gated PR stays open until its gates pass. |
| R29f | Each of the two gates is one unit of work that a separate session can do: `fr ops gate --run <id> --gate ops-pre` and `--gate ops-post[@<env>]`. The post-merge unit needs no state from the host that ran the pre-merge unit. It takes its trust from the forge alone (the merged PR, its labels, and the `ops-pre` marker with its head when there is one), repeats stage 1's refusals on the merged revision, and keeps its resume state on its own host. It reads the feature's ledger root as evidence only, under section B's label condition. An ops profile may name the gates and environments it serves; fr refuses to run a gate's ops in an ops profile that names others. |
| R29g | A PR with `ops-post` is admitted under R36a like one with a tester gate, takes any place in its train, and no train waits for its post-merge ops. `fr-queue:postmerge-done` is no longer written, and a recorded one holds nothing. |
| R30 | The continuous queue serves only a repo whose artifacts are off the product branch. From the release that carries it, the batch engine refuses a repo on the `repo` placement, naming `fr placement move --to quiet`; the kinds R29 removes exist only for that placement. A repo whose placement cannot be read is refused as unread, not as `repo`. The release before that one (the cut-over plan's) makes every `fr triage batch` and `fr triage queue` command on a `repo` repo print that the next major release will refuse it. |
| R31 | Every PR the queue knows (a batch's, or one the operator added) is on the queue line with exactly one state from a closed set, including `red at <sha>: <checks>`, `conflicts: <paths>`, `unapproved` and `gated: <gate>`. |
| R32 | A PR whose own head is red or conflicting is handed back to its session the way a failed combination is, and becomes a Need after a grace period. `fr triage queue add` on such a PR says so at once. |
| R33 | A first approval is recorded at the head the approver labelled: the newest head pushed before the time of the label event, read from the forge's push record of the head branch (on GitHub the repository activity log, which gives each push's time with the head before and after it and still answers for a deleted branch; a commit's own date is not a push time, so the PR timeline's commit events do not serve). A PR from a fork, and a forge with no such record, cannot tell the order. When that order cannot be told, or the head moved after the label and the change is not a clean succession by patch-id, the approval is refused and shown as `unapproved` (#1815). |
| R34 | Every fact a queue decision reads (build conflicts, trial results, check waits, slot leases) is in the scope's durable state. A driver that runs one process per pass decides exactly as a long-lived one does (#1912). |
| R34a | The queue runs only under the scope's drive lease. A second runner on another host is refused with the holder's name. A runner writes the scope's state only under the lease it read, and reads the lease again just before each landing push; when another holder has it, it stops and pushes nothing. A stale runner's label or comment written in that last moment is not prevented; the new holder converges over it (R34b). |
| R34b | A driver stopped at any step of a train (slots pushed, CI read, landing pushed, close-out written) is followed by a new driver that reaches the same end state: no PR lands twice, none is lost, and no slot is tested again whose result is in the durable state. A test stops the driver after each step and checks this. |
| R35 | The hold writer goes with R28. The switch op deletes the remote `fr-hold/queue` ref once the installed driver writes none. In the clean-up `release.py` reads no hold and the `hold-relay` job is removed; until then a missing hold reads as not held. The release workflow's check (R51) runs on every push to `main` and daily. |
| R35a | Under `queue.release: train` a release is made by a train. Each slot ends with the release commit for the PRs up to that slot, and CI tests the slot with it, so the suite runs at the new number. One rule decides it, for the merged PRs since the last final plus the PRs of the slot: when no gate instance that holds a final (R36b) waits, a final, if a fragment is pending or the newest tag is a release candidate; when one waits or the gate state cannot be read, a release candidate, if anything installable changed since the newest tag; otherwise no release commit. The number is computed from the tags. `queue.release: train` needs `queue.land: push` and a release program (R56) and is refused without them. Under `none` the queue makes no release. The old value `workflow` keeps today's path until the clean-up (R35); from that release the queue refuses a repo that still names it (`queue-held`, with the reason), and `fr triage check` names `train` and `none` as the two values to choose from. The merge-ref trust (`trust_merge_ref`) proves only a slot that carries no release commit. |
| R35b | The queue works in trains. A train is the set of admitted PRs that are ready when no other train is being tested or landed; fr closes it, builds its slots, tests them and lands the green prefix in one push. A PR that becomes ready later joins the next train, for which nothing is built until this one has ended. fr never moves `main` under its own train; a change that reaches `main` outside the queue does, and the train is then built again (R35d). A train holds at most the configured number of slots. |
| R35d | fr's only writer of `main` is a train: one push, refused unless `main` is still the tip the train was built on. The release workflow pushes tags only, and the release app is no bypass actor of any rule on `main`. A stale-tip refusal builds the train again. Any other refusal of the push (a rule, a missing permission) halts the queue with a Need that names it, and nothing is built again until it is cleared. |
| R35e | The setup script and `docs/merge-protection.md` name the identity that pushes a train: any identity with write access, with no bypass. Under a required-checks rule the forge admits a push whose tip already carries the required check: this repo's queue has landed that way under `require ci-ok` since 2026-11-22, with the release app as that rule's only bypass actor (read from the rulesets and the repository activity log on 2026-12-07). A train's tip is its release commit, which is the commit CI tested (R35a), so the same holds. Under `queue.release: train` the release app is a bypass actor of no rule. |
| R36 | A gate pass on a merged PR makes a release owed at once (R52), so a final follows its last gate on the driver's next pass, not on a daily run (#1923). |
| R36a | A PR with a post-merge gate is admitted only when every merged PR that still waits on a gate belongs to its own wave. When none waits and several waves have gated PRs ready, the lowest wave goes first. A PR with no post-merge gate is admitted from any wave. A gated PR that is not admitted is on the waiting list, which is not the queue: fr builds no combination for it and runs no CI, shows it as `waiting: gates of wave <N>` with the PRs it waits on, holds no session slot, and reports a conflict with `main` without handing it back until it joins. A gated PR the operator adds belongs to the wave whose gates are open, or to the lowest open wave. `fr release status` names every PR and gate instance a final waits on. |
| R36b | A repo's configuration lists its environments and says for each whether its gate instances hold a final (`environments:` in `.fr/settings.yaml`, with `holds_final: true \| false` per name). The unscoped instances (`tester`, `ops-post`), which a spec with no environment has, always hold a final. An instance at an environment that does not hold one (`tester@prod`) holds the feature's close-out only, and R36a does not count it. A spec's own `environments:` line must name a subset of the repo's list and keeps its own order. fr has no default: a spec that names an environment the repo does not list is refused at the `brainstorm` resolve, naming the setting; `fr settings init` asks for the environments at a terminal; and until the list exists every instance holds a final, which `fr release status` says. `fr release status` shows each waiting instance as holding the final or not. |
| R39 | `fr settings init` with no flag creates the quiet switch on `fr-config` when the repo has an `origin` and its default branch holds no fr artifact and no `.fr/settings.yaml`, and prints each setup step the repo still lacks (the app's installation, the `fr-config` rule). `--repo` writes the product file. A repo with no `origin` gets the product file, with a line that says why. A repo whose default branch already holds artifacts is refused, naming `fr placement move --to quiet`. fr never changes a repo's placement by itself: a repo with no switch stays `repo`, and the model's default does not change. |
| R40 | A repo on `repo` with an `origin` prints one deprecation notice per process naming the setup command and `fr placement move --to quiet`. Nothing is moved unasked. |
| R41 | R40's notice is in the code from this spec's last plan but is printed only when one constant says so. A later PR sets it, after: three consecutive waves on super-fr with no open issue labelled `placement-defect`, and runner dispatch works under quiet (R42). |
| R42 | Dispatch reachability under quiet is "the spec and plan are in a pushed feature root on `origin/fr`". `fr apply --to` and the bridge's plan discovery work under quiet across feature roots, read through the view (R1) with no worktree made in the bridge's checkout; the bridge refuses loudly when it cannot read them, and never reports no plans. A work item's refs name the feature root. The cncd runner's payload carries the spec file with the plan folder. |
| R43 | `fr placement move` carries every tracked file below the two artifact trees, including `docs/acceptance/evidence/`. A row's ref to a file below either tree is resolved through the artifact view (R1) after the move, under the old root's name too (R48), so `fr acceptance check` still passes. The move's last step removes from the product branch the two artifact trees and the product copies of the configuration files it carried to `fr-config` (R43a), and no other path: R16 retired the key that named an export directory, so the move cannot know one. This repo's removal PR also deletes `docs/triage/` and what is left below `.changes/` (its README), as a step of its cut-over op. |
| R43a | `fr placement move --to quiet` creates `fr-config` at its switch step, after the copy and its verification (a move that stops earlier leaves the placement `repo`), in one commit that holds the switch and every configuration file, `.fr/plan-config.yaml` and `.fr/profiles.yaml` included. That step needs no switch on the `fr` branch and runs before the branch's rule exists, so it opens no PR; the setup of R23 creates the rule afterwards. When `fr-config` already exists, a file that differs goes through R21. |
| R44 | The move refuses while any queue entry is building or landing, any close-out is under way, or an archive or export PR is open, or a change fragment on the product branch has not been released. It names each blocker. |
| R45 | A rehearsal scenario moves a fixture repo of this repo's shape (live and archived artifacts, fragments with amendments, an in-flight branch, configuration) against a local remote, then checks: the fold is equal, `fr validate artifacts` passes, `migrate-branch` carries the in-flight branch, a stubbed-forge batch dispatches, lands, closes out with no PR, the reverse move restores the two artifact trees and the configuration files and nothing else, and `fr run adopt <plan slug>` takes a plan that no run has started on the moved clone: it moves the plan and its journal from the `moved/<spec slug>` feature root into the caller's feature root in one commit on `fr`. |
| R46 | After the move, no file on the default branch lies below `docs/superpowers/`, `docs/fr/`, `docs/acceptance/` or `docs/triage/`, and a tripwire fails a PR that adds one. `.changes/` joins that list when the fragments move (R54). |
| R47 | fr's artifact root is `docs/fr/` under every placement (`features/<feature-id>/docs/fr/…` on the `fr` branch). The name is one constant in `fr.artifacts.paths`; skills, rules, briefs and hooks take it from there or from `fr settings paths`. `docs/acceptance/` keeps its name. |
| R48 | `fr placement move` and `fr migrate artifacts --yes` rename `docs/superpowers/` to `docs/fr/`, the archive below `implemented/` included, as path moves that change no file's bytes. For one minor release a reader that finds only the old root refuses, naming `fr migrate artifacts --yes`; the fr-enabled test of the hooks, the OpenCode plugin and `validate-plans.sh` accepts either root for good, so an unmigrated repo's base clone stays gated. |
| R49 | A committed script, `scripts/fr-adopt-quiet.py`, takes org names as arguments and holds none. It lists each org's repos, keeps those that are fr-enabled by the hooks' test, read from the default branch and from the placement switch on `fr-config`, and prints one line per repo with its state: `repo`, quiet, without the app (which is optional), missing the `fr-config` rule, blocked (with each blocker of R44 and each open branch that carries artifacts), or archived or unreadable. It writes nothing without `--yes`. |
| R50 | With `--yes` the script runs, for each repo the operator selects, in a clone it keeps between runs: `fr placement move --to quiet` (R43a) for a repo that holds artifacts, or `fr settings init` for one that holds none; the setup of R23; and it opens the removal PR itself. When the move pauses on a configuration PR, the script says so and goes on to the next repo. It stops at the first refusal of a repo, says which step refused, and goes on to the next repo. A second run skips every step already done. Its clones, its plan and its log are written outside every repo, and no org or repo name reaches a committed file. The rollout is an op of the last plan: `fr ops apply` runs the script with the terminal attached, and the script asks for the org names there. |
| R51 | After a landing the release workflow checks `main`'s tip and runs no suite. The release commit records its inputs in its message: the `fr` commit its fragments were read at, the last final tag, and the gate instances that waited. The workflow tags the tip and publishes the release when the commit changes only version files against its parent (or none, R53b), the recorded `fr` commit is on `origin/fr`, the number follows from the recorded inputs, and, for a final, no holding gate waits when the check runs. The check runs on every push to `main` and daily; tagging a tagged commit changes nothing. Notes are found by the tag, not by a commit subject. The `change-fragment` and `version-sync` jobs accept a release commit as the last commit of a queue branch and nowhere else. |
| R52 | When a release is owed, no PR is ready and no release is blocked (R53), the driver forms a train that holds only the release commit. A release is owed when R35a's rule gives a final or a release candidate for `main` as it stands. So a gate pass, and a change that reached `main` outside a train, are each released by the next train. `fr triage queue release --version <X>` forms such a train with a number the operator names; it replaces the workflow's `version` dispatch. |
| R53 | When the first red slot of a train is red, fr tests that slot once more without its release commit. Red again: the PR is handed back, as today. Green: the release is at fault. The slots before it land with their release, and the next train carries a release commit once more. When that one is at fault too, the release is recorded as blocked at that number with the failing checks, and a Need is shown. While a release is blocked a train carries no release commit, so PRs keep landing, the fix among them. `fr triage queue release --retry` lifts the block. |
| R53a | Just before the landing push the driver computes the release of the landing slot again, from the tags, the gate labels and the fragments as they then stand. When the result (kind, number or notes) differs from the one that was tested, the train does not land and is built again. |
| R53b | A release commit on `main` that the workflow does not tag (the check refuses it, or the tag push failed) is reported by the workflow with the reason, in one issue it keeps current. A later run of the check tags it when the check passes. Otherwise the next train makes a new release commit with the number the tags give, also when the version files already state that number; that commit then changes no file. Only the newest release commit of a number is ever tagged, so an untagged one is never installed and blocks nothing. A test covers an untagged commit followed by a train. |
| R53c | The daily run of the release workflow files, and later closes, one issue when a release has been owed (R52) for longer than a configured time: the driver is not running, or cannot land. The way out is a running driver; no workflow makes a release. |
| R54 | A change fragment is an fr artifact in the feature's root on the `fr` branch, written by `fr change add` (bump and summary, as now). The `change-fragment` CI job reads it there for the PR's head branch, the PR body shows the bump and the summary, and `.changes/` leaves `main`. For a PR with no feature root, such as one from a fork, a maintainer runs `fr change add --branch <head>`. Under the `repo` placement nothing changes: fragments stay in `.changes/` and a release deletes the ones it consumed. |
| R55 | A release takes its bump and its notes from the fragments of the PRs merged since the last final tag, plus the PRs of the slot when a train makes it (R35a), each read at one `fr` commit. The release commit records that commit in an `fr-commit:` trailer, whether today's workflow or a train (R51) made it. Nothing is deleted, and a later write to a fragment changes no release that was made. |
| R56 | The release program is the repo's own, named in its configuration as an argument list (`queue.release_program`; here `scripts/release.py`'s new entry). Given a tree and the facts fr read from the forge, it makes the release commit or says none is due. The driver runs the copy on `main`'s tip, never the copy in a slot, on its own host with no forge credential in the environment. A PR that changes the program takes effect from the train after it lands. |
| R57 | Every shape this spec changes ships its stamp bump, its registered migration and its validator in the PR that changes it, as the artifact-versioning rule asks: the new `change-fragment` kind; ledger-root amendments in the acceptance fragment kind; the `walks` and `tracker` fields of a gate pass; the locators moved by the `docs/fr/` rename; and the triage judgements schema, which loses `QueueRecord.wave` and four entry kinds and gains durable trials, conflicts, waits and states; the triage facts schema, for `queue.release: train` and `queue.release_program`; and the gate name (R29b) in every kind that carries one: specs (their `gate:` lines and Test Plan tags), spec journals, strategy manifests and the triage judgements; the `environments:` list of `.fr/settings.yaml` (settings schema 4); and the gates an ops profile names (the `profiles` kind). The new values of `queue.release` and `queue.release_program` in `.fr/triage.yaml` are read by the release that ships before the switch op sets them. A removed field freezes the old shape as a legacy reader, and old queue events are still read (R29). |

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

### E. Configuration PRs by an app (R21–R23)

`fr.config.change` today pushes `fr-config-change/<kind>-<hash>` and opens the PR under the
operator's credential, which the operator cannot approve. The new path:

1. fr pushes the change as `fr-config-proposal/<kind>-<hash>`.
2. fr dispatches a workflow on the default branch (`fr-config-change.yml`) with that branch
   name.
3. The workflow mints the app's token from the org secret (R23),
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
installed on. Its key is an org secret, which every workflow of those repos can read, a
branch's workflow included. That is accepted because the app bypasses no rule: its token
pushes nowhere a collaborator cannot push, and a configuration PR it opens still needs the
operator's approval. The limit: the app is a second identity, so one person can have it open
a PR against any branch and approve it alone. That costs nothing where the default branch
has no review rule (this repo), and the setup command refuses a repo that has one unless
the operator accepts it by flag (R23). The release app is different (it bypasses a rule on `main` until the
switch), so its key stays in an environment and it is not widened.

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

- **The devops barrier.** Today nothing lands behind a devops PR until its post-merge ops
  are done, so the queue waits for a person. Post-merge ops become owed work (R29g), run
  in landing order (R29d).
- **Waves in the queue.** No `QueueRecord.wave`, no open or drain, no "wave N+1 opens after
  N clears". The planner admits ready entries in readiness order, subject to overlap.
- **The hold.** `fr-hold/queue`, its writer, `release.py`'s `check_hold` and `clear_hold`,
  and `release.yml`'s `fr-hold/**` trigger and relay job. The hold did two jobs: it kept a
  release from being cut between two landings of one wave, and it made one release per
  drain. R35a replaces both: a train carries its own release, so no release run exists
  between two landings and there is nothing to hold.
- **Entry kinds.** One kind remains (R29). An operator's PR is a code PR under the same
  rule, and so is the DevOps stage's `chore/ops-*` PR, which exists only when an op changed
  product files (R8a).

What is added:

- A closed set of entry states, computed for every known PR on every pass, printed on the
  queue line and stored, so a PR that is not moving always says why (#1933).
- PR-head failures use the existing `handback_owed`, `red_handback` and `conflict` path.
- The executor keeps no decision state between passes. `conflicts`, `trials`, wait timers
  and slot leases become events and fields of the queue record. A test runs each queue
  scenario once with a long-lived executor and once with a new executor per pass, and
  compares the decisions.
- The head a first approval was given at. A label event carries a time and an actor, no
  head, so fr takes the newest head pushed before that time from the same timeline (R33).

Polling stays. It is the known cost of `d-queue-engine`.

Today one devops gate lies on both sides of a merge, and one label drives two holds: the
merge waits for a person even when the plan has no pre-merge op, and the queue stops after
the landing until the post-merge ops are done. It becomes two gates (R29a to R29g):

```diff
                  before the merge                 | after the merge
- gate:devops     stage 1  pre-merge ops           | stage 4  post-merge ops, per instance
-                 stage 2  release to the queue    | holds the next landing, the close-out
-                 holds every devops PR            | and the final
+ gate:ops-pre    pre-merge ops; holds the merge   | nothing
+                 only when the plan has one       |
+ gate:ops-post   nothing                          | post-merge ops, per instance
+                                                  | (ops-post, ops-post@staging)
+                                                  | owed: holds the close-out and the final,
+                                                  | never the queue
  gate:tester     nothing                          | walks, per instance; holds the close-out
                                                   | and the final (R36b)
  environments    never                            | only here
  holds a final   -                                | unscoped instances, and environments with
                                                   | holds_final (R36b)
```

Each gate is one unit of work with its own ops profile, so one session can do the first
and another the second, with different credentials:

```mermaid
sequenceDiagram
  participant A as session, pre-merge ops profile
  participant Q as queue
  participant M as main
  participant B as session, post-merge ops profile
  participant L as forge labels and fr branch
  A->>A: fr ops gate --gate ops-pre, runs the pre-merge ops
  A->>L: gate:ops-pre-passed, marker with head and patch-id
  L-->>Q: the PR is no longer gated
  Q->>M: lands the PR in a train, anywhere in it
  Q->>M: later trains land, none waits
  B->>M: reads the ops' status on the tip
  B->>B: fr ops gate --gate ops-post@staging, in landing order (R29d)
  B->>L: gate:ops-post@staging-passed, outcome in the ledger root
  Note over M: a final is cut when no instance that holds one waits (R36b)
```

What replaces the barrier where order matters: an epic's `needs` and a batch's `after` both
wait for the gate, not for the merge (R29e), so work that depends on an op is not started
or landed before the op ran. Work with no stated dependency may land before it. That is
accepted (`d-devops-gate-split`).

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
| Wave 3 lands, no gate | each of its trains that brings a fragment ends in a final; one may hold ungated changes of wave 4 |
| Wave 5 has two gated batches; wave 6 has one ungated and two gated | the ungated one lands as a release candidate; the two gated wait; wave 5's gates pass, a final is cut; wave 6's gated land |
| A wave 5 gate fails | the fix is a PR of wave 5; the final waits for it; ungated work keeps landing |
| A gated wave 5 batch is slow to deliver | a ready gated PR of wave 6 lands; the wave 5 batch then waits for wave 6's gates and the final. A batch named in `after` still comes first (R28) |
| A gate cannot be walked for days | every later gated PR waits; the exits are `fr gate pass` with the walks recorded as owed (R7), or `fr triage queue release --version` |
| A gated change is reverted | its gate label still holds the final until someone passes or withdraws it; this spec adds no automatic withdrawal |

The cost is stated: gated work lands one wave at a time, and a gated PR that waits drifts
from `main` while ungated PRs land ahead of it, so it is handed back for conflicts more
often. Waves order the work to keep conflicts low; a final is not tied to a wave boundary.

Ungated PRs cannot starve a final. No release run exists that a landing could cancel: the
first train formed after the last holding gate passed carries the final.

The same cases on a time line. `T` is a train; its last commit is the release:

```text
case 1   no gate anywhere: every train that brings a fragment ends in a final
main     ──T1(a b + 9.3.0)──T2(c + 9.3.1)──

case 2   wave 5: g1 g2 gated.  wave 6: u ungated, h1 h2 gated
main     ──T1(g1 g2 + rc.1)──T2(u + rc.2)────────T3(9.4.0)──T4(h1 h2 + next rc.1)──
waiting               h1 h2 ─────────────────────────────────┘ admitted once nothing waits
gates                 g1 passed ...... g2 passed ─┘ a final is owed, no PR is ready:
                                                    T3 holds only the release commit

case 3   g2 passes while T2(u) is in CI
         before the push the driver computes T2's release again: now a final, not rc.2
main     ──T2 is built again as (u + 9.4.0) and lands──        one more CI run

case 4   a hand merge moves main while T2 is in CI
         T2's push is refused, T2 is built again on the new tip; its release covers both
```

**The release rides on the train (R35a, R35d, R51–R53c).** The release commit is not only
documentation here: fr reads its own version to switch behaviour, so a new number has to be
tested. Four places for it were weighed:

| Design | `main` states the newest release | Cost |
|---|---|---|
| A tag only; the version files never reach `main` | never | a checkout of `main` acts as an older fr |
| A tag; the next train carries the release commit into `main` | one train late | `main` is always behind |
| A release run pushes the commit to `main` between two trains | always | a second writer of `main`; the queue waits for a whole suite run after every train, and two time limits guard the wait |
| **The last commit of the train (chosen)** | always | the driver makes releases, so the recoveries below are part of the design |

```mermaid
gitGraph
  commit id: "a"
  commit id: "b"
  commit id: "release 9.3.0" tag: "v9.3.0"
  commit id: "c"
  commit id: "release 9.3.1" tag: "v9.3.1"
```

Nearly everything a release holds is known when the train is built: the bump comes from
the fragments, and candidate or final from the gate labels. What is not known is which
PRs land, so every slot carries the release of its own prefix:

```text
slot 1   tip + a          + release(a)        CI green
slot 2   tip + a + b      + release(a b)      CI green   ← lands, exactly as tested
slot 3   tip + a + b + c  + release(a b c)    CI red     → c is tested once without its release
```

The release commit is made by the repo's release program (R56), run by the driver from
`main`'s tip: that copy is reviewed, a slot's copy is not. A repo with no such program has
`queue.release: none`: the queue makes no release, and a release workflow of the repo's own
is a writer outside the queue. The old value `workflow` is refused once the clean-up has
removed its path: the repo states `train` or `none`, so that no repo ends without releases
by a silent reading of an old setting.

Who may push a train (R35e): any identity with write access. `docs/merge-protection.md` says
today that a required-checks rule refuses the driver's push unless the pusher is a bypass
actor; that is wrong for a tip that already carries the check. The queue has pushed such
tips to `main` under `require ci-ok` since 2026-11-22 as a plain user, and a train's tip is
the release commit CI tested. The page is corrected with the switch.

One train, in order:

```mermaid
sequenceDiagram
  participant D as driver, the queue
  participant F as main on the forge
  participant C as CI
  participant R as release workflow
  D->>F: read tip T0, tags, fragments, gate labels
  D->>C: push the slots, each ending in its release commit
  C-->>D: slots 1 and 2 green, slot 3 red
  D->>F: compute the release of slot 2 again, unchanged
  D->>F: push slot 2 onto T0, refused unless the tip is T0
  F->>R: the push starts the check, no suite
  R->>F: tip is a release commit with the number computed here, tag it and publish
  D->>C: next train at once, built on the new tip
```

What release a slot carries (R35a, R36b):

```mermaid
flowchart TD
  S[slot with the PRs up to it] --> B{is a release blocked or queue.release none?}
  B -- yes --> N[no release commit]
  B -- no --> G{does a holding gate wait, on a merged PR or a PR of the slot?}
  G -- no --> J{a fragment pending, or the newest tag a release candidate?}
  J -- yes --> FIN[final, bump from the fragments since the last final]
  J -- no --> N
  G -- yes or unknown --> I{anything installable since the newest tag?}
  I -- yes --> RC[release candidate]
  I -- no --> N
```

**How a train fails, and what happens then.** The driver now makes releases, so each
failure has a recovery that needs no person, or a Need that says what to do:

| Failure | Avoided? | Recovery |
|---|---|---|
| A PR breaks the combination | no | the green prefix lands, the PR is handed back (as today) |
| The new number breaks the suite (as 5.0.0 did) | no | R53: the first red slot is tested once without its release; green means the release is at fault; the next train tries it once more, then PRs land without one, a Need names the checks, the fix lands like any PR, `--retry` lifts the block |
| A gate changes while the train is in CI | yes | R53a: the release is computed again before the push; a difference builds the train again |
| A final is owed and no PR is ready | yes | R52: a train that holds only the release commit |
| `main` moved under the train (a hand merge) | no | R35d: the push is refused, the train is built again; R52 releases the hand-merged change |
| The push is refused by a rule or a permission | no | R35d: the queue halts with a Need that names the refusal; no rebuild, no CI |
| The release's inputs change after the slot was built (a fragment, a label) | yes | R53a before the push; after it, R51 checks the commit against the inputs it recorded |
| The landing succeeded, the tag did not | no | R53b: the next run of the check tags it; the commit is harmless meanwhile, because installs take tags |
| The workflow's check refuses the driver's release | no | R53b: no tag, one issue with the reason; the next train makes a new release commit with the number the tags give |
| The driver stops mid-train | no | R34b: the next driver converges from the durable state |
| The driver is not running at all | no | R53c: an issue once a release has been owed too long; the way out is a running driver |
| Two drivers | mostly | R34a: the lease, read again before each landing push; R34b covers what a stale runner wrote last |

```mermaid
flowchart TD
  A[CI results of the train are in] --> B{first red slot?}
  B -- none --> L
  B -- slot k --> C[test slot k once without its release commit]
  C -- red --> H[hand PR k back, land slots before k]
  C -- green --> X[release at fault, second time in a row it is blocked with a Need, land slots before k]
  H --> L{release of the landing slot still the same?}
  X --> L
  L -- no --> RB[build the train again]
  L -- yes --> P{push onto the tip the train was built on}
  P -- refused, the tip moved --> RB
  P -- refused for another reason --> HALT[queue halts with a Need, nothing is built again]
  P -- accepted --> T[release workflow checks the tip and tags]
```

Two limits are stated, not solved. A release commit that is on `main` but untagged makes a
checkout of `main` report a number that was never released, until the next train. And
releases now need a running driver. R53c reports a stopped one; running the driver's pass
as a scheduled job on the forge would remove the dependency, and is left out of this spec
(#1937): such a driver must change its own fr whenever the repo's `main` moves to a new one.

**Fragments on the `fr` branch (R54, R55).** The pending fragments were "the files in
`.changes/`", emptied by each release. On the `fr` branch a fragment belongs to its
feature, and "pending" is the PRs merged since the last final tag. The `fr` branch has no
review: the PR body shows the fragment when the PR is reviewed, and a release reads it at
the one `fr` commit its release commit records (R55). A later edit is visible in the `fr`
history and changes no release already made.

What fills a train is "everything admitted and ready when `main` is free", up to the slot
count. No size has to be reached and no wave has to finish, so a lone PR lands at once on an
idle repo, and under load the trains grow by themselves while the one before is tested. A train that must reach a size, or hold a whole wave, waits on its slowest member:
that was the drain deadlock (#1916).

Not every gate instance holds a final (R36b). Today each one does (spec
`2026-11-29-tester-gate-walker` R5), so a repo whose production takes only finals could
never pass `tester@prod`: the final it needs waits for that gate. The repo names the
environments that are walked before a final:

```text
environments:                           in the repo's configuration, no default
  staging: {holds_final: true}
  prod:    {holds_final: false}

tester, ops-post      no environment    hold the final      hold the close-out
tester@staging        holds_final true  holds the final     holds the close-out
tester@prod           holds_final false walked on the final holds the close-out
```

**Two runners.** The drive lease already admits one driver per scope across hosts, and an
expired lease of another holder is taken only by the operator. R34a adds what can be added: a
runner that was paused past its lease and resumes cannot write the scope's state, and it
reads the lease again before a landing push. A moment remains between that read and the
push; a landing made in it is a correct landing of a tested train, and the new holder reads
it as landed. The runner therefore needs no service to be correct. A container that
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
  A->>S: resumes and reads the lease before it pushes
  S-->>A: host B holds it, A stops and pushes nothing
```

### H. The move (R15, R39–R46)

```mermaid
flowchart TD
  P1[plan 1, readers through one view, ledger root, close-out with no PR] --> P2[plan 2, cut-over tooling, CI off the product tree, change fragments on fr]
  P2 --> RH{{rehearsal op, a throwaway clone}}
  RH --> CO{{cut-over op between waves}}
  CO --> P3[plan 3, the devops gate as two gates, trains, no hold, no barrier, release program]
  P3 --> SW{{switch op, queue.release train, app bypass removed}}
  SW --> W3[three clean waves on super-fr]
  W3 --> P4[plan 4, the hold's readers out, dispatch under quiet, quiet default, deprecation notice]
  P4 --> RO{{org rollout op, fr-adopt-quiet.py}}
```

Three steps are operations on the live repo that later code depends on: the cut-over, the
switch, and the wait for three clean waves. They are the boundaries between the plans.

Order:

1. **Readers and close-out** (plan 1). It lands while this repo is still on `repo` and is
   proven on quiet fixtures. Today's queue keeps running: under quiet it already makes no
   bookkeeping PR.
2. **Rehearsal and cut-over** (plan 2, with sections E and F). R45's scenario runs in CI on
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
3. **Gates and the queue** (plan 3). The two gates, trains, the release program and the
   workflow's check land with `queue.release` still unset, so today's workflow makes the
   release that ships them. The workflow keeps its old path for a tip that is no release
   commit while the setting is not `train`. After that release is installed, an op, run with the queue
   idle and right after the install, sets `queue.release: train`, deletes the `fr-hold/queue`
   ref and removes the release app's bypass. It is not left for later: until the setting is
   `train`, trains carry no release commit and no hold is written, so each release commit
   the old workflow pushes would rebuild the train in flight.
4. **Clean-up and consumers** (plan 4), after three clean waves. Its first phase removes
   the workflow's old release path and the hold's readers (R35).
   Dispatch under quiet (R42) is built next. Adoption is a setup a person runs once per
   repo (R23). R40's notice waits for R41. Last, the operator runs R49's script with the
   org names, as an op of this plan. Its steps: a run with no `--yes` to read the list;
   installing the app on the repos that should have it; a run with `--yes` on the repos
   chosen. Its evidence is the final listing with every name redacted.

`docs/triage/` (42 files) stops being written with R16 (plan 1) and is deleted by this
repo's removal PR (R43), after its inputs were copied to the state branch (R16). Pages and rules that name a path below
`docs/superpowers/` are rewritten to slugs (R20) in the removal PR.

## Design shape

Who writes which branch after the change:

```mermaid
flowchart LR
  S[session in a workspace] -- code PR --> Q[queue, one train at a time]
  S -- spec, plan, journals, run, change fragment --> FR[(fr branch)]
  Q -- one push per train, release commit last --> MAIN[(main)]
  MAIN -- landing --> REL[release workflow]
  REL -- checks the tip, then tags it --> MAIN
  Q -- close-out, one write --> FR
  W[gate walkers] -- outcomes in the ledger root --> FR
  W -- passed label on the merged PR --> Q
  CFG[fr configuration change] -- proposal branch --> APP[config workflow, app identity]
  APP -- PR the operator approves --> FC[(fr-config branch)]
  D[driver] -- queue and batch state --> TR[(fr-triage branch)]
```

The pictures of each part are beside its text: the ledger root (B), close-out (C), the
configuration PR (E), PR states, admission, the cases, the train and its release, two
runners (G) and the order of the move (H).

```
main (product branch)                         fr (one branch, no review)
  packages/ plugins/ scripts/ tests/            features/<feature-id>/
  docs/explainers, docs/*.md, docs/reference      OWNER BASE HEADS merged.yaml
- docs/superpowers/**      (2,538 files)          docs/fr/{specs,plans,journals,runs,usage,changes}    renamed from docs/superpowers (R47); changes/ holds the change fragment (R54)
- docs/acceptance/**       (  206 files)          docs/acceptance/features/*.yaml
- docs/triage/**           (   42 files)  ──┐ + ledger/<feature-id>/          at the branch root; post-merge amendments (R6)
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
  gates.py, labels.py          ~ ops-pre and ops-post, one reader of the old name (R29a, R29b)
                               - fr-queue:release and fr-queue:postmerge-done as written labels
  ops/gate.py, commands/ops_gate_cmd.py   ~ two units, --gate; the post-merge unit trusts the forge alone (R29c, R29f)
  ops/load.py, ops/holds.py, ops/profile.py, verification/exit.py   ~ gates from op phase, landing order, profiles name gates
  triage/batch.py              ~ meets_dependency waits for ops-post (R29e)
  triage/wave_queue.py         - waves, phases, hold, the devops barrier, closeout_landed, entry kinds
                               + entry states (closed set), durable trials/conflicts/waits
  triage/queue_exec.py         - hold writer; executor holds no decision state
  triage/batch_closeout.py     ~ in-process, idempotent, no PR
  triage/model.py              ~ QueueRecord without wave, entry kinds, judgements schema (R57)
  triage/lease.py              ~ read again before a landing push (R34a)
  commands/                    + fr change add, fr spec show, fr triage queue release --retry | --version
  settings                     + environments with holds_final (R36b), queue.release train, queue.release_program
packages/fr-dispatch/src/fr_dispatch/
  __init__.py (discover_plans), reachability.py   ~ feature roots on origin/fr (R42)
scripts/
  release.py                   - check_hold, clear_hold, migrate step, LIVE_ARTIFACT_RE
                               ~ two entries: make the release commit of a tree (the driver runs it),
                                 check the tip and tag (the workflow runs it); fragments from origin/fr
                               - the push to main
  changes.py, check-change-fragment.py   ~ read the feature root on origin/fr
  ci_lane.py, build-site.py    ~ read .fr/ files from origin/fr-config
  fr-adopt-quiet.py            + lists and moves the fr-enabled repos of the orgs named at run time (R49)
  setup-release-app.sh         ~ the app's bypass on main removed; the train's identity named (R35e)
.github/workflows/
  ci.yml                       - bookkeeping lane, artifact-tests
                               ~ change-fragment, version-sync: accept a release commit last on a queue branch
  release.yml                  - fr-hold/** trigger, hold-relay
                               - collect, the test shards, split-check: the train's CI is the suite
  pages.yml, acceptance-report.yml   ~ schedule; read origin/fr
```

Queue, before and after:

```
before   wave N opens ─ hold open ─ batch PRs ─ export PR ─ close-out PR ─ drain ─ hold drained ─ release ─ hold cleared ─ wave N+1
after    train of ready code PRs, each slot ending in its release commit ─ CI ─ one push ─ tag ─ next train
         close-out: one write to fr        final owed and no PR ready: a train of the release commit alone
```

## Verification

strategy: candidate
- artifact-view-one-reader: none — a tripwire test in CI fails any module outside `fr.artifacts` that joins an artifact directory to a root
- gate-pass-walks-owed: none — unit tests in CI parse the old and new pass marker and pin what close-out records for each
- triage-export-removed: none — unit tests in CI show the pass plans no export entry and the config reader refuses `export.path`
- placement-defects-fixed: none — unit tests in CI reproduce each of the three defects on a real git fixture and show the fix
- queue-entry-states: none — unit tests in CI cover the closed set of entry states and each transition of the pure pass
- approval-at-labelled-head: none — unit tests in CI pin the approval to the head R33 derives from the push record
- queue-state-durable: none — unit tests in CI restart the pass from stored state and compare the plan
- queue-one-runner: none — unit tests in CI race two drivers on a real git remote and show one landing push
- driver-stop-converges: none — unit tests in CI stop the driver at each step and show the next pass converges
- final-gates-by-environment: none — unit tests in CI feed `fr release status` facts for each environments setting
- cutover-live: live — only the real repository, its open branches and its forge rules can show the move; it is the op the devops gate holds
- queue-continuous-live: live — a real PR landing on this repo with no hold, and the workflow tagging the release commit the train carried, need the released driver and the forge
- config-change-by-app: live — the app token, the org secret and the review rule exist only on the forge
- org-rollout-live: live — only the orgs' real repos, their app installations and their rules can show the rollout
gate: config-change-by-app=devops
gate: cutover-live=devops
gate: queue-continuous-live=devops
gate: org-rollout-live=devops

## Test Plan

1. (rows: cutover-live) After the cut-over op: the default branch holds no file below `docs/superpowers/`,
   `docs/fr/`, `docs/acceptance/`, `docs/triage/` or `.changes/`; `fr acceptance status` and `fr debt` report the
   same rows and counts as before the move; each in-flight branch that carried artifacts was carried
   by `migrate-branch` or closed.
2. (rows: queue-continuous-live) One batch is dispatched, lands through the queue and is closed out on the migrated
   repo. No hold ref exists, no close-out or archive PR was opened, the landing's
   last commit was its release commit, and the release workflow tagged it with no suite run.
3. (rows: config-change-by-app) A configuration change is proposed with fr, opened by the app, approved by the
   operator and merged; the next `fr verification walk` runs the new `candidate-install`.
4. (rows: org-rollout-live) The rollout script is run with the org names (redacted in every record): its listing
   names every fr-enabled repo with a state, each selected repo ends quiet with the rule in
   place, and the app where the operator chose it, and a second run changes nothing.

## Out of scope

- #1887, stealth gate workspaces in a devcontainer. It is a stealth-only capability, not a
  quiet defect; it stays refused with its message.
- A native forge queue (GitHub merge queue, GitLab merge trains). `d-queue-engine` rejected
  it; fr still holds a repo whose base branch requires one.
- The queue's forge port and its GitLab adapter (the R37 and R38 of an earlier draft). They
  moved to #1939 on 2026-12-07 (`d-four-plans`); until then the queue stays GitHub-only and
  holds a GitLab repo with the reason, as today.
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

One spec, four plans, in the order of section H. Each waits for the one before it and for
the operation on the live repo that section H puts between them.

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-07-readers-and-closeout | `derio-net/super-fr` | `2026-12-07-readers-and-closeout` | — |
| 2026-12-07-cutover | `derio-net/super-fr` | `2026-12-07-cutover` | `2026-12-07-readers-and-closeout`, released |
| 2026-12-07-gates-and-queue | `derio-net/super-fr` | `2026-12-07-gates-and-queue` | `2026-12-07-cutover` and its cut-over op |
| 2026-12-07-cleanup-and-default | `derio-net/super-fr` | `2026-12-07-cleanup-and-default` | `2026-12-07-gates-and-queue`, its switch op and three clean waves |

What each plan builds:

1. `readers-and-closeout`: R1–R20, R24.
2. `cutover`: R21–R23, R25–R27, R43–R48 (with R43a), R54, R55, R30's notice, the rehearsal op and the cut-over op.
3. `gates-and-queue`: R28, R29, R29a–R29g, R30–R34b, R35a–R36b, R51–R53c, R56, and the
   switch op.
4. `cleanup-and-default`: R35, R39–R42, R49, R50 and the rollout op.

R57 applies to each plan that changes a shape. It has no acceptance row: it states a rule
of this repo that `fr validate artifacts` and the migration tests already enforce in CI.
