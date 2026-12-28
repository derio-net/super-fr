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
`ticket_inputs.collect` reports `unowned feature or cursor` and `wrong product branch`, which are
facts about the checkout, so the unit says `wait` and `repair`. `Inputs.publication` compares the
feature of the run's branch with the feature the checkout owns, which is none, and says `feature
not published` of a cursor that is on the pushed `fr` branch. The valid close-out brief follows.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | `MergedFeature` carries `landed`, the head the feature's merge landed at, or None when that cannot be told. It is set only from proof: for a git merge, the second parent of the two-parent commit that introduced the feature, when it is one of the feature's own heads and entered the default ref there; for a forge merge, the head of the merged PR; for a corroborated record, that record's head. `heads` keeps its meaning (every known head on the default ref, in no promised order), and no code takes the landed head from a position in it. |
| R2 | `sha`, `position`, `how` and which features are merged do not change, and finding `landed` asks no forge and starts no git process per feature. |
| R3 | A record that `fr closeout feature` or `fr archive --branch` appends holds `head: <sha>` and `landed: true` when `landed` is known, and neither key when it is not. The feature's known heads stay in `feature.yaml`. |
| R4 | A record without `landed: true` still reads. Its `head` is a known head of the feature, and counts as the landed one only when the record also names a `pr`, as records have done since they were introduced. No old record is rewritten, a missing `pr` is no failure, and a `head` or `landed` value that is not of its type is ignored. |
| R5 | The head a planless run's post-merge tester outcomes are bound to is `landed` when it is known, with no forge read. Otherwise the forge is asked as today, and when it cannot tell, the answer stays "cannot be told"; a head that is merely known is never used. |
| R6 | A run whose last step is done, and whose cursor is byte for byte the one on the pushed placement branch in that run's own feature, projects as `action: complete` with no blocker and no wake from a checkout that is not the run's, and `publication: published`. Under `repo` the pushed copy is the one on the run's branch or on the default ref. |
| R7 | Only the facts about the checkout itself (`unowned feature or cursor`, `wrong product branch`) stop applying under R6. An unfinished run, a finished run whose cursor differs from the pushed one or cannot be read there, an interrupted publication, and every other blocker report what they report today. |
| R8 | `fr pickup --run`, its `--json` and `fr run status --json` give the same unit, `fr pickup` prints the close-out brief after it as before, and none of them writes to a checkout, a ref or the placement branch. |

## Design

### A. The landed head (R1, R2)

`refhistory.Ancestry` reads the default ref's history once, parents included. It answers the
parents of a commit on the first-parent line, so `_Judge` asks nothing more of git. After
`_Judge` has the position of a git merge, it takes the introducing commit's parents: exactly two,
the second one in `found`, entered at that same position. Anything else is None: a fast-forward
(no commit says where the branch stood), an octopus, a feature that came in through another
branch, a landed head fr never recorded and whose branch is gone.

A branch that moves after its merge does not change the answer: its new tip is not on the default
ref, and the merge commit's parent does not move.

### B. The record (R3, R4)

`record_text` and `append_record` take one `head` and a `landed` flag instead of a tuple of
heads, so no caller can pass a list and have one picked. The two merge writers pass
`feature.landed`. `fr placement move` passes the commit it made up as the feature's head with no
flag, and its bytes do not change. `CacheRecord` gains `landed: bool`, and `landed_head`, which is
`head` when `landed` or `pr` is set. An older fr ignores the new key; a forge merge's record still
has the `head` and `pr` it corroborates by.

### C. The consumers (R5)

`closeout._merged_landing` answers `feature.landed` first. `run/early_merge.py` checks its own
recorded head against `heads` as a set and against the records' PR identity; it takes no landed
head from a position in `feature.heads` and stays as it is. `acceptance/ledger_fold.py` matches a
PR by merge commit, then number, then a head among the known ones, and stays as it is.

### D. A delivered run read from elsewhere (R6, R7, R8)

`Inputs` gains the question "is this finished cursor the pushed one", asked of the feature the
cursor is filed under and not of the checkout's own. `tickets.decide` asks it only for a projection
(`remote=True`) of a finished run whose blockers are all in `inputs.misplaced`. A yes drops those
blockers before `_next_action`, and the unit says `publication: published`. `remote_ready` stays
false: there is nothing left to dispatch. The rule is in the one decision that pickup, status and
the ready listing share, so they cannot disagree.

## Design shape

```diff
  merged_features
    _Judge
      found = known heads on the default ref
+     landed = second parent of the introducing commit, if it is in found
  record_text
-   head: heads[-1]
+   head: landed, landed: true     (neither when unknown)
  _merged_landing
+   landed, when known
    the forge's merged PR
-   the only known head of a forge or recorded merge
    cannot be told
```

```text
project(run):
  blockers = unreadable inputs + facts about this checkout + ...
  if finished and blockers are only facts about this checkout
     and the pushed cursor is this cursor:   blockers = none
  blockers -> wait      finished -> complete      else -> the next unit
```

## Verification

strategy: candidate

One scenario runs the installed build on a quiet repository with a local origin: three pushed
heads, a true merge, the branch deleted, then pickup and close-out from a fresh clone. Unit tests
cover the other orders, the moved branch, the unprovable merges, old records and every warning
that stays.

## Test Plan

Nothing to walk: the candidate scenario runs the installed build through the whole hand-off, and the operator chose no gate after the merge.
