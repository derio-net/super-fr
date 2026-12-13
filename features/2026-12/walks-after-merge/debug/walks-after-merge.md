<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-walks-after-merge

<!-- fr:journal kind=repro scope=debug id=repro-four created=2026-12-12T21:17:15+00:00 -->
### repro-four · repro · All four symptoms of #2005 reproduce on main 8ff879329

tests/unit/test_walks_after_merge.py, written before any fix and driven through fr's own writer: 12 of 23 fail. (1) two walks recorded before the label share a base and the row reads contested after it. (2) set-status --issue after a waiting walk restates the old status, so the gate's own check and the labelled fold both lose the walk. (3) gated_rows_at reads walked=False for a pushed ledger walk. (4) a gated row in legacy.yaml: --feature <spec> writes ledger/feat__a/.../a.yaml, and the fold drops it as 'names feature a, and feat__a holds legacy'.

<!-- fr:journal kind=ruled-out scope=debug id=writer-counts-waiting created=2026-12-12T21:17:26+00:00 -->
### writer-counts-waiting · ruled-out · Ruled out: have the writer name the revision the row will have once the label lands

A debt-status amendment after a waiting walk counts at once, so either base is stale on one side of the label. The numbering itself must not depend on the label.

<!-- fr:journal kind=root-cause scope=debug id=label-dependent-history created=2026-12-12T21:17:38+00:00 -->
### label-dependent-history · root-cause · Symptoms 1 and 2: what a ledger amendment means depended on a forge label

The fold gave a withheld ledger amendment no revision, so every later base was right on only one side of the label; and the link-only form restates the status the row reads now, which is the status from before the waiting walk.

<!-- fr:journal kind=root-cause scope=debug id=driver-copy-has-no-ledger created=2026-12-12T21:17:55+00:00 -->
### driver-copy-has-no-ledger · root-cause · Symptom 3: the driver judges a copy of features/<id>/ alone

fr.triage.ledger snapshots the run's feature root into a tree laid out as placement repo. Neither ledger fragments nor the ledger's spec journal (Test Plan outcomes) enter it. The batch route also memoises by the product tip, which a walk on the placement branch never moves.

<!-- fr:journal kind=root-cause scope=debug id=reader-narrower-than-writer created=2026-12-12T21:18:13+00:00 -->
### reader-narrower-than-writer · root-cause · Symptom 4: the reader accepts fewer ledger fragments than the writer makes

fr.placement.ledger matches --feature against a feature's fragments or its specs; fr.acceptance.ledger_fold.read_ledgers matched fragments alone, so the fragment fr wrote for the row's spec was dropped.

<!-- fr:journal kind=finding scope=debug id=four-symptoms-fixed created=2026-12-12T21:32:14+00:00 state=fixed -->
### four-symptoms-fixed · finding [fixed] · The four symptoms of #2005 are fixed, each pinned by tests that failed first

tests/unit/test_walks_after_merge.py (24 tests). Live read-only check on this repo: all acceptance rows fold identically before and after (status, revision, issues), none contested; and the driver's reading of the merged run feat/quiet-cutover no longer lists its two Test Plan steps as open, whose outcomes are in the ledger.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-12T21:46:27+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A link written through another feature's ledger can make a row read walked

apply.py _Amending.move restates waiting[0]'s row whatever ledger the link goes to. With feature d's gate passed and a's not, a link through d reads the row walked with no walk and without the owner's label. Reproduced by the reviewer.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-12T21:46:40+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · The driver folds the local fr worktree, not origin/fr

triage/ledger.py uses read_space(checkout.path). A worktree one push behind hides a pushed retraction and the gate reads passable, or hides the run's own feature and the walk is ignored; the memo keeps the wrong answer. Reproduced both ways.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-12T21:46:53+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · The driver sees no ledger walk when the run's gated rows live in another feature root

The case of the only real ledger walks (feat/quiet-cutover): the pre-check compares with the run's own fragments, which are empty there, so the fold is skipped.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-12T21:47:05+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Every push to fr can cost the driver a full fold

The memo key now holds the fr tip; a full fold of this repo measured 125-141 s, and a clone with no fr worktree also leaves a 57 MB temp copy per tip.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-12T21:47:19+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Counting withheld amendments makes ledgers written with the old numbering read contested

fold.py. A withheld walk at base 0 then another change at base 0 (written by the released fr) reads contested.

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-12T21:47:32+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · later is threaded through five functions for one caller; a repeated link repeats its note

ops/holds.py gains a parameter in four functions only so a snapshot can see one ledger journal.

<!-- fr:journal kind=finding scope=debug id=d-r7 created=2026-12-12T22:11:27+00:00 state=open review_scope=in -->
### d-r7 · finding [open] (reviewer: in scope) · The folded features are chosen from the tip, so the run's own rows can vanish

An own fragment that does not parse or lost its rows at the tip, or an amender's removed there, leaves the narrowed fold, and the driver reads the gate passable. Reproduced by the reviewer.

<!-- fr:journal kind=finding scope=debug id=d-r8 created=2026-12-12T22:11:48+00:00 state=open review_scope=in -->
### d-r8 · finding [open] (reviewer: in scope) · The fallback to the frozen rows drops what it knows was recorded

When git finds no merge of the run's own feature (a squash merge), the ledger's retractions and other features' rows are ignored and the gate can read passable instead of unknown.

<!-- fr:journal kind=finding scope=debug id=d-r9 created=2026-12-12T22:12:13+00:00 state=open review_scope=in -->
### d-r9 · finding [open] (reviewer: in scope) · A memo does not see another PR's label change

After the driver passes one PR's gate, another gate that depends on that label stays held until a branch tip moves.

<!-- fr:journal kind=finding scope=debug id=d-r10 created=2026-12-12T22:12:37+00:00 state=open review_scope=in -->
### d-r10 · finding [open] (reviewer: in scope) · A link still undoes a waiting manual or ci

Only walked rows are restated by a link.

<!-- fr:journal kind=finding scope=debug id=d-r11 created=2026-12-12T22:13:06+00:00 state=open review_scope=in -->
### d-r11 · finding [open] (reviewer: in scope) · Two valid journals sharing an outcome id read unreadable once appended

Holds a gate the gate's own check passes; needs a writer that could not see the frozen journal.

<!-- fr:journal kind=finding scope=debug id=d-r12 created=2026-12-12T22:13:30+00:00 state=open review_scope=in -->
### d-r12 · finding [open] (reviewer: in scope) · The writer accepts walked when the latest walk failed, and the fold then withholds it

set-status --status walked exits 0 and the row stays as it was.

<!-- fr:journal kind=finding scope=debug id=d-r13 created=2026-12-12T22:22:48+00:00 state=open review_scope=in -->
### d-r13 · finding [open] (reviewer: in scope) · Own rows the fold does not hold vanish and the gate reads passable

Commit 8d6cdc224 dropped the rows <= owners check. When the frozen root lacks a row the pushed copy has (fr state committed after the merge, a row added later), the driver no longer lists it. Reproduced twice by the reviewer.

<!-- fr:journal kind=finding scope=debug id=d-r14 created=2026-12-12T22:23:11+00:00 state=open review_scope=in -->
### d-r14 · finding [open] (reviewer: in scope) · A link through another feature's ledger still gives walked without the owner's label

d-r1 again, for a row that already carries an older passing walk: the guard asks whether any latest walk passes, not whose claim waits. Reproduced by the reviewer.

<!-- fr:journal kind=finding scope=debug id=d-r15 created=2026-12-12T22:23:35+00:00 state=open review_scope=in -->
### d-r15 · finding [open] (reviewer: in scope) · Squash-merging repos are refused where they read fine before

The no-merge refusal fires on a substring of a row id, on an unmerged feature's amendment, and on a close-out retried after linking its tracker. Reproduced by the reviewer.

<!-- fr:journal kind=decision scope=debug id=dec-driver-additive created=2026-12-12T22:31:23+00:00 decided_by=operator -->
### dec-driver-additive · decision · The driver's fold may only add to the run's own rows, never replace them

After three review rounds each found a new fail-open in the driver's reading. The operator chose: the copy's rows stay as main reads them; the fold may re-judge a row it knows or add rows; a row it does not know stays listed, unwalked when a ledger names it. No refusal for a squash merge.

<!-- fr:journal kind=decision scope=debug id=dec-link-refuses created=2026-12-12T22:32:38+00:00 -->
### dec-link-refuses · decision · A link through another feature's ledger is refused while a claim waits

Chosen by the operator in the same question round as dec-driver-additive (fr verifies one entry per round, so this one carries no answered-by): the command stops and names the --feature whose ledger holds the waiting walk.

<!-- fr:journal kind=finding scope=debug id=d-r16 created=2026-12-12T22:44:28+00:00 state=open review_scope=in -->
### d-r16 · finding [open] (reviewer: in scope) · The fold's frozen walked replaces a worse reading in the run's own copy

Once a link or another feature names the row, a failing walk committed to the run's own root after its merge is dropped and the gate reads passable. Reproduced by the reviewer.

<!-- fr:journal kind=finding scope=debug id=d-r17 created=2026-12-12T22:44:42+00:00 state=open review_scope=out -->
### d-r17 · finding [open] (reviewer: out of scope) · A close-out that links a row another feature owns is held while the owner's walk waits

d gates a row that a owns and closes out its gate as owed: the tracker link is refused naming --feature a. After that link is made by hand, the driver does not retry d's close-out by itself, because only a's ledger changed; run fr closeout feature for d. Holds, never passes.

<!-- fr:journal kind=finding scope=debug id=d-r18 created=2026-12-12T22:44:57+00:00 state=open review_scope=in -->
### d-r18 · finding [open] (reviewer: in scope) · A merged feature matched only by text can make this run's gate unreadable

A fragment that does not parse, or names another repo, and only mentions the row id in prose is folded and raises.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-12T22:49:32+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A link written through another feature's ledger can make a row read walked

The fold never counts a ledger change to walked without a passing walk, and the link rule (d-r14) refuses the write. tests/unit/test_walks_after_merge.py::test_a_link_through_another_features_ledger_walks_nothing

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-12T22:49:43+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: The driver folds the local fr worktree, not origin/fr

The driver folds the pushed placement tip. tests/unit/test_walks_after_merge.py::test_the_driver_folds_what_was_pushed_not_the_local_worktree

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-12T22:49:54+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: The driver sees no ledger walk when the run's gated rows live in another feature root

Rows of other roots that cite the run's spec are read. tests/unit/test_walks_after_merge.py::test_the_driver_reads_a_gated_row_in_another_features_root; on the real repo both rows of feat/quiet-cutover read walked.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-12T22:50:04+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Every push to fr can cost the driver a full fold

Only the features that name a row of the spec are folded, memoised by tip: about 22 s first, 2 s after on the real repo, where the whole fold took 125-141 s.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-12T22:50:16+00:00 state=refuted resolves=d-r5 -->
### d-r5-resolved · finding [refuted] · resolves d-r5: Counting withheld amendments makes ledgers written with the old numbering read contested

No migration: super-fr is the only quiet repo and its fold shows no contested row; a contested row only holds a gate and one new amendment clears it. The reviewer agreed.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-12T22:50:28+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: later is threaded through five functions for one caller; a repeated link repeats its note

fr.ops.holds is main's version again; the ledger's outcomes are appended to the copy's journal instead.

<!-- fr:journal kind=finding scope=debug id=d-r7-resolved created=2026-12-12T22:50:41+00:00 state=fixed resolves=d-r7 -->
### d-r7-resolved · finding [fixed] · resolves d-r7: The folded features are chosen from the tip, so the run's own rows can vanish

The fold only adds to the run's own rows (operator decision dec-driver-additive), and features are chosen from every pushed version. tests/unit/test_walks_after_merge.py::test_a_tip_that_lost_the_runs_rows_hides_none_of_them

<!-- fr:journal kind=finding scope=debug id=d-r8-resolved created=2026-12-12T22:50:52+00:00 state=fixed resolves=d-r8 -->
### d-r8-resolved · finding [fixed] · resolves d-r8: The fallback to the frozen rows drops what it knows was recorded

A row the fold does not know is unwalked when a ledger or another merged feature amends it. tests/unit/test_walks_after_merge.py::test_a_ledger_the_fold_cannot_judge_leaves_the_row_unwalked

<!-- fr:journal kind=finding scope=debug id=d-r9-resolved created=2026-12-12T22:51:03+00:00 state=fixed resolves=d-r9 -->
### d-r9-resolved · finding [fixed] · resolves d-r9: A memo does not see another PR's label change

Passing a gate clears both memos. tests/unit/test_walks_after_merge.py::test_passing_a_gate_forgets_what_was_read_under_the_old_label

<!-- fr:journal kind=finding scope=debug id=d-r10-resolved created=2026-12-12T22:51:13+00:00 state=fixed resolves=d-r10 -->
### d-r10-resolved · finding [fixed] · resolves d-r10: A link still undoes a waiting manual or ci

A link restates any waiting status. tests/unit/test_walks_after_merge.py::test_a_link_keeps_a_waiting_status_that_is_no_walk

<!-- fr:journal kind=finding scope=debug id=d-r11-resolved created=2026-12-12T22:51:25+00:00 state=refuted resolves=d-r11 -->
### d-r11-resolved · finding [refuted] · resolves d-r11: Two valid journals sharing an outcome id read unreadable once appended

fr closeout outcome numbers past both journals, so it needs a writer that could not see the frozen one; the driver then holds the gate and names the duplicate id. The reviewer accepted this.

<!-- fr:journal kind=finding scope=debug id=d-r12-resolved created=2026-12-12T22:51:36+00:00 state=fixed resolves=d-r12 -->
### d-r12-resolved · finding [fixed] · resolves d-r12: The writer accepts walked when the latest walk failed, and the fold then withholds it

The writer refuses walked over a later failing walk. tests/unit/test_walks_after_merge.py::test_walked_is_refused_over_a_later_failing_walk

<!-- fr:journal kind=finding scope=debug id=d-r13-resolved created=2026-12-12T22:51:47+00:00 state=fixed resolves=d-r13 -->
### d-r13-resolved · finding [fixed] · resolves d-r13: Own rows the fold does not hold vanish and the gate reads passable

A row the fold does not know stays listed. tests/unit/test_walks_after_merge.py::test_a_row_the_frozen_root_lacks_is_still_listed

<!-- fr:journal kind=finding scope=debug id=d-r14-resolved created=2026-12-12T22:51:58+00:00 state=fixed resolves=d-r14 -->
### d-r14-resolved · finding [fixed] · resolves d-r14: A link through another feature's ledger still gives walked without the owner's label

A link is refused, naming --feature, unless its ledger speaks for the PR whose label the walk waits for. tests/unit/test_walks_after_merge.py::test_a_link_through_another_features_ledger_walks_nothing

<!-- fr:journal kind=finding scope=debug id=d-r15-resolved created=2026-12-12T22:52:09+00:00 state=fixed resolves=d-r15 -->
### d-r15-resolved · finding [fixed] · resolves d-r15: Squash-merging repos are refused where they read fine before

Nothing refuses a squash merge any more. tests/unit/test_walks_after_merge.py::test_a_squash_merged_run_keeps_its_rows_beside_another_roots

<!-- fr:journal kind=finding scope=debug id=d-r16-resolved created=2026-12-12T22:52:21+00:00 state=fixed resolves=d-r16 -->
### d-r16-resolved · finding [fixed] · resolves d-r16: The fold's frozen walked replaces a worse reading in the run's own copy

The copy's unwalked reading gives way only to a walk recorded outside the run's root. tests/unit/test_walks_after_merge.py::test_only_a_walk_recorded_elsewhere_raises_an_unwalked_row

<!-- fr:journal kind=finding scope=debug id=d-r18-resolved created=2026-12-12T22:52:32+00:00 state=fixed resolves=d-r18 -->
### d-r18-resolved · finding [fixed] · resolves d-r18: A merged feature matched only by text can make this run's gate unreadable

Features are matched by parsed ids. tests/unit/test_walks_after_merge.py::test_a_merged_fragment_that_only_mentions_the_row_blocks_nothing

<!-- fr:journal kind=finding scope=debug id=d-r19 created=2026-12-12T22:55:23+00:00 state=open review_scope=in -->
### d-r19 · finding [open] (reviewer: in scope) · Another row's equal walk, or a failing one, let the frozen walked win

The walks recorded elsewhere were one set for all rows and any outcome. Also raised by the commit security review.

<!-- fr:journal kind=finding scope=debug id=d-r20 created=2026-12-12T22:55:34+00:00 state=open review_scope=in -->
### d-r20 · finding [open] (reviewer: in scope) · A row the frozen root does not gate drops out of the gate

A later edit of the run's own root gates it; once another feature names it the fold's older origin or verify won.

<!-- fr:journal kind=finding scope=debug id=d-r21 created=2026-12-12T22:55:45+00:00 state=open review_scope=out -->
### d-r21 · finding [open] (reviewer: out of scope) · A frozen walked row deleted at the run's tip is listed and passes once a ledger names it

Main lists no row there and plans no pass.

<!-- fr:journal kind=finding scope=debug id=d-r22 created=2026-12-12T22:55:56+00:00 state=open review_scope=in -->
### d-r22 · finding [open] (reviewer: in scope) · A passing walk pushed late to the run's own root is dropped once an unrelated feature names the row

Holds, never passes.

<!-- fr:journal kind=finding scope=debug id=d-r19-resolved created=2026-12-12T22:56:07+00:00 state=fixed resolves=d-r19 -->
### d-r19-resolved · finding [fixed] · resolves d-r19: Another row's equal walk, or a failing one, let the frozen walked win

Walks are kept per row, and only a passing one that is the latest raises the row. tests/unit/test_walks_after_merge.py::test_another_rows_equal_walk_is_not_this_rows and test_a_failing_walk_recorded_elsewhere_raises_nothing

<!-- fr:journal kind=finding scope=debug id=d-r20-resolved created=2026-12-12T22:56:18+00:00 state=fixed resolves=d-r20 -->
### d-r20-resolved · finding [fixed] · resolves d-r20: A row the frozen root does not gate drops out of the gate

What gates an own row stays what the run's pushed copy says. tests/unit/test_walks_after_merge.py::test_a_row_the_frozen_root_does_not_gate_stays_gated

<!-- fr:journal kind=finding scope=debug id=d-r21-resolved created=2026-12-12T22:56:29+00:00 state=refuted resolves=d-r21 -->
### d-r21-resolved · finding [refuted] · resolves d-r21: A frozen walked row deleted at the run's tip is listed and passes once a ledger names it

Not a defect: the row was merged walked, by a walk its PR reviewed, and a merged root's later edits count nowhere, so listing it as walked is the fold's own answer.

<!-- fr:journal kind=finding scope=debug id=d-r22-resolved created=2026-12-12T22:56:40+00:00 state=fixed resolves=d-r22 -->
### d-r22-resolved · finding [fixed] · resolves d-r22: A passing walk pushed late to the run's own root is dropped once an unrelated feature names the row

An unrelated feature no longer touches an own row. tests/unit/test_walks_after_merge.py::test_an_unrelated_feature_changes_no_own_row. A ledger amendment of that very row still holds it until a walk is recorded in the ledger, which is where a walk after the merge belongs.

<!-- fr:journal kind=finding scope=debug id=d-r17-resolved created=2026-12-12T22:57:12+00:00 state=open resolves=d-r17 out_of_scope=true -->
### d-r17-resolved · finding [out-of-scope] · resolves d-r17: A close-out that links a row another feature owns is held while the owner's walk waits

Holds, never passes, and the message says what to do. The close-out retry rule (which roots a held close-out watches) is the driver's, not the fold's, and is unchanged here.

<!-- fr:journal kind=finding scope=debug id=d-r17-resolved-2 created=2026-12-12T22:57:30+00:00 state=open resolves=d-r17 tracked_by=https://github.com/derio-net/super-fr/issues/2014 -->
### d-r17-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2014] · resolves d-r17: A close-out that links a row another feature owns is held while the owner's walk waits

Filed at deliver as https://github.com/derio-net/super-fr/issues/2014.

<!-- fr:journal kind=finding scope=debug id=d-r23 created=2026-12-12T22:59:38+00:00 state=open review_scope=in -->
### d-r23 · finding [open] (reviewer: in scope) · A waiting ledger walk outvotes a later failing walk in the run's own copy

The awaiting filter looked only at the fold's row. Also raised by the commit security review.

<!-- fr:journal kind=finding scope=debug id=d-r24 created=2026-12-12T22:59:49+00:00 state=open review_scope=out -->
### d-r24 · finding [open] (reviewer: out of scope) · A row read through awaiting carries only the fold's issues

An issue added late to the run's own row is missing from the driver's read.

<!-- fr:journal kind=finding scope=debug id=d-r23-resolved created=2026-12-12T23:00:01+00:00 state=fixed resolves=d-r23 -->
### d-r23-resolved · finding [fixed] · resolves d-r23: A waiting ledger walk outvotes a later failing walk in the run's own copy

Waiting entries go through _rejudged as the reviewer proposed. tests/unit/test_walks_after_merge.py::test_a_later_failing_walk_in_the_runs_own_copy_wins fails without it.

<!-- fr:journal kind=finding scope=debug id=d-r24-resolved created=2026-12-12T23:00:13+00:00 state=fixed resolves=d-r24 -->
### d-r24-resolved · finding [fixed] · resolves d-r24: A row read through awaiting carries only the fold's issues

Same change: _rejudged keeps the issues of both rows.

<!-- fr:journal kind=review scope=debug id=review-walks-after-merge created=2026-12-12T23:05:17+00:00 -->
### review-walks-after-merge · review · Six rounds by one independent reviewer, 24 findings; none open

The reviewer attacked the fix and every follow-up commit, 24 findings (d-r1 to d-r24). Fixed, each with a test or a measurement: all but four. Refuted: d-r5, d-r11 and d-r21. Out of scope and filed: d-r17 (#2014). Three rounds in a row found a new wrong pass in the wave driver's reading, so the operator was asked and chose the design that shipped: the driver only adds to the run's own rows, and a link is refused where its ledger does not speak for the PR the walk waits on. The last finding, d-r23, was fixed as the reviewer proposed and has a test that fails without it; the reviewer then confirmed the last two commits and found nothing new.
