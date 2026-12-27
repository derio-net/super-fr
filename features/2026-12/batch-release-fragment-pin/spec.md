---
fr_schema: 4
---
# A release uses the change fragment that was reviewed

Under the quiet placement a PR's change fragment (its bump and its line of release notes) is on
`fr`, which every writer pushes to directly. Two things follow (super-fr#1971).

The release reads a merged PR's fragment at the newest `fr` commit whose *committer date* is not
after the merge (`changes._commit_before`, called by `changes.load_released`). The release program
and the check before the tag (`release_check.expected_version`) both call it, so a commit pushed
after the merge with an earlier date changes the release and passes the check. Whether a reused
branch's fragment is new is judged by committer dates too (`last_change`, `is_fresh`).

An approval is pinned to the PR's diff (`patch_id`), and the fragment is not in the diff, so a
fragment changed after the approval merges unseen.

Both were confirmed in the code at `401ccd7c5`. The operator decided the design on 2026-12-22 on
the issue: the push times the forge records, not committer dates; the approval stores the
fragment's digest and a later change voids it; the protected review record of
`spec:2026-12-fr-writer-trust#R5` is not planned.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Under quiet, a release reads a merged PR's change fragment as `fr` stood just before the merge. It never reads it later than the `fr` commit that this release records, nor later than the one recorded by the first release commit on the default branch that holds the PR, so a candidate and its final read the same fragment. The forge's push log says where `fr` stood. No date written in a commit of `fr` decides anything in the release or its check. |
| R2 | A push with the same time as the merge counts as after it. A PR merged before `fr` existed has no fragment. When the log cannot say where `fr` stood (the read fails, it does not reach back, two pushes do not join up, a later push may be missing from it, or the commit it names and the release's own are on no one line), the release is not made and the check does not tag; each says which PR and why. |
| R2a | The log is read as far back as the release needs, well past the 30 pages that bound the other reads of it (about four weeks of `fr` today). When it is really cut before a merge, the refusal names the way out: a final tag set by hand on a later commit of the default branch, after which that merge is no longer asked about. |
| R3 | A branch name used again does not inherit the last PR's fragment: the fragment counts only when its content differs from what the same path held at the previous merge from the same head. The previous merge is placed by the push log, at the oldest commit the log knows when it does not reach back that far. A fragment that does not count is left out, the release goes on, and the program's reason and the check's output name the PR. |
| R4 | When several features of `fr` name one head, the `change.yaml` that a commit changed last, in the order of the history, is the one read. |
| R5 | The driver and the check before the tag find the commits with the same code, the push-log reader of super-fr#1954, from the same inputs, and so give the same answer for the same history. The check reads the log with the workflow's own token, and the code that decides runs with no forge credential, as the gate decision does. |
| R6 | Under quiet, an approval records the digest of the PR's change fragment, or that there is none, beside the patch-id. This holds for a batch's PR, for a PR added to the queue by hand and for a preapproval. |
| R7 | When the fragment differs from the recorded digest (edited, added or removed), the approval is voided like one whose diff changed: the label is removed, the void is recorded with its cause, and the comment, the output and the board say that the change fragment changed, never that the label was removed or the head moved. A second such void at the same head is said again. A change elsewhere on `fr` voids nothing. |
| R8 | A first approval is recorded only when the fragment is still the one that stood when the label was added, by the push log. When it changed since, or that cannot be told, nothing is recorded, and the reason and the way out (remove the label and add it again) are said. |
| R9 | Under quiet, a fragment that cannot be read holds an approval for the pass, with the reason. It neither voids nor approves. A pass that has no way to read fragments is such a case, never a pass without the check. |
| R10 | An approval recorded before this change holds no digest. It is judged by the fragment that stood when the approval was recorded, by the push log: unchanged, it gains that digest; changed, it is voided; when that cannot be told, it is held and the way out (remove the label and add it again) is said. |
| R11 | A slot is not built, and the reason is given, when its PR has another fragment at the release's `fr` commit than its approval recorded, when that fragment cannot be read, or when the approval holds no digest yet. |
| R12 | Under `repo` the fragment is in the PR's diff: nothing changes there, and an approval records no digest. |
| R13 | `docs/fr-writer-trust.md` says what binds a fragment now, what does not, and that the protected review record is not planned. |

## Design

### The push log (R1, R2)

`PushLog` gains `before(when)`: the commit the branch was at just before *when*. It differs from
`at()`, which the gates keep: a push at that very second is after it, and it needs no fetched tip.
Its `At` says whether it is the *newest* move the log holds; then a later one may be missing. Its
`Untold` says whether the branch did not exist yet, and the oldest commit the log does know.

### Where `fr` stood for each PR (R1 to R3, R5)

`fr.release_fragments` holds `place(prs, earlier, cap, log, git)`, used by the driver and by the
check. For each merged PR it asks the log for the commit before the merge and limits it to *cap*,
the release's `fr` commit: a commit that *cap* is an ancestor of gives *cap*; an ancestor of *cap*
stands, unless it is the log's newest move, which leaves a later push possible and is refused; one
on neither side is refused. It then limits it the same way to the PR's own cap: a train's PR is dated
by its landing push, later than the build that read its fragment, so the first release commit on the
default branch's first-parent line that holds the PR's landing commit gives its `fr-commit:`
trailer. A release commit is one the release bot made with the exact subject, as `judge` reads it.

The previous merge from the same head is placed too, only when there is one, and at the oldest commit
the log knows when the log does not reach it. `place` adds two keys to the PR's record: `frCommit` (a
commit, or null when `fr` did not exist) and `frPrevious` (the same, absent when there is no
previous merge), and `frPreviousCut` when the log does not reach that merge, so that the note on a PR
left out says so. A page or a cursor handed out twice, or an answer with no body, is a failed read,
never the end of the log. Two merges of one head are ordered by their landing commits when both are known, and
by time otherwise.

- **The driver.** `release_inputs` refreshes `fr` after the default branch, so its tip holds every
  merge it lists, and places the merged PRs through the client's `branch_moves`. A slot's own PRs
  are read at the tip. A place that cannot be told, and a merged or slot PR that the forge
  could not show, is a `ReleaseProgramError`: no slot is built. When no build has
  gone through for `stall_hours`, that is a Need with the cause. A release asked for stands through
  such a failed read; only the program's own refusal ends it.
- **The check.** `release_forge` reads, for every head among the merged PRs, the PRs merged from it
  before, as the driver does; then the pages of `repos/<repo>/activity` for `fr`, back past the
  oldest merge among all of these, so it never stops short of what the driver read. It writes the
  pages, the PRs with their landing commits and the earlier PRs to a file and runs
  `fr release fragments --from-json FILE` with `credential_free_env`, as it runs
  `fr release status`. The command replays the pages through `ghclient.branch_moves_of`, so page
  rules have one home, and prints the placed records.

`branch_moves` takes the number of pages it may read. The gates keep 30; a release may read 500, a
stop against a forge that pages for ever, since the reader stops at the oldest merge it needs.

### Reading the fragment (R1, R3, R4)

`changes.load_released` reads each PR's fragment at `frCommit`. It drops every candidate file whose
content is what the same path held at `frPrevious`, so a touch, or an edit and its revert, never
makes an old fragment count, and picks among the rest by the newest commit that touched one of the
`change.yaml` files, and no other file of a feature. `_commit_before` goes, and so does the
`earlier` reader. `load_released` already
answers the PRs that contribute nothing; those left out because their fragment is the last PR's are
now named in the program's `notes`, which the driver says once each, and in the check's output and issue. `last_change` and `is_fresh` stay for
`check-change-fragment.py` alone: it tells an author whether the PR still owes a fragment and decides
nothing about a release.

The program runs from the tip of `main`, and a driver that is one release behind sends no
`frCommit`. The program then reads at `fr_sha` and tests no freshness, since the facts place no
merge, and its `notes` say that the driver's fr is older and names the upgrade. The check places every
PR itself. For most histories both give the same number; where they do not (a reused branch, an edit
after the merge), the release is not tagged, and the next one made by an upgraded driver is right.
The check also refuses a tip whose notes hold a line of no fragment it read, so an edit that keeps
the bump is not published. `main`'s files say the refused number already, so the next train makes that
release again as a commit that changes no file. The way out is to install fr from `main` on the driver's host. Refusing instead would stop every
train until that is done, the one that carries the new driver included.

### The digest (R6 to R11)

`fr.triage.approved_fragment` holds `FragmentReader(view, heads, log)`. `now(pr)` answers the digest
at the fetched tip, `at(pr, when)` the digest just before *when*, and either one an unread reason.
The digest is one SHA-256 over the path and the content of each fragment the release could pick, in
the order it would pick them, and `none` for no fragment, so a push that could change the pick voids
the approval. A conversion of `fr` to the other layout moves the paths and voids too. Files are
read through the placement's view, never by a path built here. A fragment that is not UTF-8 is
unread, since the release could not read it either.

The release's own reader (`changes.fragment_path_at`) takes the old layout's path first and has its
own small reader of `feature.yaml`. The digest must cover whatever it could pick, so where fr's view
cannot vouch for that, the answer is unread, never a digest: a tree that holds both layouts, and a
`feature.yaml` that is not valid and may name the head, are refusals of the view already. A table of
trees run through both readers pins it: whenever the script finds a fragment, the digest covers that
file or is unread.

The driver builds one reader per repository and pass and hangs it on the patch-id reader, as
`clean_since` is, so every caller of `judge_approval`, `settle_approvals`, `settle_entry_approval`
and `first_refusal` gets it with no new argument. `_NotedPatchIds`, the driver's wrapper, takes it as
a required argument: `None` only when the placement was read and is `repo`, and a reader whose every
answer is unread when the clone, the placement or `fr` could not be read (R9).

`ApprovalEvent` and `QueueApprovalEvent` gain `fragment: str | None` and `voided_by: "fragment" |
None`, judgements schema 20; an older file that holds either is refused. A fragment changes with no
move of the head, and a void at the approved head reads as a removed label today
(`ended_by_label`), so that function, `readiness._voided_sha` and the board's words in `views` ask
`voided_by`. `Void` carries the cause. The void comment asks for a review of the change fragment, not
of a new head, and its marker names the new digest beside the head, so a later fragment void at the
same head is said again. `EntryInput` carries the approved digest, and `release_inputs` compares it
at `fr_sha` (R11); under `repo` it compares nothing. A slot that carries no release is compared at a
freshly fetched `fr` just before its landing push: a difference ends the train, and an input that
cannot be read waits.

The board reads no fragment, as it reads no diff: a label whose fragment moved shows as counted
until the driver's next pass says otherwise.

### What stays open

A writer who can plant an approval in the triage state can plant a digest too: that is super-fr#1798.
A fragment that changes between a slot's build and its landing is not in the release: every release
that holds the PR reads the one at the slot's recorded commit, which the approval covers. A slot with
no release records no commit, so a push to `fr` in the seconds between its last check and its landing
push is read by the next release and compared with no approval. A PR merged
by hand has no recorded digest, and its fragment is the one at its merge. An approver who does not
read the text is not helped. A writer can hold approvals by pushing a feature file that cannot be
read. The push log proves something only while `fr` cannot be rewritten, which its ruleset forbids.
A PR the forge closed without marking it merged has no merge time from the forge; it is dated by its
landing commit on `main`, which only the queue writes.

### Tests

Where the plan's steps and this section differ, this section holds. Sandbox repositories with a bare
origin and a recorded push log:

- a commit pushed after the merge with an earlier committer date, an edit and a removal: the release
  and the check read the reviewed fragment;
- each reason of R2; a push in the second of the merge; a merge before `fr` existed; a log that lags;
- a reused branch with its old fragment, with a new one, and with a previous merge older than the log;
  the PR left out is named by the program and by the check;
- two features of one head, with misleading dates, and with a later push to another file of one;
- a candidate, then an edit of the fragment between the build and the landing, then the final;
- a log longer than 30 pages, and one that is cut, whose refusal names the way out;
- one table of histories run through the driver's path and the check's: their records are equal, a
  previous merge far back and a train's PR among the cases;
- facts with no `frCommit`, through the program and then the check, for a plain history and for a
  reused branch;
- an approval: fragment edited, added, removed, unread, and an unrelated push to `fr`, for a batch's
  PR and for a queue entry; two fragment voids at one head, and what the board, `readiness` and the
  comment say of them; a first label with a fragment changed after it; an old approval pinned,
  voided and held; a preapproval; a slot whose fragment moved, is unread or has no approved digest;
  `repo` with no digest; an unread clone through the driver's wrapped reader;
- the table of trees for the digest and `changes.fragment_path_at`.

`tests/scenarios/fr-branch-release-fragments.sh` calls `load_released` and moves to the new rule.
`README.md` changes with the CLI table.

## Design shape

```diff
  scripts/
    changes.py                    # load_released reads at frCommit; no committer date
    release_program.py            # no `earlier`; facts without frCommit read at fr_sha
    release_forge.py              # the pages of fr's push log, then fr, credential-free
    release_check.py              # places the PRs before it computes the number
  packages/fr/src/fr/
    placement/pushlog.py          # PushLog.before(when)
+   release_fragments.py          # place(): frCommit and frPrevious for each PR
    commands/release_cmd.py       # fr release fragments --from-json
    triage/
      release_facts.py            # places the merged PRs; compares a slot's digest
      queue_release.py            # slot_facts passes the two keys on
+     approved_fragment.py        # FragmentReader: the digest now, and at a time
      approval.py                 # the digest is judged beside the patch-id
      model.py                    # fragment and voided_by on both events, schema 20
      readiness.py, views.py      # a fragment's void is not a removed label
      queue_exec.py               # EntryInput.fragment
      operator_entries.py         # a preapproval records it
      wave_driver_reads.py        # one reader per repo and pass
      wave_driver_queue.py        # fills it from the approval
    ghclient.py, real_gh*.py      # branch_moves takes its page limit
  scripts/check-change-fragment.py # keeps last_change and is_fresh, for the author's hint
  docs/fr-writer-trust.md         # what binds a fragment now
```

```text
label added ──▶ digest at the label time == digest now?  no → not recorded, say why
                     yes → approval {head, patch_id, fragment}
each pass   ──▶ digest now == recorded?   no → void, like a changed diff
slot build  ──▶ digest at fr_sha == recorded?   no, unread or none → not built
merged PR   ──▶ push log: fr just before the merge, at most fr_sha and the
                fr-commit of the first release that holds the PR ──▶ the fragment
                     same code in the driver and in the check before the tag
```

## Verification

- release-reads-the-reviewed-fragment: none — sandbox repositories with a recorded push log, for the program and the check; the tests in CI verify it
- release-refuses-an-unplaced-fragment: none — recorded logs for each reason; the tests in CI verify it
- approval-binds-the-change-fragment: none — sandbox repositories and a fake forge through the driver's own settle functions; the tests in CI verify it

gate: developer

Nothing here needs a step after the merge, so there is no Test Plan.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-release-fragment-pin--fragment-pin | `derio-net/super-fr` | `2026-12-batch-release-fragment-pin--fragment-pin` | — |
