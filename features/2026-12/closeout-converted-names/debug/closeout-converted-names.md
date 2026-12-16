<!-- fr:journal-schema=5 -->
# Journal: 2026-12-closeout-converted-names--closeout-converted-names

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-15T21:43:53+00:00 -->
### repro · repro · stage 8's close-out holds feat/fr-branch-layout: Test Plan step 1 has no recorded outcome

Reproduced against a scratch bare copy of origin (main, fr, fr-config and every branch) with an isolated HOME: fr.closeout.close_out(feature=2026-12-fr-branch-layout) with the real forge read-only and issue writes faked holds with the gate's exact line, although origin/fr:features/2026-12/fr-branch-layout/after-merge/spec-journal.md holds test-plan-step-1 (ran). Driven over all 33 merged, not-closed-out features: 19 close, 14 hold.

<!-- fr:journal kind=hypothesis scope=debug id=h-ledger-key created=2026-12-15T21:44:06+00:00 -->
### h-ledger-key · hypothesis · the after-merge journal is looked up by the converted cursor's old name, served by the feature id

closeout._after_merge_journal asks view.ledger(kind, feature=fid).get(f'{slug}.md') with slug from the cursor's emitted spec path (2026-12-12-fr-branch-layout); PlacementView keys after-merge/spec-journal.md as <fid>.md and after-merge/plan-journal-<folder>.md as <fid>--<folder>.md. view.show resolves an old name through formerly (_artifact); ledger does not.

<!-- fr:journal kind=root-cause scope=debug id=root-cause created=2026-12-15T21:44:18+00:00 -->
### root-cause · root-cause · closeout reads the after-merge part of a converted feature's journals by a name the clean layout never serves

A converted feature keeps its old names in its cursor (emitted spec and plan paths). The close-out reads the feature's own journal part through view.show, which resolves an old name via formerly, but the part recorded after the merge through view.ledger(...).get(old name), whose keys are served ids. So every outcome and every deferral recorded after the merge of a converted feature is invisible: the Test Plan holds for ever (stage 8's hold) and a finding already deferred is filed as a new issue. Pinned by tests/unit/test_closeout_converted.py, built from an old-layout branch put through fr.placement.convert.build; both behaviours red before the fix.

<!-- fr:journal kind=ruled-out scope=debug id=r-old-layout-notice created=2026-12-15T21:44:31+00:00 -->
### r-old-layout-notice · ruled-out · the 'placement branch is in the old layout' notice is the stage's artifact pin, read through a conversion by design

The gate host state records artifact_pin d76a92c1d (stage 1, before op-convert-fr-branch moved fr onto the clean layout at ab6e231a4); fr.ops.placement._pin_walks reads co.view(pin).fragments(), which unconverted.clean_commit converts in memory (R19). origin/fr's tip is clean; the close-out itself reads the tip. Not a defect.

<!-- fr:journal kind=finding scope=debug id=fix-ledger-of created=2026-12-15T21:54:32+00:00 state=fixed -->
### fix-ledger-of · finding [fixed] · closeout reads a converted feature's after-merge journals through view.ledger_of, by the names its cursor keeps

fr.artifacts.view.ArtifactView.ledger_of / fr.placement.view.PlacementView.ledger_of resolve the asked name as show does (_artifact, formerly), and closeout._after_merge_journal reads through it; shown_name names the spec in holds as the branch has it. Pinned by tests/unit/test_closeout_converted.py (old-layout branch converted by fr.placement.convert.build): the outcome after the merge is read (was: held), a deferred plan-journal finding is not filed again (was: filed), the hold says spec.md (was: the old file name). Verified on the real data in a scratch copy of origin: 2026-12-fr-branch-layout closes as stage 8 calls it.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-15T22:01:04+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · no .changes/fix-closeout-converted-names.yaml although packages/fr/src changed: change-fragment CI fails, the fix gets no release

Reviewer: git ls-tree HEAD .changes/ is empty.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-15T22:01:18+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · PlacementView.shown_name catches only SettingsError but its comment claims ambiguous names; AmbiguousArtifactError/AmbiguousIdError are not SettingsError and would escape

Reviewer: unreachable from close_out today, since view.show raises first; the new method's contract is wrong.

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-15T22:01:31+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · no test that ledger_of refuses or ignores another feature's old name (cursor/formerly naming B's spec or plan)

Reviewer: confinement rests only on the _texts f.feature filter; a refactor could let A close on B's outcome with every test green.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-15T22:04:03+00:00 -->
### review-1 · review · independent adversarial review of 501a24208: fix correct and confined; three findings (d-r1..d-r3)

Reviewer confirmed: tests red at 694e68975 (git-archived src on PYTHONPATH) and green after; ledger_of resolves exactly what show resolves through _artifact with this feature's own formerly; _texts filters by feature, so no other feature's after-merge file is read; repo placement and born-clean features unchanged; no other old-name lookup missed in _read_feature, _journal, ends_of, _record_writes/write_back, _gate_passes, _closed_already or stage 8's archive_record path. Not verified by the reviewer: _link_owed_rows passes the old spec slug as --feature for a converted feature (untouched; only reached when a gate passes with walks owed, not this gate's case). Findings: d-r1 refuted, d-r2 and d-r3 fixed in e5e4c2a46.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-15T22:04:03+00:00 state=refuted resolves=d-r1 -->
### d-r1-resolved · finding [refuted] · resolves d-r1: no .changes/fix-closeout-converted-names.yaml although packages/fr/src changed: change-fragment CI fails, the fix gets no release

Under quiet the change fragment is the feature's change.yaml on the fr branch, not .changes/ (scripts/changes.py docstring; scripts/check-change-fragment.py reads origin/fr when origin/fr-config says quiet). `fr change add --bump patch` wrote and pushed features/2026-12/closeout-converted-names/change.yaml.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-15T22:04:03+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: PlacementView.shown_name catches only SettingsError but its comment claims ambiguous names; AmbiguousArtifactError/AmbiguousIdError are not SettingsError and would escape

shown_name catches paths.AmbiguousArtifactError beside SettingsError (e5e4c2a46); test_a_spec_name_the_branch_cannot_place_is_shown_as_asked, red without the catch.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-15T22:04:03+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: no test that ledger_of refuses or ignores another feature's old name (cursor/formerly naming B's spec or plan)

Two converted features in the fixture (e5e4c2a46): test_a_feature_reads_no_other_features_after_merge_journal_by_its_old_name (fails when ledger_of is mutated to resolve through find, across features) and test_a_converted_cursor_naming_another_features_spec_does_not_close_on_its_outcome.

<!-- fr:journal kind=finding scope=debug id=after-merge-unread-holds created=2026-12-16T05:31:14+00:00 state=open review_scope=out -->
### after-merge-unread-holds · finding [open] (reviewer: out of scope) · an after-merge plan journal that no cursor name resolves is read as empty, so a finding deferred there would be filed again

closeout._after_merge_journal reads through ledger_of, which returns None when PlacementView._artifact cannot resolve the plan-journal name (view.py _artifact/ledger_of). A finding deferred after the merge then reads as still out of scope, and _filing files a second issue. That is a write, not a hold. Raised by the operator's independent review of #2047. No failing case exists after #2047, because the frozen and after-merge parts share one resolver. Still, an after-merge journal file that nothing reads should hold.

<!-- fr:journal kind=finding scope=debug id=after-merge-unread-holds-resolved created=2026-12-16T05:31:59+00:00 state=open resolves=after-merge-unread-holds out_of_scope=true -->
### after-merge-unread-holds-resolved · finding [out-of-scope] · resolves after-merge-unread-holds: an after-merge plan journal that no cursor name resolves is read as empty, so a finding deferred there would be filed again

Not caused by #2047 and not fixed here, by the operator's decision (message from session t8): no case fails after this change, and the missing check (hold on an after-merge journal file nothing read) is a separate change.

<!-- fr:journal kind=finding scope=debug id=after-merge-unread-holds-resolved-2 created=2026-12-16T05:32:13+00:00 state=open resolves=after-merge-unread-holds tracked_by=derio-net/super-fr#2048 -->
### after-merge-unread-holds-resolved-2 · finding [deferred → derio-net/super-fr#2048] · resolves after-merge-unread-holds: an after-merge plan journal that no cursor name resolves is read as empty, so a finding deferred there would be filed again

Filed as derio-net/super-fr#2048 (Part of #1934), at the operator's request (t8).
