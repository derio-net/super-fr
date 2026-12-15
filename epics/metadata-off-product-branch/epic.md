---
fr_schema: 1
issue: derio-net/super-fr#1934
---
# fr metadata off the product branch, and a continuous merge queue

## Brief

fr's artifacts leave the product branch: the `quiet` placement becomes the default and
`repo` is deprecated. The wave merge queue becomes a continuous queue of code PRs that
lands trains, each carrying its own release. On `main` between 2026-11-19 and 2026-12-03,
66% of non-merge commits were fr bookkeeping, 34% of merged PRs were close-out, archive or
export PRs, and ten incidents traced to the design (#1934 has the evidence).

The design was written as one spec, `2026-12-03-metadata-off-product-branch`, with four
plans. It is split here (D35): each sub-feature has its own spec, plan, run and PR. S1 keeps
the original spec, cut down to the requirements it builds. The requirement ids of S3, S4 and
S5 are kept from that spec, so its journal, its reviews and the plans still name them
correctly.

Three steps between the sub-features are operations on the live repo that later code
depends on: the cut-over (end of S3), the switch (end of S4), and the wait for three clean
waves before S5.

```mermaid
flowchart TD
  S1[S1 readers and close-out, proven on quiet fixtures] --> S2[S2 epics under quiet and stealth]
  S2 --> S3[S3 cut-over tooling, CI off the product tree, change fragments on fr]
  S3 --> CO{rehearsal op, then the cut-over op between waves}
  CO --> S4[S4 two ops gates, trains, no hold, release program]
  S4 --> SW{switch op, queue.release train}
  SW --> W3[three clean waves on super-fr]
  W3 --> S5[S5 the hold's readers out, dispatch under quiet, quiet default, deprecation notice]
  S5 --> RO{org rollout op}
```

## Vocabulary

- **`fr` branch**: the one shared, append-only branch that holds every feature's artifacts
  under quiet, at `features/<feature-id>/docs/…`. It is not reviewed.
- **Feature root**: one feature's directory on the `fr` branch. It is frozen once the
  feature merged.
- **Ledger root**: `ledger/<feature-id>/` on the `fr` branch, where what is recorded for a
  feature after its merge goes (a walk, a gate pass, a Test Plan outcome).
- **`fr-config`**: the orphan branch that holds a quiet repo's `.fr/` configuration, changed
  only by pull request.
- **Artifact view**: `fr.artifacts.view`, the one reader of an artifact that is not the
  caller's own working copy.
- **Train**: the set of admitted, ready PRs that the queue builds, tests and lands in one
  push. Each slot ends with its release commit.
- **`ops-pre` / `ops-post`**: the devops gate split in two, before and after the merge.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Queue engine: keep fr's own queue as the only engine, slimmed. | d1 |
| D2 | Configuration home: .fr/ moves to the fr-config branch, as quiet does today. | d2 |
| D3 | Configuration rule: an app opens fr-config PRs and the operator approves them. | d3 |
| D4 | Review view: the spec's requirements and Test Plan are rendered into the PR body. | d4 |
| D5 | Verification: candidate plus a clone rehearsal; the devops gate holds the cut-over. | d5 |
| D6 | Taken from the brief, not asked: no hold, hard cut-over between waves, #1887 out of scope. | d6 |
| D7 | Batches are still judged and planned in waves; only the queue loses them. | d7 |
| D8 | A batch of a later wave is dispatched as soon as a session slot is free. | d8 |
| D9 | Docs/superpowers/ is renamed docs/fr/ in the same move; docs/acceptance/ keeps its name. | d9 |
| D10 | Quiet needs no app; one app per org when used; installing it is a deliberate act; the release app stays separate. | d10 |
| D11 | Walking post-merge gates before the merge on a pre-release is deferred. | d11 |
| D12 | A release that can be a final is cut as a final; supersedes d-no-final-per-merge. | d12 |
| D13 | A late gated batch of a lower wave does not hold a ready gated PR of a higher wave; supersedes d-final-per-wave. | d13 |
| D14 | The queue drains into main one train at a time, in one push, at most one release per train. | d14 |
| D15 | The release commit is the last commit of the train; tag-only releases and a release run between trains were rejected. | d15 |
| D16 | Change fragments move to the fr branch. | d16 |
| D17 | Every way a train can fail has a stated recovery; one automatic retry of a release at fault, then a manual one. | d17 |
| D18 | A repo lists its environments and which hold a final; fr asks and assumes no name. | d18 |
| D19 | A committed script moves the fr-enabled repos of orgs named at run time, run as an op. | d19 |
| D20 | A driver that needs no operator host is its own issue, derio-net/super-fr#1937. | d20 |
| D21 | The devops gate becomes two gates, one before the merge and one after it; the post-merge gate is owed work and never stops the queue (named by D22). | d21 |
| D22 | The two gates are named ops-pre and ops-post. | d22 |
| D23 | Four plans; the queue's forge port and GitLab adapter move to #1939. | d23 |
| D24 | Repo -> quiet is one-way; moving back to repo is not supported. | d24 |
| D25 | The configuration app's key is an org secret. | d25 |
| D26 | The batch engine's refusal of a repo-placement repo ships as a major bump. | d26 |
| D27 | After the clean-up, queue.release: workflow is refused, not read as none. | d27 |
| D28 | The gate sits on the four live rows, not on the whole run. | d28 |
| D29 | Each plan's ops.yaml holds the operations at its end; the shared Test Plan carries row pointers only. | d29 |
| D30 | The move creates fr-config at its switch step, after copy and verify, not first: a move that stops early must not leave a repo that reads quiet over an empty fr branch (second plan review, q2-8). | d30 |
| D31 | The move's removal commit deletes the artifact trees and the product copies of the carried `.fr` files (no reverse move: D24). | d31 |
| D32 | Fr run adopt takes an unstarted plan from a moved/<spec> feature root by moving it into the caller's feature root in one commit on fr (q2-2). | d32 |
| D33 | R33 reads push times from the repository activity log, not the PR timeline. | d33 |
| D34 | A train's push needs no bypass actor. | d34 |
| D35 | The design is an epic: one spec, one plan, one run and one PR per sub-feature; epics off the `repo` placement join it as S2 (supersedes one spec with four plans and four runs). | d36 |
| D36 | Q1: an epic and its journal live in one shared epic root, `epics/` on the placement branch (spec 2026-12-09-epics-off-repo). | d37 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | readers-and-closeout | #1949 | | Every reader through one view, the ledger root, close-out with no PR, the PR body's spec sections (spec `2026-12-03-metadata-off-product-branch`, R1–R20, R24). |
| S2 | epics-off-repo | #1950 | S1 | `fr epic` under quiet and stealth: where an epic and its journal live, and how its verbs read them. |
| S3 | quiet-cutover | #1951 | S1, S2 | The `docs/fr/` root, the whole-repo move and its rehearsal, change fragments on `fr`, configuration PRs by an app, this repo's CI off `main` (spec `2026-12-09-quiet-cutover`). |
| S4 | gates-and-queue | #1952 | S3, S6 | `ops-pre` and `ops-post`, the continuous queue, trains as the only writer of `main`, the release made by a train (spec `2026-12-09-gates-and-queue`). |
| S5 | quiet-cleanup-and-default | #1953 | S4 | The hold's readers removed, dispatch under quiet, quiet as the default of `fr settings init`, the org rollout (spec `2026-12-09-quiet-cleanup-and-default`). |
| S6 | fr-branch-layout | #2000 | S3 | The clean layout of the placement branch: one directory for each feature, filed by month and name; this repo's `fr` branch converted, and the move writing that layout from the start. It lands before S4 and before any other repo moves (spec `2026-12-12-fr-branch-layout`). |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals

- A native forge queue (GitHub merge queue, GitLab merge trains), D1.
- The queue's forge port and its GitLab adapter, which moved to #1939 (D23); Gitea in the
  queue.
- Event-driven queue input (webhooks), a hosted queue service, a `develop` branch or release
  branches.
- A driver that needs no operator host (#1937, D20).
- Walking post-merge gates before the merge on a pre-release build (D11).
- A move back from quiet to `repo` (D24).
