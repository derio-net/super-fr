<!-- fr:journal-schema=5 -->
# Journal: 2026-10-03-drive-legacy-closeouts

<!-- fr:journal kind=repro scope=debug id=repro created=2026-10-03T19:11:25+00:00 -->
### repro · repro · drive --once plans a close-out for every batch merged before 5.2.0

On derio-net/super-fr with fr 5.2.0, `fr triage batch drive --once --repo derio-net/super-fr` (no --yes) prints 50 `closeout <id>: start derio-net/super-fr/run/closeout-<id>` lines and `in flight 4, merged 50, pending 3, closing 50`, and no other action. Every batch that merged before the driver existed is planned for a close-out, including batches closed out by hand (e.g. gate-ordering, archived in #874). With --yes it would open 50 runner tabs and run post_merge 50 times. Found by wave-driver Test Plan item 15.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-10-03T19:11:26+00:00 -->
### root-cause · root-cause · drive_pass owes a close-out to any landed batch without a closeout event, and the default selection is 'all' when no batch has a wave

`batch_drive.drive_pass` step 2 skips a landed batch only when it has a `CloseoutEvent`, an event type that exists only since schema 3 (5.2.0); no pre-driver batch carries one, and nothing in judgements or facts records a hand close-out. `drive` with no ids selects "batches with a wave, else all" (spec Design B), and no super-fr batch has a wave yet, so all 74 batches are selected and the 50 landed ones all owe a close-out. The board had the same defect (wave-driver ri-3) and was fixed by requiring `b.wave` in `views.needs_you`; the driver pass never got the guard, and the spec never stated it.

<!-- fr:journal kind=hypothesis scope=debug id=h-archived-signal created=2026-10-03T19:12:55+00:00 -->
### h-archived-signal · hypothesis · A merged batch is archived when none of the fr artifacts its PR added is still live on the default branch

Tested on real merges, via `git diff --name-only <merge>^1 <merge>` filtered to live artifact dirs (plans, specs, journals, runs, usage) and `git cat-file -e origin/main:<path>`: #867 (gate-ordering, closed out by hand in #874) -> every path gone; #865 (forge-honesty, owed per `fr status`) -> its debug journal LIVE; #876 (wave-driver, archived in #890) -> all 13 paths gone. Verdict: confirmed. Refinement: count only paths the PR ADDED (`--diff-filter=A`), so a PR that edits another run's live artifact (a spec amendment) does not owe a close-out forever. Needs no new forge operation: the merge commit is already read per candidate, and git runs only through gitseam.

<!-- fr:journal kind=finding scope=debug id=fix created=2026-10-03T19:26:13+00:00 state=fixed -->
### fix · finding [fixed] · Close out only waved or named batches, never an archived one

Fixed in 0da32b45. `batch_drive.drive_pass` step 2 skips a batch with no wave unless `Snapshot.named`, and any batch in `Snapshot.archived`; both before the `closing` count, so the summary and the loop's end condition no longer count legacy batches. `is_archived(added, live)`: the merge commit added at least one run artifact (live plans/specs/journals/runs/usage) and none is on `origin/<default>` — no evidence keeps the close-out owed. gitseam gains `added_paths` (`diff --diff-filter=A` against the first parent) and `exists_at`. The command snapshot applies the wave guard before any forge read. Failing tests first: `test_triage_batch_drive.py` (3 pass-level + 6 is_archived cases), `test_triage_batch_drive_cmd.py::test_a_merged_batch_with_no_wave_is_not_closed_out_unless_named` (reproduced the bug once the fixture had no waved batch) and `::test_a_named_batch_already_archived_by_hand_is_not_closed_out`, `test_triage_gitseam.py` (2, real repos). Live: the Test 15 command now prints `closing 0` (was 50); naming gate-ordering and forge-honesty plans only forge-honesty's (its journal is still live). Spec R5, Design B and Test Plan 4 amended; fr-triage skill and mirrors updated. Full suite: 8088 passed, 105 skipped.

<!-- fr:journal kind=ruled-out scope=debug id=ro-wave-guard created=2026-10-03T19:58:23+00:00 -->
### ro-wave-guard · ruled-out · The wave guard (a) is not needed and breaks no-wave repos

Independent review (Opus, read-only): on a repo with no waved batch an unnamed drive dispatches wave-less batches, merges them, then the guard skipped their close-out, so post_merge never ran and the loop ended 'done' (R2, R14). No event distinguishes a pre-driver merge from a fresh one. Measured on this repo with every batch named and only the archived check: 'closing 2' — forge-honesty and acceptance-integrity, exactly the two runs fr status lists as owed; the other 48 read as archived. Operator chose to drop (a) and keep (b). Removed in 90e6291c; spec amendments and fr-triage skill reworded; tests rewritten (wave-less merged batch is still closed out; archived hand close-out is not; a mutation disabling the archived skip fails the pass and command tests). Unnamed live plan now: closing 2. Full suite 8087 passed, 105 skipped.

<!-- fr:journal kind=review scope=debug id=review created=2026-10-03T19:58:25+00:00 -->
### review · review · Independent adversarial review: 1 medium (fixed), 4 low (filed or accepted)

Reviewer: Opus, read-only, separate context. Medium — wave guard drops close-outs of driver-dispatched wave-less batches: fixed (ro-wave-guard). Low: (2) the board keeps a 'post_merge not done' row for a waved batch closed out by hand (the board has no git, so no archived signal) — out of scope, to file; (3) an archived batch gets no event and is re-probed each pass (cost/cosmetic) — out of scope, to file; (4) the summary's closing count included wave-less merges that would never close out — resolved by removing the guard; (5) under a rebase merge added_paths sees only the last commit — conservative (a missed artifact keeps the close-out owed), no realistic false-archived flow found; accepted. Verified sound: squash and merge commits, missing/shallow merge commit, half-archived goal batches, error handling (GitError is a TriageError), plan-mode reader, tests fail without the fix.

<!-- fr:journal kind=discovery scope=debug id=count-correction created=2026-10-03T19:58:45+00:00 -->
### count-correction · discovery · Correction: 76 batches were selected, not 74

The root-cause entry says all 74 batches are selected; that figure was estimated, not counted. load_judgements on this repo's state file gives 76 batches, 50 of them merged. Nothing else in the entry depends on it.

<!-- fr:journal kind=discovery scope=debug id=closeout-filed created=2026-10-03T20:22:56+00:00 -->
### closeout-filed · discovery · Filed at close-out: #899, #900 (review lows), #901, #902 (Test Plan 17 defects)

The review entry's out-of-scope lows: board stale post_merge row for a hand-closed waved batch -> #899; archived batches re-probed every pass -> #900. Wave-driver Test Plan item 17 render defects, found alongside this fix: architecture cards clip at 400px -> #901; open PRs counted as unplaced issues -> #902. The review's rebase-merge item stays accepted (conservative); the summary-count item was resolved by dropping the wave guard.
