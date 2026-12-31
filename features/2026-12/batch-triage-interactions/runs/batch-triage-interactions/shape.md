What was delivered: three new modules under `packages/fr/src/fr/triage/`, and the four older filters gone.

```diff
  packages/fr/src/fr/triage/
+   inspector.py        # ADDRESS_SCRIPT, INSPECT_SCRIPT, INSPECT_CSS: constants, no renderer import
+   records.py          # issue_record, pr_record, Records, forge_records, published_copy, render.py's text helpers
+   filters.py          # Dimension, View, filter_bar, item_attrs, FILTER_CSS, FILTER_SCRIPT
    shell.py            # page_shell(records=): the address script first, templates after main
    components.py       # Linker marks inspectable keys; fold and tab scripts hear fr:anchor
-                       # strip_nav (published_copy in records.py: no nav, no templates, no markers)
    render.py           # rows and Overview use the bar and the records
-                       # SCRIPT, FILTER_BAR, STAGE_FILTER_SCRIPT, KIND_FILTER_SCRIPT
    origins.py          # origin_record, the bar, ids for its issue lists
-                       # STATE_FILTER_SCRIPT
    kanban_render.py, history.py, architecture.py   # records, links through Linker
  packages/fr/src/fr/commands/
    triage_kanban_cmd.py           # write_board passes linker and records; publish -> published_copy
+ tests/scenarios/triage-interactions.sh
```

How a click and the history work together:

```mermaid
sequenceDiagram
  participant R as reader
  participant I as INSPECT_SCRIPT
  participant A as ADDRESS_SCRIPT
  participant F as FILTER_SCRIPT
  R->>I: click an issue
  I->>A: push #inspect=key
  I-->>R: record beside the list, item at its height
  R->>F: change a filter
  F->>A: replace the pairs, same entry
  R->>A: follow #batch-x
  A->>F: fr:anchor, clear what hides the target
  R->>A: Back within the page
  A->>I: the entry's inspected issue only, nothing moves
  R->>A: reload, or a return from another page
  A-->>R: the entry's sections and position
```
