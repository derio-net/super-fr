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
