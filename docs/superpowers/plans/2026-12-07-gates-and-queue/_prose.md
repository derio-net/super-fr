# Gates and the queue

The plan for spec `2026-12-09-gates-and-queue`, sub-feature S4 of the epic `metadata-off-product-branch` (R28, R29, R29a–R29g,
R30–R34b, R35a–R36b, R51–R53c, R56). It starts after the cut-over op of plan 2
(`2026-12-07-cutover`): this repo is then quiet, so no close-out, archive or export PR
exists and the queue can drop those kinds.

## What it does

```mermaid
flowchart LR
  P1[1 ops-pre and ops-post, one reader of the old name] --> P2[2 migrations, skills]
  P1 --> P3[3 two units, landing order, no barrier]
  P1 --> P4[4 continuous: no waves, no hold, off repo only]
  P1 --> P6[6 approval at the labelled head]
  P3 --> P5[5 one entry kind, closed states, schema 17]
  P4 --> P5
  P5 --> P7[7 durable state, one lease, converge]
  P3 --> P8[8 trains, waiting list, environments]
  P7 --> P8
  P8 --> P9[9 release program, commit per slot]
  P9 --> P10[10 recovery, release-only train, workflow checks and tags]
  P10 --> SW{{ops: install, set queue.release train, delete the hold ref, drop the app's bypass, land one batch}}
```

A train, as phases 6 and 7 leave it:

```mermaid
sequenceDiagram
  participant D as driver
  participant G as forge
  participant CI
  D->>D: close the train: the admitted PRs that are ready, at most depth slots
  D->>G: push slot k = merge of slot k-1 and PR k, then the release commit for PRs 1..k
  G->>CI: test each slot at its release commit
  CI-->>D: green prefix 1..j
  D->>D: compute slot j's release again; lease read again
  D->>G: one push: main moves to slot j's release commit, only if main is still the base
  G->>G: release workflow checks the tip and tags it, no suite
  D->>D: train ends; PRs that became ready meanwhile form the next one
```

## Rules every phase keeps

- Old events, labels and marker comments are still read; nothing on the forge is rewritten.
- A removed field of the judgements file freezes the old shape in `fr/triage/legacy.py`.
- The five held modules keep their line budget: code moves out, budgets do not rise.
- Until the switch op, `queue.release` is not `train` on this repo, and today's release
  workflow path stays. Phases 6 and 7 add the `train` path beside it; plan 4 removes the
  old one.
- This plan's PR is a major bump: the gate names change and a `repo`-placement repo is
  refused by the batch engine (R30). Plan 2's release warned of the refusal.

## Operations

`ops.yaml`, all post-merge and done in one sitting with the queue idle: install the release
candidate that carries this plan in the driver and in every session; set `queue.release:
train` and the release program through a configuration PR; delete the `fr-hold/queue` ref;
remove the release app's bypass; then land one batch (Test Plan step 2).

After the cut-over this repo's acceptance rows, spec and journals are written through `fr`
to the feature root on the `fr` branch, and `.fr/triage.yaml` is changed only by the op: a
phase's `files:` entry that names one of them is a hint for the size check, not a path on
the product branch.
