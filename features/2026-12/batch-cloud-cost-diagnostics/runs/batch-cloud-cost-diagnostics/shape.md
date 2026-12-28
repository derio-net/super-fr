How a missing price gets its reason, and what a later reader is told.

```text
last price record in a Claude Code main transcript
  none ---------------------------> no price record        \
  total is not a number ----------> record unusable         | tokens kept,
  new work after it --------------> work after last price   | no dollars,
  harness flagged a model --------> model not priced       /  reason stored
  otherwise ----------------------> exact dollars, as before

fr run cost, for each session with tokens and no dollars
  transcript here, this host recorded it   -> a later capture here can add it
  transcript here, another host recorded it
      the run names the session            -> fr run cost <run> --recompute
      it does not                          -> fr usage report --session <id>
  transcript not here                      -> only the original host, while it keeps it
figures carried from an old cursor         -> not a session: no reason, no advice
```

Where it lives.

```diff
  packages/fr/src/fr/
    usage/
      model.py                    # Cost.missing: one of four words
      readers/claude_code.py      # picks the word, drops a price that is not the whole session
      file.py                     # SessionEntry.unpriced
      capture.py                  # stamps the file version 3
+     unpriced.py                 # every sentence, the recovery answer, the coverage count
      rollup.py, render.py        # fr usage report
    artifacts/
+     usage_unpriced_v3.py        # version 2 -> 3, stamp only
    run/cost.py                   # live_readings (host label + entry), price_notice
    commands/run_cmd.py           # prints it; --recompute reads an archived run too
    commands/usage_cmd.py         # re-reads a cached session that has no price
    record/pr_body.py, archive.py # counts per reason; the archive note
```
