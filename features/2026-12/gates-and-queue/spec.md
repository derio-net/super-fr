---
fr_schema: 4
epic: metadata-off-product-branch#S4
---
# Two ops gates and a continuous queue of trains

Design for sub-feature S4 (derio-net/super-fr#1952) of the epic `metadata-off-product-branch`
(derio-net/super-fr#1934). The devops gate becomes `ops-pre` and `ops-post`; the wave merge
queue becomes a continuous queue of code PRs with no waves and no hold; trains are the only
writer of `main`, and each carries its own release. Split on 2026-12-09 from spec
`2026-12-03-metadata-off-product-branch`, which was reviewed as a whole (its journal holds
the reviews and decisions). The requirement ids are those of the spec this one was split from, so the reviews and the plan name them correctly; an id this spec does not hold belongs to another spec of the epic.

## Background

Ten incidents trace to the queue acting as release gate and wave lifecycle, to bookkeeping
PRs passing through it, and to state it keeps to itself (#1879, #1925, #1932, #1928, #1916,
#1923, #1912, #1933, #1815; the S1 spec `2026-12-03-metadata-off-product-branch` has the
evidence). Under quiet the queue already carries no bookkeeping PR (S1), and this repo is on
quiet after S3's cut-over. This spec builds on the epic's decisions D1 (fr's own queue,
slimmed), D6 (no hold), D7 and D8 (waves stay in triage; dispatch ahead), D11 (gates before
the merge deferred), D12 to D15 (finals when possible, ready first, trains, the release in
the train), D17 (recoveries), D18 (environments that hold a final), D20 (a driver off host
deferred), D21 and D22 (the two ops gates), D26 and D27 (the refusals), D28 (row-level gates),
D33 and D34 (the push record; no bypass actor).

It is built on fr 9.4 (S6, #2000, the clean layout of the `fr` branch). What the epic called a
feature's ledger root is its `after-merge/` directory, `features/<YYYY-MM>/<name>/after-merge/`,
and the gate passes of a merged feature are `after-merge/gate-passes.yaml` (the `gate-pass`
kind). A merged feature's root is frozen at its stamp: a migration this spec registers rewrites
only the root of the feature that runs it, and every other reader migrates in memory.
#2043 is folded in as R29h: the ops-gap check that both units of R29f run is rewritten here.

## Requirements

| ID | Requirement |
|---|---|
| R28 | The queue has no waves, no open or drained phase and no hold. One queue per repo runs whenever the driver runs; an entry is admitted when it is ready. Batches are still judged and planned in waves. A batch is dispatched as soon as a session slot is free and every `after` it names is met (the named batch has landed, and R29e), lowest wave first; it does not wait for the wave before it (`d-dispatch-ahead`). |
| R29 | The queue has one entry kind, a code PR, with one admission rule: open, approved at a recorded head, its own head green, not conflicting, no pre-merge gate pending, and R36a's rule for a PR with a post-merge gate. The close-out, archive, export and housekeeping kinds are removed; their old events are still read. |
| R29a | The devops gate is two gates. `ops-pre` holds the merge and takes no environment. `ops-post` is a post-merge gate with one instance per environment (`ops-post@<env>`); it holds the close-out and, under R36b, a final. A run carries `ops-pre` exactly when its plan has an op of `phase: pre-merge`, and `ops-post` when its plan has an op of `phase: post-merge` or its spec names the gate; a plan whose ops cannot be read carries both. A PR whose plan has no pre-merge op is therefore not held before its merge. The merge queue holds a batch's PR by that verdict, read from the run's plan at the PR's live head, whether or not the `gate:ops-pre` label is on it: a label anyone who can triage may remove, and a cursor or plan the driver could not read holds the PR, naming the cause class (review t8-a1). A PR that was merged while its `ops-pre` was not passed holds a final like an unscoped instance, and `fr release status` names it. An environment name has at most 29 characters for every gate, so that `gate:ops-post@<env>-passed` fits the forge's limit of 50; fr refuses a longer one where it is written (a spec's `environments:` line, an op's `env`, the repo's list of R36b), and R29b's migration refuses a live artifact that has one, naming it. |
| R29b | The name `devops` is no longer written. One function reads it, for every carrier. It is `ops-post` in a spec's `gate:` lines, in a spec journal's exit baseline and `gate=` tokens, in a strategy manifest, a Test Plan tag, an ops tag, a triage remap, a gate-backfill plan file, a ledger-root record (R8a), and a tracker or gate-pass marker comment. On a PR label, `gate:devops` is `ops-post`, and also `ops-pre` while the PR is open and its plan has a pre-merge op or cannot be read; `gate:devops-passed` and `gate:devops@<env>-passed` are the pass of the matching `ops-post` instance, so an old held label and a new passed label cancel. `fr migrate artifacts` rewrites the live artifacts (R57); labels and comments on the forge are not rewritten. A DevOps stage in flight at the upgrade keeps its host-side state, which is read under the old instance names. `ops-pre` is never written by hand as a gate line: it comes from the ops alone. |
| R29c | A PR with `ops-pre` not passed is not admitted to the queue (state `gated`). The pre-merge unit passes the gate as stage 2 releases a PR today: no pre-merge op is open, the required checks are green, the operator confirms, a marker comment names the verified head and patch-id, and the label `gate:ops-pre-passed` counts only when an actor with write access added it. A change of the PR's diff after the pass voids it, as it voids an approval (R33), and fr removes the label. `fr-queue:release` is still read, with its marker, as that pass. |
| R29d | Post-merge ops are run in landing order. The post-merge unit refuses to start the ops of a PR at an environment while a PR of the same repo that landed earlier has its `ops-post` instance at that environment open, and names that PR. An instance with no environment orders against every instance of a later PR. The exit for an earlier PR whose ops cannot be run is a recorded skip of the order, `fr ops gate --gate ops-post[@<env>] --before <PR> --why <reason>`: it is written to the later feature's ledger root and closes no op of the earlier PR. The unit reads each op's status live on the default branch's tip, never the state at the PR's own landing. |
| R29e | A batch's `after` on a batch whose PR carries `ops-post` is met when every instance of that gate has passed, not at the merge. An epic's `needs` waits at least that long, because the issue of a gated PR stays open until its gates pass. |
| R29f | Each of the two gates is one unit of work that a separate session can do: `fr ops gate --run <id> --gate ops-pre` and `--gate ops-post[@<env>]`. The post-merge unit needs no state from the host that ran the pre-merge unit. It takes its trust from the forge alone (the merged PR, its labels, and the `ops-pre` marker with its head when there is one), repeats stage 1's refusals on the merged revision, and keeps its resume state on its own host. It reads the feature's ledger root as evidence only, under section B's label condition. An ops profile may name the gates and environments it serves; fr refuses to run a gate's ops in an ops profile that names others. |
| R29g | A PR with `ops-post` is admitted under R36a like one with a tester gate, takes any place in its train, and no train waits for its post-merge ops. `fr-queue:postmerge-done` is no longer written, and a recorded one holds nothing. |
| R29h | The ops-gap check of stage 1 (`fr ops gate`, both units; #2043) fails closed on what it reads at the artifact pin. When the fold of the merged features at the pin drops a feature it could not read (no frozen commit there, an unreadable ledger file), the unit refuses with code 2 and names the feature; it does not go on with a notice. A spec name that is ambiguous at the pin is the same refusal, never a traceback. When the pin's feature for the run cannot be found, the unit refuses; it never falls back to the newest feature of the branch. |
| R30 | The continuous queue serves only a repo whose artifacts are off the product branch. From the release that carries it, the batch engine refuses a repo on the `repo` placement, naming `fr placement move --to quiet`; the kinds R29 removes exist only for that placement. A repo whose placement cannot be read is refused as unread, not as `repo`. The notice before it is spec `2026-12-09-quiet-cutover` R30. |
| R31 | Every PR the queue knows (a batch's, or one the operator added) is on the queue line with exactly one state from a closed set, including `red at <sha>: <checks>`, `conflicts: <paths>`, `unapproved` and `gated: <gate>`. |
| R32 | A PR whose own head is red or conflicting is handed back to its session the way a failed combination is, and becomes a Need after a grace period. `fr triage queue add` on such a PR says so at once. |
| R33 | A first approval is recorded at the head the approver labelled: the newest head pushed before the time of the label event, read from the forge's push record of the head branch (on GitHub the repository activity log, which gives each push's time with the head before and after it and still answers for a deleted branch; a commit's own date is not a push time, so the PR timeline's commit events do not serve). A PR from a fork, and a forge with no such record, cannot tell the order. When that order cannot be told, or the head moved after the label and the change is not a clean succession by patch-id, the approval is refused and shown as `unapproved` (#1815). |
| R34 | Every fact a queue decision reads (build conflicts, trial results, check waits, slot leases) is in the scope's durable state. A driver that runs one process per pass decides exactly as a long-lived one does (#1912). |
| R34a | The queue runs only under the scope's drive lease. A second runner on another host is refused with the holder's name. A runner writes the scope's state only under the lease it read, and reads the lease again just before each landing push; when another holder has it, it stops and pushes nothing. A stale runner's label or comment written in that last moment is not prevented; the new holder converges over it (R34b). |
| R34b | A driver stopped at any step of a train (slots pushed, CI read, landing pushed, close-out written) is followed by a new driver that reaches the same end state: no PR lands twice, none is lost, and no slot is tested again whose result is in the durable state. A test stops the driver after each step and checks this. |
| R35 | The hold writer goes with R28. The switch op deletes the remote `fr-hold/queue` ref once the installed driver writes none. Until the clean-up (spec `2026-12-09-quiet-cleanup-and-default` R35) a missing hold reads as not held. The release workflow's check (R51) runs on every push to `main` and daily. |
| R35a | Under `queue.release: train` a release is made by a train. Each slot ends with the release commit for the PRs up to that slot, and CI tests the slot with it, so the suite runs at the new number. One rule decides it, for the merged PRs since the last final plus the PRs of the slot: when no gate instance that holds a final (R36b) waits, a final, if a fragment is pending or the newest tag is a release candidate; when one waits or the gate state cannot be read, a release candidate, if anything installable changed since the newest tag; otherwise no release commit. The number is computed from the tags. `queue.release: train` needs `queue.land: push` and a release program (R56) and is refused without them. Under `none` the queue makes no release. The old value `workflow` keeps today's path until the clean-up (R35); from that release the queue refuses a repo that still names it (`queue-held`, with the reason), and `fr triage check` names `train` and `none` as the two values to choose from. The merge-ref trust (`trust_merge_ref`) proves only a slot that carries no release commit. |
| R35b | The queue works in trains. A train is the set of admitted PRs that are ready when no other train is being tested or landed; fr closes it, builds its slots, tests them and lands the green prefix in one push. A PR that becomes ready later joins the next train, for which nothing is built until this one has ended. fr never moves `main` under its own train; a change that reaches `main` outside the queue does, and the train is then built again (R35d). A train holds at most the configured number of slots. |
| R35d | fr's only writer of `main` is a train: one push, refused unless `main` is still the tip the train was built on. The release workflow pushes tags only, and the release app is no bypass actor of any rule on `main`. A stale-tip refusal builds the train again. Any other refusal of the push (a rule, a missing permission) halts the queue with a Need that names it, and nothing is built again until it is cleared. |
| R35e | The setup script and `docs/merge-protection.md` name the identity that pushes a train: any identity with write access, with no bypass. Under a required-checks rule the forge admits a push whose tip already carries the required check: this repo's queue has landed that way under `require ci-ok` since 2026-11-22, with the release app as that rule's only bypass actor (read from the rulesets and the repository activity log on 2026-12-07). A train's tip is its release commit, which is the commit CI tested (R35a), so the same holds. Under `queue.release: train` the release app is a bypass actor of no rule. |
| R36 | A gate pass on a merged PR makes a release owed at once (R52), so a final follows its last gate on the driver's next pass, not on a daily run (#1923). |
| R36a | A PR with a post-merge gate is admitted only when every PR merged since the repo's last final release that still waits on a gate belongs to its own wave (the window `fr release status` reads; a gate on a PR merged before that final holds no final and parks no wave, and when the last final cannot be read no gated PR is admitted). When none waits and several waves have gated PRs ready, the lowest wave goes first. A PR with no post-merge gate is admitted from any wave. A gated PR that is not admitted is on the waiting list, which is not the queue: fr builds no combination for it and runs no CI, shows it as `waiting: gates of wave <N>` with the PRs it waits on, holds no session slot, and reports a conflict with `main` without handing it back until it joins. A gated PR the operator adds belongs to the wave whose gates are open, or to the lowest open wave. `fr release status` names every PR and gate instance a final waits on. |
| R36b | A repo's configuration lists its environments and says for each whether its gate instances hold a final (`environments:` in `.fr/settings.yaml`, with `holds_final: true \| false` per name). The unscoped instances (`tester`, `ops-post`), which a spec with no environment has, always hold a final. An instance at an environment that does not hold one (`tester@prod`) holds the feature's close-out only, and R36a does not count it. A spec's own `environments:` line must name a subset of the repo's list and keeps its own order. fr has no default: a spec that names an environment the repo does not list is refused at the `brainstorm` resolve, naming the setting; `fr settings init` asks for the environments at a terminal; and until the list exists every instance holds a final, which `fr release status` says. `fr release status` shows each waiting instance as holding the final or not. A post-merge instance's pass label (`gate:<gate>[@<env>]-passed`) counts toward a release only when its newest add was by an account with write access that is no bot, as `ops-pre`'s does (R29c): every reader of the release's gate state (`fr release status`, the train's release inputs, `release.py`) checks the adder, and a read that fails makes the gate state unknown (review t8-a2). |
| R51 | After a landing the release workflow checks `main`'s tip and runs no suite. The release commit records its inputs in its message: the `fr` commit its fragments were read at, the last final tag, and the gate instances that waited. The workflow tags the tip and publishes the release when the commit changes only version files against its parent (or none, R53b), the recorded `fr` commit is on `origin/fr`, the number follows from the recorded inputs, and, for a final, no holding gate waits when the check runs. The check runs on every push to `main` and daily; tagging a tagged commit changes nothing. Notes are found by the tag, not by a commit subject. The `change-fragment` and `version-sync` jobs accept a release commit as the last commit of a queue branch and nowhere else. |
| R52 | When a release is owed, no PR is ready and no release is blocked (R53), the driver forms a train that holds only the release commit. A release is owed when R35a's rule gives a final or a release candidate for `main` as it stands. So a gate pass, and a change that reached `main` outside a train, are each released by the next train. `fr triage queue release --version <X>` forms such a train with a number the operator names; it replaces the workflow's `version` dispatch. |
| R53 | When the first red slot of a train is red, fr tests that slot once more without its release commit. Red again: the PR is handed back, as today. Green: the release is at fault. The slots before it land with their release, and the next train carries a release commit once more. When that one is at fault too, the release is recorded as blocked at that number with the failing checks, and a Need is shown. While a release is blocked a train carries no release commit, so PRs keep landing, the fix among them. `fr triage queue release --retry` lifts the block. |
| R53a | Just before the landing push the driver computes the release of the landing slot again, from the tags, the gate labels and the fragments as they then stand. When the result (kind, number or notes) differs from the one that was tested, the train does not land and is built again. |
| R53b | A release commit on `main` that the workflow does not tag (the check refuses it, or the tag push failed) is reported by the workflow with the reason, in one issue it keeps current. A later run of the check tags it when the check passes. Otherwise the next train makes a new release commit with the number the tags give, also when the version files already state that number; that commit then changes no file. Only the newest release commit of a number is ever tagged, so an untagged one is never installed and blocks nothing. A test covers an untagged commit followed by a train. |
| R53c | The daily run of the release workflow files, and later closes, one issue when a release has been owed (R52) for longer than a configured time: the driver is not running, or cannot land. The way out is a running driver; no workflow makes a release. |
| R56 | The release program is the repo's own, named in its configuration as an argument list (`queue.release_program`; here `scripts/release.py`'s new entry). Given a tree and the facts fr read from the forge, it makes the release commit or says none is due. The driver runs the copy on `main`'s tip, never the copy in a slot, on its own host with no forge credential in the environment. A PR that changes the program takes effect from the train after it lands. |
| R57 | Every shape this spec changes ships its stamp bump, its registered migration and its validator in the PR that changes it, as the artifact-versioning rule asks: the triage judgements schema, which loses `QueueRecord.wave` and four entry kinds and gains durable trials, conflicts, waits and states; the triage facts schema, for `queue.release: train` and `queue.release_program`; and the gate name (R29b) in every kind that carries one: specs (their `gate:` lines and Test Plan tags), spec journals, strategy manifests and the triage judgements; the `environments:` list of `.fr/settings.yaml` (settings schema 4); and the gates an ops profile names (the `profiles` kind). The new values of `queue.release` and `queue.release_program` in `.fr/triage.yaml` are read by the release that ships before the switch op sets them. A removed field freezes the old shape as a legacy reader, and old queue events are still read (R29). |

## Design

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


### H. Order

**Gates and the queue.** The two gates, trains, the release program and the
workflow's check land with `queue.release` still unset, so today's workflow makes the
release that ships them. The workflow keeps its old path for a tip that is no release
commit while the setting is not `train`. After that release is installed, an op, run with the queue
idle and right after the install, sets `queue.release: train`, deletes the `fr-hold/queue`
ref and removes the release app's bypass. It is not left for later: until the setting is
`train`, trains carry no release commit and no hold is written, so each release commit
the old workflow pushes would rebuild the train in flight.

## Design shape

Who writes which branch after the change:

```mermaid
flowchart LR
  S[session in a workspace] -- code PR --> Q[queue, one train at a time]
  Q -- one push per train, release commit last --> MAIN[(main)]
  MAIN -- landing --> REL[release workflow]
  REL -- checks the tip, then tags it --> MAIN
  Q -- close-out, one write --> FR[(fr branch)]
  W[gate walkers] -- passed label on the merged PR --> Q
  D[driver] -- queue and batch state --> TR[(fr-triage branch)]
```

```
packages/fr/src/fr/
  gates.py, labels.py          ~ ops-pre and ops-post, one reader of the old name (R29a, R29b)
                               - fr-queue:release and fr-queue:postmerge-done as written labels
  ops/gate.py, commands/ops_gate_cmd.py   ~ two units, --gate; the post-merge unit trusts the forge alone (R29c, R29f)
  ops/load.py, ops/holds.py, ops/profile.py, verification/exit.py   ~ gates from op phase, landing order, profiles name gates
  triage/batch.py              ~ meets_dependency waits for ops-post (R29e)
  triage/wave_queue.py         - waves, phases, hold, the devops barrier, closeout_landed, entry kinds
                               + entry states (closed set), durable trials/conflicts/waits
  triage/queue_exec.py         - hold writer; executor holds no decision state
  triage/model.py              ~ QueueRecord without wave, entry kinds, judgements schema (R57)
  triage/lease.py              ~ read again before a landing push (R34a)
  commands/                    + fr triage queue release --retry | --version
  settings                     + environments with holds_final (R36b), queue.release train, queue.release_program
scripts/
  release.py                   - check_hold, clear_hold
                               ~ two entries: make the release commit of a tree (the driver runs it),
                                 check the tip and tag (the workflow runs it); fragments from origin/fr
                               - the push to main
  setup-release-app.sh         ~ the app's bypass on main removed; the train's identity named (R35e)
.github/workflows/
  ci.yml                       ~ change-fragment, version-sync: accept a release commit last on a queue branch
  release.yml                  - fr-hold/** trigger (the hold-relay job goes in the clean-up)
                               - collect, the test shards, split-check: the train's CI is the suite
```

Queue, before and after:

```
before   wave N opens ─ hold open ─ batch PRs ─ export PR ─ close-out PR ─ drain ─ hold drained ─ release ─ hold cleared ─ wave N+1
after    train of ready code PRs, each slot ending in its release commit ─ CI ─ one push ─ tag ─ next train
         close-out: one write to fr        final owed and no PR ready: a train of the release commit alone
```

## Verification

strategy: candidate
- queue-entry-states: none — unit tests in CI cover the closed set of entry states and each transition of the pure pass
- approval-at-labelled-head: none — unit tests in CI pin the approval to the head R33 derives from the push record
- queue-state-durable: none — unit tests in CI restart the pass from stored state and compare the plan
- queue-one-runner: none — unit tests in CI race two drivers on a real git remote and show one landing push
- driver-stop-converges: none — unit tests in CI stop the driver at each step and show the next pass converges
- ops-gap-pin-fails-closed: none — unit tests in CI fold a merged feature the pin cannot read and show stage 1 refuse
- final-gates-by-environment: none — unit tests in CI feed `fr release status` facts for each environments setting
- queue-continuous-live: live — a real PR landing on this repo with no hold, and the workflow tagging the release commit the train carried, need the released driver and the forge
gate: queue-continuous-live=ops-post

## Test Plan

1. (rows: queue-continuous-live) One batch is dispatched, lands through the queue and is closed out on the migrated
   repo. No hold ref exists, no close-out or archive PR was opened, the landing's
   last commit was its release commit, and the release workflow tagged it with no suite run.

## Out of scope

- A native forge queue (GitHub merge queue, GitLab merge trains). D1 rejected it; fr still
  holds a repo whose base branch requires one.
- The queue's forge port and its GitLab adapter (the R37 and R38 of an earlier draft). They
  moved to #1939 on 2026-12-07 (D23); until then the queue stays GitHub-only and holds a
  GitLab repo with the reason, as today.
- Event-driven queue input (webhooks). The driver keeps polling.
- A hosted queue service for several repos. R34a makes one unnecessary for correctness.
- A `develop` branch or release branches (section G gives the reason).
- Walking post-merge gates before the merge on a pre-release build (D11).
- Gitea in the queue.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-07-gates-and-queue | `derio-net/super-fr` | `2026-12-07-gates-and-queue` | `2026-12-07-cutover` and its cut-over op |
