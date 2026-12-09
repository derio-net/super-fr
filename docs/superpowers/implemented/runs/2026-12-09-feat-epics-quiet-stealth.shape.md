Epics get one home off the product branch: the epic root `epics/` at the top of the placement
branch (`fr` under quiet, `<target-dir>/epics/` on the stealth tracking branch). Every epic write
lands there in one pushed commit, and `fr placement move` turns the `implemented/` archive into
live paths marked closed out.

```diff
  packages/fr/src/fr/
    artifacts/paths.py      # + EPIC_ROOT_DIR, README_FILE, epic_read_root, epic_write_root,
                            #   closed_out (cached); search_roots adds the epic root, skips closed-out roots
    artifacts/registry.py   # own_feature: the epic root is never this checkout's own
+   epic/root.py            # commit_epic (fetch, build on the tip, leased push, take back, retry);
                            #   closed / closed.yaml; create, close, edit, save off repo
    epic/{check,close,create,speclink}.py  # read the epic root; delivered = a closeout: true record
    commands/epic_cmd.py    # - _repo_placement_only; + edit, save
    commands/journal_cmd.py # --scope epic off repo: checks run on each attempt's tip
    commands/migrate_cmd.py # the epic root migrates through commit_epic
    record/apply.py         # _apply_epic: a journal record written through commit_epic
    closeout.py             # branch_artifacts never archives an epic or its journal (#1957)
+   placement/move_paths.py # archived path -> live path; closed_out rule
    placement/move.py       # + EpicGroup, Group.sources, _refuse_epic_root; one done state
+   placement/readme.py     # the placement branch's README.md
```

```text
commit_epic(build):  up to 3 attempts
  fetch → refuse if the epic root is dirty or the local branch is ahead → build(tip)
  → commit → push leased on the fetched tip
  refused: take the commit back, restore the files; retry only if the remote moved
```
