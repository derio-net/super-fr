```diff
  packages/fr/src/fr/
    epic/model.py                 # parse_epic: the optional Relationships table, refused twice or under another heading
+   epic/links.py                 # charts in, links with states out: held, problems, view, document, disclosure
    epic/check.py                 # relationship problems; --ready asks held
    epic/intake.py                # run start asks held, on the charts and specs that landed
    epic/index.py                 # the index's Relationships section and `links` in the machine line
    epic/publish.py
+     ChartReads                  # related charts, read once per command and ref
+     _parent_alone               # --parent-only refuses a chart with a sub-feature
    epic/root.py                  # save raises the stamp of a copy that holds the table
    artifacts/structure.py        # what one chart file can show wrong about its rows
+   artifacts/epic_relationships.py  # epic kind 1 -> 2, stamp only
    artifacts/trigger.py          # `epic links` is a preview: it never migrates
    commands/epic_cmd.py          # links, publish --parent-only, the hint of child, awaiting design
    triage/model.py               # facts 28: EpicIndex.links
    triage/epics.py, render.py    # order warning across charts; awaiting design
+ tests/scenarios/epic-links.sh, epic-parent-only.sh
```

```text
state of a needs row
  no decision            → proposed    shown, holds nobody
  target child delivered → satisfied
  target child open      → blocking    holds the From child alone
  anything unreadable    → unknown     holds it too

the published index names a chart only when it has a parent issue; the rest is one count
```
