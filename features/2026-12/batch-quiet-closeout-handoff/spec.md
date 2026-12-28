---
fr_schema: 4
---
# A quiet close-out names the head that landed, and pickup says a delivered run is complete

## Background

Two defects show up between a quiet feature's merge and its close-out.

**The merge record can name an earlier head (super-fr#2286).** `placement/merged.py` judges a
feature merged from the heads fr knows for it: the refs its branch has now, then the `heads` that
`fr push` recorded in `feature.yaml`. `_Judge` walks `dict.fromkeys([*live, *owned])`, so a branch
tip that is both live and recorded moves to the front, and `record_text` writes `heads[-1]`. With
recorded heads A, B, C and a live ref at C, the order is C, A, B and the record says `head: B`,
although the PR merged at C. With the ref gone (a fresh clone), or the branch moved on, the order
is another one again. The list answers "which known heads are on the default ref", and nothing in
it says which one landed; yet the record's key reads as if it did.

**Pickup says "wait" for a delivered run (super-fr#2287).** `fr pickup --run <run>` prints the
run's unit before the close-out brief. In a base checkout on `main`, with no workspace of the
feature, `tickets._next_action` looks at blockers before it asks whether the run is finished.
`ticket_inputs.collect` reports `unowned feature or cursor` and `wrong product branch`, which there
are facts about the checkout, so the unit says `wait` and `repair`. `Inputs.publication` compares
the feature of the run's branch with the feature the checkout owns, which is none, and says
`feature not published` of a cursor that is on the pushed `fr` branch. The valid close-out brief
follows.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | `MergedFeature` carries `landed_head`, the head the feature's merge landed at, or None when that cannot be told. It is set only from proof: for a git merge, the second parent of the two-parent commit that introduced the feature, when that parent is a head recorded for the feature before any merge record of it, entered the default ref at that commit, and the introducing commit is not itself a known head of the feature; for a forge merge, the head of the merged PR; for a corroborated record, that record's head. `heads` keeps its meaning (every known head on the default ref, in no promised order), and no code takes the landed head from a position in it. |
| R2 | `sha`, `position`, `how` and which features are merged do not change, and finding `landed_head` asks no forge and starts no git process per feature. |
| R3 | A record that `fr closeout feature` or `fr archive --branch` appends holds `head: <sha>` and `landed: true` when `landed_head` is known. When it is not, the record holds no `head` and no `landed`; it lists the known heads that show the merge under `evidence: [<sha>, …]`, which claims nothing about which one landed. |
| R4 | A record without `landed: true` still reads. Its `head` is a known head of the feature, and counts as the landed one only when the record also names a `pr`. No old record is rewritten, a missing `pr` is no failure, and a `head`, `landed` or `evidence` value that is not of its type is ignored. |
| R5 | The head a planless run's post-merge tester outcomes are bound to is `landed_head` when it is known, with no forge read. Otherwise the forge is asked as today, and when it cannot tell, the answer stays "cannot be told"; a head that is merely known is never used. |
| R6 | A run whose last step is done, and whose cursor is filed in a feature, not below its `after-merge/`, and is byte for byte the one on the pushed placement branch in that same feature, projects as `action: complete` with no blocker and no wake from a checkout that is not the run's, and `publication: published`. The pushed copy is `origin/fr` under quiet, the tracking branch's fetched ref under stealth (a checkout that names no tracking branch cannot read it, so nothing changes there), and under `repo` the one on the run's branch or on the default ref. |
| R7 | Only the facts about the checkout itself (its branch is not the run's, its feature is not the run's) stop applying under R6. A cursor filed in no feature or below `after-merge/`, an unfinished run, a finished run whose cursor differs from the pushed one or cannot be read there, an interrupted publication, and every other blocker report what they report today. |
| R8 | `fr pickup --run`, its `--json` and `fr run status --json` give the same unit, `fr pickup` prints the close-out brief after it as before, and none of them writes to a checkout, a ref or the placement branch. |
| R9 | A reader that took a record's `head` as evidence reads `evidence` the same way: `placement/ledger.py` `feature_of_pr` (which feature a PR delivered) and `placement/rows_stand.py` `_confirmed` (which late heads a merge record bears out) answer for a new record what they answer for the old one. |

## Design

### A. The landed head (R1, R2)

`refhistory.Ancestry` reads the default ref's history once, with `parents`, so `_Judge` asks
nothing more of git. Once `_Judge` has the position of a git merge, it looks at the introducing
commit. `landed_head` is its second parent when all of these hold: the commit has exactly two
parents; the second is one of the feature's recorded heads and not a late one (`late_heads` of its
records: a head recorded after a merge record proves nothing about that merge); that parent entered
the default ref at this same position; and the introducing commit is itself no known head, recorded
or live.

Each condition closes a wrong answer. A live ref is no proof, because a branch name used again
points at another feature's commits. A feature that landed by fast-forward may end in a merge
commit of its own, whose second parent is an earlier head. What stays None: a fast-forward, an
octopus merge, a feature that came in through another branch, a landed head fr never recorded. One
case is not detectable: a fast-forward to an internal merge commit that no push recorded and no
ref names any more. `fr push` records every head it pushes, so it takes a push outside fr.

A branch that moves on after its merge does not change the answer: its new tip is not the
introducing commit, and that commit's parents do not move.

### B. The record (R3, R4)

`record_text` and `append_record` take `head`, `landed` and `evidence` by name instead of a tuple
of heads, so no caller can pass a list and have one picked. The two merge writers pass
`landed_head` with `landed=True`, or the feature's `heads` as `evidence`. As today they then record
each head the feature does not hold yet, which goes to `merged.yaml` as a late `- head:` entry.

`fr placement move` keeps its record and its bytes: its `head` equals its `merged`, the form
readers already take as naming no PR, and it carries no `landed`. The operator's rule is about the
records a merge writes.

`CacheRecord` gains `landed` (the key), `evidence`, and the property `landed_head`: `head` when
`landed` or `pr` is set. `_Judge` takes a corroborated record's head through it. An older fr
ignores the new keys; a forge merge's record still has the `head` and `pr` it corroborates by.

### C. The consumers (R5, R9)

`closeout._merged_landing` answers `landed_head` first. `feature_of_pr` and `_confirmed` read a
record's `head` together with its `evidence`. `run/early_merge.py` checks its own recorded head
against `heads` as a set and against the records' PR identity, and `acceptance/ledger_fold.py`
matches a PR by merge commit, then number, then a head among the known ones: neither takes a landed
head from a position in `heads`, and both stay as they are. `docs/explainers/01-fr-goal.md`
describes the record and changes with it.

### D. A delivered run read from elsewhere (R6, R7, R8)

`Inputs` gains one question, `delivered`: is this finished cursor the pushed one? It is asked of the
feature the cursor is filed under (`Layout.home_of`), not of the checkout's own, and a cursor with
no home, or one below `after-merge/`, is answered no. `tickets.decide` asks it only for a
projection (`remote=True`) of a finished run whose blockers are all in `inputs.misplaced`. A yes
drops those blockers before `_next_action`, and the unit then says `publication: published` in
place of what `Inputs.publication` finds for the checkout. `remote_ready` stays false: there is
nothing left to dispatch. The rule is in the one decision that pickup, status and the ready
listing share, so they cannot disagree. `tickets.projected` still puts an interrupted publication
of this host over it.

## Design shape

```diff
  merged_features
    _Judge
      found = known heads on the default ref
+     landed_head = second parent of the introducing commit, if recorded before the merge
  CacheRecord (parse_cache)
+   landed, evidence, landed_head
  record_text
-   head: heads[-1]
+   head: landed_head, landed: true     when known
+   evidence: heads                     when not
  _merged_landing
+   landed_head, when known
    the forge's merged PR
-   the only known head of a forge or recorded merge
    cannot be told
  feature_of_pr, rows_stand._confirmed
-   head
+   head and evidence
```

```text
decide(run, remote):
  blockers = unreadable inputs + facts about this checkout + ...
  if remote and finished and blockers are only facts about this checkout
     and delivered (the pushed cursor is this cursor):   blockers = none, publication = published
  blockers -> wait      finished -> complete      else -> the next unit
```

## Verification

strategy: candidate
gate: developer
settle.conflicts: report — the wave driver owns this PR's mergeability
settle.ci: report — the wave driver owns this PR's CI

- closeout-names-landed-head: candidate — `tests/scenarios/quiet-closeout-handoff.sh`
- pickup-delivered-is-complete: candidate — `tests/scenarios/quiet-closeout-handoff.sh`

One scenario runs the installed build on a quiet repository with a local origin: three pushed
heads, a true merge, the branch deleted, then pickup and close-out from a fresh clone. Unit tests
cover the other orders, the moved branch, the unprovable merges, a reused branch, old records and
every warning that stays.

## Test Plan

Nothing to walk: the candidate scenario runs the installed build through the whole hand-off, and the operator chose no gate after the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-quiet-closeout-handoff--quiet-closeout-handoff | `derio-net/super-fr` | `2026-12-batch-quiet-closeout-handoff--quiet-closeout-handoff` | — |
