---
title: "Epics: chart a big design before you build it"
tldr: |
  An epic is one file that holds the decisions and the sub-features of a design that is too
  big for one spec. This guide covers the file, how decisions link to the journal, how a
  spec points back to an epic, the six verbs of `fr epic`, and where epics live under the
  quiet and stealth placements.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/epic/**
  - packages/fr/src/fr/commands/epic_cmd.py
reviewed: 2026-12-16 still true; the epic root records the sha of each commit it makes on fr so a push of fr vouches for it (fix/quiet-fr-writes), a detail the page does not describe; 2026-12-14 a feature's files are in one directory, features/<month>/<name>/ (fr-branch-layout); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-09 epics under quiet and stealth, the epic root, edit and save, the closed record, the move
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

An epic lives at `docs/fr/epics/<slug>.md`. A finished epic moves to
`docs/fr/implemented/epics/`. The slug has no date, because an epic lives for months.

The file starts with front matter. `fr_schema` is the version stamp. `issue` is optional and
names the epic's issue in this repo, written in full as `<owner>/<repo>#<n>`. Then comes a title, then six sections in this order:
`Brief`, `Vocabulary`, `Decisions`, `Sub-features`, `Open questions` and `Non-goals`.

Three of the sections hold a table. Every other section is free prose.

```markdown
---
fr_schema: 1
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

Each epic has a journal at `docs/fr/journals/epics/<slug>.md`. The journal is the
log. The file is the current truth.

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

- `epic:<slug>` names the epic. It resolves live first, then archived.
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
every live and archived spec for the key. An archived spec never gets the key added.

`fr epic check` refuses a key that is not `<slug>#S<n>`, and a live spec whose key names an
epic that does not exist. It prints these problems once, on lines that start with `specs:`,
because they belong to no one epic.

## The six verbs

Run them from a normal checkout. Each verb gets the repo from the current directory.

| Verb | What it does |
|------|--------------|
| `fr epic create <slug> [--title T]` | Writes an empty epic and its journal. It refuses a slug with a date or a path part, a slug that is taken, a title of more than one line, and a slug that already has a journal. |
| `fr epic check [<slug>] [--ready S<n>] [--offline]` | Checks one epic, or every live epic with no slug. |
| `fr epic status <slug> [--offline]` | Prints each sub-feature's issue state, spec, plan and run. |
| `fr epic close <slug> [--yes] [--offline]` | Previews, then with `--yes` closes the epic. Under `repo` it moves the epic and its journal to the archive in one commit. Under quiet and stealth it adds a closed record. |
| `fr epic edit <slug>` | Quiet and stealth only. Writes a copy of the epic for you to edit, and prints its path. |
| `fr epic save <slug>` | Quiet and stealth only. Checks the copy, then writes it into the epic root and pushes it. |

`check` prints one line per problem and exits 1 when it prints any. It exits 0 when the epic
is clean. It exits 2 when you misuse it: an unknown epic, or `--ready` with no slug.

`check --ready S<n>` adds the order rule. It exits 1 while a sub-feature that S<n> needs is
not delivered, or while an open question blocks S<n>. A sub-feature is delivered when its
issue is closed. With no issue, it is delivered when the spec that names it is archived. With
`--offline`, an issue cannot be read. The check then refuses, and says so, for each needed
sub-feature that has an issue.

`status` stores nothing. With `--offline` it prints `—` for a sub-feature that has an issue. A
sub-feature with no issue shows `no issue`.

`close` refuses, with exit 2, while a sub-feature is not delivered, while a question is open,
and for an epic with no sub-feature. Under `repo`, with `--yes` it also refuses in these
cases:

- You are on the default branch, or fr cannot tell (for example, the checkout has no
  remote). Close the epic on a branch.
- The epic file or its journal is not committed, or has changes that are not committed.

If a move or the commit fails, `close` puts the files back. It moves both files or neither.
Under quiet and stealth, `close` moves no file (see below). With `--yes` it refuses while the
epic file has a change that is not committed or not on the remote.

Under `repo`, `edit` and `save` refuse with exit 2. Edit the epic on a branch and commit it.

## Epics under quiet and stealth

Under the quiet and stealth placements, fr keeps its artifacts on a placement branch, not
on the product's branches. A feature's files are in `features/<month>/<name>/` on that branch,
and they freeze when the feature merges. An epic cannot live there: many branches change
one epic over its life. So every epic and its journal are in one shared directory, the
**epic root**: `epics/` at the top of the placement branch (`<target-dir>/epics/` under
stealth). The epic `demo` is the directory `epics/demo/`. It holds `epic.md`, `journal.md` and,
after the epic is closed, `closed.yaml`. The epic root
belongs to no feature and never freezes.

All six verbs work under quiet and stealth. Each verb that writes to the epic root does
these steps under the placement's lock:

1. It fetches the placement branch and moves the placement worktree to its tip.
2. It makes its change on that tip, then commits and pushes it.
3. If the remote refuses the push, it takes the commit back. If another writer pushed
   first, `create`, `close` and `fr journal add|resolve --scope epic` then try again on
   the new tip, three times in all. Each try runs the checks of the command again on that
   tip. Any other refusal stops the command at once.

When the command stops, the epic root has the change on the remote, or it has nothing.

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

## Not in this release

The issue index, native sub-issues, the `render` and `publish` verbs and the `fr-wayfinding`
skill are not in this release. They come in later plans of the same spec.
