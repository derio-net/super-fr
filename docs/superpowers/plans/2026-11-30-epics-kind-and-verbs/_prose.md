# Epics: the kind, the journal scope and the offline verbs

Plan 1 of the four that spec `2026-11-29-epics-architect` names in its Design H. It builds
R1 to R11, R19 and R26: everything about an epic that needs no forge write.

## What it delivers

- An `epic` artifact kind at `docs/superpowers/epics/<slug>.md`, stamped and validated.
- An `epic` journal scope, and journal version 5 for it and its two tokens (`supersedes`,
  `imported`).
- `epic:<slug>#D<n>` and `#S<n>` as checked logical references, and the `epic:` key of a spec.
- `fr epic create | check | status | close`. `render` and `publish` come with plan 2.

## What it leaves

Plan 2 (forge port, publish, index, close rule: R12 to R17), plan 3 (triage: R18, R20, R21) and
plan 4 (the fr-wayfinding skill, the other skills, the #1652 conversion: R22 to R25). Their
acceptance rows stay `not-implemented` and are tracked by derio-net/super-fr#1658.

## Order

Phase 1 is the skeleton: the paths, the model, the validator, the registered kind and the journal
change with its migration. It is tier `hard` because it adds a kind to the artifact framework and
moves a kind every plan and spec journal in every repo carries. Phase 2 builds the engine and the
commands on it.

## Risks

- The journal move restamps every live journal of this repo in the same PR; a branch that merges
  later with a journal at 4 is carried by the `--allow-migratable` lane.
- `fr.epic` must stay free of `typer` and `fr.commands`; a layering test holds it.
