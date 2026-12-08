---
title: "Epics: chart a big design before you build it"
tldr: |
  An epic is one file that holds the decisions and the sub-features of a design that is too
  big for one spec. This guide covers the file, how decisions link to the journal, how a
  spec points back to an epic, and the four verbs of `fr epic`.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/epic/**
  - packages/fr/src/fr/commands/epic_cmd.py
reviewed: 2026-11-30 new page
---

# Epics: chart a big design before you build it

Some designs are too big for one spec. They hold several parts that you build one after
another. An epic is the file that holds the whole design: what you decided, which parts
exist, and which part needs which.

An epic is not a spec. It states no requirement and builds nothing. Each sub-feature of an
epic becomes its own spec later, and goes through the usual flow.

An epic is not a status board either. The file stores no status. Whether a part is done is
always read from somewhere else: its issue, or its archived spec.

## The file

An epic lives at `docs/superpowers/epics/<slug>.md`. A finished epic moves to
`docs/superpowers/implemented/epics/`. The slug has no date, because an epic lives for months.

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

## Decisions and the journal

Each epic has a journal at `docs/superpowers/journals/epics/<slug>.md`. The journal is the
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

## The four verbs

Run them from a normal checkout. Each verb gets the repo from the current directory.

| Verb | What it does |
|------|--------------|
| `fr epic create <slug> [--title T]` | Writes an empty epic and its journal. It refuses a slug with a date or a path part, a slug that is taken, a title of more than one line, and a slug that already has a journal. |
| `fr epic check [<slug>] [--ready S<n>] [--offline]` | Checks one epic, or every live epic with no slug. |
| `fr epic status <slug> [--offline]` | Prints each sub-feature's issue state, spec, plan and run. |
| `fr epic close <slug> [--yes] [--offline]` | Previews, then with `--yes` moves the epic and its journal to the archive in one commit. |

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
and for an epic with no sub-feature. With `--yes` it also refuses in these cases:

- You are on the default branch, or fr cannot tell (for example, the checkout has no
  remote). Close the epic on a branch.
- The epic file or its journal is not committed, or has changes that are not committed.

If a move or the commit fails, `close` puts the files back. It moves both files or neither.

`create`, `check`, `status` and `close` all refuse, with exit 2, outside the `repo`
placement. Under quiet or stealth an epic has no feature root to live in, because many
branches edit one epic over its life. The message names the placement.

## Not in this release

The issue index, native sub-issues, the `render` and `publish` verbs and the `fr-wayfinding`
skill are not in this release. They come in later plans of the same spec.
