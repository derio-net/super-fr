```diff
  packages/fr/src/fr/
    epic/root.py                    # commit_epic: build, check, commit and push in a private checkout
-     _to_tip, _put_back, to_tip, pending_change
+     at_tip                        # a block in which a checkout's artifacts are the fetched tip's
+     pending_on                    # the unpublished change of one epic in the shared worktree
    epic/publish.py, epic/close.py  # ask pending_on
+   placement/published_epics.py    # which epics have unpublished changes; the published epics for a reader
    placement/unconverted.py        # a reader's layout, with the published epics beside a worktree that is behind
    placement/own.py, merged.py     # the pushed ref of a moved space
    placement/quiet.py
+     worktree_held                 # the shared lock without the boundary guard, tried once or waited for
    artifacts/paths.py
+     moved_space                   # answers another space for one checkout, for a block
    artifacts/clean_layout.py       # epics answered from a second root (epics_top)
    git_policy/push.py              # replay leaves uncommitted files to vouch.move
+   scratch.py                      # detached temporary worktrees, taken out of archive_preview.py
    commands/journal_cmd.py         # an epic's journal is found inside the write
    commands/migrate_cmd.py         # the epic root migrates also when the clone cannot be synced
+ tests/scenarios/epics-pending.sh
```

```text
commit_epic
  private detached checkout at the last-fetched tip
  epic writers' own lock                        (never the shared worktree's)
  up to 3 attempts:  fetch → stand on the tip → build and check there
                     → refuse if the shared worktree has unpublished work on the SAME epic
                     → commit → push only if the tip has not moved
  landed:  move the shared worktree forward only if it is free and holds nothing unpublished
```
