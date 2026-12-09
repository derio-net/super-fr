# Readers and close-out

> After the plan review (2026-12-07) phase 5 was split: phase 5 builds the close-out and its verb, and a new phase 8 makes the driver and the gate walkers call it.


Plan 1 of 4 for spec `2026-12-03-metadata-off-product-branch` (R1–R20, R24).

## What it does

Under the quiet placement a feature's artifacts live on the `fr` branch, below
`features/<feature-id>/`. Many readers still look in the product checkout, so under quiet
they answer "nothing" where the true answer is "not read": the wave driver finds no run,
`fr debt` finds no journals, gate backfill finds no spec. This plan gives every such reader
one way to read another feature's artifacts, and makes a close-out under quiet one write to
`fr` instead of a pull request.

Nothing in this plan moves a file of this repo. This repo stays on the `repo` placement
until plan 2's cut-over, and every phase keeps the `repo` behaviour unchanged: each phase
re-runs the existing `repo` tests without editing them.

## Shape

```text
packages/fr/src/fr/
  artifacts/view.py     # + the one reader of an artifact at a ref (show, files, every, features, snapshot, ledger)
  artifacts/paths.py    # + ledger_root, read_space
  triage/ledger.py …    # the driver's readers go through the view            (phase 2)
  debt/, gatebackfill/, usage/, closeout.py   # every-feature reads          (phase 3)
  acceptance/fold.py    # folds ledger/<feature-id>/ after the frozen files  (phase 4)
  verification/labels.py# gate pass marker gains walks= and tracker=         (phase 4)
  closeout.py           # + close_out: one idempotent write to fr            (phase 5)
  record/pr_body.py     # + Requirements, Test Plan, Plan sections           (phase 6)
  commands/spec_cmd.py  # + fr spec show                                     (phase 7)
tests/unit/test_tripwire_artifact_paths.py   # PENDING_READERS, a list that only shrinks
```

## Phase order

```mermaid
flowchart LR
  P1[1 view, refusals, tripwire] --> P2[2 driver reads]
  P1 --> P3[3 debt, status, backfill, usage]
  P1 --> P4[4 ledger root, gate pass]
  P1 --> P6[6 export removed, PR body]
  P2 --> P5[5 close-out with no PR]
  P4 --> P5
  P6 --> P7[7 defects, prose paths, spec show, CI]
```

Phase 1 is the skeleton: its first task is one real read at `origin/fr` with no worktree,
on the fixtures the placement tests already use.

## Rules every phase keeps

- A reader that cannot reach its ref refuses and names the ref and the fetch. It never
  answers "no run", "no row" or zero.
- `PENDING_READERS` in the tripwire lists the modules that still build an artifact path by
  hand. A phase removes the modules it converts; the tripwire fails for an entry that is
  clean and still listed.
- Rows move with `fr acceptance set-status`, in the phase that adds the test.
- Tests use the existing fixtures (`Product`, `quiet`, `stealthy`, `make_repo`), not
  hand-built trees.

## Operations

None. This plan changes code only; the spec's command steps belong to plans 2 to 4.
