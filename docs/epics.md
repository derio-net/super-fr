---
title: "Epics: chart a big design before you build it"
tldr: |
  An epic is one file that holds the decisions and the sub-features of a design that is too
  big for one spec. This guide covers the file, how decisions link to the journal, how a
  spec points back to an epic, how to publish and check its issues, and where epics live
  under quiet and stealth.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/epic/**
  - packages/fr/src/fr/commands/epic_cmd.py
  - plugins/super-fr/skills/fr-wayfinding/SKILL.md
---

# Epics: chart a big design before you build it

Some designs are too big for one spec. They hold several parts that you build one after
another. An epic is the file that holds the whole design: what you decided, which parts
exist, and which part needs which.

An epic is not a spec. It states no requirement and builds nothing. Each sub-feature of an
epic becomes its own spec later, and goes through the usual flow.

An epic is not a status board either. The file stores no status. fr always reads whether a
part is done from somewhere else: its issue, or the state of its spec. Under `repo` that
state is "archived". Under quiet and stealth it is "closed out".

<!-- site:illustration route-cards -->

## The file

Where an epic lives depends on the repo's placement (`fr settings show` names it):

- **Quiet and stealth.** Every epic is a directory in the **epic root**, `epics/` at the top
  of the placement branch. Under quiet that is the `fr` branch. Under stealth it is
  `<target-dir>/epics/` on the tracking repo's branch. The epic `<slug>` is `epics/<slug>/`. It holds the
  epic file `epic.md`, its journal `journal.md` and, once the epic is closed, its closed
  record `closed.yaml`. A closed epic stays where it is: nothing moves it to an archive.
  `fr settings paths` prints the epic root as `FR_EPICS_DIR`. Change an epic only through
  fr's commands, never by hand in the placement worktree (see "Epics under quiet and
  stealth" below).
- **`repo`.** The epic is the file `docs/fr/epics/<slug>.md` on your branch, and its journal
  is `docs/fr/journals/epics/<slug>.md`. Closing the epic moves both to the archive,
  `docs/fr/implemented/epics/` and `docs/fr/implemented/journals/epics/`.

The slug has no date, because an epic lives for months.

The file starts with front matter. `fr_schema` is the version stamp. `issue` is optional and
names the epic's issue in this repo, written in full as `<owner>/<repo>#<n>`. Then comes a title, then six sections in this order:
`Brief`, `Vocabulary`, `Decisions`, `Sub-features`, `Open questions` and `Non-goals`. An
optional seventh, `Relationships`, goes before `Non-goals` (see "Link one epic to another").

Three of the sections hold a table, and so does `Relationships` when it is there. Every other
section is free prose.

```markdown
---
fr_schema: 2
---
# Payments rework

## Brief
One short paragraph on the whole design.

## Vocabulary
The terms the sub-features share.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Card data never reaches our servers. | d1 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | hosted-checkout | | | The checkout page. |
| S2 | refunds | | S1 | The refund flow. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|
| Q1 | Which currencies at launch? | S2 |

## Non-goals
Subscriptions.
```

Ids are fixed: `D<n>` for decisions, `S<n>` for sub-features and `Q<n>` for questions. An id is
never reused. A table may be empty.

`Needs` and `Blocks` name sub-feature ids of the same epic. A `Needs` cycle is an error. A sub-feature slug appears once. An `Issue` cell is empty or
an issue in this repo, written `#12` or `owner/repo#12`.

`fr validate artifacts` checks one epic file alone. `fr epic check` checks what needs other
files.

<!-- site:illustration station-logbook -->

## Decisions and the journal

Each epic has a journal: `journal.md` beside `epic.md` in `epics/<slug>/` under quiet and
stealth, and `docs/fr/journals/epics/<slug>.md` under `repo`. The journal is the log. The
file is the current truth.

Every row of `## Decisions` names, in its `Journal` cell, the id of a `decision` entry in that
journal. The entry must be one of two kinds:

- **Answered by the operator.** The entry carries `decided_by=operator`.
- **Imported.** The entry carries `imported=<scope>:<slug>#<entry id>`, and that entry exists
  in the journal it names. An imported decision was not answered in this journal, so it may
  not also claim `decided_by`.

To change a decision, append a new `decision` entry with `supersedes=<the old entry id>`. Then
point the row at the new entry. The row keeps its `D<n>` id. To remove a decision, keep its
row with the text `withdrawn`, and point it at the entry that withdrew it. A `decision` entry
that no row names, and that no other entry supersedes, is an orphan, and the check refuses it.

## Reference an epic

An epic is a logical reference kind, like `spec:` and `plan:`:

- `epic:<slug>` names the epic. Under `repo` it resolves live first, then archived. Under
  quiet and stealth a closed epic is still in the epic root, so there is one place to look.
- `epic:<slug>#D<n>` names a decision.
- `epic:<slug>#S<n>` names a sub-feature.

A spec's `#R<n>` anchor is not checked. An epic's anchor is. A reference to an id the epic
does not hold does not resolve.

## Link a spec to its epic

A spec that builds a sub-feature carries one extra key in its front matter:

```yaml
epic: payments-rework#S1
```

The key is optional. No spec version moves. The epic names no spec, because a spec's dated
slug does not exist when you write the epic. `fr epic status` finds the spec by reading
every spec for the key. Under `repo` it reads every live and archived spec. Under quiet and
stealth it reads the spec of every feature on the placement branch. An archived or merged spec never gets
the key added.

`fr epic check` refuses a key that is not `<slug>#S<n>`, and a live spec whose key names an
epic that does not exist. It prints these problems once, on lines that start with `specs:`,
because they belong to no one epic.

### Start from an issue number

A request often names an issue and no epic. Look the issue up before you start a run or ask
a question:

```sh
fr epic child 12
```

fr reads every live chart that landed: on the default branch under `repo`, and on the
placement branch under quiet and stealth. It fetches that branch first and refuses when it
cannot. `--no-fetch` reads the charts as last fetched. In a devcontainer workspace, run the
command on the host, where git can reach the remote. The answer is one of three:

- `epic: payments-rework#S2`. The issue is a child. That line is what its spec carries.
  If a live spec already has the key, fr names that spec. Resume that work. Under quiet and
  stealth fr also names the spec's branch, until the feature merges.
  fr also prints the `fr epic check` to run before you start.
- `not an epic child`. Every chart was read and none lists the issue. Start an ordinary
  feature.
- A refusal, with exit 2. fr does not guess. Correct the cause, which is one of these:
  - Two rows list the issue.
  - fr cannot read a chart or a live spec.
  - The issue is an epic's parent.
  - The issue belongs to another repository.

`fr run start --issue 12` makes the same lookup. It refuses a child that is not ready, with
the reasons, and prints the `epic:` line for one that is. Under quiet and stealth it also
refuses a child that another branch has started and not merged, and names that branch.

A child whose `Issue` cell is empty cannot be found by its number. Name it by its epic and
`S<n>` id.

## Link one epic to another

A big design can span several charts: an overview chart explains the split, and each part is
a chart of its own. A chart names the others in one optional table, `## Relationships`,
between `Open questions` and `Non-goals`:

```markdown
## Relationships
| ID | Kind | From | To | Why | Decision |
|----|------|------|----|-----|----------|
| L1 | part-of | | epic:operations | The overview explains the split. | |
| L2 | needs | S2 | epic:observability#S2 | Reads its observation contract. | D4 |
| L3 | related | | #1730 | The orchestrator owns the queue today. | |
```

Each row has an id `L<n>`, a kind and a reason in `Why`. `From` is empty for the whole chart,
or one `S<n>` of this chart. `To` is `epic:<slug>` or `epic:<slug>#S<n>`. A `related` row may
also name an issue of this repo, `#<n>` or `<owner>/<repo>#<n>`. Everything stays in one
repository.

The three kinds stay apart:

- `part-of` names the one overview chart this chart belongs to. `From` is empty, and a chart
  has at most one such row.
- `needs` names a prerequisite in another chart.
- `related` names other work. It never holds anything.

Being part of an overview, sharing a wave or importing a decision is no prerequisite. Inside
one chart, keep using `Needs` and `Blocks`.

A chart has one `Relationships` section. fr refuses a second one, and a table with its header
under any other heading, such as a misspelt `## Relationship`: it would otherwise skip the rows.

### What binds

A `needs` row binds when its `Decision` cell names a decision `D<n>` of the same chart. The
journal already proves that the operator answered that decision, or that it was imported.
`fr epic check` refuses a cell that names no decision or a withdrawn one, but any text in the
cell holds the child at run start: to free it, clear the cell. A binding row names a child at
both ends. With an empty `Decision` the row is a suggestion: it is shown with its reason and
holds nothing. A suggestion may name a whole chart.

`fr epic check --ready S<n>` and `fr run start --issue` hold a child while a binding
prerequisite of that child is not delivered, by the same rule as inside a chart. A target that
cannot be read is unknown, and holds too. A target in a closed chart counts as any other. The
other children of the chart are free. A binding row whose `From` names no child holds every
child of the chart.

Each `needs` link has a state:

| State | Meaning |
|-------|---------|
| `satisfied` | The target child is delivered. |
| `blocking` | The target child is not delivered. |
| `unknown` | Its issue or its chart cannot be read, or the child is not there. For a child with no issue, an archived spec that could deliver it cannot be read. Of any kind, the row's `To` names nothing fr can read. |
| `proposed` | The row is a suggestion. |

`part-of` and `related` links have no state, unless their `To` cannot be read: then they are
`unknown`, as a suggestion is.

`fr epic check` refuses a row whose chart or child does not exist, whose chart cannot be read,
that names its own chart or repeats another row. It refuses a cycle of binding prerequisites
across charts, also one that passes through `Needs`, and a cycle of overviews, and names the
rows. It also refuses a chart that lacks a child which a row of another chart names, so
`fr epic save` cannot remove that child first. A chart that cannot be read and is no target is
not this chart's problem: `fr epic links` names it.

### Read the links

`fr epic links <slug>` prints, from any live chart: its overview, the other charts of that
overview, the charts that are part of it, its prerequisites, the needs within the chart, its
dependents and related work. Each link names the other chart's title, file and parent issue,
and the reason, decision and state, and says when that chart is closed. A row whose `To` names
nothing fr can read is shown as written, as `unknown`. An empty group is left out. With no slug
it lists every live chart. It writes nothing, and it works for a chart with no issue under every placement.
Like `render`, it refuses over stale artifacts and never migrates them: under `repo`, migrate
any stale artifact first, another chart still at `fr_schema: 1` included.
A chart it cannot read is named, with the warning that a relationship from it may be missing.
So is an archived spec it cannot read, when a target with no issue is `unknown` for it.
`fr epic child <issue>` prints this command when the chart has relationships or another chart
names it.

`fr epic links --json` prints a versioned contract, for one chart or every live one:

```json
{"schema": 1, "charts": [], "links": [], "unread": []}
```

- `charts`: `slug`, `title`, `file`, `issue` (null when there is none), `closed` and
  `overview`.
- `links`: `id`, `kind`, `origin` (`relationship` for a row, `needs` for a `Needs` inside a
  chart), `from` and `to` (each `epic`, `child`, `issue`), `state`, `why` and `decision`
  (`id`, `text`, `journal`). A `to` that fr cannot read has all three null, and `raw`, the
  cell as written.
- `unread`: the `slug` and `why` of each chart that cannot be read.

With a slug, `charts` and `links` are those the text shows. The output names charts that have
no issue. A tool that writes a page others read, such as a roadmap, must leave out every chart
whose `issue` is null, every link with an end in such a chart or in one it cannot read, every
`overview` that names such a chart, and all of `unread`, and say how many it left out.

Roadmap, the triage page, is the consumer this contract was made for, and the exception to that
rule: it reads the relationships through the same rule as this command, not through its JSON,
and it is a page of one scope that is never published, exported or carried by the state branch.
So it names a chart with no issue, as the other end of a link too, and says what it cannot
read. [Its cards](explainers/fr-triage.md#dependencies) show each link with its state, its
evidence and what waits on it.

### The stamp

A chart that holds the table is at `fr_schema: 2`. `fr epic create` writes the current stamp,
and `fr epic save` raises it when the copy holds the table. Under `repo`, set it yourself. A
chart at 1 that holds the table is refused, and no migration certifies it.

An older fr fails `fr validate artifacts` on a chart at 2. Its `fr run start` and
`fr epic check --ready` read no stamp, though: they skip the table and call a held child
ready. Upgrade fr on every host before a chart gets a binding row.

## Publish the chart as issues

The file stays authoritative. To see the part of the parent issue that fr owns, run
`fr epic render payments-rework`. It prints the first paragraph of the brief, a link to
the file, the decisions, the parts and their dependencies, open questions and non-goals.
It also prints the machine-readable line. GitLab and Gitea read the project's web URL
for the link. Neither `render`, `links` nor the publication preview migrates stale
artifacts: migrate them first, then retry.

```sh
fr epic check payments-rework --offline
fr epic publish payments-rework
fr epic publish payments-rework --yes
fr epic check payments-rework
```

The first `publish` is a preview. Review every proposed creation, saved number, link
and index change. **Abandoning a pull request does not undo publication.** With `--yes`,
fr creates missing issues, parent first, and prints each number as it goes. It commits
each number to the file before it creates the next issue. Under `repo` these are commits
of just the epic on your branch. The link points to the remote default branch, so a new
file becomes reachable there when you merge. Under quiet the link points to `fr`, and
each commit lands on `fr` immediately.

- Use issues in the same repository. Enable issue writes and tracking, and use an
  account that can write issues. A closed epic cannot be published. Under stealth,
  `render` and `publish` refuse rather than expose the tracking location.
- To save missing numbers, use a named product branch other than the default, even
  under quiet. Commit the epic first under `repo`; under quiet, start from the fetched
  epic, with no pending edits. With all numbers present, a refresh does not write the
  file and can run on the default branch. Under quiet it still refuses a stale chart.
  Remove credentials and private home paths before rendering or publishing.
  Before creating an issue or saving its number, fr checks that the forge's current
  default branch agrees with the local remote default. After a rename, fetch the new
  branch and run `git remote set-head origin --auto` before retrying.
- On GitHub, fr checks the parent chain before attaching missing sub-issues. It never
  replaces a different parent or creates a cycle.
  On GitLab and Gitea, fr includes `Part of owner/repo#number` when it creates a child
  and adds the line to existing children that need it. A matching `Part of #number`
  already suffices. Publication requires a two-part `owner/repo` origin; GitLab
  subgroup projects are not supported. Use a GitLab Developer or higher role, or
  Gitea push access. Unknown access or
  issue availability stops publication. A conflicting line needs your attention.
  Native links are reported as unchecked.
- After an interruption, keep the committed numbers. Check the printed identities
  and repeat the preview. A unique trusted creation marker identifies even a closed
  issue. fr recovers its number without reopening it or matching by title.
  If creation was uncertain, check the forge before you retry.

  A scan that reaches 10,000 issues is incomplete. If discovery is incomplete or
  ambiguous, reconcile the issues yourself. Record the correct numbers in the file.

  With all numbers present, refresh reads the named issues directly. Online `check`
  reads the parent and compares GitHub's child list, not each child issue. On GitLab
  and Gitea it does not inspect the children's `Part of` lines.

**Relationships in the index.** When the chart has rows in `## Relationships`, the index
adds a `Relationships` section after the open questions. It shows a row only when its target
chart has a parent issue, and then by number: the kind, `From`, the target's parent issue, the
child and its issue (or `no issue yet`), the reason, and for `needs` whether it is a
prerequisite or a suggestion. A `related` issue is shown by its number. Rows to charts with no
parent issue are one count, such as `2 relationships to charts with no issue, 1 of them a
prerequisite`. Their slug, title, child and reason appear nowhere in the block.

The machine line then carries `links`, one entry per row: `id`, `kind`, `from` (an `S<n>` or
null), `binding`, and the target as the text shows it, `epic` (the parent issue), `child` and
`issue`. A row the index does not show keeps its `id`, `kind`, `from` and `binding`, with all
three targets null, so a reader never takes a hidden prerequisite as free. A chart with no
rows renders exactly as before.

This keeps unpublished charts out of the issue tracker and out of collected facts. It does
not make them private: under `repo` and quiet, everyone who can read the repository can read
every chart, under quiet on the `fr` branch. Your own text (the brief, decisions, a `Why`) is
published as written, so keep the names of unpublished charts out of it, and read the render
before you publish.

An fr older than this one reads an index with `links` as invalid. Upgrade fr wherever
issues are read, such as a triage collector, before you publish a chart that has
relationships.

Write your own notes outside `<!-- fr-epic:payments-rework -->` and `<!-- /fr-epic -->`.
fr retains them. `check` compares only the block against the checkout and the file on
the last-fetched default branch (under quiet, fr fetches the `fr` branch).

**Refresh after an edit.** Save or commit the edit, then run `publish` again. The issue
now holds an older version of the chart. If the block is, byte for byte, what fr renders
from an earlier committed version, nobody edited it. `check` then reports `index-behind`
with that commit, and `publish` previews the refresh. fr looks only at the history of the
version you publish. That is the fetched `fr` branch under quiet and your branch under
`repo`. A block put back to an earlier saved version by hand counts too. Under `repo`, commit
every version before you publish it, or a later refresh cannot recognize it.

**Refresh after a related chart changes.** The index shows the issue numbers of other
charts, so it falls behind when one of them is published or a target child gets its issue.
fr renders each version with the numbers the block itself shows, as long as each target
chart still holds them, or the child had no issue yet. `check` then reports `index-behind`,
saying that the index holds an older issue number of a related chart, and `publish`
refreshes it. A number in the block that the target chart does not hold is an edit, and
drift. Under quiet, fr fetches `fr` first and reads the other charts there; under `repo`,
it reads them in your checkout, and refuses to write an index while a chart whose numbers it
shows has changes that are not committed. A closed epic whose index is behind only gets a
note: fr publishes no closed epic again.

**Drift.** Any other block is refused, and `--yes` does not override that. The
likely causes are:

- Someone edited the block.
- Its version was never committed here. For example, you published it from another branch,
  or a squash merge dropped it.
- The link in the block changed: the chart's file moved, or someone renamed the repository
  or its default branch.
- Another fr version rendered it differently.
- A chart it names changed an issue number the block shows, or lost the child a row names.

To recover:

1. Read the diff. Under `repo`, fetch the default branch, and try again from the branch
   that published if there is one.
2. Move every edit you want to keep into the chart, and save or commit it.
3. On the forge, replace the whole block, both markers included, with the output of
   `fr epic render payments-rework`. Leave the text around it alone.
4. Run `fr epic check payments-rework`, then preview `publish` again.

In a shallow clone fr cannot see every version, so it refuses and says so. Run
`git fetch --unshallow` first.

Only publication can initialize a missing block;
it appends one without replacing unmarked text.

With a parent number, online `check` also reports each charted child missing from
GitHub's links. Extra children are listed but do not fail the check. Run `publish` to
repair missing links. `check --offline` skips both the index and native link reads.
Under `repo`, closing an epic archives the file without rewriting the issue.
A named check of an archived epic compares the index using the original live file
link. Check and repair the index before closing: closed epics cannot be republished.

## Publish a parent before the split

A chart with no sub-feature yet can get its tracking parent, so the work has an issue to
point at while the design goes on:

```sh
fr epic render payments-rework
fr epic publish payments-rework --parent-only
fr epic publish payments-rework --parent-only --yes
```

`--parent-only` is the ordinary publication with one refusal in front: a chart with any row
in `Sub-features`. fr checks it on every run, the preview and `--yes` alike, so a child added
after the preview stops the approval before anything reaches the forge. An approval of a
parent alone never creates a child issue. The rest is the same: fr creates the parent,
commits its number to the chart and writes an index with no children. Stealth still
refuses, and an interrupted creation is recovered by its marker. With a parent already
recorded, it only refreshes the index.

After the split, publish without `--parent-only`. The preview lists the children to create
and attach to the same parent; review and approve it as usual.

`fr epic status` of a chart with no child prints `no sub-features yet: awaiting design`.
After collection, `fr triage check` lists the parent under open epics without a feature,
never among parents whose children are all closed. Roadmap shows it as `awaiting design`,
ranked or not, while the epic is open, fully read and childless, and neither its index nor
its chart lists a sub-feature. Where the charts were not read it is unknown. Publishing the
parent ranks nothing and makes nothing ready; it creates no batch and no run. Ranking it is a judgement of its own.

Keeping the chart unpublished is a choice too: an overview or an early exploration can stay
a chart only. That does not make it private: under quiet, everyone who can read the
repository can read it on the `fr` branch. The wayfinding skill offers the parent after the
review of a saved, valid chart with no children and no parent, never under stealth. It
records a decline in the epic journal as a `discovery` with the id `parent-unpublished`, and
does not offer again unless you ask. The decline covers the parent alone: once the chart has
children, the ordinary publication is open again.

## Deliver a child, not its parent

Give `fr run start --issue` or `fr triage batch create` and `edit` a child issue.
An issue with **any** native children, even closed ones, is not a unit of work.
A valid epic index in an issue by a trusted author also identifies a parent, even
before the first link is attached. A marker from an untrusted author does not.
If fr cannot check whether a supported issue is a parent, it refuses admission.

Closure has a different rule. For example, while `#1191` is open under `#1189`,
write `Closes #1191` and `Refs #1189`. fr blocks a direct close of the parent.
`deliver` rejects a closing keyword for it even in a minimal PR body or
without an acceptance matrix. This applies to **all** GitHub parents, not just
published epics. A failed or incomplete child read is not permission to close.

Closing the last child leaves the parent open. Check the result, then close the
parent explicitly if its other gates allow it. It still cannot enter a batch.

## Read relationships on the triage board

To rank a parent alongside manual feature groups, give its entry in
`judgements.yaml` an `epic` key **instead of** `ids` (schema 18):

```yaml
features:
  - rank: 1
    title: Split the backlog
    epic: "super-fr#1652"
    why: Keep the remaining work visible together.
    start: Check which child is ready.
```

A chart can be ranked before it has an issue: name it by its repo and slug
with a `chart` key instead (schema 23). An entry names one of `ids`, `epic`
and `chart`. Publishing the chart changes neither the entry nor its card's
address. Run `fr triage collect` again after you publish: until then the card's
progress is unknown and it leaves Next up.

```yaml
features:
  - rank: 2
    title: Observe the operations
    chart: "super-fr:operational-observability"
    why: Nobody can see a stuck pass today.
    assessed_at: 2026-12-30
```

Set `assessed_at` to the day you last weighed the entry's rank and `why`, and
`parked: "<reason>"` to put the whole initiative aside: it stays on the page and
leaves Next up.

`fr triage overview` also writes the Roadmap page, one card per initiative:
a ranked entry, a tracked epic or a chart, each once, whatever names it. It
reads the charts from the clone it runs in, at the last fetched commit of the
branch that holds them, and says so when it could not. In a stealth repo, run it
in the stealth workspace: an ordinary clone is read as `repo`, so its charts are
missing and no note says so. A chart nobody ranked
shows there as unranked, and nowhere else until it is ranked or published.
Each card also gives the initiative's main stage, from Exploring to Verified, and its
workstreams at their own stages: an epic's issues, and each sub-feature of its chart with no
issue yet. Such a sub-feature is Exploring until an archived spec that names it delivers it
(`fr epic check --ready` reads the same specs), Closed once one does or its chart is recorded
closed, and Unknown when those specs cannot be read. Merged work is Verified only on a counted
pass of its post-merge gate, and a gate still held keeps the initiative out of Completed. The
Lifecycle view lists the initiatives by main stage. Each card also lists what its workstreams
wait on, as satisfied, blocking or unknown by the rule `fr epic check --ready` uses, its
suggestions and the links of its finished work apart, how many unfinished workstreams of other
initiatives wait on its work, and its overview and related work, each link with its evidence; where a chart was not read, its published index
stands in and the card says that links from unpublished charts may be missing.
[The triage explainer](explainers/fr-triage.md#roadmap) describes the page and
[its stages](explainers/fr-triage.md#stages) and [its links](explainers/fr-triage.md#dependencies).

`fr triage collect` reads native GitHub relationships separately from the
epic index. The group follows the parent's children, including children not
yet charted. It never writes that list back into the feature. An unavailable
parent or child list shows `child list not collected`, not a confirmed empty group. An open
parent whose child list was read in full and is empty shows `awaiting design`, unless its
index or its chart lists sub-features. Where the charts were not read, a published epic is
unknown instead. A parent with no published index still shows `awaiting design` there, and the
note at the top of Roadmap names the repo whose charts are missing. A
Roadmap card also lists and counts the issues its index or chart names; `check` and Next up use the native children alone.
When membership is known but a child's state is not, the card lists the
child and counts it as `unknown` separately from the open children.
Recollect after upgrading from facts older than schema 26.

`fr triage check` reports closed parents with open children, parents whose
children are all closed, and open epics without a feature. It counts an epic
as ranked when an entry names it by its issue, by its chart or as a group's
only id, and `fr triage collect` keeps reading the parent of an entry ranked by
its chart once that epic is closed. Collect finds that parent in the last facts, or in
the chart itself as last fetched in the clone it runs in; when neither names it, collect
warns and says what to do. A past merge does
not settle a reopened parent with outstanding children.

Only an index by a trusted author supplies the chart's order. Admitting an
outside author's issue text does not grant that trust. If a scheduled child
needs another open issue, the board warns unless the batch explicitly comes
`after` a batch containing that issue. An earlier wave alone does not count.
The warning never schedules work, and `after` does not make an open need
ready.

A binding prerequisite in another chart counts too, as the index shows it: the warning names
it while its issue is open. A suggestion never warns. The warning says that a prerequisite in
another chart cannot be judged from the index when the index has no issue for it, or when its
issue's state cannot be read. The index has no issue for it when the target chart is not
published, when the child has no issue yet, or when this chart's index is behind a target
published since: run `fr epic publish` on this chart, then collect again. Facts keep an index's
`links` from schema 28. Older facts hold none, so recollect after upgrading.

## The commands

Run them from a normal checkout. Each verb gets the repo from the current directory.

| Verb | What it does |
|------|--------------|
| `fr epic create <slug> [--title T]` | Writes an empty epic and its journal. It refuses a slug with a date or a path part, a slug that is taken, a title of more than one line, and a slug that already has a journal. |
| `fr epic check [<slug>] [--ready S<n>] [--offline]` | Checks one epic, or every live epic with no slug. |
| `fr epic child <issue> [--no-fetch]` | Prints the sub-feature an issue is, or says it is none. |
| `fr epic links [<slug>] [--json] [--offline]` | Prints a chart's relationships with other charts, or every live chart's. Writes nothing. |
| `fr epic render <slug>` | Prints the issue index without writing. |
| `fr epic publish <slug> [--yes] [--parent-only]` | Previews the issues, links and index. With `--yes`, publishes them. `--parent-only` publishes the parent alone and refuses a chart with a sub-feature. |
| `fr epic status <slug> [--offline]` | Prints each sub-feature's issue state, spec, plan and run, or `no sub-features yet: awaiting design`. |
| `fr epic close <slug> [--yes] [--offline]` | Previews, then with `--yes` closes the epic. Under `repo` it moves the epic and its journal to the archive in one commit. Under quiet and stealth it adds a closed record. |
| `fr epic edit <slug>` | Quiet and stealth only. Writes a copy of the epic for you to edit, and prints its path. |
| `fr epic save <slug>` | Quiet and stealth only. Checks the copy, then writes it into the epic root and pushes it. |

`check` exits 1 for problems. Index drift can include a multiline diff.
It exits 0 when the epic is clean and 2 for an unknown epic or `--ready` with no slug.

`check --ready S<n>` adds the order rule. It exits 1 while a sub-feature that S<n> needs is
not delivered, while an open question blocks S<n>, or while a binding prerequisite in another
chart is not delivered (see "Link one epic to another"). A sub-feature is delivered when its
issue is closed. With no issue, it is delivered when the spec that names it is archived
under `repo`. Under quiet and stealth, that spec must be closed out (see "Delivered" below). With
`--offline`, an issue cannot be read. The check then refuses, and says so, for each needed
sub-feature that has an issue.

`status` stores nothing. With `--offline` it prints `—` for a sub-feature that has an issue. A
sub-feature with no issue shows `no issue`. A run belongs to the row of the spec it recorded,
also when another feature holds that spec. If fr cannot read a run file, or no feature
holds its spec, `status` still prints every row. It names the file and the reason on stderr.
It does the same for a spec whose front matter or `epic:` key it cannot read. A sub-feature shown without a run may then have one.

`close` refuses, with exit 2, while a sub-feature is not delivered, while a question is open,
and for an epic with no sub-feature. Under `repo`, with `--yes` it also refuses in these
cases:

- You are on the default branch, or fr cannot tell (for example, the checkout has no
  remote). Close the epic on a branch.
- The epic file or its journal is not committed, or has changes that are not committed.

Under `repo`, if a move or the commit fails, `close` puts the files back. It moves both files
or neither.
Under quiet and stealth, `close` moves no file (see below). Its preview and `--yes` refuse while
the epic has an unpublished change in the placement worktree.

Under `repo`, `edit` and `save` refuse with exit 2. Edit the epic on a branch and commit it.

## Epics under quiet and stealth

Under quiet, fr commits epic changes on `fr` without running the product's commit
hooks. Git still signs those commits when configured to do so.

Under the quiet and stealth placements, fr keeps its artifacts on a placement branch, not
on the product's branches. A feature's files are in `features/<month>/<name>/` on that branch,
and they freeze when the feature merges. An epic cannot live there: many branches change
one epic over its life. So every epic and its journal are in one shared directory, the
**epic root**: `epics/` at the top of the placement branch (`<target-dir>/epics/` under
stealth). The epic `demo` is the directory `epics/demo/`. It holds `epic.md`, `journal.md` and,
after the epic is closed, `closed.yaml`. The epic root
belongs to no feature and never freezes.

All commands work under quiet. Stealth excludes `render` and `publish`. An online
`check` of an epic with a parent issue also refuses under stealth; use `--offline`
to check the file without exposing the tracking location.

**Where a write is made.** All sessions on one computer share one placement worktree. Most of
the time it holds work that a session has not published yet. So fr does not write an epic
there. Each write to the epic root takes these steps:

1. fr makes a private checkout of the placement branch in the temporary directory. No hook of
   the repository runs in it.
2. It waits for its turn, because epic writers on one computer take turns. If the wait is longer
   than one minute, the command stops and says that another epic write is running.
3. It fetches the placement branch and moves the private checkout to the fetched tip.
4. It makes its change and runs its checks there. Then it looks in the placement worktree for an
   unpublished change of the same epic.
5. It commits only the files of the epic, and pushes that one commit. The remote takes it only if
   the branch is still at the fetched tip.
6. It moves the placement worktree to the new tip, unless another command uses it or something is
   in the way. An unpublished commit is in the way. So is a rebase or a merge that is not
   finished, or an uncommitted file that the new tip changes. Then the worktree stays as it is,
   and the write still counts.
7. It removes the private checkout.

If another writer pushed first, `create`, `close`, `publish` and
`fr journal add|resolve --scope epic` retry on the new tip. Each command makes at most three
attempts. `publish` retries only the file commit, never issue creation. If another writer
changed the epic, `publish` stops. Any other refusal stops the command at once.

Each write is on the remote as a whole, or not at all. A write that does not land leaves nothing in
the placement worktree.

If git stops during step 6, the worktree can hold a part of the new files. Then fr prints a
warning that says which commit landed. Look at `git status` in that worktree. It can show changed
files that no session made. Before you undo a change there, ask the sessions that use the
worktree. If a step after the push fails, the write counts all the same.

`publish --yes` makes one write for each issue number. If it stops, the numbers that it saved
before stay on the remote.

**Work of other sessions.** You do not have to push or discard the commits of another session
before you write an epic. An epic write does not publish or change them. It does not change
staged files, changed files or new files either. It also works while a rebase or a merge is not
finished there, and while another fr command uses the worktree. The other session later
publishes its work as usual, and fr then puts its commits on top of the new tip. Under quiet it
uses `fr push`, or the next step of its run does it. Uncommitted files can stay in the placement
worktree during that push. If the new tip changes one of them, the push stops and names the file.
Under stealth the next command that records feature work publishes the commits. `fr push` does not:
there it pushes only the code.

**What refuses a write.** fr refuses to write an epic while the placement worktree holds an
unpublished change below `epics/<slug>/`. That is a file that is not committed, or a commit that
is not on the remote. The message names the epic, and the file or the commit. The session that made
that change must publish it or take it back. Then run the command again. An unpublished change of a
different epic refuses nothing.

**What a read shows.** `check`, `status`, `render`, `links`, and `fr journal render` and `check` with
`--scope epic` show an epic as last fetched from the placement branch. So you see a decision
immediately after you record it, also when the placement worktree is behind. An epic with an
unpublished change in the placement worktree is shown with that change. These commands read specs
and runs from the placement worktree, with the ones that are not published yet.

`publish` and `close` are stricter, also when they only preview. They refuse an epic with an
unpublished change. `close` fetches first, and reads the epic, the specs and the close-out records
at the fetched tip. So a spec or a close-out that is not published yet does not count there, although
`status` shows it.
`FR_EPICS_DIR` names the epic root in the placement worktree, so its files can be older than what
the commands show.

**A hand edit.** Do not edit the epic in the placement worktree: other commands use that
worktree. Run `fr epic edit <slug>`. It writes a copy outside every git checkout, records the
commit it copied from, and prints the path of the copy. Edit the copy. Then run
`fr epic save <slug>`. `save` checks the copy: its structure, its decisions and journal, and
the cross-file rules. It refuses when the check finds a problem. It also refuses when the
epic changed on the remote after your `edit`, and it names that commit. In both cases your
copy stays. When the commit is on the remote, `save` deletes the copy. `save` does not try
again.

**Closed.** Under quiet and stealth, `close` moves no file. With `--yes` it adds the record
`{epic: <slug>, closed: <time>}` to `epics/<slug>/closed.yaml`. That file is a list, and fr only adds
to it. A closed epic stays where it is. `check` with no slug skips it, `status` says it is
closed, `create` refuses its slug, and `close` refuses it again. If `closed.yaml` does not
parse, every verb that reads it refuses and names the file.

**Delivered.** Under quiet and stealth, a sub-feature with no issue is delivered when the
feature that holds its spec is closed out. Closed out means that the feature's `merged.yaml`
has a record with `closeout: true`. `status` shows that spec as closed out. If `merged.yaml` does not parse,
the command refuses and names the file.

**Prerequisites under stealth.** The epic's parent issue and a child's issue have different
effects:

- With a parent issue (`issue:` in the front matter), only `--offline` checks work under
  stealth. The parent itself never makes a child unready.
- With `--offline`, fr reads no issue. A needed child that has an `Issue` cell is then unknown,
  so `check --ready` refuses. A closed-out spec of that child does not change this. If fr
  cannot read an issue, it never takes the issue as closed.

So choose one of two setups before you add issue references:

| Setup | Parent issue | `Issue` cell of a needed child | What proves the child delivered |
|-------|--------------|--------------------------------|---------------------------------|
| Local proof | allowed | empty | Its closed-out spec. Check with `--offline`. |
| Issue proof | none | filled | Its closed issue. Check without `--offline`. |

With local proof, record the issue number in the epic's journal as a `discovery`. A number that
is not in the chart is unknown to `fr epic child`.

If a child is already held with `cannot read #11`, change the chart to one of the setups:

1. Make sure that the needed child is delivered. Look at its issue yourself.
2. Run `fr epic edit <slug>`. If the needed child has a closed-out spec that names it, clear its
   `Issue` cell. Record the number in the journal. If it has no such spec, remove the front
   matter's `issue:` line instead.
3. Run `fr epic save <slug>`, then the check for your setup again.

Clearing a cell of a child that is not delivered does not release anything: fr then asks for
its closed-out spec.

**Archive.** No archive or close-out command moves an epic or its journal, under any
placement. Only `fr epic close` changes the state of an epic.

**The move.** Run `fr placement move --to quiet` or `--to stealth` from `repo`. The move
copies every epic and epic journal of the repo into `epics/<name>/`. This
includes the archived ones. For each archived epic it adds a closed record, dated by the last commit on the
default branch that changed it. No commit that writes an epic writes a feature. The last
commit writes `README.md` at the top of the
placement branch. The README tells you what the branch holds and which `fr` commands show
the state. The move also puts the archived files of each feature where its live files are. It
closes out each feature whose files all came from the archive. So a `closeout: true` record
is the only sign that a feature is done. The files of a closed-out feature are history: fr
does not validate or migrate them.

A move out of quiet, to `repo` or to stealth, does not carry the epic root. When the `fr`
branch holds a file below `epics/`, fr refuses that move before it writes anything.

## Chart an epic with fr-wayfinding

Use `fr-wayfinding` when a design spans independently deliverable features. It starts
in isolation and builds the chart and its journal, not a feature spec or run. The skill
asks one consequential question at a time and records the actual answer before the
next question. An unanswered choice stays in `Open questions` and blocks its named
children. A decision copied from a checked journal entry is an import, not a new
operator answer.

Under `repo`, if omp refuses a selective commit in the base checkout, keep the untracked
chart and journal. Finish any open operator gate in the original session or stop. Start a
[new omp session in the existing worktree](omp.md#selective-commits-from-a-base-session)
with `omp --cwd <worktree>`, not `--resume`. Reconcile the same chart with its journal and
review the pending changes before selecting them. Do not ask again for verified decisions.

Before appending a redacted brief, exchange or import, check that it fits a single
journal entry. Quoting shell arguments alone cannot protect a pasted journal header.
For example, check a private UTF-8 file **before** reading it into a shell variable:

```sh
python3 - "$brief_file" <<'PY'
from pathlib import Path
import sys

lines = Path(sys.argv[1]).read_bytes().decode("utf-8").split("\n")
for number, line in enumerate(lines, 1):
    if "\0" in line:
        rule = "a NUL character"
    elif line.startswith("<!-- fr:journal"):
        rule = "text that reads as a journal header"
    elif line and line.splitlines() != [line]:
        rule = "a line break other than LF"
    elif number in (1, len(lines)) and not line.strip():
        rule = "a blank first or last line, or a final newline"
    else:
        continue
    sys.exit(f"Stop: line {number} has {rule}, so one journal entry cannot hold this text verbatim.")
PY
```

On failure, stop before appending. The message names the line and the rule, never the
text. Keep the original private and request a representable version. Do not silently
drop surrounding newlines or quote an embedded header differently. Leave any affected
question open.

fr can check an operator answer only where it can read the session's questions. On
Hermes it never can, so record the exchange there as a `discovery` and keep the
question open. Elsewhere, fr still writes an answer it could not read as a decision.
It prints a `recorded unverified` notice, and the entry says that fr could not verify
it. While `FR_TRANSCRIPT_ROOT`, `FR_OPENCODE_DB` or `FR_OMP_SESSIONS_DIR` is set, fr
refuses the claim and writes nothing. No row should name an unverified entry, so
`fr epic check` reports a `decision-orphan`. Every check, `--ready` and quiet
or stealth save then fails until a verified answer supersedes it. A decision row that
names the entry would silence the check, but the answer would still be unverified.
Append a `discovery` that names the entry and says that the question is still open.
Then ask again.

An import proves only that its source entry exists. Say in the import who decided it,
or that the source does not say.

For a chart with no children and no parent, the skill first offers a tracking parent (see
"Publish a parent before the split").

You can stop at a reviewed offline chart without publishing issues. Under quiet and
stealth, offline checks skip issue reads, but saving a chart or journal writes to the
placement branch; authorize these writes separately. Publishing requires its own
preview and approval and is unavailable under stealth.
Show `fr epic render <slug>` as well as `fr epic publish <slug>`: the latter lists
actions, not the text to review. After a saved or committed edit, repeat the check,
render, preview and approval to refresh the index. On drift, stop: compare the live
block and the new render with the operator, and follow the recovery steps under
"Publish the chart as issues".

After the chart lands, check the state of each child and hand off only an eligible one
to `fr-brainstorming`. `fr epic check <slug> --ready S<n>` checks a child's
prerequisites and open questions, not whether the child itself has already been
delivered. Skip delivered work; resume an existing live spec or run rather than
starting another.
