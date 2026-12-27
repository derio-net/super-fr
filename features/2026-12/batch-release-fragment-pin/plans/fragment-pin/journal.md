<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-release-fragment-pin--fragment-pin

<!-- fr:journal kind=decision scope=plan id=fragment-reader-takes-the-head-per-call created=2026-12-27T10:11:26+00:00 phase=1 -->
### fragment-reader-takes-the-head-per-call · decision · FragmentReader(view, log) takes the PR's head on each read, not a `heads` map (phase 1)

The spec names `FragmentReader(view, heads, log)` with `now(pr)`. Every caller already
holds the PR's live `pr_view` (head_ref, head_repo), so the head is passed per read
(`head_of(view, repo)`, a fork by its owner, a fork that is gone is unread) and bound
once per PR in `approval.PrFragment`. Behaviour is the spec's.

<!-- fr:journal kind=decision scope=plan id=stealth-reads-no-fragment-digest created=2026-12-27T10:11:26+00:00 phase=1 -->
### stealth-reads-no-fragment-digest · decision · Under stealth the driver's wrapper carries no fragment reader (phase 1)

R6 is stated for quiet, and the release train runs under quiet or `repo` only, so
`_NotedPatchIds.fragments` is None for any placement other than quiet (as for `repo`).

<!-- fr:journal kind=discovery scope=plan id=fr-change-add-pushes-to-fr created=2026-12-27T10:11:26+00:00 phase=1 -->
### fr-change-add-pushes-to-fr · discovery · `fr change add` committed and pushed this run's fragment to `fr` itself (phase 1)

The brief's command for the change fragment pushes on `fr` as part of its work; that is
the only push this step made.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

before() and at() were made to share one walk (_walk) and one join check (_joined) as they were written; nothing else was left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

place() is new and small; the fr call of release_forge was shared with _run_release_decide (_run_fr) in the green step itself

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the earlier reader, _commit_before and the facts' `earlier` were removed in the green step; no copy was left behind

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-27T10:11:26+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

pages, the change fragment and the quality gate: no code to clean; the gate's one finding (the no-push-log forges' branch_moves signature) was fixed

<!-- fr:journal kind=finding scope=plan id=phase1-f1 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f1 · finding [open] (reviewer: in scope) · (p1-r1) The approval digest misses feature files the release's reader accepts, so a writer changes the bump after approval with no void and the slot is built (phase 1)

p1-r1 (P1, in): a writer can change the release after approval without voiding anything
**Where:** `packages/fr/src/fr/triage/approved_fragment.py:93-106`, against `scripts/changes.py:291` and `:297`.

The digest covers only valid index entries that claim the head, and refuses only "doubtful" ones. The release's reader accepts any `features/<x>/<y>/feature.yaml` with a flat `branch:` line. Several files are read by the release but invisible to the digest.

**Case, run end to end:**
1. An approval records digest D for a `patch` fragment.
2. A writer pushes `features/2026-12/a--b/{feature,change}.yaml` naming the same branch with `bump: major`.
3. `settle_approvals` still answers `Approved` and writes nothing.
4. `approved_fragments` lets the slot build.
5. `load_released` returns `[('major', 'evil')]`.

- **Directory names that bypass it:** `a--b`, `a b`, `@x` (what the index calls stray).
- **`feature.yaml` contents that bypass it,** in a normal directory whose name does not match the branch:
  - broken YAML after the `branch:` line
  - a non-UTF-8 byte
  - a NUL byte
  - a quoted `"branch":` key beside a plain one
  - a form feed before `branch:`

**Why it matters:** this is the attack #1971 is about. The check before the tag reads the same file, so it passes. The spec requires "covers that file or is unread".

**Fix:** also compute the release's own candidate set at that commit, using the same path shape and line reader. Answer `Unread` when a candidate is not among the digested files. Alternatively, make `clean_fragment_path` refuse what the view refuses. Add these trees to `TREES`; its current cases miss all of them.

<!-- fr:journal kind=finding scope=plan id=phase1-f2 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f2 · finding [open] (reviewer: in scope) · (p1-r2) A non-UTF-8 byte in a change.yaml raises UnicodeEncodeError out of the settle pass instead of holding that approval (phase 1)

p1-r2 (P1, in): one non-UTF-8 byte in a `change.yaml` crashes the driver's pass
**Where:** `approved_fragment.py:100` and `:106`.

The view decodes with `surrogateescape`, then `text.encode()` raises `UnicodeEncodeError`. The `except` catches only `SettingsError` and `AmbiguousArtifactError`.

**Case, run:** `summary: caf\xe9` in the fragment of an approved PR makes `settle_approvals` raise.

**Why it matters:** R9 says such a fragment holds that one approval. By reading, `_settle_approvals` catches only forge errors, so the exception ends the pass for every batch and repo, and recurs until the file is fixed.

**Fix:** encode with `"surrogateescape"`, or return `Unread` on `UnicodeError`. Test it through the settle.

<!-- fr:journal kind=finding scope=plan id=phase1-f3 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f3 · finding [open] (reviewer: in scope) · (p1-r3) The settle pass uses the previous pass's push log: a valid label is refused, the snapshot queues the PR with no digest, and the log is read twice a pass (phase 1)

p1-r3 (P2, in): the settle pass reads the previous pass's push log
**Where:** `wave_driver_snapshot.py:130`, `wave_driver_execute.py:205-206`, `wave_driver_reads.py:274`.

`_push_logs` is cleared in `snapshot()`, but `_settle_approvals` runs earlier in the pass and now uses it.

**Case, run with a real `WaveDriver` and a fake forge:**

| Pass | What happened |
|---|---|
| 1 | A label is refused; the log is read twice (settle, then snapshot). |
| between | The fragment is edited, then the label is correctly removed and re-added. |
| 2 | Settle uses the old log and records nothing. The snapshot reads a fresh log, accepts the label and queues the PR with digest `None`. |
| 3 | The approval is recorded. |

**Why it matters:**
- Settle and snapshot disagree within one pass.
- Under `release: train`, a `None` digest raises "holds no digest yet", so the whole train is not built that pass.
- The operator can be told to redo a label that was right.
- Each pass with a refused label pays for two log reads. By reading, a held pre-upgrade approval does too, up to 30 pages each.

**Fix:** clear `_push_logs` beside `_patch_ids` at the start of `run_pass`, not in `snapshot`. Also have `FragmentReader.at` treat `At.newest` as "cannot be told" when that commit is not the fetched tip.

<!-- fr:journal kind=finding scope=plan id=phase1-f4 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f4 · finding [open] (reviewer: in scope) · (p1-r4) A slot PR's previous merge that the forge closed unmerged is seen by the check but not the driver, so the release can go untagged (phase 1)

p1-r4 (P2, in): driver and check disagree when the previous PR from a head was closed unmerged
**Where:** `packages/fr/src/fr/triage/release_facts.py:283`.

A slot's PRs are placed with `place(list(slot.values()), earlier, …)`. `earlier` holds only PRs with a forge `mergedAt`, so a landed PR that the forge closed unmerged is in `merged` alone and is never seen. The check passes all PRs together.

**Case, run:** #1 (`feat/x`) landed but closed unmerged; #2 reuses `feat/x` with the old fragment.
- **Driver:** no `frPrevious`, two fragments counted.
- **Check:** `frPrevious` set, #2 left out, one fragment.

**Why it matters:** when the extra fragment changes the number, the release lands and is never tagged. The replaced code searched `[*merged_prs, *earlier]`, so this is a regression against R5.

**Fix:** place `[*merged, *slot.values()]` in one call with `unlanded=set(slot)`, then split the result. Add the case to the shared history table.

<!-- fr:journal kind=finding scope=plan id=phase1-f5 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f5 · finding [open] (reviewer: in scope) · (p1-r5) place() accepts the log's newest move for a previous merge, so a lagging log counts the earlier PR's fragment again (phase 1)

p1-r5 (P3, in): a lagging log is accepted for the previous merge
**Where:** `packages/fr/src/fr/release_fragments.py:222`.

`_previous` ignores `At.newest`. A slot's own PR is read at the cap without asking the log, so nothing else catches the lag.

**Case, run:** #1's last fragment push is missing from the log. The driver counts that fragment again for #2 (`['minor']`). With the full log it is left out.

**Why it matters:** R2 names "a later push may be missing" as a refusal. The check later sees the full log and does not tag.

**Fix:** refuse when `got.newest` and `got.commit` is not the cap, as `_capped` does.

<!-- fr:journal kind=finding scope=plan id=phase1-f6 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f6 · finding [open] (reviewer: in scope) · (p1-r6) A closed-unmerged slot PR is dated by the driver's clock in the check, so a slow clock makes the check read an older fragment than the release did (phase 1)

p1-r6 (P3, in): a slow driver clock can leave a closed-unmerged PR's release untagged
**Where:** `release_fragments.py:156-159`; the date comes from `release_forge.py:230`.

The driver reads a slot's PR at `fr_sha`. The check dates a closed-unmerged PR by its landing commit, which carries the driver's clock, and compares that with forge push times.

**Case, run:** `fr` pushed at 11:00:00 forge time, landing commit stamped 10:59:58. The driver read the new fragment, the check the old one (`patch` instead of `minor`).

**Why it matters:** only repos whose landings close PRs unmerged (squash or rebase push) are exposed. The spec accepts dating by the landing commit, but not this mismatch.

**Fix:** mark such records and read them at their first release's `fr-commit:`, since only the queue lands them.

<!-- fr:journal kind=finding scope=plan id=phase1-f7 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f7 · finding [open] (reviewer: in scope) · (p1-r7) A second fragment void at one head that returns to an earlier digest posts no comment, against R7 (phase 1)

p1-r7 (P3, in): a repeated fragment void at one head can be silent
**Where:** `packages/fr/src/fr/triage/approval.py:880`.

The comment is deduplicated on `(head, new digest)`.

**Case, run:** approved at D1, changed to D2 (void, comment), changed back and relabelled, changed to D2 again. The label is removed and no comment is posted. Removing the fragment twice should do the same, since both digests are `none`.

**Why it matters:** R7 says a second such void at the same head is said again.

**Fix:** put something unique to the voided approval, such as its `at`, in the marker.

<!-- fr:journal kind=finding scope=plan id=phase1-f8 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f8 · finding [open] (reviewer: in scope) · (p1-r8) Six wiring points of R3, R6, R7, R11 and the check's landing cap can be removed with the 919 related unit tests still green (phase 1)

p1-r8 (P2, in): the wiring of R3, R6, R7 and R11 can be removed with every test green
I mutated a copy and ran 13 related unit files (919 tests). These survived:

| Mutation | Place |
|---|---|
| `_fragments` returns `None` under quiet | `wave_driver_reads.py:274` |
| the snapshot judges no fragment | `wave_driver_snapshot.py` |
| a batch entry carries no digest | `wave_driver_queue.py:276` |
| an operator entry carries no digest | `wave_driver_queue.py:263` |
| the check never sets `landing` | `release_forge.py:655` |
| the check never prints the PRs left out | `release_check.py:391` |

A grep of `tests/` found no other test for them. I did not run the integration suite against the mutants.

**Why it matters:** the first turns the approval feature off. The fifth removes the rule that a candidate and its final read the same fragment, from the check only.

**Fix:** add one quiet drive test (label, record, edit, void, and `entry_of(...).fragment`), one `merged_facts` test asserting `landing`, and one `check()` test asserting the printed note.

<!-- fr:journal kind=finding scope=plan id=phase1-f9 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=out -->
### phase1-f9 · finding [open] (reviewer: out of scope) · (p1-r9) Under the REST client a fork's merged PR gives no fragment in the driver but counts in the check; the same on origin/main (phase 1)

p1-r9 (P3, out): under the REST client, a fork's merged PR gives no fragment in the driver but counts in the check
**Where:** `release_facts.py:278`.

REST lists no fork PRs by head, so the owner is unknown and the driver drops the fragment, while the check's `gh` read names it. The release would then not be tagged. I only read this; an existing test pins the driver half. It is `out` because `origin/main` has the same code and comment.

<!-- fr:journal kind=finding scope=plan id=phase1-f10 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f10 · finding [open] (reviewer: in scope) · (p1-r10) A closed-unmerged PR that landed with no release is read at the next slot's fr commit, so a fragment written after its merge blocks the tag and then enters the next release (phase 1)

p1-r10 (P1, in): a fragment written after the merge can enter a release
**Where:** `packages/fr/src/fr/release_fragments.py:206`, `_read_by_its_release`.

It assumes that the first release commit holding a `landingDated` PR also landed it, unless that release was made alone. A PR can land with no release, because the program answers "none" when no fragment is pending. The next slot's release is then taken for its own.

**Case, run:**
1. #1 lands closed-unmerged with no fragment, so no release is made.
2. A writer then pushes a `major` fragment for #1 on `fr`.
3. #2's slot is built.

| Reader | Fragments read |
|---|---|
| driver at the build | `patch` (#2 only) |
| check before the tag | `major` "after the merge" + `patch` |
| driver on the next pass | `major` "after the merge" + `patch` |

**Why it matters:** the first release is never tagged. After that, both sides agree on text nobody reviewed, which breaks R1. The date rule before this fix read it correctly. Only repositories whose landings close PRs unmerged (squash or rebase push) are exposed.

**Fix:** have the release commit record which PRs its slot held, for example in its `fr-queue-v1` record. Read at that commit only for those PRs, and use the landing date for any other. Commit shape alone cannot tell the two cases apart.

<!-- fr:journal kind=finding scope=plan id=phase1-f11 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f11 · finding [open] (reviewer: in scope) · (p1-r11) An unread fragment gives Held with no approvers list or under preapproved-fr, and a train with a Held member is cut short instead of kept (phase 1)

p1-r11 (P2, in): an unread fragment still shortens a train when the verdict is `Held`
**Where:** `packages/fr/src/fr/triage/wave_queue.py:924` (`_unread_train`) and `approval.py` (`unread_why`).

`unread_why` answers only for `Unlabelled` with `kept`. An unread fragment gives `Held` in a repo with no `approvers:` list (run through the driver). By reading, it does the same under a counted `preapproved-fr`.

**Case, run on the planner:** train a, b with b still in CI. With b `Held`, the plan lands a alone and ends the train. With b read, it does nothing.

**A second path, only read:** at landing, `release_changed` reads the inputs again. A failed push-log read there becomes "could not be computed again", and the train ends.

**Why it matters:** one failed read, or one planted file, costs a rebuild and a CI run. `Held` for an unread patch-id already did this on `origin/main`; the fragment and the push log add new ways to reach it.

**Fix:** let `_unread_train` also keep a train whose member is `Held`. In `_release_changed`, treat a failed read of the inputs as "wait", as `_trees_unproven` does.

<!-- fr:journal kind=finding scope=plan id=phase1-f12 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f12 · finding [open] (reviewer: in scope) · (p1-r12) An unread fragment or a lagging push log never marks the repo to be read again, so a paced driver can leave a valid label waiting (phase 1)

p1-r12 (P2, in): an unread fragment or a lagging log schedules no retry
**Where:** `wave_driver_reads.py`, `_fragments`; compare `noted` in the same file.

An unread patch-id and a failed label read both add the repo to `_queue_again`, so the next paced pass reads it again. The fragment reader does not.

**Case, run:** after a pass with an unread fragment, and after one where the log lagged a first label, `_queue_again` is empty, with and without the list.

**Why it matters:** the message says "the next pass reads it again". By my reading of `pacing.py`, a paced driver may carry the repo until something else changes or a full pass is due. A short lag in the forge's log can then delay a valid label.

**Fix:** give `FragmentReader` a callback for each unread answer that may pass, and add the repo to `_queue_again` there.

<!-- fr:journal kind=finding scope=plan id=phase1-f13 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f13 · finding [open] (reviewer: in scope) · (p1-r13) The board and the driver's own page keep showing a first label as counted after the driver refused it because its fragment changed (phase 1)

p1-r13 (P3, in): the board keeps counting a label the driver refused for its fragment
**Where:** `packages/fr/src/fr/triage/board_reads.py:250`.

**Case, run:** the fragment changed after the label. After two driver passes the driver's verdict is `Unlabelled` with the remedy, while the driver's own page still shows `First`. It is the same with and without the list.

**Why it matters:** the spec accepts this only "until the driver's next pass says otherwise", but a refused first label records no event, so the page never changes. The operator sees an approved PR that never merges, and the remedy appears only in the driver's output.

**Fix:** carry the pass's fragment answers on `answered()`, as the patch-ids are, and pass `fragment=` in `judge`.

<!-- fr:journal kind=finding scope=plan id=phase1-f14 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f14 · finding [open] (reviewer: in scope) · (p1-r14) The driver's page counts a refused label again on the next carried pass, and says a valid recorded approval does not count when the pass did not judge that PR (phase 1)

p1-r14 (P2, in): the driver's page is wrong about PRs its pass did not judge
**Where:** `packages/fr/src/fr/triage/board_reads.py:251-258`, with `_page_ids` in `wave_driver_reads.py:306`.

The answers live for one pass, and only for the PRs that pass settled. There are two failing cases, and I ran both through the real `WaveDriver`:

1. **Carried repo.**
   - Pass 1 refuses the label because its fragment changed, and the page says so.
   - Pass 2 carries the repo, and the page shows `First(head='sha-101')`, so the label reads as counted.
   - A refused label is not "unread", so nothing makes the next pass read the repo.
2. **Named selection, in a repo with an `approvers:` list.**
   - b1 and b2 both have recorded approvals, and the driver runs for b1 only.
   - The page says b2 is not counted: "its change fragment cannot be read: this pass did not read it".
   - At 949ec53207 the same run gave `Approved`, so this is a regression from ecada00e29.
   - By reading, a batch the queue landed that the forge still shows open takes the same path.

**Why it matters:** case 1 is p1-r13 again, one pass later. Case 2 tells the operator that a valid approval does not count.

**Fix:**
- Keep each PR's last fragment answers across passes that carry its repo, and replace them when the PR is judged again.
- When the pass asked nothing about a PR, give the page no fragment reader (`fragment=None`) if that PR has a recorded approval.

<!-- fr:journal kind=finding scope=plan id=phase1-f15 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f15 · finding [open] (reviewer: in scope) · (p1-r15) A train with a member held by a lasting cause stops the whole queue for good with one warning per driver process and never a Need (phase 1)

p1-r15 (P2, in): a train can wait for good, and only one log line says what to do
**Where:** `packages/fr/src/fr/triage/wave_queue.py:934` (`_unread_warns`) and `:1090`.

**Case, run on the planner:** the train is a, b, both slots are green, and b is `Held` by a planted file. The first pass warns. With that warning already said and the clock 30 days later, the plan has no action. The states read "in train" for a and b, and "ready" for c.

**Why it matters:**
- Before 56d5a5290b the queue landed a, dropped b and went on. Now one file on `fr` stops every PR in the repo.
- The remedy is correct and works, but it is said once per driver process and is never a Need. The settle pass does repeat "held this pass", without saying that the train is stopped.
- The queue already has a rule for this. `queue_handback._unread` turns a hold into a Need after `stall_hours`, "never held silently".
- "The next pass reads it again" is also untrue for a lasting cause, such as a log that is cut.

**Fix:** after `stall_hours`, emit a `queue-need` on every pass that names the member, the cause and the label to take off. Drop the "reads it again" sentence for a lasting cause.

<!-- fr:journal kind=finding scope=plan id=phase1-f16 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f16 · finding [open] (reviewer: in scope) · (p1-r16) plan.unread still uses unread_why, so a held operator entry's PR comment says it left the queue (phase 1)

p1-r16 (P3, in): a held operator entry is told that it left the queue
**Where:** `packages/fr/src/fr/triage/wave_queue.py:1384`, read at `queue_comment.py:128`.

56d5a5290b moved the train and state code to `undecided_why`, but `plan.unread` still uses `unread_why`. A `Held` entry is therefore not among the PRs that keep their comment.

**Case, run:** `operator#7` is queued and not in the train, and its fragment is unread for one pass. Its PR comment becomes "left the queue (it is no longer an entry of this queue)". An unread label keeps the comment. Before the commit it said "unapproved: it enters the queue once approved at its head".

**Why it matters:** one failed read posts a false statement on the PR.

**Fix:** build `plan.unread` with `undecided_why`, and update the field's comment.

<!-- fr:journal kind=finding scope=plan id=phase1-f17 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=out -->
### phase1-f17 · finding [open] (reviewer: out of scope) · (p1-r17) A failed read while an asked release is built is recorded as a lasting refusal of that release; the same on origin/main (phase 1)

p1-r17 (P3, out): one failed read refuses an asked release for good
**Where:** `packages/fr/src/fr/triage/queue_exec.py:2483`.

**Case, run:** `fr triage queue release --version 9.9.9`, with `ReleaseUnreadError` (HTTP 502) raised while the train is built. The result is a recorded `release_refused`. The `GitError` branch just below says of a passing failure that "the ask stands".

**Why it matters:** the operator has to ask again after an outage.

**Fix:** catch `ReleaseUnreadError` before `MergeStopError` and return "not built".

**Why out:** origin/main has the same branch, and a failed forge read was already a `MergeStopError` there. The new error type only makes the fix easy.

<!-- fr:journal kind=finding scope=plan id=phase1-f18 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f18 · finding [open] (reviewer: in scope) · (p1-r18) With no approvers: list the driver's page says "Approved, merges next" and shows no Need for a recorded approval the driver holds on its change fragment (phase 1)

p1-r18 (P2, in): with no `approvers:` list, the page says "Approved, merges next" of an approval the driver holds
**Where:** `packages/fr/src/fr/triage/board_reads.py:297` and `:88`.

`_approvals` judges a recorded approval only in a listed repo, and `counted` lets any other verdict stand. So the kept fragment answers are never used for a recorded approval in a repo with no list.

**Case, run through the real `WaveDriver`:**
- The repo is quiet and has no list. b1 has a recorded approval and is in an open train.
- A file that fr cannot read is then planted on `fr`.
- The driver holds the approval and reports `blocked b1: the train b1 has not moved for 4 h…`.
- The page of the same pass has `Approved('sha-101')`, "in train" and no action.
- In a board-level run the card reads "Approved, merges next" and Needs You is empty. The same run with a list shows the Need and "Not ready".

**Why it matters:**
- The page says the opposite of the driver, and the Need that p1-r15 asked for appears only in the terminal.
- super-fr is such a repo: it is quiet, and I found no `approvers:` in its `.fr/triage.yaml` on `fr-config`.
- The docstring at `:241` promises the driver's answers "in every repo".

**Fix:**
- In `_approvals`, also judge a recorded approval when the driver's kept answers know the PR.
- Let `counted` use that answer when there is one. With none, keep today's verdict, so other pages do not change.
- Add a no-list case to `test_a_page_of_a_carried_repo_says_why_its_approval_is_held`, which now sets a list.

<!-- fr:journal kind=finding scope=plan id=phase1-f19 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f19 · finding [open] (reviewer: in scope) · (p1-r19) One failed read in a train older than stall_hours is at once a Need to take a valid label off, without saying the next pass reads again, and it stops batch merge (phase 1)

p1-r19 (P3, in): one failed read in a train older than `stall_hours` is at once a Need to take the label off
**Where:** `packages/fr/src/fr/triage/wave_queue.py:955-960`.

The time is counted from the train's last build or the member's last push, not from when the approval became unreadable. The Need also drops "The next pass reads it again" for a cause that may pass.

**Case, run through the real `WaveDriver`:** the train is old, and `git fetch` fails once with HTTP 502. That first pass says "the train b1 has not moved for 4 h: … HTTP 502. To let the train go on without it, take the approved-fr label off b1". On the planner, slots still in CI give the same Need, and it is gone on the next good read.

**Why it matters:**
- This happens when a driver starts again after a night, or when CI is slow. The operator is told to drop a valid approval over an outage of one pass.
- `fr triage batch merge` stops on any `queue-need` (`triage_batch_cmd.py:1776`, only read), so one failed fetch ends it. A `queue-warn` did not.

**Fix:**
- For a cause that is not lasting, warn first. Raise the Need only once the driver has seen that cause for `stall_hours`, so it must remember when it first saw it.
- At the least, keep "The next pass reads it again" in the Need for such a cause.

<!-- fr:journal kind=finding scope=plan id=phase1-f20 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f20 · finding [open] (reviewer: in scope) · (p1-r20) The first-seen time is keyed on the full failure text, so a failure whose message changes on each read (a request id) never becomes a Need and warns on every pass (phase 1)

p1-r20 (P2, in): a failure whose text changes on each read never becomes a Need
**Where:** `packages/fr/src/fr/triage/wave_driver_reads.py:354`. The same text is the warning's key at `wave_queue.py:963`.

`_date_undecided` keeps the first-seen time only while `cause.why` is exactly the same. A forge's message carries request ids and times, as the docstring of `PushLogReadError` says. The stable `cause` of the fragment's `Unread` is dropped when `fragment_judged` builds its `Held` (`approval.py:390`). `label_trust.py:148` has no stable cause at all.

**Case, run through the real `WaveDriver`:** the train is two days old, and one read fails on every pass with `HTTP 403: … (request ID N)`, where N changes.

| Failing read | HEAD at 0, 5 and 30 h | d3435cbfb1 at 0, 5 and 30 h |
|---|---|---|
| push log, for an approval with no digest | a warning each time, first-seen time reset each time | a Need each time |
| label events, in a repo with `approvers:` | the same | a Need each time |

With a fixed message, HEAD gives the Need at 5 h.

By reading, two more texts change this way: the "newest move is X, not the fetched tip Y" lag, and a git fetch error that says "after N ms".

**Why it matters:**
- The train stays held for as long as the read fails, and nobody is asked. That is the case p1-r15 was raised for.
- The driver prints a new warning on every pass, though it should be said once.
- `fr triage batch merge` no longer stops on it (read, not run).
- The explainer's "asks for you once the same cause has lasted for `queue.stall_hours`" is then false.

**Fix:**
- Give `label_trust.Unread` and `Held` a stable `cause`, empty when `why` is stable already.
- Fill it from the fragment's `Unread.cause`, and from `forge_cause(exc)` in `TrustReader.unread`.
- Compare `cause or why` in `_date_undecided` and in the `queue-unread` key.
- Add a test whose message changes on each pass.

<!-- fr:journal kind=finding scope=plan id=phase1-f21 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f21 · finding [open] (reviewer: in scope) · (p1-r21) With no approvers: list the driver's page counts a recorded approval from an older fragment answer while the driver holds it because its diff cannot be read, and shows no Need (phase 1)

p1-r21 (P2, in): with no `approvers:` list, the page counts an approval the driver holds on its diff
**Where:** `packages/fr/src/fr/triage/board_reads.py:317-322`.

The new branch takes a kept fragment answer as proof that the diff was kept, and judges `Approved(live.head)` whatever the facts said. The comment says only the fragment is left to judge. That is wrong when a later pass at the same head cannot read the diff: the driver returns `Held` before it asks for the fragment, so the older good answer stays.

**Case, run through the real `WaveDriver`:**
1. The repo has no list, and b1 is approved and in an open train.
2. The head moves to `sha-new` with the same patch-id, for example by a clean merge of `main`. The pass keeps the approval and reads the fragment.
3. On the next pass the patch-id cannot be read.

| | Driver | Page on HEAD |
|---|---|---|
| 1 h | warns that the train waits | `Approved('sha-101')`, no Need |
| 6 h | Need: "could not read the patch-id of sha-new … take the approved-fr label off b1" | `Approved('sha-101')`, no Need |

With a list, the page shows the held verdict correctly. On d3435cbfb1 the page did not count this approval; it asked for a new label.

**Why it matters:** the page says "approved" where the driver refuses, and the Need appears only in the terminal. super-fr has no list, according to the previous review.

**Fix:**
- The driver already keeps the undecided cause for each entry in `_undecided`, for carried repos too. Pass the cause to the page with `since`, and show the approval as undecided when the driver has one for that entry.
- Judging with the pass's compared diffs, as a listed repo does, is not enough alone: a carried pass has none.
- Add this case to `test_the_drivers_page_shows_a_recorded_approval_as_the_driver_judged_it`, or a drive test beside it.

<!-- fr:journal kind=finding scope=plan id=phase1-f22 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f22 · finding [open] (reviewer: in scope) · (p1-r22) When the snapshot fails after the settle ended or recorded an approval, the board a stopping driver writes shows the previous pass's verdict, so an ended approval reads as approved (phase 1)

p1-r22 (P2, in): a stopped driver's last board shows an approval its settle has just ended
**Where:** `packages/fr/src/fr/triage/wave_driver_reads.py:303-313`, used at `wave_driver_execute.py:453` and `board_reads.py:248`.

`_told` changes only in the snapshot. The settle runs earlier in the pass, writes the approval records, and its verdicts are discarded (`wave_driver_execute.py:131`). If the snapshot then fails, `_told` still holds the previous pass's verdict. The head and labels are unchanged, so the page accepts it. `_stop` (`triage_drive_loop.py`) draws the board in that state, after a refusal or ten failed passes in a row.

**Case, run:**
1. The repo lists `operator`, and b1's approval is recorded.
2. `mallory`, who is not on the list, removes `approved-fr` and adds it again.
3. The settle ends the record and leaves the label on. The required-checks read then fails with HTTP 500, so the snapshot raises.

| | Board verdict for b1 |
|---|---|
| ffcac539d6 | not counted: "mallory is not on this repo's `approvers:` list … an approver removes the label and adds it again" |
| HEAD | `Approved('sha-101')` |

I also ran the real `_stop`. The `batches.html` it wrote gives the reason on ffcac539d6 and leaves it out on HEAD.

The reverse also happens. If the approver labels again and the settle records it, HEAD's page still says "not counted", where ffcac539d6 said approved.

**Why it matters:** the board says approved where the driver has ended the approval. It stays that way until someone restarts the driver, and the instruction to label again is missing. Nothing lands wrongly, because `_told` feeds only the pages and the first-seen times.

**Fix:** keep the verdicts `settle_approvals` returns and put them in `_told`, with the facts' head and labels, before the snapshot. Carry over the first-seen time when the cause is the same. Operator entries need the same if a read fails between `settle_entry_approval` and `_tell`. Add a drive test whose snapshot fails after the settle ended a record.

**`in`:** on ffcac539d6 the page judged this label itself and was right.

<!-- fr:journal kind=finding scope=plan id=phase1-f23 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f23 · finding [open] (reviewer: in scope) · (p1-r23) docs/merge-protection.md:580-582 still says the driver's pages use the diffs of the last pass and do not count an approval in a repo that pass did not read (phase 1)

p1-r23 (P3, in): the approval page still describes the old rule for the driver's pages
**Where:** `docs/merge-protection.md:580-582`.

It says the driver's pages "use the diffs that its last pass compared. If that pass did not read the repo, they do not show it as counted either." Both sentences describe the removed `driver_ids`.

**Case:** a listed repo has a recorded approval, then a clean merge of the default branch, then a pass that carries the repo. The page now shows the approval as counted. The branch's own test asserts this (`test_the_page_shows_what_the_driver_decided`, "moved cleanly", listed). These commits change no file in `docs/`.

**Why it matters:** an operator would read a correctly shown approval as an error.

**Fix:** say that the driver's pages show what the driver last decided for the PR, also when a pass did not read the repo, until the head or the labels change.

**`in`:** the paragraph was true before these commits.

<!-- fr:journal kind=finding scope=plan id=phase1-f24 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f24 · finding [open] (reviewer: in scope) · (p1-r24) After a pass that fails past its settle, the stopped driver's board shows a label the driver refused or holds as ready, because _untell drops every verdict of the repos read and not only those the settle changed (phase 1)

p1-r24 (P2, in): after a failed pass, the board calls a label ready that the driver refused or holds
**Where:** `packages/fr/src/fr/triage/wave_driver_reads.py:301-302`, called at `wave_driver_execute.py:214`.

`_untell` drops the verdict of every entry in the repos being read, not only those the settle changed. The page then judges the label itself, and it reads no change fragment.

**Case, run with and without an `approvers:` list:**
1. The label is added at 10:30 and the fragment is edited at 11:00. The driver refuses the label.
2. The next pass settles and writes nothing. Its required-checks read then fails with HTTP 500.
3. The driver stops and `_stop` draws the board.

| | Verdict for b1 | `batches.html` |
|---|---|---|
| parent commit | not counted | "b1 unapproved", and a need: "its change fragment changed after the label was added; remove the approved-fr label and add it again" |
| HEAD | `First`, which counts as approved | "b1 ready", with no need |

A recorded approval held because its fragment cannot be read does the same. The parent commit gives the reason and the first-seen time; HEAD says `Approved('sha-101')`.

**Why it matters:** the board of a stopped driver stays up until someone restarts it. It says ready where the driver refused, and the instruction to label again is gone. `docs/merge-protection.md:581-582` is also false here, because the head and labels did not change. Nothing lands wrongly.

**Fix:** forget a verdict only when the settle writes an approval event for that entry.
- Add `self._told.pop((repos[batch_id], batch_id), None)` in `record` of `_settle_approvals`.
- Add the same for `(repo, f"{OPERATOR_KIND}#{event.entry.pr}")` in `record` of `operator_reads` (`operator_entries.py:511`).
- Remove `_untell` and `_told_before`.
- Change the new test's last assertion, which pins `_told_before`, and add the refused and held cases.

I tried these two lines on the parent commit. Both p1-r22 cases stay closed, and this finding and p1-r25 go away. One difference from HEAD: if the pass fails before an entry is settled, the page keeps the driver's last verdict for it, as the docs paragraph says.

**`in`:** the parent commit's board was right in these cases.

<!-- fr:journal kind=finding scope=plan id=phase1-f25 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f25 · finding [open] (reviewer: in scope) · (p1-r25) A failed pass followed by a good pass that skips the repo loses when a cause was first seen, so the Need for a stuck train starts counting again (phase 1)

p1-r25 (P3, in): a failed pass followed by one that skips the repo loses the first-seen time
**Where:** `wave_driver_reads.py:311` and `:322`.

After a failed pass, a repo's verdict is only in `_told_before`. If the next pass succeeds but does not read that repo, `_tell` copies only from `_told`, then clears `_told_before`.

**Case, run:** b1's fragment becomes unreadable at 0 h. The passes at 1 h fail after their settle. The pass at 2 h succeeds with the repo in `facts.skipped`. The pass at 5 h reads it again.

| | First-seen time at 5 h |
|---|---|
| parent commit | 0 h |
| HEAD | 5 h |

**Why it matters:** with `stall_hours` at 4, the Need for a stuck train is due at 5 h. HEAD starts counting again and gives it at 9 h, or later if the sequence repeats. This needs an org or group scope, where collect can skip one repo.

**Fix:** p1-r24's fix covers it. If `_told_before` stays, keep its entries for the repos in `unread` instead of clearing them all.

**`in`:** the parent commit kept the time.

<!-- fr:journal kind=finding scope=plan id=phase1-f26 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f26 · finding [open] (reviewer: in scope) · (p1-r26) When a pass approves a preapproved batch PR, _tell writes back the refusal judged before that approval, so the driver's pages ask the operator to redo a label on an approved PR and the new docs sentence is false there (phase 1)

p1-r26 (P3, `in`): a pass that approves a preapproved batch PR still tells the pages it is refused
**Where:** `packages/fr/src/fr/triage/operator_entries.py:439`, undone by `wave_driver_reads.py:311` (called at `wave_driver_snapshot.py:296`). The false sentence is `docs/merge-protection.md:581-582`.

The snapshot judges the batch's label first. Then `operator_reads` records the driver's approval, and the new line drops the told verdict. After that, `_tell` writes the earlier verdict back. So the new line only helps when the snapshot fails after the approval.

**Case, run:**
1. The repo has `approvers: [operator]`.
2. Batch PR #101 carries `approved-fr`, added by `mallory`, and `preapproved-fr`, added by `operator`.
3. It was queued with `--preapproved`, and one normal pass runs.

| | Result |
|---|---|
| Recorded | an approval at `sha-101` |
| The driver's `batches.html` | "b1 unapproved", plus a need: "mallory is not on this repo's `approvers:` list … an approver removes the label and adds it again" |
| The same page without the driver's verdicts | `Approved` |
| After a pass that carries the repo | still refused |
| After the next pass that reads the repo | `Approved` |

**Why it matters:** the operator is asked to redo a label on a PR the driver has just approved. If they only remove the label, the approval ends. It normally corrects itself on the next pass that reads the repo.

**Why the tests miss it:** `test_with_a_list_a_preapproved_batch_pr_is_recorded_in_its_batch` uses a fake driver that never calls `_tell`.

**Fix:** do not tell a verdict that was judged before this pass approved the entry.
- In `_approver`, also add the key to a per-pass set, for example `driver._approved_now`.
- In `_tell`, skip `told[key] = …` for keys in that set.
- Clear the set at the start of each pass, so a failed pass leaves nothing behind.
- Add a test with the real driver.

I tried this in a `/tmp` clone, clearing the set in `_tell` rather than at pass start. The page then says `Approved` after the pass, after a carried pass, and when the snapshot fails.

**`in`:** 9281cc9993 shows the same page, but this diff adds the line meant to drop that verdict and the docs sentence that this case makes false.

<!-- fr:journal kind=finding scope=plan id=phase1-f27 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f27 · finding [open] (reviewer: in scope) · (p1-r27) The approval digest does not bind which fragment the release picks, so a chmod, an edit and revert, or a swap after approval changes the release with no void (phase 1)

p1-r27 (P1, in): a writer can switch the release to another fragment and the approval still holds
**Where:** `packages/fr/src/fr/triage/approved_fragment.py:124`, with `scripts/changes.py:333` and `:343`.

The digest is a sorted list of content hashes. It does not say which file the release picks. The release picks by which file a commit touched last, and it counts any touch as "changed".

**Cases, run** through the real reader, `settle_approvals`, `approved_fragments`, `place` and `load_released`. In each one the approval stayed `Approved`, nothing was written and the slot check passed.

| After the approval, a writer pushes | Release before | Release after |
|---|---|---|
| `chmod +x` on the other feature's `change.yaml` | `patch` "PR 7 reviewed" | `major` "PR 1 old" |
| an edit and its revert on that file, in one push | same | same |
| the two files' contents swapped | same | same |
| `chmod +x`, or edit and revert, on a reused branch's old fragment | left out | `major` "PR 1 old" |

By reading, the writer can also choose the text: push a second feature that names the head before the real fragment's last edit, then touch it after the approval. The check before the tag reads the same file, so it passes.

**Fix:**
- Record in the digest the path the release would pick, and each path with its hash.
- In `load_released`, leave out any candidate whose blob is the same at `frPrevious`, before choosing.
- Add the four cases above as tests.

**Why in:** the digest and the pick rule are both new here, and R7 requires a void.

<!-- fr:journal kind=finding scope=plan id=phase1-f28 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f28 · finding [open] (reviewer: in scope) · (p1-r28) A PR landed in a slot with no release is read at its landing push, so a fragment pushed after the pass's fetch enters the next release unapproved (phase 1)

p1-r28 (P2, in): an edit just before the landing enters the next release when the slot carried no release
**Where:** `packages/fr/src/fr/triage/queue_exec.py:2554`; the claim is in the spec under "What stays open".

**Case:**
1. PR #7 is approved with digest `none`. Its slot carries no release, because no fragment is pending and the newest tag is a final.
2. After the pass fetched `fr`, a writer pushes a `major` fragment for #7.
3. The landing push follows. `_release_changed` returns "" for such a slot, so the digest is not compared again.
4. No release commit recorded an `fr` commit for this slot, so the next release reads `fr` just before the forge's merge time.

I ran step 4 with `place` and `load_released`: it returns `major` "nobody approved". I only read step 3. The window is one pass, from its fetch to its push.

**Why it matters:** the spec says every release that holds the PR reads the fragment at the slot's recorded commit. That is false here.

**Fix:** record the checked `fr` commit on a landing with no release too, and cap by it in `place`. At the least, refetch `fr` and run `approved_fragments` just before that push, and correct the spec.

**Why in:** the spec states this guarantee and the code does not give it.

<!-- fr:journal kind=finding scope=plan id=phase1-f29 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f29 · finding [open] (reviewer: in scope) · (p1-r29) The 500-page limit (check and both clients), the board's words for a fragment void and the unread-placement hold can be removed with the related tests green (phase 1)

p1-r29 (P2, in): parts of R2a, R7 and R9 can be removed with the related tests green

| Change that survived | Place | Tests run |
|---|---|---|
| the check replays 30 pages, not 500 | `release_cmd.py:383` | 107 passed |
| both GitHub clients ignore the page limit | `real_ghclient.py:727`, `real_ghrestclient.py:913` | 181 passed |
| the board says "a push" for a fragment void | `readiness.py:455` and `:473` | 392 passed |
| an unread placement gives no fragment check at all | `wave_driver_reads.py:291` | 166 passed |

**Why it matters:** with the first change, a 34-page log is refused and the release is not tagged; the current code places it. The last one turns the approval check off. The spec's test list names a log longer than 30 pages.

**Fix:**
- one 31-page test through the command, and one through each client;
- one `batch_readiness` test on a fragment void;
- one drive test whose `view()` raises `SettingsError`.

**Why in:** these are requirements of this change with no test.

<!-- fr:journal kind=finding scope=plan id=phase1-f30 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f30 · finding [open] (reviewer: in scope) · (p1-r30) With a driver one release behind, a same-bump edit after the merge is published in the notes, because the check compares only the number (phase 1)

p1-r30 (P3, in): with a driver one release behind, the check tags release notes nobody reviewed
**Where:** `scripts/release_check.py:239`, which compares the number only.

**Case, run:** the fragment is `patch` "reviewed" at the merge. After the merge it is edited to `patch` "NOBODY REVIEWED THIS". Facts with no `frCommit` give v4.23.1 with the new text, and `judge` answers "tag 4.23.1". Those notes are what gets published.

**Why it matters:** the spec says that after an edit following the merge, the release is not tagged. That holds only when the bump changes.

**Fix:** also compare `commit_body` of the fragments the check read with the notes in the tip's message.

**Why in:** this change adds the path for older drivers and makes that claim.

<!-- fr:journal kind=finding scope=plan id=phase1-f31 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f31 · finding [open] (reviewer: in scope) · (p1-r31) The driver discards the program's reason, so a left-out PR and the upgrade remedy never reach the operator from it (phase 1)

p1-r31 (P3, in): the driver throws away the reason that names a left-out PR or the upgrade
**Where:** `queue_exec.py:600` is the only use of `answer.why`, and only when an asked version was not made. The notes are added at `scripts/release_program.py:382` and `:487`.

**Case, only read:**
- A reused branch's fragment is left out. The program says so, and the driver prints nothing. Only the check's workflow log names the PR.
- With an older driver, "install fr from main on the driver's host" reaches nobody.
- If the check then refuses, its issue says the driver makes the next release "on its next pass" (`release_check.py:402`). An older driver would read the same wrong inputs again.

**Fix:** have the driver say the program's notes once. Put the left-out PRs and the upgrade remedy in the check's issue.

**Why in:** R3 and the older-driver path rely on a message nobody sees.

<!-- fr:journal kind=finding scope=plan id=phase1-f32 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f32 · finding [open] (reviewer: in scope) · (p1-r32) A slow driver clock makes the check reverse the order of two PRs of one head, so the driver and the check can disagree and the release goes untagged (phase 1)

p1-r32 (P3, in): a slow driver clock can still swap two PRs of one head in the check
**Where:** `packages/fr/src/fr/release_fragments.py:261`.

**Case, run in the shared history table:** #1 is merged by the forge at 11:00:05. #2 reuses its head, is closed unmerged, and its landing commit is stamped 10:55 by a slow clock.

| Reader | #1 | #2 |
|---|---|---|
| driver at the build | no previous merge | previous is #1 |
| check | previous is #2, so its fragment is left out | no previous merge |

**Why it matters:** the two can give different numbers, and then the release is not tagged. Only repos whose landings close PRs unmerged are exposed, and the clock must be slower than the gap between the two PRs.

**Fix:** order the merges of one head by their landing commits on the default branch when both are known, not by dates from two clocks.

**Why in:** the p1-r6 fix covers where such a PR is read, not the order of merges.

<!-- fr:journal kind=finding scope=plan id=phase1-f33 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=out -->
### phase1-f33 · finding [open] (reviewer: out of scope) · (p1-r33) A previous PR closed unmerged and shipped before the last final is not seen, so a reused branch counts its fragment again; same on origin/main (phase 1)

p1-r33 (P3, out): a previous PR closed unmerged before the last final is not seen
**Where:** `packages/fr/src/fr/triage/release_facts.py:286`, and `merged_from_head` in the check.

**Case, run:** #1 landed closed-unmerged and shipped in v1.1.0. #2 reuses the head with the old fragment. Driver and check both find no previous merge, so #1's fragment counts a second time and is tagged.

**Fix:** also read the closed-unmerged PRs of a reused head, and look for their landing on the default branch.

**Why out:** by reading, `origin/main` has the same filter and the same result.

<!-- fr:journal kind=finding scope=plan id=phase1-f34 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f34 · finding [open] (reviewer: in scope) · (p1-r34) A tip refused only for its notes uses up its number, so the program cannot make the correct release of that number: no later train is built, while the check's issue says the driver recovers on its next pass (phase 1)

p1-r34 (P2, in): a tip refused for its notes stops every later train, and the issue says the driver recovers
**Where:** `scripts/release_check.py:251` (the refusal) and `:449` (the issue text), with `scripts/release_program.py:425-463` (`make_commit`).

**Case, run with the real program and check:**
1. The last final is v4.23.0. PR #1 merges with `patch` "reviewed". The fragment is then edited to `patch` "BAD".
2. A driver one release behind makes and lands `release: v4.23.1` with "BAD" in its notes. The check refuses it, as intended.
3. The driver is upgraded. The correct release is again 4.23.1, but `main`'s version files already say 4.23.1.
4. `make_commit` then has nothing to commit, so `git commit` fails and the program answers with an error (exit 1). This happened for a release alone and for the next train carrying another PR.
5. `waits_for_tag` answers "release 4.23.1 … waits for its tag", so no release-only train is made either.

The same happens with `4.23.1-rc.1`. By reading, the program's error becomes "not built" in `queue_exec.build`, so no PR lands through the queue. It lasts until a train's fragments give a higher number, or someone tags by hand or asks for another version.

**Why it matters:**
- Before this diff, this tip was tagged and the queue went on. The older refusal, for a different number, still recovers: with a `major` edit, the next release was made as 4.23.1.
- The issue tells the operator "The wave driver makes the next release commit on its next pass" and to install fr from `main`. Neither frees the queue.
- The spec's "the next one made by an upgraded driver is right" is also false here.
- `fr triage queue release --version 4.23.2` does work: the program made it and the check accepted it.

**Fix, one of:**
- Let a release of the number already in the files be made as an empty commit. That needs `--allow-empty` in `make_commit`, no "changed no file" refusal for it at `queue_exec.py:618`, and `waits_for_tag` not waiting on a refused tip.
- When only the notes differ, tag the tip and publish notes built from the fragments the check read.
- At the least, have this refusal say that the number is used up and name `fr triage queue release --version <next>`, and correct the spec.

Add a test that runs the program again after such a refusal.

**Why in:** the refusal is new in `48220e0b95`, and no earlier refusal of a tip's notes existed.

<!-- fr:journal kind=finding scope=plan id=phase1-f35 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f35 · finding [open] (reviewer: in scope) · (p1-r35) The named command does nothing once a PR train is open: the unbuildable train is retried every pass and the asked release is never formed, so p1-r34 is not closed (phase 1)

p1-r35 (P2, in): the named command does nothing once a PR train is open
**Where:** `scripts/release_check.py:254-257` (the promise). The cause is in `packages/fr/src/fr/triage/wave_queue.py`, `_plan_open`: `if not members:` guards `_form_release_train`. `queue_exec.py`, in `execute`, records `train_open` before the build.

**Failing case:**
1. `release: v4.23.1` is refused for its notes while PRs a and b are ready.
2. The next driver pass records `train_open [a, b]`, then builds. The release program cannot make 4.23.1 again, so the pass says "not built". No `train_end` is recorded, so the train stays open.
3. The operator reads the issue and runs `fr triage queue release --version 4.23.2 --yes`.
4. Every later pass plans only `queue-build a, b`, which asks for 4.23.1 again and fails again. The asked release is formed only when no train has members, so it never runs.

**What I observed:** I ran the real planner and executor with the build stubbed to fail.
- The only event recorded was `train_open`.
- With the ask added after it, two plans gave `[('queue-build', 'build a, b …')]` and no `queue-release-train`.
- With no open train, the same ask gives `queue-release-train`.

The command therefore works only if it is written before the next pass that has a ready PR. The new test calls the program directly, so it misses this.

**Fix:** in `_plan_open`, when `rep.asked` is set, releases are on, and the open train has no standing combination (`not valid`), end the train instead of building it. The next pass then forms the asked release first. Add a planner test with `train_open`, no `queue_built`, then `release_retry` with a version. Making the refused number again as an empty commit (p1-r34's first option) would also fix it.

**Why in:** the commit's purpose is to name a command that frees the queue, and in the main case it does not.

<!-- fr:journal kind=finding scope=plan id=phase1-f36 created=2026-12-27T18:12:01+00:00 phase=1 state=open review_scope=in -->
### phase1-f36 · finding [open] (reviewer: in scope) · (p1-r36) The refusal names a number without reading the gates or the tags: while a gate waits (or, for an RC, when that tag exists) the program refuses the named command, though the queue recovers by itself (phase 1)

p1-r36 (P3, in): the refusal names a number without looking at the gates or the tags
**Where:** `scripts/release_check.py:252-257`.

**Failing cases, run with the real program and check:**
- **A gate now waits.** Final 4.23.1 is refused for its notes, then #1 waits on `tester`.
  - The refusal names `--version 4.23.2`, and the program answers "the asked final 4.23.2 cannot be made: #1 tester still wait".
  - The advice is also unnecessary. With no number asked, the program makes 4.23.1-rc.1 and the check accepts it, so the queue recovers by itself.
- **The free number's tag exists.** This is reachable only for an RC whose number was asked for below an existing one: `asked: 4.23.1-rc.1` with v4.23.1-rc.2 tagged.
  - The refusal names rc.2, and the program answers "exists already".
  - With no number asked, it makes rc.3.

**Fix:**
- For an RC, name one above the highest `rc` tag of that final.
- For a final, read `waiting()` first. While something holds it, say that the next train makes a candidate, or name `<next>-rc.1`; the program made 4.23.2-rc.1 and the check accepted it.

**Why in:** this commit adds the sentence, and in these cases the command it names is refused.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-27T18:12:01+00:00 phase=1 -->
### p1-review · review · Independent reviews of phase 1, of the merge with #2267, and of every round of fixes (phase 1)

PhaseOneReviewer raised p1-r1 to p1-r9 on the phase, then p1-r10 to p1-r13 on the fixes and the merge e065fbecb1. It replayed 14 real releases against the forge's push log with equal numbers, and found nothing lost from #2267 and neither rule standing in for the other. Later reviewers, each new to the code, raised p1-r14 to p1-r26 on the fixes. PhaseOneRequirementsReviewer read the finished whole against every requirement, with 36 mutations, and raised p1-r27 to p1-r33; two rechecks raised p1-r34 to p1-r36 on those fixes. PhaseOneRemakeReviewer reviewed the last code, 9864ab483d, and raised none. 33 fixed; p1-r9, p1-r17 and p1-r33 out of scope. Each finding is journaled as phase1-f<k>, with the reviewer's own id p1-r<k> in its title: the reviews that returned them ran under tickets reissued after each fix.

<!-- fr:journal kind=decision scope=plan id=merge-2267-judge-label created=2026-12-27T18:12:01+00:00 phase=1 -->
### merge-2267-judge-label · decision · The merge with #2267 judges the fragment inside judge_label (phase 1)

Both rules hold in one place: who labelled, which diff, which fragment. A listed login who labels again after the fragment changed approves the new one; any other login never does. An approval whose record holds asks the push log nothing.

<!-- fr:journal kind=decision scope=plan id=pages-show-the-drivers-verdict created=2026-12-27T18:12:01+00:00 phase=1 -->
### pages-show-the-drivers-verdict · decision · The driver's pages show the driver's own last verdict (phase 1)

The pages worked the approval out again from kept answers, and five reviews found cases where they said otherwise than the driver. The driver now hands them its verdict. This replaces #2267's `driver_ids`, which handed them the diffs a pass compared.

<!-- fr:journal kind=finding scope=plan id=phase1-f1-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f1 -->
### phase1-f1-resolved · finding [fixed] · resolves phase1-f1: (p1-r1) The approval digest misses feature files the release's reader accepts, so a writer changes the bump after approval with no void and the slot is built (phase 1)

5c7a8fdf72: fr computes the files the release reader could pick; one the digest does not cover is unread, naming the file. Every bypass is in the table.

<!-- fr:journal kind=finding scope=plan id=phase1-f2-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f2 -->
### phase1-f2-resolved · finding [fixed] · resolves phase1-f2: (p1-r2) A non-UTF-8 byte in a change.yaml raises UnicodeEncodeError out of the settle pass instead of holding that approval (phase 1)

5c7a8fdf72: the exact bytes are digested, and a read that fails holds that one approval.

<!-- fr:journal kind=finding scope=plan id=phase1-f3-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f3 -->
### phase1-f3-resolved · finding [fixed] · resolves phase1-f3: (p1-r3) The settle pass uses the previous pass's push log: a valid label is refused, the snapshot queues the PR with no digest, and the log is read twice a pass (phase 1)

06a7f5a294: the push log is cleared at the start of the pass, so settle and snapshot share one; its newest move tells nothing unless it is the fetched tip.

<!-- fr:journal kind=finding scope=plan id=phase1-f4-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f4 -->
### phase1-f4-resolved · finding [fixed] · resolves phase1-f4: (p1-r4) A slot PR's previous merge that the forge closed unmerged is seen by the check but not the driver, so the release can go untagged (phase 1)

0dd132e2e3: merged and slot PRs are placed in one call; the case is in the shared table of histories.

<!-- fr:journal kind=finding scope=plan id=phase1-f5-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f5 -->
### phase1-f5-resolved · finding [fixed] · resolves phase1-f5: (p1-r5) place() accepts the log's newest move for a previous merge, so a lagging log counts the earlier PR's fragment again (phase 1)

0dd132e2e3: a previous merge at a lagging log is refused.

<!-- fr:journal kind=finding scope=plan id=phase1-f6-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f6 -->
### phase1-f6-resolved · finding [fixed] · resolves phase1-f6: (p1-r6) A closed-unmerged slot PR is dated by the driver's clock in the check, so a slow clock makes the check read an older fragment than the release did (phase 1)

0dd132e2e3 and 72510f030f: such a PR is read at the fr commit of the release that says it landed it.

<!-- fr:journal kind=finding scope=plan id=phase1-f7-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f7 -->
### phase1-f7-resolved · finding [fixed] · resolves phase1-f7: (p1-r7) A second fragment void at one head that returns to an earlier digest posts no comment, against R7 (phase 1)

247c428705: the marker names the voided approval by its time.

<!-- fr:journal kind=finding scope=plan id=phase1-f8-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f8 -->
### phase1-f8-resolved · finding [fixed] · resolves phase1-f8: (p1-r8) Six wiring points of R3, R6, R7, R11 and the check's landing cap can be removed with the 919 related unit tests still green (phase 1)

06a7f5a294 and ddbfb5ecf4: a test for each of the six wirings, each seen failing with the wiring removed.

<!-- fr:journal kind=finding scope=plan id=phase1-f9-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=open resolves=phase1-f9 out_of_scope=true -->
### phase1-f9-resolved · finding [out-of-scope] · resolves phase1-f9: (p1-r9) Under the REST client a fork's merged PR gives no fragment in the driver but counts in the check; the same on origin/main (phase 1)

origin/main has the same code and an existing test pins the driver half: the REST client lists no PRs of a fork by head, so the driver knows no owner. This change did not cause it.

<!-- fr:journal kind=finding scope=plan id=phase1-f10-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f10 -->
### phase1-f10-resolved · finding [fixed] · resolves phase1-f10: (p1-r10) A closed-unmerged PR that landed with no release is read at the next slot's fr commit, so a fragment written after its merge blocks the tag and then enters the next release (phase 1)

72510f030f: a release commit names the PRs its slot landed (`landed:`); any other is placed by its landing date.

<!-- fr:journal kind=finding scope=plan id=phase1-f11-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f11 -->
### phase1-f11-resolved · finding [fixed] · resolves phase1-f11: (p1-r11) An unread fragment gives Held with no approvers list or under preapproved-fr, and a train with a Held member is cut short instead of kept (phase 1)

56d5a5290b: a train with a held member stays as it is, and a landing whose release inputs cannot be read waits; both say why and the way out.

<!-- fr:journal kind=finding scope=plan id=phase1-f12-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f12 -->
### phase1-f12-resolved · finding [fixed] · resolves phase1-f12: (p1-r12) An unread fragment or a lagging push log never marks the repo to be read again, so a paced driver can leave a valid label waiting (phase 1)

949ec53207: an unread fragment marks the repo to be read again, unless no later read can tell it.

<!-- fr:journal kind=finding scope=plan id=phase1-f13-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f13 -->
### phase1-f13-resolved · finding [fixed] · resolves phase1-f13: (p1-r13) The board and the driver's own page keep showing a first label as counted after the driver refused it because its fragment changed (phase 1)

ecada00e29, then 9281cc9993: the driver's pages show the driver's own last verdict.

<!-- fr:journal kind=finding scope=plan id=phase1-f14-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f14 -->
### phase1-f14-resolved · finding [fixed] · resolves phase1-f14: (p1-r14) The driver's page counts a refused label again on the next carried pass, and says a valid recorded approval does not count when the pass did not judge that PR (phase 1)

1d5057cde1, then 9281cc9993: the verdict is kept across carried passes; an entry the driver said nothing of is judged as on any page.

<!-- fr:journal kind=finding scope=plan id=phase1-f15-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f15 -->
### phase1-f15-resolved · finding [fixed] · resolves phase1-f15: (p1-r15) A train with a member held by a lasting cause stops the whole queue for good with one warning per driver process and never a Need (phase 1)

8dc19fe05b: after stall_hours a Need on every pass names the member, the cause and the way out.

<!-- fr:journal kind=finding scope=plan id=phase1-f16-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f16 -->
### phase1-f16-resolved · finding [fixed] · resolves phase1-f16: (p1-r16) plan.unread still uses unread_why, so a held operator entry's PR comment says it left the queue (phase 1)

7d8a7be48d: a held batch or operator entry keeps its PR comment.

<!-- fr:journal kind=finding scope=plan id=phase1-f17-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=open resolves=phase1-f17 out_of_scope=true -->
### phase1-f17-resolved · finding [out-of-scope] · resolves phase1-f17: (p1-r17) A failed read while an asked release is built is recorded as a lasting refusal of that release; the same on origin/main (phase 1)

origin/main has the same branch: a failed forge read there was already recorded as a refusal. This change did not cause it.

<!-- fr:journal kind=finding scope=plan id=phase1-f18-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f18 -->
### phase1-f18-resolved · finding [fixed] · resolves phase1-f18: (p1-r18) With no approvers: list the driver's page says "Approved, merges next" and shows no Need for a recorded approval the driver holds on its change fragment (phase 1)

8b8c6bfe1c, then 9281cc9993: with no list too, the page shows the driver's verdict.

<!-- fr:journal kind=finding scope=plan id=phase1-f19-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f19 -->
### phase1-f19-resolved · finding [fixed] · resolves phase1-f19: (p1-r19) One failed read in a train older than stall_hours is at once a Need to take a valid label off, without saying the next pass reads again, and it stops batch merge (phase 1)

93603a5657: a cause a later read may clear becomes a Need only once it was seen for stall_hours.

<!-- fr:journal kind=finding scope=plan id=phase1-f20-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f20 -->
### phase1-f20-resolved · finding [fixed] · resolves phase1-f20: (p1-r20) The first-seen time is keyed on the full failure text, so a failure whose message changes on each read (a request id) never becomes a Need and warns on every pass (phase 1)

b296cf6585: a stable cause, not the text, keys the first-seen time and the once-only reports.

<!-- fr:journal kind=finding scope=plan id=phase1-f21-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f21 -->
### phase1-f21-resolved · finding [fixed] · resolves phase1-f21: (p1-r21) With no approvers: list the driver's page counts a recorded approval from an older fragment answer while the driver holds it because its diff cannot be read, and shows no Need (phase 1)

9281cc9993: one source decides; a table compares page and driver for every kind of verdict.

<!-- fr:journal kind=finding scope=plan id=phase1-f22-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f22 -->
### phase1-f22-resolved · finding [fixed] · resolves phase1-f22: (p1-r22) When the snapshot fails after the settle ended or recorded an approval, the board a stopping driver writes shows the previous pass's verdict, so an ended approval reads as approved (phase 1)

29972827b1, replaced by 21b49b165a: the settle drops the told verdict of each entry it wrote an approval event for.

<!-- fr:journal kind=finding scope=plan id=phase1-f23-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f23 -->
### phase1-f23-resolved · finding [fixed] · resolves phase1-f23: (p1-r23) docs/merge-protection.md:580-582 still says the driver's pages use the diffs of the last pass and do not count an approval in a repo that pass did not read (phase 1)

29972827b1: the paragraph says the pages show the driver's last decision.

<!-- fr:journal kind=finding scope=plan id=phase1-f24-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f24 -->
### phase1-f24-resolved · finding [fixed] · resolves phase1-f24: (p1-r24) After a pass that fails past its settle, the stopped driver's board shows a label the driver refused or holds as ready, because _untell drops every verdict of the repos read and not only those the settle changed (phase 1)

21b49b165a: only what the settle changed is dropped.

<!-- fr:journal kind=finding scope=plan id=phase1-f25-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f25 -->
### phase1-f25-resolved · finding [fixed] · resolves phase1-f25: (p1-r25) A failed pass followed by a good pass that skips the repo loses when a cause was first seen, so the Need for a stuck train starts counting again (phase 1)

21b49b165a: nothing else is dropped, so the first-seen time stays.

<!-- fr:journal kind=finding scope=plan id=phase1-f26-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f26 -->
### phase1-f26-resolved · finding [fixed] · resolves phase1-f26: (p1-r26) When a pass approves a preapproved batch PR, _tell writes back the refusal judged before that approval, so the driver's pages ask the operator to redo a label on an approved PR and the new docs sentence is false there (phase 1)

1b4a827e22: a verdict judged before the pass approved the entry itself is not told.

<!-- fr:journal kind=finding scope=plan id=phase1-f27-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f27 -->
### phase1-f27-resolved · finding [fixed] · resolves phase1-f27: (p1-r27) The approval digest does not bind which fragment the release picks, so a chmod, an edit and revert, or a swap after approval changes the release with no void (phase 1)

b64207431a: a candidate counts only when its content changed since the previous merge, and the digest binds path, content and pick order.

<!-- fr:journal kind=finding scope=plan id=phase1-f28-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f28 -->
### phase1-f28-resolved · finding [fixed] · resolves phase1-f28: (p1-r28) A PR landed in a slot with no release is read at its landing push, so a fragment pushed after the pass's fetch enters the next release unapproved (phase 1)

fd114e1012: a slot with no release is compared at a freshly fetched fr just before its landing push.

<!-- fr:journal kind=finding scope=plan id=phase1-f29-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f29 -->
### phase1-f29-resolved · finding [fixed] · resolves phase1-f29: (p1-r29) The 500-page limit (check and both clients), the board's words for a fragment void and the unread-placement hold can be removed with the related tests green (phase 1)

ecf59a5e6e: a test for each, seen failing with the reviewer's mutation.

<!-- fr:journal kind=finding scope=plan id=phase1-f30-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f30 -->
### phase1-f30-resolved · finding [fixed] · resolves phase1-f30: (p1-r30) With a driver one release behind, a same-bump edit after the merge is published in the notes, because the check compares only the number (phase 1)

48220e0b95: the check refuses a tip whose notes hold a summary of no fragment it read.

<!-- fr:journal kind=finding scope=plan id=phase1-f31-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f31 -->
### phase1-f31-resolved · finding [fixed] · resolves phase1-f31: (p1-r31) The driver discards the program's reason, so a left-out PR and the upgrade remedy never reach the operator from it (phase 1)

a9fd46eee1: the program's notes have a key of their own; the driver says each once and the check's issue holds them.

<!-- fr:journal kind=finding scope=plan id=phase1-f32-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f32 -->
### phase1-f32-resolved · finding [fixed] · resolves phase1-f32: (p1-r32) A slow driver clock makes the check reverse the order of two PRs of one head, so the driver and the check can disagree and the release goes untagged (phase 1)

b6265119a3: two merges of one head are ordered by their landing commits when both are known.

<!-- fr:journal kind=finding scope=plan id=phase1-f33-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=open resolves=phase1-f33 out_of_scope=true -->
### phase1-f33-resolved · finding [out-of-scope] · resolves phase1-f33: (p1-r33) A previous PR closed unmerged and shipped before the last final is not seen, so a reused branch counts its fragment again; same on origin/main (phase 1)

origin/main has the same filter and the same result: a previous PR closed unmerged before the last final is not seen. This change did not cause it.

<!-- fr:journal kind=finding scope=plan id=phase1-f34-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f34 -->
### phase1-f34-resolved · finding [fixed] · resolves phase1-f34: (p1-r34) A tip refused only for its notes uses up its number, so the program cannot make the correct release of that number: no later train is built, while the check's issue says the driver recovers on its next pass (phase 1)

9864ab483d: a refused release is made again with its number, as a commit that changes no file.

<!-- fr:journal kind=finding scope=plan id=phase1-f35-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f35 -->
### phase1-f35-resolved · finding [fixed] · resolves phase1-f35: (p1-r35) The named command does nothing once a PR train is open: the unbuildable train is retried every pass and the asked release is never formed, so p1-r34 is not closed (phase 1)

9864ab483d: the open train can be built, so it lands and carries the release.

<!-- fr:journal kind=finding scope=plan id=phase1-f36-resolved created=2026-12-27T18:12:01+00:00 phase=1 state=fixed resolves=phase1-f36 -->
### phase1-f36-resolved · finding [fixed] · resolves phase1-f36: (p1-r36) The refusal names a number without reading the gates or the tags: while a gate waits (or, for an RC, when that tag exists) the program refuses the named command, though the queue recovers by itself (phase 1)

9864ab483d: the refusal names no number; the program picks it from the tags and gates.

<!-- fr:journal kind=finding scope=plan id=phase1-f9-resolved-2 created=2026-12-27T18:12:50+00:00 phase=1 state=open resolves=phase1-f9 tracked_by=https://github.com/derio-net/super-fr/issues/2280 answered_by=operator -->
### phase1-f9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2280] · resolves phase1-f9: (p1-r9) Under the REST client a fork's merged PR gives no fragment in the driver but counts in the check; the same on origin/main (phase 1)

Handed off by the operator as https://github.com/derio-net/super-fr/issues/2280.

<!-- fr:journal kind=finding scope=plan id=phase1-f17-resolved-2 created=2026-12-27T18:12:52+00:00 phase=1 state=open resolves=phase1-f17 tracked_by=https://github.com/derio-net/super-fr/issues/2280 answered_by=operator -->
### phase1-f17-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2280] · resolves phase1-f17: (p1-r17) A failed read while an asked release is built is recorded as a lasting refusal of that release; the same on origin/main (phase 1)

Handed off by the operator as https://github.com/derio-net/super-fr/issues/2280.

<!-- fr:journal kind=finding scope=plan id=phase1-f33-resolved-2 created=2026-12-27T18:12:54+00:00 phase=1 state=open resolves=phase1-f33 tracked_by=https://github.com/derio-net/super-fr/issues/2280 answered_by=operator -->
### phase1-f33-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2280] · resolves phase1-f33: (p1-r33) A previous PR closed unmerged and shipped before the last final is not seen, so a reused branch counts its fragment again; same on origin/main (phase 1)

Handed off by the operator as https://github.com/derio-net/super-fr/issues/2280.

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f1 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f1 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r1) herdr-control-sessions.md:333 (stamped "still true"), AGENTS.md:342 and the fr-triage SKILL.md:101 still say judgements schema 19; writers stamp 20

herdr-control-sessions.md:333 (stamped "still true"), AGENTS.md:342 and the fr-triage SKILL.md:101 still say judgements schema 19; writers stamp 20

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f2 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f2 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r2) The pages say a changed fragment voids an approval, but not that under --preapproved the driver approves the changed fragment again by itself (fr-writer-trust.md:204, fr-wave-driver.md:481)

The pages say a changed fragment voids an approval, but not that under --preapproved the driver approves the changed fragment again by itself (fr-writer-trust.md:204, fr-wave-driver.md:481)

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f3 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f3 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r3) fr-writer-trust.md:198 and AGENTS.md:1161 say the driver reports that its fr is too old; only an older driver triages that note and its parse_answer ignores `notes`, so it is never said

fr-writer-trust.md:198 and AGENTS.md:1161 say the driver reports that its fr is too old; only an older driver triages that note and its parse_answer ignores `notes`, so it is never said

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f4 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f4 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r4) fr-writer-trust.md:212 says every landing push rechecks the fragment; that happens only under queue.release: train, and "What stays open" omits that and the no-release window

fr-writer-trust.md:212 says every landing push rechecks the fragment; that happens only under queue.release: train, and "What stays open" omits that and the no-release window

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f5 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f5 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r5) fr-writer-trust.md:197 promises a refused release comes again "with the same number"; the program picks it again from tags, gates and fragments

fr-writer-trust.md:197 promises a refused release comes again "with the same number"; the program picks it again from tags, gates and fragments

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f6 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f6 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r6) fr-wave-driver.md:159 says one void comment per head; a fragment void is said once per voided approval, so one head can get several

fr-wave-driver.md:159 says one void comment per head; a fragment void is said once per voided approval, so one head can get several

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f7 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f7 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r7) fr-triage.md:548 says only a repo with an approvers: list has the "could not tell" answer; the driver's pages now give it in every repo

fr-triage.md:548 says only a repo with an approvers: list has the "could not tell" answer; the driver's pages now give it in every repo

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f8 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f8 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r8) fr-triage.md:544-552 does not say a drawn page reads no change fragment, so it shows "merges next" for a label the driver refused or holds

fr-triage.md:544-552 does not say a drawn page reads no change fragment, so it shows "merges next" for a label the driver refused or holds

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f9 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f9 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r9) fr-triage.md:411 still says an approval holds while the PR's own diff stays the same; under quiet its change fragment must too

fr-triage.md:411 still says an approval holds while the PR's own diff stays the same; under quiet its change fragment must too

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f10 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f10 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r10) fr-wave-driver.md:202 says each PR's fragment is read where the push log puts its merge; the train's own PRs are read at the release's fr commit

fr-wave-driver.md:202 says each PR's fragment is read where the push log puts its merge; the train's own PRs are read at the release's fr commit

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f11 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f11 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r11) fr-wave-driver.md:209 omits the new causes that build no slot: a merged PR that cannot be placed on fr, an unread fragment, an approval with no digest

fr-wave-driver.md:209 omits the new causes that build no slot: a merged PR that cannot be placed on fr, an unread fragment, an approval with no digest

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f12 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f12 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r12) fr-wave-driver.md:222 and AGENTS.md:1198 say a slot with no release is rebuilt when one is owed; a train that carries none on purpose is asked about fragments only

fr-wave-driver.md:222 and AGENTS.md:1198 say a slot with no release is rebuilt when one is owed; a train that carries none on purpose is asked about fragments only

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f13 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f13 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r13) merge-protection.md:461 lists all conditions for a tag without the notes check and the placing of PRs by fr's push log, and :486 omits fr release fragments

merge-protection.md:461 lists all conditions for a tag without the notes check and the placing of PRs by fr's push log, and :486 omits fr release fragments

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f14 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f14 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r14) fr-writer-trust.md:193 and AGENTS.md:1160 say the file changed last is read; the old layout's file is taken first whenever it counts

fr-writer-trust.md:193 and AGENTS.md:1160 say the file changed last is read; the old layout's file is taken first whenever it counts

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f15 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f15 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r15) fr-writer-trust.md:223 says fr's ruleset forbids a rewrite, but the same page calls that ruleset a proposal that needs separate adoption

fr-writer-trust.md:223 says fr's ruleset forbids a rewrite, but the same page calls that ruleset a proposal that needs separate adoption

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f16 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f16 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r16) fr-wave-driver.md:354 omits the unread diff or fragment from `waiting` in repos with no list, and AGENTS.md:1169 omits that `fragments` is None under stealth

fr-wave-driver.md:354 omits the unread diff or fragment from `waiting` in repos with no list, and AGENTS.md:1169 omits that `fragments` is None under stealth

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f17 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f17 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r17) fr-writer-trust.md covers: names none of the new code it describes (release_fragments, pushlog, release_reader, approved_fragment, release_check), so later changes owe it no review

fr-writer-trust.md covers: names none of the new code it describes (release_fragments, pushlog, release_reader, approved_fragment, release_check), so later changes owe it no review

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f18 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f18 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r18) fr-wave-driver.md:215 says the board shows a build refused for stall_hours as a Need; the time is in the driver's memory, so a restart counts again, --once and the cloud driver never show it, nor does a page you draw

fr-wave-driver.md:215 says the board shows a build refused for stall_hours as a Need; the time is in the driver's memory, so a restart counts again, --once and the cloud driver never show it, nor does a page you draw

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f19 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f19 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r19) fr-writer-trust.md does not say that when the log does not reach the previous merge from a head, the release is still made and the fragment is compared with the oldest known commit, which can leave a new one out

fr-writer-trust.md does not say that when the log does not reach the previous merge from a head, the release is still made and the fragment is compared with the oldest known commit, which can leave a new one out

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f20 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f20 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r20) fr-exit-gates.md:281 (stamped "still true") says an unknown gate state can give a release candidate; under quiet a PR that cannot be read now builds no slot

fr-exit-gates.md:281 (stamped "still true") says an unknown gate state can give a release candidate; under quiet a PR that cannot be read now builds no slot

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f21 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f21 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r21) fr-triage SKILL.md:102 and its two copies still bind an approval to the diff alone, limit an unread `waiting` to repos with an approvers: list, and omit the fragment under --preapproved

fr-triage SKILL.md:102 and its two copies still bind an approval to the diff alone, limit an unread `waiting` to repos with an approvers: list, and omit the fragment under --preapproved

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f22 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f22 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r22) fr-wave-driver.md:255 and fr-exit-gates.md:294 omit that a failed read of the release facts, now also one unread PR under quiet, refuses and drops any asked release number

fr-wave-driver.md:255 and fr-exit-gates.md:294 omit that a failed read of the release facts, now also one unread PR under quiet, refuses and drops any asked release number

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f23 created=2026-12-27T21:23:11+00:00 state=open review_scope=out -->
### lensfix-docs-accuracy-f23 · finding [open] (reviewer: out of scope) · (l-docs-accuracy-r23) merge-protection.md:446 says the release commit goes on the last slot of a train; every slot gets one (older than this branch)

merge-protection.md:446 says the release commit goes on the last slot of a train; every slot gets one (older than this branch)

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f24 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f24 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r24) fr-exit-gates.md:297 says an asked final is dropped whenever the gate state cannot be read; under quiet an unread pull request now leaves the ask standing (queue_exec.py:2523)

fr-exit-gates.md:297 says an asked final is dropped whenever the gate state cannot be read; under quiet an unread pull request now leaves the ask standing (queue_exec.py:2523)

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f25 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f25 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r25) fr-wave-driver.md:261 says an ask stands when the driver cannot read what the release is made from; an unread label or gate state still makes the program refuse an asked final and ends the ask, and the page does not say that no new pull request train starts while an ask stands

fr-wave-driver.md:261 says an ask stands when the driver cannot read what the release is made from; an unread label or gate state still makes the program refuse an asked final and ends the ask, and the page does not say that no new pull request train starts while an ask stands

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f26 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f26 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r26) fr-wave-driver.md:215 counts queue.stall_hours from the last build that went through; the code counts from the first refusal since then, and a pass that tries no build clears it

fr-wave-driver.md:215 counts queue.stall_hours from the last build that went through; the code counts from the first refusal since then, and a pass that tries no build clears it

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f27 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f27 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r27) fr-exit-gates.md:298 and fr-wave-driver.md:262 say nothing is made and the ask stands while a gate's state is unread; an asked release candidate is still made then (release_program.py _asked returns rc before the gate check)

fr-exit-gates.md:298 and fr-wave-driver.md:262 say nothing is made and the ask stands while a gate's state is unread; an asked release candidate is still made then (release_program.py _asked returns rc before the gate check)

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f28 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f28 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r28) fr-wave-driver.md:217 says the build Need's time starts again after a pass that has nothing to build; wave_driver_execute.py:321 now keeps it while a queued pull request's approval is unread

fr-wave-driver.md:217 says the build Need's time starts again after a pass that has nothing to build; wave_driver_execute.py:321 now keeps it while a queued pull request's approval is unread

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f29 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f29 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r29) fr-wave-driver.md now says no new train of pull requests starts while an ask stands; when the asked release is blocked after two red trains the ask still stands and pull request trains do start (wave_queue.py:1121)

fr-wave-driver.md now says no new train of pull requests starts while an ask stands; when the asked release is blocked after two red trains the ask still stands and pull request trains do start (wave_queue.py:1121)

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f30 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-docs-accuracy-f30 · finding [open] (reviewer: in scope) · (l-docs-accuracy-r30) fr-wave-driver.md: the new sentence "It runs on while the open train waits" sits between "The time starts again after a restart" and "So --once and the cloud driver never show it", so the page gives the wrong reason; move it after "A page that you draw does not show it either"

fr-wave-driver.md: the new sentence "It runs on while the open train waits" sits between "The time starts again after a restart" and "So --once and the cloud driver never show it", so the page gives the wrong reason; move it after "A page that you draw does not show it either"

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f1 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f1 · finding [open] (reviewer: in scope) · (l-errors-r1) A repeated page or an empty answer of the push log is taken for a log that is really cut, so a reviewed fragment is dropped with a false reason, or the operator is told to tag by hand or that no later pass can tell

A repeated page or an empty answer of the push log is taken for a log that is really cut, so a reviewed fragment is dropped with a false reason, or the operator is told to tag by hand or that no later pass can tell

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f2 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f2 · finding [open] (reviewer: in scope) · (l-errors-r2) load_released files a listed fragment or feature.yaml that git cannot read under `missing`, which nobody reports, so the release goes on without it

load_released files a listed fragment or feature.yaml that git cannot read under `missing`, which nobody reports, so the release goes on without it

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f3 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f3 · finding [open] (reviewer: in scope) · (l-errors-r3) A failed pr_view of a merged or slot PR leaves its fragment out of the release and the slot is still built, with only the gate state marked unknown

A failed pr_view of a merged or slot PR leaves its fragment out of the release and the slot is still built, with only the gate state marked unknown

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f4 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f4 · finding [open] (reviewer: in scope) · (l-errors-r4) A slot refused because fr cannot be placed is only a "not built" line on each pass, never a Need, though the way out is a tag the operator must set by hand

A slot refused because fr cannot be placed is only a "not built" line on each pass, never a Need, though the way out is a tag the operator must set by hand

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f5 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f5 · finding [open] (reviewer: in scope) · (l-errors-r5) A fragment that is not UTF-8 passes the approval and R11, then crashes the release program with a cut traceback that names no PR, file or cause

A fragment that is not UTF-8 passes the approval and R11, then crashes the release program with a cut traceback that names no PR, file or cause

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f6 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f6 · finding [open] (reviewer: in scope) · (l-errors-r6) Under quiet a failed read of a commit's PR falls back to the number in its subject, so another PR's fragment replaces the reviewed one and the slot is still built

Under quiet a failed read of a commit's PR falls back to the number in its subject, so another PR's fragment replaces the reviewed one and the slot is still built

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f7 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f7 · finding [open] (reviewer: in scope) · (l-errors-r7) A refusal is kept and ages while the queue is held, so the Need says a build tried once has been refused for hours and is tried on each pass

A refusal is kept and ages while the queue is held, so the Need says a build tried once has been refused for hours and is tried on each pass

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f8 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f8 · finding [open] (reviewer: in scope) · (l-errors-r8) One failed forge or push-log read durably refuses the release the operator asked for and tells them to ask for another number

One failed forge or push-log read durably refuses the release the operator asked for and tells them to ask for another number

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f9 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f9 · finding [open] (reviewer: in scope) · (l-errors-r9) Any other passing fault restarts the clock of a lasting build refusal, so its Need may never come

Any other passing fault restarts the clock of a lasting build refusal, so its Need may never come

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f10 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f10 · finding [open] (reviewer: in scope) · (l-errors-r10) A failed gate read (labels, ops-pre pass, typed obligations) still durably refuses an asked final, because the program answers "the gate state cannot be read" and that counts as its own refusal

A failed gate read (labels, ops-pre pass, typed obligations) still durably refuses an asked final, because the program answers "the gate state cannot be read" and that counts as its own refusal

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f11 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f11 · finding [open] (reviewer: in scope) · (l-errors-r11) A pass whose train waits on an unread approval or change fragment drops the kept refusal, so the clock of a lasting build refusal starts again and its Need may never come

A pass whose train waits on an unread approval or change fragment drops the kept refusal, so the clock of a lasting build refusal starts again and its Need may never come

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f12 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-errors-f12 · finding [open] (reviewer: in scope) · (l-errors-r12) Two docs pages say nothing is made while a gate's state cannot be read, but an asked release candidate is still built and can land; only an asked final waits

Two docs pages say nothing is made while a gate's state cannot be read, but an asked release candidate is still built and can land; only an asked final waits

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f1 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-security-f1 · finding [open] (reviewer: in scope) · (l-security-r1) An unread fragment's reason prints raw file names from fr, so a non-UTF-8 directory name crashes the driver's settle pass with UnicodeEncodeError and an ESC in a name reaches the operator's terminal

An unread fragment's reason prints raw file names from fr, so a non-UTF-8 directory name crashes the driver's settle pass with UnicodeEncodeError and an ESC in a name reaches the operator's terminal

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f2 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-security-f2 · finding [open] (reviewer: in scope) · (l-security-r2) The copied feature.yaml reader runs a quadratic regex inside the driver with no time limit (85.6 s for one 256 KiB line) and checks the size limit only after loading the blob, so one push to fr stalls every pass

The copied feature.yaml reader runs a quadratic regex inside the driver with no time limit (85.6 s for one 256 KiB line) and checks the size limit only after loading the blob, so one push to fr stalls every pass

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f3 created=2026-12-27T21:23:11+00:00 state=open review_scope=out -->
### lensfix-security-f3 · finding [open] (reviewer: out of scope) · (l-security-r3) scripts/changes.py decodes git's listing as strict UTF-8, so one non-UTF-8 path under features/ ends the release program and the check in an uncaught UnicodeDecodeError; the same at the base commit

scripts/changes.py decodes git's listing as strict UTF-8, so one non-UTF-8 path under features/ ends the release program and the check in an uncaught UnicodeDecodeError; the same at the base commit

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f4 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-security-f4 · finding [open] (reviewer: in scope) · (l-security-r4) The hold's reason deletes control and bidi characters from a planted file's name, so a directory `a<U+0001>` is named as the approved `a/change.yaml` and the operator is told to remove the reviewed fragment, which does not end the hold

The hold's reason deletes control and bidi characters from a planted file's name, so a directory `a<U+0001>` is named as the approved `a/change.yaml` and the operator is told to remove the reviewed fragment, which does not end the hold

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f5 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-security-f5 · finding [open] (reviewer: in scope) · (l-security-r5) The r4 fix escapes only characters Python calls non-printable, so a planted directory `a<U+FE0F>` (also U+034F, U+E0100, U+3164) still prints as the approved `a/change.yaml` and the operator is told to remove what looks like the reviewed fragment

The r4 fix escapes only characters Python calls non-printable, so a planted directory `a<U+FE0F>` (also U+034F, U+E0100, U+3164) still prints as the approved `a/change.yaml` and the operator is told to remove what looks like the reviewed fragment

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f6 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-security-f6 · finding [open] (reviewer: in scope) · (l-security-r6) The `_shown` docstring in approved_fragment.py still says a path is made safe by `plain`, but this commit moved the callers to `plain_path` because `plain` lets look-alike names through; a new message written by it would bring r5 back (P3, docstring only)

The `_shown` docstring in approved_fragment.py still says a path is made safe by `plain`, but this commit moved the callers to `plain_path` because `plain` lets look-alike names through; a new message written by it would bring r5 back (P3, docstring only)

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f1 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f1 · finding [open] (reviewer: in scope) · (l-tests-r1) No test runs the real fragment_reader that holds a slot to its approved fragment (R11): every test replaces it, so one that never reads anything passes

No test runs the real fragment_reader that holds a slot to its approved fragment (R11): every test replaces it, so one that never reads anything passes

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f2 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f2 · finding [open] (reviewer: in scope) · (l-tests-r2) No test covers a git failure while placing a PR: a failed first_release read can drop the cap silently, and PlaceGitError can escape the build's handling

No test covers a git failure while placing a PR: a failed first_release read can drop the cap silently, and PlaceGitError can escape the build's handling

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f3 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f3 · finding [open] (reviewer: in scope) · (l-tests-r3) No test holds an operator entry's digest pin or fragment void to dry_run, so a run without --yes could write the record, remove the label and comment

No test holds an operator entry's digest pin or fragment void to dry_run, so a run without --yes could write the record, remove the label and comment

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f4 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f4 · finding [open] (reviewer: in scope) · (l-tests-r4) _release_changed is untested for a train retested without its release (R53) and for an entry whose PR cannot be read, so either could end the train

_release_changed is untested for a train retested without its release (R53) and for an entry whose PR cannot be read, so either could end the train

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f5 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f5 · finding [open] (reviewer: in scope) · (l-tests-r5) No test covers a git or disk error while the release is made again at landing, so a passing failure could end a tested train instead of waiting

No test covers a git or disk error while the release is made again at landing, so a passing failure could end a tested train instead of waiting

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f6 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f6 · finding [open] (reviewer: in scope) · (l-tests-r6) No test gives the check before the tag an invalid fragment, so its refusal could become a traceback with no issue filed

No test gives the check before the tag an invalid fragment, so its refusal could become a traceback with no issue filed

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f7 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f7 · finding [open] (reviewer: in scope) · (l-tests-r7) The check's page size for fr's push log is not pinned to the clients' 100, so it could reach less far back than the driver

The check's page size for fr's push log is not pinned to the clients' 100, so it could reach less far back than the driver

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f8 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f8 · finding [open] (reviewer: in scope) · (l-tests-r8) Five approval branches are unpinned: the head a digest pin keeps, the Need's words for a live fragment Void, no reader under stealth, an entry digest's repo and scope, and the fragment in a listed preapproval

Five approval branches are unpinned: the head a digest pin keeps, the Need's words for a live fragment Void, no reader under stealth, an entry digest's repo and scope, and the fragment in a listed preapproval

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f9 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f9 · finding [open] (reviewer: in scope) · (l-tests-r9) No test asks one release reader twice after a feature file git cannot read, so a failed read kept as "no claim" would give the next PR the digest none and void its approval

No test asks one release reader twice after a feature file git cannot read, so a failed read kept as "no claim" would give the next PR the digest none and void its approval

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f10 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f10 · finding [open] (reviewer: in scope) · (l-tests-r10) No test holds the release script's messages to a printable file name, so a name any writer of fr chose could end the driver's pass or put control characters in the terminal and the check's issue

No test holds the release script's messages to a printable file name, so a name any writer of fr chose could end the driver's pass or put control characters in the terminal and the check's issue

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f11 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f11 · finding [open] (reviewer: in scope) · (l-tests-r11) A failed label or gate read reaches the release program as an unknown gate state, its refusal is recorded as its own answer, and one HTTP 502 ends an asked final release; the new test covers only failures that raise

A failed label or gate read reaches the release program as an unknown gate state, its refusal is recorded as its own answer, and one HTTP 502 ends an asked final release; the new test covers only failures that raise

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f12 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f12 · finding [open] (reviewer: in scope) · (l-tests-r12) No test runs a driver pass whose executor had nothing to build, so an old refusal kept through an idle queue would raise a Need with an old cause and date on the next train

No test runs a driver pass whose executor had nothing to build, so an old refusal kept through an idle queue would raise a Need with an old cause and date on the next train

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f13 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f13 · finding [open] (reviewer: in scope) · (l-tests-r13) No test has the release program answer none for an asked number, so an ask that never ends and holds every pull request train would go unseen

No test has the release program answer none for an asked number, so an ask that never ends and holds every pull request train would go unseen

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f14 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f14 · finding [open] (reviewer: in scope) · (l-tests-r14) No test has the program refuse a release-only train nobody asked for, so recording it as a refused ask, which raises a ValidationError out of the driver's pass, would go unseen

No test has the program refuse a release-only train nobody asked for, so recording it as a refused ask, which raises a ValidationError out of the driver's pass, would go unseen

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f15 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f15 · finding [open] (reviewer: in scope) · (l-tests-r15) A PR outside the train whose approval cannot be read keeps an old build refusal through an idle queue, so the next train raises a Need at once with the old cause, against the docs; the new test sets unread by hand and cannot tell the two apart

A PR outside the train whose approval cannot be read keeps an old build refusal through an idle queue, so the next train raises a Need at once with the old cause, against the docs; the new test sets unread by hand and cannot tell the two apart

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f16 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f16 · finding [open] (reviewer: in scope) · (l-tests-r16) No test gives scripts/changes.py a printable non-ASCII file name, so undoing this commit's change to _named, which lets a planted path look like the approved one in a release refusal, goes unseen

No test gives scripts/changes.py a printable non-ASCII file name, so undoing this commit's change to _named, which lets a planted path look like the approved one in a release refusal, goes unseen

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f17 created=2026-12-27T21:23:11+00:00 state=open review_scope=in -->
### lensfix-tests-f17 · finding [open] (reviewer: in scope) · (l-tests-r17) fr-wave-driver.md now says no new train of pull requests starts while an ask stands, but an asked release blocked after two red trains keeps its ask and pull request trains do start; no test covers an ask together with a block

fr-wave-driver.md now says no new train of pull requests starts while an ask stands, but an asked release blocked after two red trains keeps its ask and pull request trains do start; no test covers an ask together with a block

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-27T21:23:11+00:00 -->
### lens-review · review · The whole diff through four lenses, six rounds

Security, errors, tests and docs accuracy, each by a reviewer new to the code. The first round read the whole diff; each later one read the fixes since and what they touch, because a ticket ends when code changes. The last four reviewed 34270eba3c and raised none. Every finding was fixed, the two out-of-scope ones (l-security-r3, l-docs-accuracy-r23) included, since they were on the same lines. Each is journaled as lensfix-<lens>-f<k> with the reviewer's own id in its title: the reviews that returned them ran under earlier tickets.

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f1-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f1 -->
### lensfix-docs-accuracy-f1-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f1: (l-docs-accuracy-r1) herdr-control-sessions.md:333 (stamped "still true"), AGENTS.md:342 and the fr-triage SKILL.md:101 still say judgements schema 19; writers stamp 20

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f2-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f2 -->
### lensfix-docs-accuracy-f2-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f2: (l-docs-accuracy-r2) The pages say a changed fragment voids an approval, but not that under --preapproved the driver approves the changed fragment again by itself (fr-writer-trust.md:204, fr-wave-driver.md:481)

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f3-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f3 -->
### lensfix-docs-accuracy-f3-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f3: (l-docs-accuracy-r3) fr-writer-trust.md:198 and AGENTS.md:1161 say the driver reports that its fr is too old; only an older driver triages that note and its parse_answer ignores `notes`, so it is never said

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f4-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f4 -->
### lensfix-docs-accuracy-f4-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f4: (l-docs-accuracy-r4) fr-writer-trust.md:212 says every landing push rechecks the fragment; that happens only under queue.release: train, and "What stays open" omits that and the no-release window

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f5-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f5 -->
### lensfix-docs-accuracy-f5-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f5: (l-docs-accuracy-r5) fr-writer-trust.md:197 promises a refused release comes again "with the same number"; the program picks it again from tags, gates and fragments

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f6-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f6 -->
### lensfix-docs-accuracy-f6-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f6: (l-docs-accuracy-r6) fr-wave-driver.md:159 says one void comment per head; a fragment void is said once per voided approval, so one head can get several

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f7-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f7 -->
### lensfix-docs-accuracy-f7-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f7: (l-docs-accuracy-r7) fr-triage.md:548 says only a repo with an approvers: list has the "could not tell" answer; the driver's pages now give it in every repo

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f8-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f8 -->
### lensfix-docs-accuracy-f8-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f8: (l-docs-accuracy-r8) fr-triage.md:544-552 does not say a drawn page reads no change fragment, so it shows "merges next" for a label the driver refused or holds

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f9-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f9 -->
### lensfix-docs-accuracy-f9-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f9: (l-docs-accuracy-r9) fr-triage.md:411 still says an approval holds while the PR's own diff stays the same; under quiet its change fragment must too

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f10-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f10 -->
### lensfix-docs-accuracy-f10-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f10: (l-docs-accuracy-r10) fr-wave-driver.md:202 says each PR's fragment is read where the push log puts its merge; the train's own PRs are read at the release's fr commit

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f11-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f11 -->
### lensfix-docs-accuracy-f11-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f11: (l-docs-accuracy-r11) fr-wave-driver.md:209 omits the new causes that build no slot: a merged PR that cannot be placed on fr, an unread fragment, an approval with no digest

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f12-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f12 -->
### lensfix-docs-accuracy-f12-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f12: (l-docs-accuracy-r12) fr-wave-driver.md:222 and AGENTS.md:1198 say a slot with no release is rebuilt when one is owed; a train that carries none on purpose is asked about fragments only

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f13-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f13 -->
### lensfix-docs-accuracy-f13-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f13: (l-docs-accuracy-r13) merge-protection.md:461 lists all conditions for a tag without the notes check and the placing of PRs by fr's push log, and :486 omits fr release fragments

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f14-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f14 -->
### lensfix-docs-accuracy-f14-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f14: (l-docs-accuracy-r14) fr-writer-trust.md:193 and AGENTS.md:1160 say the file changed last is read; the old layout's file is taken first whenever it counts

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f15-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f15 -->
### lensfix-docs-accuracy-f15-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f15: (l-docs-accuracy-r15) fr-writer-trust.md:223 says fr's ruleset forbids a rewrite, but the same page calls that ruleset a proposal that needs separate adoption

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f16-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f16 -->
### lensfix-docs-accuracy-f16-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f16: (l-docs-accuracy-r16) fr-wave-driver.md:354 omits the unread diff or fragment from `waiting` in repos with no list, and AGENTS.md:1169 omits that `fragments` is None under stealth

4340393224

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f17-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f17 -->
### lensfix-docs-accuracy-f17-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f17: (l-docs-accuracy-r17) fr-writer-trust.md covers: names none of the new code it describes (release_fragments, pushlog, release_reader, approved_fragment, release_check), so later changes owe it no review

4340393224 and 1949443d25

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f18-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f18 -->
### lensfix-docs-accuracy-f18-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f18: (l-docs-accuracy-r18) fr-wave-driver.md:215 says the board shows a build refused for stall_hours as a Need; the time is in the driver's memory, so a restart counts again, --once and the cloud driver never show it, nor does a page you draw

dcea90c0d1

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f19-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f19 -->
### lensfix-docs-accuracy-f19-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f19: (l-docs-accuracy-r19) fr-writer-trust.md does not say that when the log does not reach the previous merge from a head, the release is still made and the fragment is compared with the oldest known commit, which can leave a new one out

dcea90c0d1

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f20-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f20 -->
### lensfix-docs-accuracy-f20-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f20: (l-docs-accuracy-r20) fr-exit-gates.md:281 (stamped "still true") says an unknown gate state can give a release candidate; under quiet a PR that cannot be read now builds no slot

dcea90c0d1

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f21-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f21 -->
### lensfix-docs-accuracy-f21-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f21: (l-docs-accuracy-r21) fr-triage SKILL.md:102 and its two copies still bind an approval to the diff alone, limit an unread `waiting` to repos with an approvers: list, and omit the fragment under --preapproved

dcea90c0d1

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f22-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f22 -->
### lensfix-docs-accuracy-f22-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f22: (l-docs-accuracy-r22) fr-wave-driver.md:255 and fr-exit-gates.md:294 omit that a failed read of the release facts, now also one unread PR under quiet, refuses and drops any asked release number

c77ab948fe (the ask stands) and dcea90c0d1

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f23-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f23 -->
### lensfix-docs-accuracy-f23-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f23: (l-docs-accuracy-r23) merge-protection.md:446 says the release commit goes on the last slot of a train; every slot gets one (older than this branch)

dcea90c0d1

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f24-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f24 -->
### lensfix-docs-accuracy-f24-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f24: (l-docs-accuracy-r24) fr-exit-gates.md:297 says an asked final is dropped whenever the gate state cannot be read; under quiet an unread pull request now leaves the ask standing (queue_exec.py:2523)

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f25-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f25 -->
### lensfix-docs-accuracy-f25-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f25: (l-docs-accuracy-r25) fr-wave-driver.md:261 says an ask stands when the driver cannot read what the release is made from; an unread label or gate state still makes the program refuse an asked final and ends the ask, and the page does not say that no new pull request train starts while an ask stands

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f26-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f26 -->
### lensfix-docs-accuracy-f26-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f26: (l-docs-accuracy-r26) fr-wave-driver.md:215 counts queue.stall_hours from the last build that went through; the code counts from the first refusal since then, and a pass that tries no build clears it

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f27-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f27 -->
### lensfix-docs-accuracy-f27-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f27: (l-docs-accuracy-r27) fr-exit-gates.md:298 and fr-wave-driver.md:262 say nothing is made and the ask stands while a gate's state is unread; an asked release candidate is still made then (release_program.py _asked returns rc before the gate check)

3ed5ff9aea

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f28-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f28 -->
### lensfix-docs-accuracy-f28-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f28: (l-docs-accuracy-r28) fr-wave-driver.md:217 says the build Need's time starts again after a pass that has nothing to build; wave_driver_execute.py:321 now keeps it while a queued pull request's approval is unread

3ed5ff9aea

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f29-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f29 -->
### lensfix-docs-accuracy-f29-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f29: (l-docs-accuracy-r29) fr-wave-driver.md now says no new train of pull requests starts while an ask stands; when the asked release is blocked after two red trains the ask still stands and pull request trains do start (wave_queue.py:1121)

34270eba3c

<!-- fr:journal kind=finding scope=plan id=lensfix-docs-accuracy-f30-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-docs-accuracy-f30 -->
### lensfix-docs-accuracy-f30-resolved · finding [fixed] · resolves lensfix-docs-accuracy-f30: (l-docs-accuracy-r30) fr-wave-driver.md: the new sentence "It runs on while the open train waits" sits between "The time starts again after a restart" and "So --once and the cloud driver never show it", so the page gives the wrong reason; move it after "A page that you draw does not show it either"

34270eba3c

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f1-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f1 -->
### lensfix-errors-f1-resolved · finding [fixed] · resolves lensfix-errors-f1: (l-errors-r1) A repeated page or an empty answer of the push log is taken for a log that is really cut, so a reviewed fragment is dropped with a false reason, or the operator is told to tag by hand or that no later pass can tell

d12ba30e25

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f2-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f2 -->
### lensfix-errors-f2-resolved · finding [fixed] · resolves lensfix-errors-f2: (l-errors-r2) load_released files a listed fragment or feature.yaml that git cannot read under `missing`, which nobody reports, so the release goes on without it

47d2622f7f

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f3-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f3 -->
### lensfix-errors-f3-resolved · finding [fixed] · resolves lensfix-errors-f3: (l-errors-r3) A failed pr_view of a merged or slot PR leaves its fragment out of the release and the slot is still built, with only the gate state marked unknown

835ab7de57

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f4-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f4 -->
### lensfix-errors-f4-resolved · finding [fixed] · resolves lensfix-errors-f4: (l-errors-r4) A slot refused because fr cannot be placed is only a "not built" line on each pass, never a Need, though the way out is a tag the operator must set by hand

3c10adacd8

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f5-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f5 -->
### lensfix-errors-f5-resolved · finding [fixed] · resolves lensfix-errors-f5: (l-errors-r5) A fragment that is not UTF-8 passes the approval and R11, then crashes the release program with a cut traceback that names no PR, file or cause

6328195f24

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f6-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f6 -->
### lensfix-errors-f6-resolved · finding [fixed] · resolves lensfix-errors-f6: (l-errors-r6) Under quiet a failed read of a commit's PR falls back to the number in its subject, so another PR's fragment replaces the reviewed one and the slot is still built

45a7aa23f7

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f7-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f7 -->
### lensfix-errors-f7-resolved · finding [fixed] · resolves lensfix-errors-f7: (l-errors-r7) A refusal is kept and ages while the queue is held, so the Need says a build tried once has been refused for hours and is tried on each pass

8ddaca22e7

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f8-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f8 -->
### lensfix-errors-f8-resolved · finding [fixed] · resolves lensfix-errors-f8: (l-errors-r8) One failed forge or push-log read durably refuses the release the operator asked for and tells them to ask for another number

c77ab948fe

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f9-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f9 -->
### lensfix-errors-f9-resolved · finding [fixed] · resolves lensfix-errors-f9: (l-errors-r9) Any other passing fault restarts the clock of a lasting build refusal, so its Need may never come

8ddaca22e7

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f10-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f10 -->
### lensfix-errors-f10-resolved · finding [fixed] · resolves lensfix-errors-f10: (l-errors-r10) A failed gate read (labels, ops-pre pass, typed obligations) still durably refuses an asked final, because the program answers "the gate state cannot be read" and that counts as its own refusal

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f11-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f11 -->
### lensfix-errors-f11-resolved · finding [fixed] · resolves lensfix-errors-f11: (l-errors-r11) A pass whose train waits on an unread approval or change fragment drops the kept refusal, so the clock of a lasting build refusal starts again and its Need may never come

5ce23af9a3, narrowed in 3ed5ff9aea

<!-- fr:journal kind=finding scope=plan id=lensfix-errors-f12-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-errors-f12 -->
### lensfix-errors-f12-resolved · finding [fixed] · resolves lensfix-errors-f12: (l-errors-r12) Two docs pages say nothing is made while a gate's state cannot be read, but an asked release candidate is still built and can land; only an asked final waits

3ed5ff9aea

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f1-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-security-f1 -->
### lensfix-security-f1-resolved · finding [fixed] · resolves lensfix-security-f1: (l-security-r1) An unread fragment's reason prints raw file names from fr, so a non-UTF-8 directory name crashes the driver's settle pass with UnicodeEncodeError and an ESC in a name reaches the operator's terminal

4bdf6942bd

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f2-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-security-f2 -->
### lensfix-security-f2-resolved · finding [fixed] · resolves lensfix-security-f2: (l-security-r2) The copied feature.yaml reader runs a quadratic regex inside the driver with no time limit (85.6 s for one 256 KiB line) and checks the size limit only after loading the blob, so one push to fr stalls every pass

234fd6d428

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f3-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-security-f3 -->
### lensfix-security-f3-resolved · finding [fixed] · resolves lensfix-security-f3: (l-security-r3) scripts/changes.py decodes git's listing as strict UTF-8, so one non-UTF-8 path under features/ ends the release program and the check in an uncaught UnicodeDecodeError; the same at the base commit

7f3431e334

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f4-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-security-f4 -->
### lensfix-security-f4-resolved · finding [fixed] · resolves lensfix-security-f4: (l-security-r4) The hold's reason deletes control and bidi characters from a planted file's name, so a directory `a<U+0001>` is named as the approved `a/change.yaml` and the operator is told to remove the reviewed fragment, which does not end the hold

4026476e08

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f5-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-security-f5 -->
### lensfix-security-f5-resolved · finding [fixed] · resolves lensfix-security-f5: (l-security-r5) The r4 fix escapes only characters Python calls non-printable, so a planted directory `a<U+FE0F>` (also U+034F, U+E0100, U+3164) still prints as the approved `a/change.yaml` and the operator is told to remove what looks like the reviewed fragment

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-security-f6-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-security-f6 -->
### lensfix-security-f6-resolved · finding [fixed] · resolves lensfix-security-f6: (l-security-r6) The `_shown` docstring in approved_fragment.py still says a path is made safe by `plain`, but this commit moved the callers to `plain_path` because `plain` lets look-alike names through; a new message written by it would bring r5 back (P3, docstring only)

3ed5ff9aea

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f1-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f1 -->
### lensfix-tests-f1-resolved · finding [fixed] · resolves lensfix-tests-f1: (l-tests-r1) No test runs the real fragment_reader that holds a slot to its approved fragment (R11): every test replaces it, so one that never reads anything passes

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f2-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f2 -->
### lensfix-tests-f2-resolved · finding [fixed] · resolves lensfix-tests-f2: (l-tests-r2) No test covers a git failure while placing a PR: a failed first_release read can drop the cap silently, and PlaceGitError can escape the build's handling

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f3-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f3 -->
### lensfix-tests-f3-resolved · finding [fixed] · resolves lensfix-tests-f3: (l-tests-r3) No test holds an operator entry's digest pin or fragment void to dry_run, so a run without --yes could write the record, remove the label and comment

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f4-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f4 -->
### lensfix-tests-f4-resolved · finding [fixed] · resolves lensfix-tests-f4: (l-tests-r4) _release_changed is untested for a train retested without its release (R53) and for an entry whose PR cannot be read, so either could end the train

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f5-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f5 -->
### lensfix-tests-f5-resolved · finding [fixed] · resolves lensfix-tests-f5: (l-tests-r5) No test covers a git or disk error while the release is made again at landing, so a passing failure could end a tested train instead of waiting

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f6-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f6 -->
### lensfix-tests-f6-resolved · finding [fixed] · resolves lensfix-tests-f6: (l-tests-r6) No test gives the check before the tag an invalid fragment, so its refusal could become a traceback with no issue filed

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f7-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f7 -->
### lensfix-tests-f7-resolved · finding [fixed] · resolves lensfix-tests-f7: (l-tests-r7) The check's page size for fr's push log is not pinned to the clients' 100, so it could reach less far back than the driver

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f8-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f8 -->
### lensfix-tests-f8-resolved · finding [fixed] · resolves lensfix-tests-f8: (l-tests-r8) Five approval branches are unpinned: the head a digest pin keeps, the Need's words for a live fragment Void, no reader under stealth, an entry digest's repo and scope, and the fragment in a listed preapproval

f11d0262ae

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f9-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f9 -->
### lensfix-tests-f9-resolved · finding [fixed] · resolves lensfix-tests-f9: (l-tests-r9) No test asks one release reader twice after a feature file git cannot read, so a failed read kept as "no claim" would give the next PR the digest none and void its approval

f0156f7d53

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f10-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f10 -->
### lensfix-tests-f10-resolved · finding [fixed] · resolves lensfix-tests-f10: (l-tests-r10) No test holds the release script's messages to a printable file name, so a name any writer of fr chose could end the driver's pass or put control characters in the terminal and the check's issue

f0156f7d53

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f11-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f11 -->
### lensfix-tests-f11-resolved · finding [fixed] · resolves lensfix-tests-f11: (l-tests-r11) A failed label or gate read reaches the release program as an unknown gate state, its refusal is recorded as its own answer, and one HTTP 502 ends an asked final release; the new test covers only failures that raise

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f12-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f12 -->
### lensfix-tests-f12-resolved · finding [fixed] · resolves lensfix-tests-f12: (l-tests-r12) No test runs a driver pass whose executor had nothing to build, so an old refusal kept through an idle queue would raise a Need with an old cause and date on the next train

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f13-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f13 -->
### lensfix-tests-f13-resolved · finding [fixed] · resolves lensfix-tests-f13: (l-tests-r13) No test has the release program answer none for an asked number, so an ask that never ends and holds every pull request train would go unseen

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f14-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f14 -->
### lensfix-tests-f14-resolved · finding [fixed] · resolves lensfix-tests-f14: (l-tests-r14) No test has the program refuse a release-only train nobody asked for, so recording it as a refused ask, which raises a ValidationError out of the driver's pass, would go unseen

5ce23af9a3

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f15-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f15 -->
### lensfix-tests-f15-resolved · finding [fixed] · resolves lensfix-tests-f15: (l-tests-r15) A PR outside the train whose approval cannot be read keeps an old build refusal through an idle queue, so the next train raises a Need at once with the old cause, against the docs; the new test sets unread by hand and cannot tell the two apart

3ed5ff9aea

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f16-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f16 -->
### lensfix-tests-f16-resolved · finding [fixed] · resolves lensfix-tests-f16: (l-tests-r16) No test gives scripts/changes.py a printable non-ASCII file name, so undoing this commit's change to _named, which lets a planted path look like the approved one in a release refusal, goes unseen

3ed5ff9aea

<!-- fr:journal kind=finding scope=plan id=lensfix-tests-f17-resolved created=2026-12-27T21:23:11+00:00 state=fixed resolves=lensfix-tests-f17 -->
### lensfix-tests-f17-resolved · finding [fixed] · resolves lensfix-tests-f17: (l-tests-r17) fr-wave-driver.md now says no new train of pull requests starts while an ask stands, but an asked release blocked after two red trains keeps its ask and pull request trains do start; no test covers an ask together with a block

34270eba3c
