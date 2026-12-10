"""The README at the top of the placement branch (spec 2026-12-09-epics-off-repo R15).

`fr placement move` writes it into quiet's `fr` branch (`README.md`) and into a stealth
tracking branch (`<target-dir>/README.md`), replacing an older copy. It explains the
layout and what "done" means there, and names the `fr` commands that show the state.

The text names no layout path below a feature root, so a rename of the artifact tree does
not touch it; the directory names come from `fr.artifacts.paths`.
`tests/unit/test_placement_readme.py` checks that every `fr` command it names is a
registered command.
"""

from __future__ import annotations

from typing import Final

from fr.artifacts.paths import EPIC_ROOT_DIR, FEATURES_DIR, LEDGER_DIR
from fr.epic.root import CLOSED_FILE
from fr.placement.merged import MERGED_FILE

README_TEXT: Final = f"""\
# fr's records for this repository

fr keeps its specs, plans, journals, run state and acceptance rows on this branch, not on
the product's branches. Do not edit these files by hand: change them with the `fr`
commands below, from a checkout of the product repository.

## Layout

- `{FEATURES_DIR}/<feature>/`: one directory for each feature, named from its branch. It
  holds the feature's spec, plan, journals, run state and acceptance rows. When the
  feature merges, its directory is frozen.
- `{LEDGER_DIR}/<feature>/`: what fr records about a feature after it merged, such as an
  acceptance amendment or a gate pass. The frozen directory never changes.
- `{EPIC_ROOT_DIR}/`: the epics and their journals, shared by every feature. An epic
  changes here until it closes.

## What "done" means here

- A feature is done when its `{FEATURES_DIR}/<feature>/{MERGED_FILE}` holds a record
  with `closeout: true`. fr writes that record when it closes the feature out. fr does
  not validate or migrate a done feature's files again: they are history.
- An epic is done when `{EPIC_ROOT_DIR}/{CLOSED_FILE}` holds a record for it. Run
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
"""
"""The README's text: Markdown, ending in a newline."""
