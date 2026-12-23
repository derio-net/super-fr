```diff
  packages/fr/src/fr/
+   stations/
+     model.py              # the two files' models and parsers, spaces, RunnerFacts
+     reach.py              # the form of a profile's reach:
+     resolve.py            # shipped stations, the repo's over them; the host file; this space's name
+     check.py              # pure: every binding and fallback -> Report
+   commands/hosts_cmd.py   # `fr hosts check`: gathers, prints, exits 0/1/2
~   config/degraded.py      # usable_text; a missing stealth clone is asked about, not assumed absent
~   config/space.py         # the `stations` key; require_whole_clone is public
~   config/migrate.py       # a move to quiet carries stations.yaml
~   artifacts/structure.py  # validate_profiles names a malformed reach:
~   _shipped.py             # `stations`, a fourth kind of the one defaults tree
~ packages/fr-dispatch/src/fr_dispatch/registry.py        # runner_facts: read off the class
~ packages/fr-herdr, packages/fr-claude-cloud             # `harnesses` on each runner class
+ plugins/super-fr/defaults/stations/stations.yaml        # the five shipped stations
+ docs/stations.md
```

```text
usable_text(.fr/stations.yaml)
  repo: a clone that may lack fr-config -> refuse, file or no file; else the checkout's file
  quiet and stealth:
    owner's grant (quiet)     -> the granted commit's file
    branch known not to exist -> shipped
    branch not protected      -> shipped, and say so
    protected                 -> fetch, then the file at the tip
    cannot fetch or read      -> refuse (exit 2)
```
