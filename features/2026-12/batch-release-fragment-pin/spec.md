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
| R1 | Under quiet, a release reads a merged PR's change fragment as `fr` stood just before the merge, and never later than the one `fr` commit the release records. The forge's push log says where `fr` stood. No date written in a commit of `fr` decides anything in the release or its check. |
| R2 | A push with the same time as the merge counts as after it. A PR merged before `fr` existed has no fragment. When the log cannot say where `fr` stood (the read fails, it does not reach back, two pushes do not join up, a later push may be missing from it, or the commit it names and the release's own are on no one line), the release is not made and the check does not tag; each says which PR and why. |
| R3 | A branch name used again does not inherit the last PR's fragment: the fragment counts only when a commit of `fr` after the previous merge from the same head changed it. The previous merge is placed by the push log. When the log does not reach back to it, a fragment changed since the oldest place the log does know counts, and one that was not is refused, never guessed. |
| R4 | When several features of `fr` name one head, the fragment that a commit changed last, in the order of the history, is the one read. |
| R5 | The driver and the check before the tag find the commits with the same code, the push-log reader of super-fr#1954. The check reads the log with the workflow's own token, and the code that decides runs with no forge credential, as the gate decision does. |
| R6 | Under quiet, an approval records the digest of the PR's change fragment, or that there is none, beside the patch-id. This holds for a batch's PR, for a PR added to the queue by hand and for a preapproval. |
| R7 | When the fragment differs from the recorded digest (edited, added or removed), the approval is voided like one whose diff changed: the label is removed, the void is recorded, and the comment and the output say that the change fragment changed. A change elsewhere on `fr` voids nothing. |
| R8 | A first approval is recorded only when the fragment is still the one that stood when the label was added, by the push log. When it changed since, or that cannot be told, nothing is recorded, and the reason and the way out (remove the label and add it again) are said. |
| R9 | A fragment that cannot be read holds an approval for the pass. It neither voids nor approves. |
| R10 | An approval recorded before this change, which holds no digest, gains the digest its fragment has on the next pass that finds the approval valid. |
| R11 | A slot whose PR has another fragment at the release's `fr` commit than its approval recorded is not built. |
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
on neither side is refused. It does the same for the previous merge from the same head, only when
there is one. It adds two keys to the PR's record: `frCommit` (a commit, or null when `fr` did not
exist) and `frPrevious` (`{commit, exact}`, absent when there is no previous merge; not exact when
it is the oldest place the log knows).

- **The driver.** `release_inputs` refreshes `fr` after the default branch, so its tip holds every
  merge it lists, and places the merged PRs through the client's `branch_moves`. A slot's own PRs
  are read at the tip. A place that cannot be told is a `ReleaseProgramError`: no slot is built.
- **The check.** `release_forge` reads the pages of `repos/<repo>/activity` for `fr` back to the
  oldest merge it needs, writes them with the PRs to a file, and runs
  `fr release fragments --from-json FILE` with `credential_free_env`, as it runs
  `fr release status`. The command replays the pages through `ghclient.branch_moves_of`, so page
  rules have one home, and prints the placed records.

### Reading the fragment (R1, R3, R4)

`changes.load_released` reads each PR's fragment at `frCommit` and tests freshness with
`git log --first-parent <previous>..<commit> -- <path>`. `_commit_before` goes, and so does the
`earlier` reader. `clean_fragment_path` picks among several features by the newest commit that
touched one of their files. `last_change` and `is_fresh` stay for `check-change-fragment.py` alone:
it tells an author whether the PR still owes a fragment and decides nothing about a release.

The program runs from the tip of `main`, and a driver that is one release behind sends no
`frCommit`. The program then reads at `fr_sha`, with no date. The check places every PR itself, so
a release whose number comes out differently is not tagged. Without this, the release that carries
the new driver could never be made.

### The digest (R6 to R11)

`fr.triage.approved_fragment` holds `FragmentReader(view, heads, log)`. `now(pr)` answers the digest
at the fetched tip, `at(pr, when)` the digest just before *when*, and either one an unread reason.
The digest is the SHA-256 of the file's bytes, `none` for no fragment, and when several features
name the head, every one of their digests, so the one the release picks is always bound. Files are
read through the placement's view, never by a path built here.

The driver builds one reader per repository and pass and hangs it on the patch-id reader, as
`clean_since` is, so every caller of `judge_approval`, `settle_approvals`, `settle_entry_approval`
and `first_refusal` gets it with no new argument. Under `repo` there is none.

`ApprovalEvent` and `QueueApprovalEvent` gain `fragment: str | None`, judgements schema 20; an older
file that holds one is refused. `Void` gains the reason, so the comment, the output and the board say
"its change fragment changed". `EntryInput` carries the approved digest, and `release_inputs`
compares it at `fr_sha` (R11).

The board reads no fragment, as it reads no diff: a label whose fragment moved shows as counted
until the driver's next pass says otherwise.

### What stays open

A writer who can plant an approval in the triage state can plant a digest too: that is super-fr#1798.
Between the last pass that judged the approval and the landing, a fragment can still change; the
release then reads the one at its own recorded commit. An approver who does not read the text is not
helped. The push log proves something only while `fr` cannot be rewritten, which its ruleset forbids.
A PR the forge closed without marking it merged has no merge time from the forge; it is dated by its
landing commit on `main`, which only the queue writes.

### Tests

Sandbox repositories with a bare origin and a recorded push log:

- a commit pushed after the merge with an earlier committer date, an edit and a removal: the release
  and the check read the reviewed fragment;
- each reason of R2; a push in the second of the merge; a merge before `fr` existed; a log that lags;
- a reused branch with its old fragment, with a new one, and with a previous merge older than the log;
- two features of one head, with misleading dates;
- the driver's records and the check's are equal for the same history;
- facts with no `frCommit`;
- an approval: fragment edited, added, removed, unread, and an unrelated push to `fr`, for a batch's
  PR and for a queue entry; a first label with a fragment changed after it; an old approval pinned;
  a preapproval; a slot whose fragment moved; `repo` with no digest.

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
+     approved_fragment.py        # FragmentReader: the digest now, and at a time
      approval.py                 # the digest is judged beside the patch-id
      model.py                    # fragment on both approval events, schema 20
      operator_entries.py         # a preapproval records it
      wave_driver_reads.py        # one reader per repo and pass
      wave_driver_queue.py        # EntryInput.fragment
  docs/fr-writer-trust.md         # what binds a fragment now
```

```text
label added ──▶ digest at the label time == digest now?  no → not recorded, say why
                     yes → approval {head, patch_id, fragment}
each pass   ──▶ digest now == recorded?   no → void, like a changed diff
slot build  ──▶ digest at fr_sha == recorded?   no → not built
merged PR   ──▶ push log: fr just before the merge, at most fr_sha ──▶ the fragment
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
