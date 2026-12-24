```diff
+ .docs-reviews/<branch-slug>.yaml   # one per pull request that stamps a page as still true
  packages/fr/src/fr/docs/
+   stamps.py       # the file's strict shape; which stamps are new; the mix; the latest stamp
~   model.py        # Page.reviewed is optional
~   load.py         # Span: merge base and HEAD, once; stamp files there, or in the checkout
~   check.py        # stale: a page edit or a new stamp; kinds bad-stamp, mixed-stamps
~   gate.py         # evaluate(..., one_change)
~   render.py       # the fix text shows a stamp file; status shows the latest stamp and its file
~ packages/fr/src/fr/commands/docs_cmd.py              # one_change = --base was given
~ packages/fr/src/fr/run/evidence/{derived,target}.py  # deliver judges one change, hashes stamps
~ scripts/installable.py, tests/fr_scope.py            # .docs-reviews/ is not installable
~ .github/workflows/ci.yml                             # a step name
~ docs/**/*.md                                         # every page loses its `reviewed:` line
~ plugins/super-fr/{rules,skills,defaults/workflows}, .claude/rules, AGENTS.md  # and the mirrors
+ tests/scenarios/docs-review-stamps.sh
```

```text
covered path changed, page p unchanged:
  p in a file the merge base lacks, and not held there -> current
  p stamped, but the stamp is old or in an old file    -> stale, saying which and where
  p has only old stamps                                -> stale, naming the latest one
  p has none                                           -> stale, with both fixes
one pull request (--base, deliver) also fails on:
  a new stamp that names no page                       -> bad-stamp
  a stamp file deleted and another added               -> mixed-stamps
```
