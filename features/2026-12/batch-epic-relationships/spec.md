---
fr_schema: 4
---
# Epic relationships across charts, and publishing a parent before the split

Implements derio-net/super-fr#2322 and derio-net/super-fr#2325 in one pull request. The Roadmap graph (#2317) reads the contract this feature defines; its user interface is not built here.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A chart may hold one optional table, `## Relationships`, between `Open questions` and `Non-goals`, with the columns ID, Kind, From, To, Why and Decision. A row has a stable id `L<n>`, a kind (`part-of`, `needs` or `related`) and a reason. A chart without the table reads, checks, renders and publishes exactly as before. |
| R2 | The three kinds stay distinct. `part-of` names the one overview chart this chart belongs to, at most once per chart. `related` names another chart, a child of one, or an issue of the same repository, and never constrains work. `needs` names a prerequisite in another chart. Same-chart `Needs` and `Blocks` keep their meaning. Being part of an overview, sharing a wave or importing a decision creates no prerequisite. |
| R3 | A `needs` row binds when its Decision cell names a decision `D<n>` of its own chart, which the epic journal already proves is the operator's or a checked import. Without one it is a suggestion: shown with its reason, never blocking. A binding row names a child at both ends. A whole chart at either end is allowed only on a suggestion. |
| R4 | `fr epic check --ready S<n>` and `fr run start --issue` hold a child while a binding prerequisite of that child is not delivered, by the same rule that decides delivery inside a chart. A target that cannot be read is unknown and holds too. A prerequisite in a closed chart counts as any other: its child is delivered. Other children of the chart are not affected. |
| R5 | `fr epic links <slug>` shows, from any chart: its overview, the other charts of that overview, the charts that are part of it, its prerequisites and dependents in both directions, and related work, each with chart title, file, parent issue if any, reason, decision and state (`satisfied`, `blocking`, `unknown` or `proposed`). It works for charts with no issue, and under every placement. A chart that cannot be read is named, with the warning that a relationship from it may be missing. It writes nothing. |
| R6 | `fr epic links --json`, for one chart or all live ones, prints the versioned data contract the Roadmap reads: charts, every link including same-chart `Needs`, its origin, state, reason and decision, and unread charts. |
| R7 | A session that starts from a tracked child finds the chart's relationships: `fr epic child <issue>` names the `fr epic links` command when the chart has any or another chart names it. The wayfinding skill reads the links on resume and explains how to record each kind. |
| R8 | `fr epic check` refuses a relationship to a chart or child that does not exist, to a chart that cannot be read, to its own chart, or listed twice, a cycle of binding prerequisites across charts, and a cycle of overviews. It names the rows or children involved. It also refuses a chart that lacks a child which a row of another chart names, so a save cannot break that row silently. |
| R9 | The published index shows a relationship to another chart only when that chart has a parent issue, by issue number. Relationships to charts without one are counted, with no name and no reason. |
| R10 | The index's machine line also carries the relationships, disclosed under R9, when the chart has any. A binding prerequisite whose target is not disclosed is present and marked as undisclosed, so a reader never takes it as free. Triage collection keeps them, and the existing order warning of a scheduled batch counts an open cross-chart prerequisite and says when one is undisclosed or has no issue yet. Indexes of charts without relationships keep their exact bytes. |
| R11 | A published index whose chart did not change, but whose disclosed issue numbers did, is reported as behind and can be refreshed. It is not drift. |
| R12 | The wayfinding skill, after review of a saved and valid chart with no children and no parent, offers to publish a tracking parent or to keep the chart unpublished. It says what later collection sees, that a ranked feature needs its own judgement, and that an overview or an early exploration can stay a chart only. It does not call an unpublished chart private: under quiet, everyone who can read the repository can read it on the `fr` branch. It shows the render and the action preview, and publishes only on explicit approval. No answer leaves it unpublished. It is not offered under stealth or when the chart has children. |
| R13 | A decline is recorded in the epic journal, and a later session does not make the parent-only offer again unless the operator asks. The decline covers the parent alone: once the chart has children, the ordinary publication of parent and children is open again, with its own preview and approval. |
| R14 | `fr epic publish --parent-only` refuses a chart that has any child, both in the preview and with `--yes`, so an approval of a parent alone can never create a child issue. A later ordinary publication reuses the same parent and adds the children after its own preview. |
| R15 | An epic with no children reads as awaiting design, not as finished work: in `fr epic status`, and in the state of a ranked feature whose collected epic has no children. |

## Design shape

```diff
  packages/fr/src/fr/
    epic/
      model.py         # parse the optional Relationships table
      root.py          # save raises the stamp of a copy that holds the table
+     links.py         # charts in, links with states out; cross-chart checks and reasons
      ready.py         # delivery rule, shared with links.py
      check.py         # one more group: relationships; --ready adds cross-chart reasons
      intake.py        # run start judges binding prerequisites on what landed
      index.py         # Relationships section and `links` in the machine line
      publish.py       # disclosure, refresh proof, --parent-only
    artifacts/
      structure.py     # rules one chart file can show alone
      registry.py      # epic kind 1 -> 2
      trigger.py       # `epic links` never migrates, like `epic render`
+     epic_relationships.py  # the stamp-only hop
    commands/epic_cmd.py     # `links`, `publish --parent-only`, `child` hint, awaiting design
    triage/{model,epics,render}.py  # facts keep links; order warning; awaiting design
  plugins/super-fr/skills/fr-wayfinding/SKILL.md
  docs/epics.md
```

```mermaid
flowchart LR
  B[triage-experience] -->|part-of| A[fr-operations]
  C[operational-observability] -->|part-of| A
  B1[triage child S8] -->|binding needs| C2[observability child S2]
```

## Design

### The chart

```markdown
## Relationships
| ID | Kind | From | To | Why | Decision |
|----|------|------|----|-----|----------|
| L1 | part-of | | epic:fr-operations | The overview explains the split. | |
| L2 | needs | S8 | epic:operational-observability#S2 | Reads its observation contract. | D4 |
| L3 | related | | #1730 | Orchestrator, existing owner. | |
```

`From` is empty (the whole chart) or one `S<n>` of this chart. `To` uses the logical grammar `epic:<slug>` or `epic:<slug>#S<n>`; `related` also takes `#<n>` or `<own repo>#<n>`. Everything stays in one repository. `Why` is required. `Decision` is empty or one `D<n>` of this chart that is not withdrawn.

What the file alone shows is the structure validator's: section order, header, ids, kinds, the grammar and legal ends of each kind, a binding row without a child at both ends, more than one `part-of`, duplicates (same kind, From and To), a link to its own chart, an unknown `S` or `D`, a withdrawn decision. `parse_epic` stays the grammar.

The `epic` kind goes from 1 to 2 with a stamp-only migration, because an older fr skips a section it does not know. The stamp makes `fr validate artifacts` of an older fr fail and say that a newer fr wrote the chart. It does not stop an older `fr run start` or `fr epic check --ready`, which read no stamp: they still call a held child ready. That limit is accepted and written in the guide, which says to upgrade every host before a chart gets a binding row.

A chart at stamp 1 that holds the table is refused by the structure validator and by the migration hop itself, so `--allow-migratable` does not pass it either. The refusal says to set `fr_schema: 2`. `fr epic save` raises the stamp in the text it checks and writes when the copy holds the table, because the migration gate never writes the shared epic root; the copy on disk is not changed. `fr epic create` writes the current stamp, as for every kind.

This repo's own charts are not migrated in the pull request, and nothing from the unmerged branch writes the shared epic root (no `fr migrate artifacts --yes`, no epic verb that writes): a chart at 2 on the `fr` branch would fail validation in every checkout that has not got this change. After the merge they stay valid as `stale, migratable`.

### The engine, `fr.epic.links`

Pure: no console, no command import, no forge beyond the `IssueStates` port. Its input is every chart (live and closed), the slugs that cannot be read with why, and every spec link. Two callers build that input: from the checkout as a reader sees it (`check`, `links`), and from what landed (`run_intake`), as each already does for one chart. `save` passes its edited copy in place of the stored chart. The input is built once per command and shared by all the charts that command checks.

At intake, a closed chart (an archived one under `repo`) is read at the landed ref as a target only; it is never looked up for the asked issue. An unreadable closed chart makes the rows aimed at it unknown and nothing else. A target child with no issue is judged by the target chart's landed specs alone.

A row binds, for the engine, when its Decision cell is not empty, whatever it holds. The validator refuses a cell that names no decision or a withdrawn one; a reader that runs without the validator then holds the child.

The state of a `needs` link: `proposed` when it does not bind; else from `delivered` on the target child: `satisfied`, `blocking`, or `unknown` (its issue or its chart cannot be read, or the child is not there). Issue states are read once per issue, and only for prerequisites. `--offline` makes an issue unknown.

Readiness adds one reason for each binding row from the asked child that is not satisfied, naming the row, the target and the cause. A binding row whose ends are malformed holds, because intake does not run the validator.

Cross-chart checks: target exists, target readable, no cycle through this chart in the graph of same-chart `Needs` and binding `needs`, no cycle in the chain of overviews. A cycle fails each chart on it. A suggestion takes part in no cycle check. For a chart that other charts name, each named child must exist: the check of the named chart refuses too, and so `fr epic save` cannot remove such a child first. Another chart that cannot be read and is no target does not fail this chart; `links` names it.

### `fr epic links`

The verb is classified like `fr epic render` for the migration gate: it refuses over stale artifacts of the checkout and never migrates or commits. Text output has the groups of R5 and leaves out an empty one. JSON:

```json
{"schema": 1,
 "charts": [{"slug": "...", "title": "...", "file": "...", "issue": null, "closed": false, "overview": "fr-operations"}],
 "links": [{"id": "triage-experience#L2", "kind": "needs", "origin": "relationship",
            "from": {"epic": "...", "child": "S8", "issue": "#2317"},
            "to": {"epic": "...", "child": "S2", "issue": null},
            "state": "blocking", "why": "...", "decision": {"id": "D4", "text": "...", "journal": "..."}}],
 "unread": [{"slug": "...", "why": "..."}]}
```

A same-chart `Needs` has `origin: needs` and no reason or decision. `part-of` and `related` have a null state. With a slug, `charts` and `links` are those the text shows. This output is local: it names unpublished charts. A consumer that writes a shared page must leave out every chart whose `issue` is null, and say how many it left out. That duty is written in `docs/epics.md` for #2317.

### The published index

`render_index` takes a disclosure per row: the target chart's parent issue number, the child id and its issue number, or nothing. The section `**Relationships**` follows `**Open questions**` and is present only when the chart has the table with rows. A disclosed row prints its kind, ends, reason and whether it is a prerequisite or a suggestion. The rest print as one count.

The machine line gains `links` only when there are rows: `{id, kind, from, binding, epic, child, issue}`. `from` is the `S<n>` of this chart or null. For a target chart with a parent issue, `epic` is that issue (`#<n>`), `child` is the target's `S<n>` or null for the whole chart, and `issue` is that child's issue or null when it has none. For a `related` issue, `epic` and `child` are null and `issue` is the `#<n>`. An undisclosed row keeps `id`, `kind`, `from` and `binding`, with all three targets null. These fields are exactly what the text prints of a target.

`find_index` validates the key as strictly as the rest: unique ids, known kinds, `from` a listed child, legal null patterns. A block with an empty `links` list is refused, because fr omits the key then. The facts form (`EpicIndex`) always has the list and may have it empty. An fr older than this reads an index with `links` as invalid; the operator accepted that. Indexes without relationships do not change.

The render now depends on other charts, so the refresh proof (`Source.superseded`) renders each saved version with the disclosure recorded in the published block itself, the current version included. The recorded disclosure is used only when each target is either undisclosed or has exactly the numbers its chart holds now or no child issue yet. Any other number is an edit, and stays drift. When the matching version is the current one, `index-behind` says that a related chart's issue changed, not that an older chart is shown.

This keeps unpublished charts out of the issue tracker and out of collected facts. It does not make them secret in the repository. The author's free text (brief, decisions, a `Why`) is published as written. The skill tells the author to keep unpublished chart names out of it, and the operator reviews the render.

Facts go from schema 27 to 28: `EpicIndex.links`, empty in older files. `EpicRelationships.batch_warnings` adds an open, disclosed, binding target to a member's unmet needs, and marks a member that has a binding prerequisite with no known issue; the warning then says that a prerequisite in another chart cannot be judged from the index. No other board change.

### Parent-only publication

`fr epic publish <slug> --parent-only [--yes]` is the ordinary publication with one refusal in front: any row in `Sub-features`. The refusal is evaluated on each invocation, so a child added between preview and approval stops `--yes`. Markers, recovery, authority, policy and stealth refusals are the existing ones. With a parent already recorded it only refreshes the index.

The skill step stands between the offline review and the existing publication steps. On a decline it appends a `discovery` with the id `parent-unpublished` (a suffix `-2` and so on when taken) that states the choice. On resume an existing `issue:` means the parent exists: never offer or create another. After the split, the existing publication steps add the children to the same parent. Publication never implies rank, readiness, a batch or a run.

`fr epic status` of a chart with no child prints `no sub-features yet: awaiting design`. The board's ranked feature shows `awaiting design` when its collected epic is open, complete and has no children.

### Outside this feature

The Roadmap graph (#2317), relationships between repositories, editing the real fr-operations charts (the operator does it in a later wayfinding session), pre-merge operation coverage (#2307), and any scheduling.

## Verification

strategy: candidate
gate: developer

Scenarios run on fictional charts in a throwaway repository, with a scripted forge where an issue is written or read. `tests/scenarios/epic-links.sh` walks three charts and an overview: from a child's issue to the overview, siblings and reasons; a held integration child beside a ready local child; a delivered target in a closed chart; an unreadable target; a cycle; an unpublished overview absent from the text and the machine line of the published index; then the publication of the related chart, `index-behind`, and the refresh. `tests/scenarios/epic-parent-only.sh` walks `fr epic status` that says awaiting design, the preview, a decline recorded with no forge write, parent creation, refusal once a child exists, and a later publication that keeps the one parent. Collection, the order warning and the board's state need a collected scope: an integration test over the collector shows the parent as an open epic with no ranked feature, then as awaiting design when ranked. That a later session reads a recorded decline is a rule of the skill text; the scenario proves only that the record is there to read.

## Test Plan

Nothing to walk: the candidate scenarios and the suite exercise the commands before the merge, and the skill text is reviewed there.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-epic-relationships--epic-relationships | `derio-net/super-fr` | `2026-12-batch-epic-relationships--epic-relationships` | — |
