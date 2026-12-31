```diff
  packages/fr/src/fr/
    triage/
      origins.py          # classified_at (schema 3); ForgeGap, later_issues; Coverage section; four sources
      architecture.py     # Measurement; Other card by theme and directory; Other row; coverage figure; Definition changes
-                         # measure_subsystems and its plain mapping
+     definitions.py      # the append-only record: canonical, measure_effect, change, write_entry, load_record
      fragments.py        # authored: on entries and group members; splice(undated=)
      gitseam.py          # line counts cached by commit, not by ref name
      render.py           # share(): only all is 100%
      shell.py            # counts take int | None; None is a dash
      state_ref.py, state_sync.py   # + definitions/; on a fetch the branch's copy wins
      wave_driver{,_ports,_execute}.py   # pass the scope arguments, the Measurement, measure_code
    commands/
      triage_origins_cmd.py         # read_forge reads facts.json softly; check prints the date and the new issues
      triage_architecture_cmd.py    # measures when definitions differ, writes the one owed entry, renders
      triage_{cmd,state_cmd}.py     # PageWritten.measured is a Measurement; help text
  plugins/super-fr/skills/{fr-origins,fr-audit,fr-triage}/SKILL.md   # + mirrors, guides, CLI reference, AGENTS.md
  tests/scenarios/triage-{origins-freshness,architecture-coverage}.sh   # new, one per issue
```

```text
origins-facts.json + origins.yaml + facts.json (or why not) -> Coverage: classified | unclassified | not collected yet -> 3 commands
subsystems.yaml -> no entry yet -> first entry: the definitions alone, no measurement needed
                -> differs from the newest entry, and the commit is measured -> one new entry: before -> after at that commit
Size: two commits, one set of definitions = growth      Definition changes: one commit, two sets of definitions = redefinition
```
