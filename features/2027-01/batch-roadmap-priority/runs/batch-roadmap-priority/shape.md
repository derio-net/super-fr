What was delivered: three new modules under `packages/fr/src/fr/triage/`; the ranked-features table on Issues is gone.

```diff
  packages/fr/src/fr/triage/
+   charts.py           # read_charts: each scope repo's charts as they landed, or why they were not read
+   roadmap.py          # initiatives(): one Initiative per epic, chart or group, with its progress and parking
+   roadmap_render.py   # render_roadmap: ranked, unranked and completed cards, the filter bar
    epics.py            # EpicRelationships.resolve: the one join of entries, indexes and charts
    model.py            # Feature: chart, assessed_at, parked; judgements schema 23
    components.py       # PAGES: roadmap after overview; plural; a closed section opens on a filter match
    views.py            # next_up over the initiatives, without the parked ones
    render.py           # Next up links to cards; a line at #ranked-features
-                       # _features_table
    privacy.py          # the repo of a ranked chart
    gitseam.py          # Checkout.here: the clone a command runs in
    collect_epics.py    # an epic ranked by its chart is read, also once closed
  packages/fr/src/fr/epic/
    intake.py, root.py  # landed(at_ref_only=), closed_at: closed records from the fetched ref alone
  packages/fr/src/fr/commands/triage_cmd.py   # write_overview writes roadmap.html; collect_into
+ tests/scenarios/triage-roadmap.sh
```

How one card comes about:

```text
ranked entries ─┐
facts.epics ────┼─ EpicRelationships.resolve ─→ initiatives() ─┬─→ render_roadmap   (roadmap.html)
read_charts ────┘   ambiguous or unread: a reason, no join     └─→ next_up          (overview.html)

completed  = something to complete, nothing open or unknown, its epic issue closed (or, with no issue, its
             chart recorded closed), and no sub-feature without an issue unless the chart is recorded closed
unknown    = something not read or not known that could change the answer, with its reason on the card;
             a chart branch not read beside a known open issue is a note, and progress stays open
```
