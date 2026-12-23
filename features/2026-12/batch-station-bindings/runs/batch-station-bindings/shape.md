```diff
  packages/fr/src/fr/
+   stations/
+     model.py              # the two files' models and parsers, spaces, RunnerFacts
+     reach.py              # the form of a profile's reach:
+     resolve.py            # shipped stations, the repo's over them; the host file; this space's name
+     check.py              # pure: every binding and fallback -> Report
+   commands/hosts_cmd.py   # `fr hosts check`: gathers, prints, exits 0/1/2
~   config/degraded.py      # usable_text: one guarded file, else the shipped one
~   artifacts/structure.py  # validate_profiles names a malformed reach:
~   _shipped.py             # `stations`, a fourth kind of the one defaults tree
~ packages/fr-dispatch/src/fr_dispatch/registry.py        # runner_facts: read off the class
~ packages/fr-herdr, packages/fr-claude-cloud             # `harnesses` on each runner class
+ plugins/super-fr/defaults/stations/stations.yaml        # the five shipped stations
+ docs/stations.md
```

```text
usable_text(.fr/stations.yaml), under quiet and stealth
  owner's grant            -> the granted commit's file
  branch known not to exist -> shipped            (a missing stealth clone: ask the tracking repo)
  branch not protected     -> shipped, and say the file was ignored
  protected                -> fetch, then the file at the tip
  cannot tell, at any step -> refuse (exit 2)
```
