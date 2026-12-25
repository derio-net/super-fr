<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-write-containment--batch-write-containment

<!-- fr:journal kind=repro scope=debug id=repro-all-five created=2026-12-24T23:27:34+00:00 -->
### repro-all-five · repro · All five defects reproduce on main 0b7a364c9 (fr 11.5.1)

Scratch tests, 7 of 8 cases failed.
- #2027: under quiet, with the own feature's plans (or plans/a) a committed link to a directory outside the checkout, run_migrations(dry_run=False) restamped the outside journal.md 5 -> 6 and validate_repo reported it only as stale. A link at the file itself is replaced by a regular file, the target is unchanged, and validation does not name the link either.
- #1829: under repo, plan_dir with a cursor plan of ../o, or an absolute path, loaded probes.yaml from outside the workspace.
- #1828: for 'bash probe.sh' with probe.sh linking outside the workspace, referenced_files returned [].
- #1832: describe returned raw ESC and CR from an op's summary and commands; the Op model accepts them.
- #1995: with the spec journal in moved__<spec> and the pin in the old layout, exclusions().entries_spec is empty, both before the conversion and after it.

<!-- fr:journal kind=finding scope=debug id=wc-2027-nested-links created=2026-12-24T23:28:22+00:00 state=open -->
### wc-2027-nested-links · finding [open] · #2027: migration writes through a nested link on the placement branch

registry._on_the_placement globs without clean_layout.unlinked, and own_feature answers yes for a target outside the placement. Validation does not name the link. Cause A.

<!-- fr:journal kind=finding scope=debug id=wc-1829-plan-path created=2026-12-24T23:28:39+00:00 state=open -->
### wc-1829-plan-path · finding [open] · #1829: the run cursor's plan path is joined unchecked under repo

ops.placement.plan_dir accepts ../ and absolute paths, so ops and probes load from outside the workspace. Cause A.

<!-- fr:journal kind=finding scope=debug id=wc-1828-dropped-link created=2026-12-24T23:28:57+00:00 state=open -->
### wc-1828-dropped-link · finding [open] · #1828: a probe file linked out of the workspace is left out of the trust fingerprint

ops.trust.referenced_files drops it silently, so its target can change while the grant holds. Shared by tester/trust.py. Cause A.

<!-- fr:journal kind=finding scope=debug id=wc-1995-moved-journal created=2026-12-24T23:29:18+00:00 state=open -->
### wc-1995-moved-journal · finding [open] · #1995: the pin's exclusions miss a spec journal kept in moved__<spec>

old_journal_rels looks only in the run's own old feature directory. Cause B.

<!-- fr:journal kind=finding scope=debug id=wc-1832-control-chars created=2026-12-24T23:29:36+00:00 state=open -->
### wc-1832-control-chars · finding [open] · #1832: the ops trust prompt prints control characters

ops.trust.describe never calls strip_control; the tester's describe does. Cause C.

<!-- fr:journal kind=ruled-out scope=debug id=one-shared-cause created=2026-12-24T23:29:59+00:00 -->
### one-shared-cause · ruled-out · The five members do not share one root cause

Three causes. (A) A path taken from artifact or repo content is used without a refusal when it leaves its root: wc-2027-nested-links, wc-1829-plan-path, wc-1828-dropped-link. One pattern, three separate sites. (B) A lookup in the wrong directory, no path escapes: wc-1995-moved-journal. (C) Text printed without strip_control, no path involved: wc-1832-control-chars.

<!-- fr:journal kind=decision scope=debug id=scope-all-five created=2026-12-24T23:38:09+00:00 decided_by=operator -->
### scope-all-five · decision · Fix all five members, three causes, in this one PR; no manual follow-up

Asked after the five findings were on record. The operator chose all-five and followup none.

<!-- fr:journal kind=root-cause scope=debug id=three-causes created=2026-12-24T23:52:48+00:00 -->
### three-causes · root-cause · Three causes: unguarded paths from content, a lookup in one directory only, and unstripped text

A. registry._on_the_placement globbed through links and own_feature answered yes for a target outside the placement; ops.placement.plan_dir joined the cursor's plan unchecked; ops.trust.referenced_files dropped a path that a link took out.
B. old_journal_rels never looked in moved__<spec>, where the move filed a spec no run named.
C. ops.trust.describe did not call strip_control.

<!-- fr:journal kind=finding scope=debug id=wc-2027-nested-links-resolved created=2026-12-24T23:52:48+00:00 state=fixed resolves=wc-2027-nested-links -->
### wc-2027-nested-links-resolved · finding [fixed] · resolves wc-2027-nested-links: #2027: migration writes through a nested link on the placement branch

Migration skips anything behind a link on the placement branch and fails for a link in its own feature; validation names every link there, from a detached checkout's commit too. The old layout's op journal is not written through a link. Tests: test_placement_quiet_migrate, test_validate_in_flight_newer, test_clean_layout_hostile (final write targets and merge records).

<!-- fr:journal kind=finding scope=debug id=wc-1829-plan-path-resolved created=2026-12-24T23:52:48+00:00 state=fixed resolves=wc-1829-plan-path -->
### wc-1829-plan-path-resolved · finding [fixed] · resolves wc-1829-plan-path: #1829: the run cursor's plan path is joined unchecked under repo

GateTarget.plan refuses a path that is not inside the checkout; plan_dir refuses one a link takes out; load_probes refuses a linked probes.yaml. Tests: test_ops_gate_plan_dir_quiet, test_probes_kind.

<!-- fr:journal kind=finding scope=debug id=wc-1828-dropped-link-resolved created=2026-12-24T23:52:48+00:00 state=fixed resolves=wc-1828-dropped-link -->
### wc-1828-dropped-link-resolved · finding [fixed] · resolves wc-1828-dropped-link: #1828: a probe file linked out of the workspace is left out of the trust fingerprint

referenced_files raises EscapingLinkError; fr ops and the tester walk refuse the grant with it. Refused, not hashed: a grant made on the host would hash another file than the ops container runs. Tests: test_ops_trust, test_tester_trust.

<!-- fr:journal kind=finding scope=debug id=wc-1995-moved-journal-resolved created=2026-12-24T23:52:48+00:00 state=fixed resolves=wc-1995-moved-journal -->
### wc-1995-moved-journal-resolved · finding [fixed] · resolves wc-1995-moved-journal: #1995: the pin's exclusions miss a spec journal kept in moved__<spec>

old_journal_rels also reads moved__<spec>, live and recorded after the merge. Test: test_ops_gate_artifact_pin, before and after the conversion.

<!-- fr:journal kind=finding scope=debug id=wc-1832-control-chars-resolved created=2026-12-24T23:52:48+00:00 state=fixed resolves=wc-1832-control-chars -->
### wc-1832-control-chars-resolved · finding [fixed] · resolves wc-1832-control-chars: #1832: the ops trust prompt prints control characters

describe and the changed-since line strip control characters. Test: test_ops_trust.

<!-- fr:journal kind=review scope=debug id=review-13 created=2026-12-25T08:33:23+00:00 -->
### review-13 · review · Thirteen independent reviews: 36 findings, 27 fixed, 6 refuted, 3 out of scope; the last raised none

Reviewers ContainmentReview and ContainmentReviewTwo to Thirteen, each on the code as it then was. The thirteenth read the final code and raised nothing.

<!-- fr:journal kind=decision scope=debug id=linked-merge-record created=2026-12-25T08:33:23+00:00 decided_by=operator -->
### linked-merge-record · decision · A linked merge record of any feature refuses every gated command, as on main

Asked after three failed fixes. The operator chose as-main over keeping the tolerance.

<!-- fr:journal kind=finding scope=debug id=wc-rev-1 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-1 · finding [open] (reviewer: in scope) · Another feature's linked merge record makes own_feature raise, so gated commands fail in every workspace

Raised as d-r1 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-2 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-2 · finding [open] (reviewer: in scope) · fr ops still loads ops from a cursor plan path that is ../, absolute or linked out of the workspace

Raised as d-r2 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-3 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-3 · finding [open] (reviewer: in scope) · validate_repo aborts on a link at the own feature's runs instead of naming every link

Raised as d-r3 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-4 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-4 · finding [open] (reviewer: in scope) · validate with kind feature silently drops a stray link that main reported

Raised as d-r4 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-5 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-5 · finding [open] (reviewer: in scope) · In a detached checkout's copy a file link is judged as a stale or unreadable artifact

Raised as d-r5 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-6 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-6 · finding [open] (reviewer: in scope) · A plan's ops.yaml that links out of the workspace is still loaded

Raised as d-r6 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-7 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-7 · finding [open] (reviewer: in scope) · A linked own merge record makes a squash-merged feature read as unmerged, so its frozen root is rewritten

Raised as d-r7 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-8 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-8 · finding [open] (reviewer: in scope) · Another feature's linked acceptance.yaml, plan or journal makes fr acceptance check, fr status and fr debt exit 2 in every workspace

Raised as d-r8 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-9 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-9 · finding [open] (reviewer: in scope) · A cursor plan path outside the checkout ends fr gate pass in a traceback

Raised as d-r9 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-10 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-10 · finding [open] (reviewer: in scope) · known_merged reads a squash-merged feature with a linked merge record as unmerged, so fr journal add writes into the merged root

Raised as d-r10 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-11 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-11 · finding [open] (reviewer: in scope) · A link at the own feature's merge records silently disables its migration

Raised as d-r11 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-12 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-12 · finding [open] (reviewer: in scope) · _used_again and merged_or_unknown let another feature's linked merge record refuse this workspace's writes

Raised as d-r12 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-13 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-13 · finding [open] (reviewer: in scope) · unconverted._copy drops a linked merge record without a trace, so the frozen root is written

Raised as d-r13 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-14 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-14 · finding [open] (reviewer: in scope) · fr closeout feature and fr archive --branch refuse on another feature's linked merge record

Raised as d-r14 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-15 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-15 · finding [open] (reviewer: in scope) · Own acceptance and verification writes and usage backfill refuse on another feature's linked merge record

Raised as d-r15 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-16 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-16 · finding [open] (reviewer: in scope) · fr closeout outcome commits the outcome and then exits 2 on another feature's link

Raised as d-r16 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-17 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-17 · finding [open] (reviewer: in scope) · fr run resolve commits spec-review as done and then exits 2 on another feature's linked merge record

Raised as d-r17 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-18 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-18 · finding [open] (reviewer: in scope) · With another feature's linked merge record spec-review resolves with no exit baseline

Raised as d-r18 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-19 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-19 · finding [open] (reviewer: in scope) · is_stale ignores links in the own feature, so the gate passes and spec-review resolves without a baseline

Raised as d-r19 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-20 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-20 · finding [open] (reviewer: in scope) · fr validate artifacts --kind journal, plan or acceptance-fragment calls a linked artifact valid

Raised as d-r20 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-21 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-21 · finding [open] (reviewer: in scope) · The tester's refusal prints a link target's control characters

Raised as d-r21 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-22 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-22 · finding [open] (reviewer: in scope) · A link at the own feature's directory or month passes the gate, and the next write starts a second feature

Raised as d-r22 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-23 created=2026-12-25T08:33:23+00:00 state=open review_scope=out -->
### wc-rev-23 · finding [open] (reviewer: out of scope) · Committed file names are printed with raw control characters above the tester's trust question and in the fr ops not-trusted refusal

Raised as d-r23 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-24 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-24 · finding [open] (reviewer: in scope) · Under repo, Gate.plan_arg and fr ops --plan skip the link check, so a later stage can trust and run probes from a plan directory linked out of the workspace

Raised as d-r24 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-25 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-25 · finding [open] (reviewer: in scope) · Any link below epics/ makes fr migrate artifacts --yes exit 2 with nothing stale, while the preview says all is current

Raised as d-r25 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-26 created=2026-12-25T08:33:23+00:00 state=open review_scope=out -->
### wc-rev-26 · finding [open] (reviewer: out of scope) · fr ops stub --plan <dir linked out> --yes writes ops.yaml outside the checkout

Raised as d-r26 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-27 created=2026-12-25T08:33:23+00:00 state=open review_scope=out -->
### wc-rev-27 · finding [open] (reviewer: out of scope) · The runbook path in .fr/ops.yaml is joined unchecked, so ops are read from outside the checkout

Raised as d-r27 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-28 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-28 · finding [open] (reviewer: in scope) · Under quiet and stealth an absolute --plan to a linked plan directory passes, so fr ops stub writes outside and fr ops trust asks about outside ops

Raised as d-r28 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-29 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-29 · finding [open] (reviewer: in scope) · leaves_by_link misses a checkout named through an alias

Raised as d-r29 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-30 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-30 · finding [open] (reviewer: in scope) · fr ops refusals still print raw control characters

Raised as d-r30 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-31 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-31 · finding [open] (reviewer: in scope) · The test for wc-rev-23 passes without the fix

Raised as d-r31 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-32 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-32 · finding [open] (reviewer: in scope) · A link at the epics directory itself is not named by fr migrate artifacts

Raised as d-r32 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-33 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-33 · finding [open] (reviewer: in scope) · Under stealth a pushed link at the target directory passes every link check, and fr migrate artifacts --yes rewrites files outside the tracking clone

Raised as d-r33 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-34 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-34 · finding [open] (reviewer: in scope) · With epics linked to features, fr migrate artifacts --yes migrates, commits and pushes other features' artifacts through it

Raised as d-r34 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-35 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-35 · finding [open] (reviewer: in scope) · With epics linked, fr migrate artifacts drops the lines about other features' stale artifacts

Raised as d-r35 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-36 created=2026-12-25T08:33:23+00:00 state=open review_scope=in -->
### wc-rev-36 · finding [open] (reviewer: in scope) · fr migrate artifacts --yes returns at a linked epics before it fetches

Raised as d-r36 by an earlier review of this fix, whose attempt was abandoned when the code changed; recorded here under an id of the run's own.

<!-- fr:journal kind=finding scope=debug id=wc-rev-1-resolved created=2026-12-25T08:33:23+00:00 state=refuted resolves=wc-rev-1 -->
### wc-rev-1-resolved · finding [refuted] · resolves wc-rev-1: Another feature's linked merge record makes own_feature raise, so gated commands fail in every workspace

The operator decided to keep main's behaviour: every workspace refuses and names the link until it is removed. Four tries to tolerate it each opened a gap (decision linked-merge-record).

<!-- fr:journal kind=finding scope=debug id=wc-rev-2-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-2 -->
### wc-rev-2-resolved · finding [fixed] · resolves wc-rev-2: fr ops still loads ops from a cursor plan path that is ../, absolute or linked out of the workspace

fr.artifacts.emitted.inside judges the path for file_of_run and plan_of_current_branch. Test: test_a_cursors_plan_outside_the_checkout_gives_no_ops.

<!-- fr:journal kind=finding scope=debug id=wc-rev-3-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-3 -->
### wc-rev-3-resolved · finding [fixed] · resolves wc-rev-3: validate_repo aborts on a link at the own feature's runs instead of naming every link

Tests: test_validation_names_every_link_wherever_it_is, test_validation_of_the_own_features_linked_runs_folder_goes_on.

<!-- fr:journal kind=finding scope=debug id=wc-rev-4-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-4 -->
### wc-rev-4-resolved · finding [fixed] · resolves wc-rev-4: validate with kind feature silently drops a stray link that main reported

Test: test_validation_names_every_link_wherever_it_is.

<!-- fr:journal kind=finding scope=debug id=wc-rev-5-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-5 -->
### wc-rev-5-resolved · finding [fixed] · resolves wc-rev-5: In a detached checkout's copy a file link is judged as a stale or unreadable artifact

The copy keeps the link as one that leads nowhere. Test: test_a_link_is_named_from_a_detached_checkouts_copy_too.

<!-- fr:journal kind=finding scope=debug id=wc-rev-6-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-6 -->
### wc-rev-6-resolved · finding [fixed] · resolves wc-rev-6: A plan's ops.yaml that links out of the workspace is still loaded

Test: test_a_plans_ops_are_not_read_through_a_link.

<!-- fr:journal kind=finding scope=debug id=wc-rev-7-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-7 -->
### wc-rev-7-resolved · finding [fixed] · resolves wc-rev-7: A linked own merge record makes a squash-merged feature read as unmerged, so its frozen root is rewritten

merged_features refuses it again, as on main. Test: test_a_linked_merge_record_is_refused_by_name_and_validation_goes_on.

<!-- fr:journal kind=finding scope=debug id=wc-rev-8-resolved created=2026-12-25T08:33:23+00:00 state=refuted resolves=wc-rev-8 -->
### wc-rev-8-resolved · finding [refuted] · resolves wc-rev-8: Another feature's linked acceptance.yaml, plan or journal makes fr acceptance check, fr status and fr debt exit 2 in every workspace

CleanLayout refuses a link by design, pinned by test_clean_layout_hostile, as before this change: a report that left the file out would say there are no rows or findings. The refusal names the link.

<!-- fr:journal kind=finding scope=debug id=wc-rev-9-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-9 -->
### wc-rev-9-resolved · finding [fixed] · resolves wc-rev-9: A cursor plan path outside the checkout ends fr gate pass in a traceback

_promote holds both ops gates. Test: test_a_plan_path_outside_the_checkout_holds_both_ops_gates.

<!-- fr:journal kind=finding scope=debug id=wc-rev-10-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-10 -->
### wc-rev-10-resolved · finding [fixed] · resolves wc-rev-10: known_merged reads a squash-merged feature with a linked merge record as unmerged, so fr journal add writes into the merged root

As wc-rev-7: refused, as on main.

<!-- fr:journal kind=finding scope=debug id=wc-rev-11-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-11 -->
### wc-rev-11-resolved · finding [fixed] · resolves wc-rev-11: A link at the own feature's merge records silently disables its migration

As wc-rev-7: every gated command refuses and names it.

<!-- fr:journal kind=finding scope=debug id=wc-rev-12-resolved created=2026-12-25T08:33:23+00:00 state=refuted resolves=wc-rev-12 -->
### wc-rev-12-resolved · finding [refuted] · resolves wc-rev-12: _used_again and merged_or_unknown let another feature's linked merge record refuse this workspace's writes

The operator's decision linked-merge-record: that refusal is main's behaviour and stays.

<!-- fr:journal kind=finding scope=debug id=wc-rev-13-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-13 -->
### wc-rev-13-resolved · finding [fixed] · resolves wc-rev-13: unconverted._copy drops a linked merge record without a trace, so the frozen root is written

The copy keeps it a link, so it is refused. Test: test_a_copy_of_the_branch_keeps_a_linked_merge_record_a_link.

<!-- fr:journal kind=finding scope=debug id=wc-rev-14-resolved created=2026-12-25T08:33:23+00:00 state=refuted resolves=wc-rev-14 -->
### wc-rev-14-resolved · finding [refuted] · resolves wc-rev-14: fr closeout feature and fr archive --branch refuse on another feature's linked merge record

As on main, nothing written and the link named; the operator's decision linked-merge-record.

<!-- fr:journal kind=finding scope=debug id=wc-rev-15-resolved created=2026-12-25T08:33:23+00:00 state=refuted resolves=wc-rev-15 -->
### wc-rev-15-resolved · finding [refuted] · resolves wc-rev-15: Own acceptance and verification writes and usage backfill refuse on another feature's linked merge record

As wc-rev-14.

<!-- fr:journal kind=finding scope=debug id=wc-rev-16-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-16 -->
### wc-rev-16-resolved · finding [fixed] · resolves wc-rev-16: fr closeout outcome commits the outcome and then exits 2 on another feature's link

The hints warn on a SettingsError. Test: test_l_errors_r3_an_unreadable_matrix_warns_after_the_outcome_is_recorded.

<!-- fr:journal kind=finding scope=debug id=wc-rev-17-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-17 -->
### wc-rev-17-resolved · finding [fixed] · resolves wc-rev-17: fr run resolve commits spec-review as done and then exits 2 on another feature's linked merge record

The gate refuses before any write again, as on main. The seventh review ran it.

<!-- fr:journal kind=finding scope=debug id=wc-rev-18-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-18 -->
### wc-rev-18-resolved · finding [fixed] · resolves wc-rev-18: With another feature's linked merge record spec-review resolves with no exit baseline

As wc-rev-17.

<!-- fr:journal kind=finding scope=debug id=wc-rev-19-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-19 -->
### wc-rev-19-resolved · finding [fixed] · resolves wc-rev-19: is_stale ignores links in the own feature, so the gate passes and spec-review resolves without a baseline

The gate counts own links. Test: test_the_gate_stops_at_a_link_in_the_own_feature_alone.

<!-- fr:journal kind=finding scope=debug id=wc-rev-20-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-20 -->
### wc-rev-20-resolved · finding [fixed] · resolves wc-rev-20: fr validate artifacts --kind journal, plan or acceptance-fragment calls a linked artifact valid

Links are named for every kind on the placement branch. Test: test_validation_names_every_link_wherever_it_is.

<!-- fr:journal kind=finding scope=debug id=wc-rev-21-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-21 -->
### wc-rev-21-resolved · finding [fixed] · resolves wc-rev-21: The tester's refusal prints a link target's control characters

Stripped where the error is built. Test: test_the_refusal_of_a_link_prints_no_control_character.

<!-- fr:journal kind=finding scope=debug id=wc-rev-22-resolved created=2026-12-25T08:33:23+00:00 state=refuted resolves=wc-rev-22 -->
### wc-rev-22-resolved · finding [refuted] · resolves wc-rev-22: A link at the own feature's directory or month passes the gate, and the next write starts a second feature

Main does the same whenever the content behind the link can be read; it stopped only because it read an invalid file outside the checkout, which #2027 forbids. That a link holds its name, so the branch gets the next one, is the layout's pinned rule (test_a_name_a_directory_or_a_link_holds_is_taken). Nothing is written through the link and validation names it.

<!-- fr:journal kind=finding scope=debug id=wc-rev-23-resolved created=2026-12-25T08:33:23+00:00 state=open resolves=wc-rev-23 out_of_scope=true -->
### wc-rev-23-resolved · finding [out-of-scope] · resolves wc-rev-23: Committed file names are printed with raw control characters above the tester's trust question and in the fr ops not-trusted refusal

Older than this change. The code of this branch closes it (fr.ops.trust.shown_paths; tests test_a_committed_file_name_prints_no_control_character and test_no_refusal_prints_a_control_character); whether it counts as fixed here is the operator's word.

<!-- fr:journal kind=finding scope=debug id=wc-rev-24-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-24 -->
### wc-rev-24-resolved · finding [fixed] · resolves wc-rev-24: Under repo, Gate.plan_arg and fr ops --plan skip the link check, so a later stage can trust and run probes from a plan directory linked out of the workspace

Tests: test_no_stage_hands_fr_ops_a_plan_that_a_link_takes_out_of_the_workspace, test_a_named_plan_that_a_link_takes_out_of_the_checkout_is_refused.

<!-- fr:journal kind=finding scope=debug id=wc-rev-25-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-25 -->
### wc-rev-25-resolved · finding [fixed] · resolves wc-rev-25: Any link below epics/ makes fr migrate artifacts --yes exit 2 with nothing stale, while the preview says all is current

Both name it and exit 0. Test: test_a_link_in_the_shared_epic_root_is_named_and_fails_nobodys_migration.

<!-- fr:journal kind=finding scope=debug id=wc-rev-26-resolved created=2026-12-25T08:33:23+00:00 state=open resolves=wc-rev-26 out_of_scope=true -->
### wc-rev-26-resolved · finding [out-of-scope] · resolves wc-rev-26: fr ops stub --plan <dir linked out> --yes writes ops.yaml outside the checkout

Older than this change. The check for wc-rev-24 closes it (test_a_named_plan_that_a_link_takes_out_of_the_checkout_is_refused); whether it counts as fixed here is the operator's word.

<!-- fr:journal kind=finding scope=debug id=wc-rev-27-resolved created=2026-12-25T08:33:23+00:00 state=open resolves=wc-rev-27 out_of_scope=true -->
### wc-rev-27-resolved · finding [out-of-scope] · resolves wc-rev-27: The runbook path in .fr/ops.yaml is joined unchecked, so ops are read from outside the checkout

Older than this change. The code of this branch closes it (test_a_runbook_outside_the_checkout_is_refused); whether it counts as fixed here is the operator's word.

<!-- fr:journal kind=finding scope=debug id=wc-rev-28-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-28 -->
### wc-rev-28-resolved · finding [fixed] · resolves wc-rev-28: Under quiet and stealth an absolute --plan to a linked plan directory passes, so fr ops stub writes outside and fr ops trust asks about outside ops

Test: test_no_fr_ops_command_takes_a_linked_plan_of_the_placement_branch.

<!-- fr:journal kind=finding scope=debug id=wc-rev-29-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-29 -->
### wc-rev-29-resolved · finding [fixed] · resolves wc-rev-29: leaves_by_link misses a checkout named through an alias

Test: test_a_linked_plan_is_refused_by_any_name_of_the_checkout.

<!-- fr:journal kind=finding scope=debug id=wc-rev-30-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-30 -->
### wc-rev-30-resolved · finding [fixed] · resolves wc-rev-30: fr ops refusals still print raw control characters

Test: test_no_refusal_prints_a_control_character.

<!-- fr:journal kind=finding scope=debug id=wc-rev-31-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-31 -->
### wc-rev-31-resolved · finding [fixed] · resolves wc-rev-31: The test for wc-rev-23 passes without the fix

It uses BEL and U+202E, which nothing else removes.

<!-- fr:journal kind=finding scope=debug id=wc-rev-32-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-32 -->
### wc-rev-32-resolved · finding [fixed] · resolves wc-rev-32: A link at the epics directory itself is not named by fr migrate artifacts

Test: test_a_linked_epic_root_is_named.

<!-- fr:journal kind=finding scope=debug id=wc-rev-33-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-33 -->
### wc-rev-33-resolved · finding [fixed] · resolves wc-rev-33: Under stealth a pushed link at the target directory passes every link check, and fr migrate artifacts --yes rewrites files outside the tracking clone

fr.placement.stealth.root_in refuses it. Test: test_a_target_directory_that_is_a_link_is_refused.

<!-- fr:journal kind=finding scope=debug id=wc-rev-34-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-34 -->
### wc-rev-34-resolved · finding [fixed] · resolves wc-rev-34: With epics linked to features, fr migrate artifacts --yes migrates, commits and pushes other features' artifacts through it

Test: test_a_linked_epic_root_gives_no_way_into_another_feature.

<!-- fr:journal kind=finding scope=debug id=wc-rev-35-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-35 -->
### wc-rev-35-resolved · finding [fixed] · resolves wc-rev-35: With epics linked, fr migrate artifacts drops the lines about other features' stale artifacts

Same test as wc-rev-34.

<!-- fr:journal kind=finding scope=debug id=wc-rev-36-resolved created=2026-12-25T08:33:23+00:00 state=fixed resolves=wc-rev-36 -->
### wc-rev-36-resolved · finding [fixed] · resolves wc-rev-36: fr migrate artifacts --yes returns at a linked epics before it fetches

Test: test_a_linked_epic_root_is_judged_as_the_remote_has_it.

<!-- fr:journal kind=finding scope=debug id=wc-rev-23-resolved-2 created=2026-12-25T09:01:41+00:00 state=fixed resolves=wc-rev-23 answered_by=operator -->
### wc-rev-23-resolved-2 · finding [fixed] · resolves wc-rev-23: Committed file names are printed with raw control characters above the tester's trust question and in the fr ops not-trusted refusal

The operator chose to count it as fixed in this PR: the code and its tests are in it.

<!-- fr:journal kind=finding scope=debug id=wc-rev-26-resolved-2 created=2026-12-25T09:02:03+00:00 state=fixed resolves=wc-rev-26 answered_by=operator -->
### wc-rev-26-resolved-2 · finding [fixed] · resolves wc-rev-26: fr ops stub --plan <dir linked out> --yes writes ops.yaml outside the checkout

The operator chose to count it as fixed in this PR: the code and its tests are in it.

<!-- fr:journal kind=finding scope=debug id=wc-rev-27-resolved-2 created=2026-12-25T09:02:19+00:00 state=fixed resolves=wc-rev-27 answered_by=operator -->
### wc-rev-27-resolved-2 · finding [fixed] · resolves wc-rev-27: The runbook path in .fr/ops.yaml is joined unchecked, so ops are read from outside the checkout

The operator chose to count it as fixed in this PR: the code and its tests are in it.

<!-- fr:journal kind=discovery scope=debug id=ci-after-review created=2026-12-25T09:36:09+00:00 -->
### ci-after-review · discovery · CI asked for two documentation fixes after the review

The change fragment moved to the fr branch, as quiet asks, and three sentences in docs/ops.md and docs/tester-gate.md became shorter. No code changed. CI is green on cdf8579413.

<!-- fr:journal kind=review scope=debug id=review-14 created=2026-12-25T09:37:52+00:00 -->
### review-14 · review · Fourteenth independent review, of the delivered head: no findings

ContainmentReviewFourteen confirmed that only documentation changed since the thirteenth review and that the pages say what the code does. It raised nothing.

<!-- fr:journal kind=discovery scope=debug id=merged-main-11-7 created=2026-12-25T09:41:06+00:00 -->
### merged-main-11-7 · discovery · Merged origin/main (v11.7.0) so that CI proves the current base

No conflicts.

<!-- fr:journal kind=review scope=debug id=review-15 created=2026-12-25T09:43:14+00:00 -->
### review-15 · review · Fifteenth independent review, of the merge with main: one finding, out of scope

ContainmentReviewFifteen found the merge sound. It raised d-r37, in code that main brought in.

<!-- fr:journal kind=finding scope=debug id=d-r37 created=2026-12-25T09:43:14+00:00 state=open review_scope=out -->
### d-r37 · finding [open] (reviewer: out of scope) · The host-worktree notice prints committed .devcontainer directory names with raw control characters above the tester's trust question

packages/fr/src/fr/isolation/hostworktree.py, _profile_guard: when the host file says isolation: worktree and fr tester gate brings up a workspace, the notice lists every .devcontainer/<name>/ directory unstripped. Fix: pass the names through fr.ops.mask.strip_control.

<!-- fr:journal kind=finding scope=debug id=d-r37-resolved created=2026-12-25T09:43:14+00:00 state=open resolves=d-r37 out_of_scope=true -->
### d-r37-resolved · finding [out-of-scope] · resolves d-r37: The host-worktree notice prints committed .devcontainer directory names with raw control characters above the tester's trust question

Came with main (v11.7.0), in fr/isolation, which this batch does not own.

<!-- fr:journal kind=finding scope=debug id=d-r37-resolved-2 created=2026-12-25T09:43:59+00:00 state=open resolves=d-r37 tracked_by=https://github.com/derio-net/super-fr/issues/2241 -->
### d-r37-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2241] · resolves d-r37: The host-worktree notice prints committed .devcontainer directory names with raw control characters above the tester's trust question

Filed at deliver as https://github.com/derio-net/super-fr/issues/2241.
