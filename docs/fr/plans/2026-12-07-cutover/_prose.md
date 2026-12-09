# Cut-over

The plan for spec `2026-12-09-quiet-cutover`, sub-feature S3 of the epic `metadata-off-product-branch` (R21–R23, R25–R27, R43–R48
with R43a, R54, R55). It starts after plan 1 (`2026-12-07-readers-and-closeout`) has
landed and been released, on a branch of its own.

## What it does

It builds everything the cut-over of this repo needs, proves it on a fixture, and ends with
two operations the operator runs: a rehearsal on a throwaway clone, then the real move of
this repo's artifacts to the `fr` branch and its configuration to `fr-config`.

```mermaid
flowchart LR
  P1[1 codemod: every path behind the root constant] --> P2[2 the root is docs/fr: gate, rename, hooks]
  P2 --> P3[3 prose, mirrors, agents hop, scenario]
  P3 --> P4[4 the move: blockers, fr-config, adopt, clean main]
  P3 --> P5[5 change fragments on fr]
  P2 --> P6[6 config PRs by an app]
  P2 --> P7[7 CI and release off main]
  P4 --> P8[8 rehearsal scenario]
  P5 --> P8
  P7 --> P8
  P8 --> R{{op: rehearse on a throwaway clone}}
  R --> F{{op: release-final, a final with an explicit version}}
  F --> T{{op: copy the triage inputs to the state branch}}
  T --> M{{op: move-to-quiet}}
  M --> C{{ops: fr-config rule, carry branches, land the removal, one config change by the app}}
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

- This repo is still on `repo` while the plan is built. Phase 1 changes no path. Phase 2
  renames this repo's own root to `docs/fr/` with `fr migrate artifacts --yes`; nothing
  else of this repo moves before the ops.
- Every phase keeps the `repo` behaviour for a repo that has not moved, and says so with a
  test.
- The move writes nothing until every refusal has been checked.
- A script that CI runs with `--no-project` reads git, never `fr`.

## Operations

`ops.yaml` holds them, all post-merge, in the order of the spec's section H: the rehearsal, a
final release, the triage-state copy, the move, the `fr-config` rule, the branches, the
removal PR, and the live proof of a configuration change by the app. The automatic final
release is held by this plan's own post-merge gate, and the move refuses while a change
fragment is pending, so `release-final` cuts the final with an explicit version first.

The move creates `fr-config` at its switch step, after the copy was verified. Its removal
commit deletes what the move carried: the two artifact trees and the product copies of the
`.fr/` files; the reverse move restores both. This repo's removal PR also deletes
`docs/triage/` and what is left below `.changes/`, the only two things the reverse move does
not bring back.
