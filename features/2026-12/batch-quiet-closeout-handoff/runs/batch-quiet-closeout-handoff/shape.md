```diff
  packages/fr/src/fr/
    placement/merged.py
      _Judge
        heads        # every known head on the default ref, in no promised order
+       landed_head  # _Line.merged_parent: the merge commit's second parent, or None
+       evidence     # the known heads that show the merge
      record_text
-       head: heads[-1]
+       head: landed_head, landed: true     # proven
+       evidence: [heads]                   # not proven
+     proof                                 # what both record writers pass
    closeout.py
      _merged_landing
+       landed_head, with no forge read
        the forge's merged PR
-       the only known head
        cannot be told
    placement/ledger.py, placement/rows_stand.py
-     read a record's head
+     read a record's head and evidence     # CacheRecord.known
```

```text
decide(run, remote):
  blockers = unreadable inputs + facts about this checkout + ...
  if remote, finished, and this checkout is not the run's:
    theirs = Inputs.delivered          # the pushed cursor is byte for byte this one
    if theirs: read the inputs again in the run's own feature
               all readable -> no blocker, publication = published
  blockers -> wait      finished -> complete      else -> the next unit
```
