```diff
  packages/fr/src/fr/run/
    check_block.py
+     Answer            # one fix-check block: its text, and the parsed block or why not
+       .alone          # names no commit but the round's: may be a warning about it
+     _entries          # the one line reader; the lines under `unrelated:` are its value
~     parse_fix_check   # a list under `unrelated:` names files, so it voids the round
~     called_unrelated  # any line that says the word, less plain none and paths that hold it
+     amounts_to        # (void, unclear, malformed) for a block that parses and one that does not
    checkers.py
~     read_round        # every answer of each checker to the round; judges none
    rounds.py
~     classify          # judges them once the changed paths are known
+     _decided          # a checker's warning stands until its own valid answer
    fix_check.py
~     brief             # the word belongs only on the `unrelated:` line
```

```text
one checker's answers to a round, newest first
  valid                                    -> it decides
  a changed path under `unrelated:`        -> void
  malformed, but says "unrelated"          -> held: nobody else's answer releases it
  forgot a file, malformed, other commit   -> look at the answer before it
  no warning found                         -> its newest answer decides, as before
```
