# Cut-over

> After the plan review (2026-12-07) this plan has seven phases: a new phase 1 puts every path literal behind the root constant, and the phases drawn below as 1 to 6 are now 2 to 7. A new op, `release-final`, precedes the move.


Plan 2 of 4 for spec `2026-12-03-metadata-off-product-branch` (R21–R23, R25–R27, R43–R48
with R43a, R54, R55). It starts after plan 1 (`2026-12-07-readers-and-closeout`) has
landed and been released, on a branch of its own.

## What it does

It builds everything the cut-over of this repo needs, proves it on a fixture, and ends with
two operations the operator runs: a rehearsal on a throwaway clone, then the real move of
this repo's artifacts to the `fr` branch and its configuration to `fr-config`.

```mermaid
flowchart LR
  P1[1 docs/fr root] --> P2[2 the move: fr-config first, blockers, clean main]
  P1 --> P3[3 change fragments on fr]
  P1 --> P4[4 config PRs by an app]
  P1 --> P5[5 CI and release off main]
  P2 --> P6[6 rehearsal scenario]
  P3 --> P6
  P5 --> P6
  P6 --> R{{op: rehearse on a throwaway clone}}
  R --> C{{ops: release, move, rule, carry branches, land the removal}}
```

## What changes on disk at the cut-over

```diff
  main
- docs/superpowers/**   (2,538 files)
- docs/acceptance/**    (  206 files)
- docs/triage/**        (   42 files)
- .changes/**
- .fr/{ci,docs,lenses,triage,ops,debt,plan-config,profiles}.yaml, .fr/candidate-install
  fr          (orphan)
+ features/<feature-id>/docs/fr/{specs,plans,journals,runs,usage,changes}/…
+ features/<feature-id>/docs/acceptance/{features,evidence}/…
+ ledger/<feature-id>/…                      (plan 1)
  fr-config   (orphan, one commit at creation)
+ .fr/settings.yaml  (placement: quiet)  and every configuration file
```

## Rules every phase keeps

- This repo is still on `repo` while the plan is built. Phase 1 renames this repo's own
  root to `docs/fr/` with `fr migrate artifacts --yes`; nothing else of this repo moves
  before the ops.
- Every phase keeps the `repo` behaviour for a repo that has not moved, and says so with a
  test.
- The move writes nothing until every refusal has been checked.
- A script that CI runs with `--no-project` reads git, never `fr`.

## Operations

`ops.yaml` holds them, all post-merge, in order: the rehearsal, the triage-state copy, the
move, the `fr-config` rule, the branches, the removal PR, and the live proof of a
configuration change by the app. The move waits for a final release, so that no change
fragment is pending.
