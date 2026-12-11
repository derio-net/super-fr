# fr's records for this repository

fr keeps its specs, plans, journals, run state and acceptance rows on this branch, not on
the product's branches. Do not edit these files by hand: change them with the `fr`
commands below, from a checkout of the product repository.

## Layout

- `features/<feature>/`: one directory for each feature, named from its branch. It
  holds the feature's spec, plan, journals, run state and acceptance rows. When the
  feature merges, its directory is frozen.
- `ledger/<feature>/`: what fr records about a feature after it merged, such as an
  acceptance amendment or a gate pass. The frozen directory never changes.
- `epics/`: the epics and their journals, shared by every feature. An epic
  changes here until it closes.

## What "done" means here

- A feature is done when its `features/<feature>/merged.yaml` holds a record
  with `closeout: true`. fr writes that record when it closes the feature out. fr does
  not validate or migrate a done feature's files again: they are history.
- An epic is done when `epics/closed.yaml` holds a record for it. Run
  `fr epic close <slug>` to add that record.

## Commands that show the state

- `fr status`: every plan with its phases, so you see which features are unfinished and
  how far along each one is.
- `fr run status <run-id>`: where one run of a feature is, step by step.
- `fr epic status <slug>`: an epic's sub-features, which are delivered and which are
  ready to start.
- `fr acceptance status`: the acceptance rows that are still owed.
- `fr debt`: everything the repository still owes in one report: open rows, plans to
  archive and owed work.
