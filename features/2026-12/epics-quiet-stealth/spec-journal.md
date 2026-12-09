<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-epics-off-repo

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-09T12:08:56+00:00 input=true -->
### brief · discovery · The operator's brief for S2

/fr-goal Build sub-feature S2, "epics under quiet and stealth" (derio-net/super-fr#1950), of the epic docs/superpowers/epics/metadata-off-product-branch.md (parent derio-net/super-fr#1934). S2 has no spec yet, so run the full pipeline: brainstorm, then spec, plan and implementation. Read the epic first: its brief, decisions D1-D36 and journal docs/superpowers/journals/epics/metadata-off-product-branch.md, and question Q1 (where an epic's file and journal live when the placement is not repo). Q1 blocks S2 and is yours to settle with the operator in your question round. The spec carries `epic: metadata-off-product-branch#S2` in its front matter. S1 (readers and close-out, the archived spec 2026-12-03-metadata-off-product-branch) has merged, so build on its single feature-root view. Known defect for scope: `fr archive` moved this live epic's journal to implemented/ during S1's close-out (it was moved back by hand in PR #1957). Another session builds S3 (quiet cut-over, plan docs/superpowers/plans/2026-12-07-cutover) in parallel on feat/quiet-cutover. Check its branch before you touch shared files, and say in your PR where S3 must follow your design. The PR says "Part of #1934" (never a closing keyword next to #1934) and closes #1950. Stop at the open PR and report. Do not start the wave driver.

<!-- fr:journal kind=decision scope=spec id=d-epic-root created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-epic-root · decision · Q1: under quiet and stealth an epic and its journal live in one shared epic root, epics/ beside features/ and ledger/ on the placement branch

Operator, round 1 question 1, chose the recommended option: one shared `epics/` root on
`fr` (stealth: `<target-dir>/epics/` on the tracking branch), laid out like a feature
root, never frozen, every write committed and pushed at once under the placement lock as
ledger writes are. Rejected: keeping epics in the product (breaks stealth, contradicts the
epic's brief) and the reviewed fr-config branch (every journal entry a PR).

<!-- fr:journal kind=decision scope=spec id=d-epic-save created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-epic-save · decision · A hand edit of an epic lands through a new verb, fr epic save <slug>, which checks it offline before it commits and pushes

Operator, round 1 question 2, chose the recommended option. Rejected: plain git in the fr
worktree sent by fr push (nothing checks the epic), and one verb per table change (much
larger scope).

<!-- fr:journal kind=decision scope=spec id=d-move-in-s2 created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-move-in-s2 · decision · S2 teaches fr placement move to put epics in the epic root; S3's rehearsal exercises it unchanged

Operator, round 1 question 3, chose the recommended option over leaving the move to S3.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-verification · decision · Verification: strategy candidate with one scenario, tests/scenarios/epics-quiet.sh; other rows CI tests; no post-merge gate

Operator, round 1 question 4, chose the recommended option. Nothing is deployed, so no gate.

<!-- fr:journal kind=decision scope=spec id=d-one-done-state created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-one-done-state · decision · One representation of done off repo: the move writes archived features at live paths with a closeout record, and a README on fr explains the state commands

Operator, round 2 question 1, answered in their own words (not an offered option): "during
migration, the implemented/ features/epics etc should be moved next to the unimplemented
and a merged.yaml must be added to them. Having two ways of representing the same
implemented state is confusing. A Readme.md at the root of the docs/fr should give
instructions on how to find out the state of all features, show the unfinished ones and
how far along they are etc, using fr commands."
Spec consequences: R9 (delivered = closeout: true), R12 (the move writes archived
artifacts at live paths, closeout: true for fully archived features), R13 (the README),
R8 (an epic's closed state is a record, not a move).

<!-- fr:journal kind=decision scope=spec id=d-concurrency created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-concurrency · decision · Concurrent epic writers: journal adds retry on the new tip (three attempts); fr epic save refuses when the file changed upstream

Operator, round 2 question 2, chose the recommended option over refusing both and a forge lease ref.

<!-- fr:journal kind=decision scope=spec id=d-closed-record created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-closed-record · decision · An epic's closed state off repo is a record in epics/closed.yaml, appended by fr epic close; no file moves

Taken by the spec author from d-one-done-state, which asked for one representation of
done: a feature's is the closeout record in its own merged.yaml; the epic root is shared,
so its epics' closed records share one append-only list in the root. Under repo close
still moves the two files below implemented/.

<!-- fr:journal kind=decision scope=spec id=d-readme-location created=2026-12-09T12:08:56+00:00 decided_by=operator -->
### d-readme-location · decision · The README sits at the top of the placement branch (fr's root; <target-dir>/README.md under stealth), written by the move

Taken by the spec author reading d-one-done-state's "the root of the docs/fr": under quiet
the product holds no artifact tree, and the place a reader of fr's artifacts lands is the
top of the fr branch, where features/, ledger/ and epics/ sit. docs/fr is S3's rename of
the layout below each root; the README names no layout path, so it survives that rename.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-09T12:08:56+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Every epic-root write has a refusal, a push-pending and a retry path; a wrong one loses or duplicates an operator's journal entry

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-09T12:08:56+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · The move's path remap and the concurrent-writer rules need real git fixtures, not mocks

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-12-09T12:08:57+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: design-risk. Round 1 chose the epic root (Q1). Checking it against the code showed two gaps that the choice opened: under quiet "archived" is a merged record, not a file below implemented/, so the delivered rule for a sub-feature with no issue needed a decision; and atomic_push replays on a shared root, so concurrent writers to one epic needed one.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R12's closed-out rule never fires for a feature that has an acceptance fragment

A spec's move group also holds its fragment, which has no archived kind, so 'every file archived' never held (move.py:441-443, paths.py:107-108); run groups are split from spec groups (move.py:456-460).

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R12 puts the frozen archive at live paths, where every locator, migration and validator reaches it

registry.py:954-979 never yields implemented/ paths; after the remap the archive is validated, migrated and fails the move's own verify (move.py:1230-1257).

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The move's remove step and verify validation do not survive the path map or the epic group

_remove deletes flat() paths present at the tip (move.py:1444-1455); _dest_roots and _space_validation read only features/ (move.py:1165-1227); _commit_feature writes one prefix (move.py:843-855).

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R12's inverse move into repo, and the 'and back' test, contradict the epic's D24 (the move is one-way)

No decision overrides D24 (epic line 79, non-goal line 115).

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R3 and R5 disagree on a refused push, and the retry cannot tell a lost race from other refusals

Under quiet the ledger body turns a lost race into push-pending (ledger.py:241-248); under stealth a refused push already rolls back (stealth.py:1217-1221).

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · A push-pending epic-root commit that conflicts on replay blocks every feature's quiet push on that host

atomic_push replays every local fr commit and refuses on a conflict (push.py:426-436, 496, 516); the epic root is the first shared path.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · fr epic save: where the hand edit lives is unspecified, it blocks other workspaces, and a refusal can discard it

A dirty fr worktree refuses every quiet replay (quiet.py:1254-1262); restore_files resets the file to HEAD (stealth.py:1084-1104).

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · One epic_space_root serves readers and writers, but readers need read_space and writers space_for

space_for creates the worktree (paths.py:554-582); read_space never does and snapshots in CI (paths.py:622-646).

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · The migration gate would rewrite the shared epic root from every workspace, and epic journals miss the locator change

own_feature counts every path outside features/ as own (registry.py:1007-1011); the journal locator is journals/** (registry.py:579).

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R9 reads merged.yaml only in the local worktree; nothing says an unreadable closed.yaml fails closed

read_cache never raises (merged.py:143-153); the close-out readers read at the ref and fail closed (closeout.py:1042-1049, 1418-1430).

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R8's 'checks what it checks today' includes checks that are meaningless off repo

The default-branch refusal and _unclean run against the product root (epic_cmd.py:228-243).

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · R6 and Design B disagree on what save checks

fr epic check <slug> also runs the repo-wide check_spec_links (epic_cmd.py:145).

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · journal_cmd: _anchor_problem does not exist, and append_journal's relation to apply_record is unspecified

The check is _orphan_refusal (journal_cmd.py:148-178); add/resolve write through apply_record (journal_cmd.py:453-487); duplicate-id and --resolves checks read the local file (360-378).

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · EPICS_DIR names both the epic root and the epic kind directory

FR_EPICS_DIR is already the epic kind directory (paths.py:81).

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The S3 section does not tell S3 that R12 changes its R48, its Test Plan comparison and its rehearsal

quiet-cutover spec line 40 (R48), 175-177 (Test Plan), 193.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · The spec settles the epic's Q1 but does not say the epic itself records the answer

Q1 stays open and blocks close (epic line 104, close.py:47).

<!-- fr:journal kind=finding scope=spec id=s17 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s17 · finding [open] (reviewer: in scope) · R4 checks whether the slug is taken without fetching the placement branch first

Also, materialise already copies epics/ (view.py:363-382): mark it unchanged.

<!-- fr:journal kind=finding scope=spec id=s18 created=2026-12-09T12:20:05+00:00 state=open review_scope=in -->
### s18 · finding [open] (reviewer: in scope) · Row fr-branch-readme cites R14, but neither it nor its verification line checks docs/epics.md

docs/acceptance/features/2026-12-09-epics-off-repo.yaml:74-85.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-09T12:20:05+00:00 -->
### spec-review-1 · review · Independent spec review by fr-spec-reviewer: 18 findings, all in scope, all fixed in the spec

The dispatched fr-spec-reviewer checked the spec against the spec journal's decisions, the
code (file:line for every named helper) and itself. Hardest areas: the move's remap (s1-s4,
s15), concurrency and error paths on the shared root (s5-s7), reader versus writer space and
the migration gate (s8, s9). It confirmed feature_roots callers do not mis-handle epics/.

<!-- fr:journal kind=decision scope=spec id=d-take-back-not-pending created=2026-12-09T12:20:05+00:00 -->
### d-take-back-not-pending · decision · An epic-root write whose push is refused is taken back, never left push-pending; fr-built writes rebuild on the new tip, at most three attempts

Taken by the spec author to fix s5 and s6, within the operator's d-concurrency answer
(retry adds, refuse saves). A pending commit on a shared path would make every later quiet
push on the host refuse. atomic_push's `record` callback already takes a commit back when
its push fails, and the stealth seam rolls back itself, so the rule is the same on both.

<!-- fr:journal kind=decision scope=spec id=d-epic-edit-copy created=2026-12-09T12:20:05+00:00 -->
### d-epic-edit-copy · decision · fr epic save lands an edit made on a copy outside every checkout, written by a new companion verb fr epic edit <slug>

Taken by the spec author to fix s7, as the smallest change that keeps the operator's
d-epic-save choice safe: a hand edit in the shared fr worktree blocks every other
workspace's quiet replay, and the shared commit bodies' restore_files would reset it to
HEAD on a refusal. The copy also records the base commit R6's upstream check compares.

<!-- fr:journal kind=decision scope=spec id=d-closed-out-roots-frozen created=2026-12-09T12:20:05+00:00 -->
### d-closed-out-roots-frozen · decision · A feature root with a closeout: true record is frozen history: validation, migration and the gate skip it, state readers still read it

Taken by the spec author to fix s2, following d-one-done-state: under repo the frozen
archive was exempt because of its implemented/ path; with one representation of done the
exemption keys on the same record.

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-12-09T12:20:05+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · The move's remap widens the move beyond Q1; check a smaller rule would not meet d-one-done-state

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R12's closed-out rule never fires for a feature that has an acceptance fragment

R12 now counts only kinds with an archived form; Design E judges run groups by their own cursor and usage.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R12 puts the frozen archive at live paths, where every locator, migration and validator reaches it

New R13: a closed-out root is frozen history, skipped by validate, migrations and the gate; Design A and E name the readers.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The move's remove step and verify validation do not survive the path map or the epic group

Design E: Group.sources drives remove; verify reads the epic root; a generalised tree writer builds the epics commit and README for quiet and stealth.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R12's inverse move into repo, and the 'and back' test, contradict the epic's D24 (the move is one-way)

The inverse and the 'and back' clauses are dropped; R12 states the move stays one-way (D24); Out of scope says so; the row is reworded.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R3 and R5 disagree on a refused push, and the retry cannot tell a lost race from other refusals

R3 rewritten as one rule for both placements: take back on a refused push, rebuild only when the remote moved, three attempts, else refuse with nothing written.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: A push-pending epic-root commit that conflicts on replay blocks every feature's quiet push on that host

Every epic-root write takes its commit back on a refused push (R3, d-take-back-not-pending); create and close retry like journal writes.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: fr epic save: where the hand edit lives is unspecified, it blocks other workspaces, and a refusal can discard it

R6 and Design B: the edit lives on a copy outside every checkout (fr epic edit), save never touches it except to delete it once pushed.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: One epic_space_root serves readers and writers, but readers need read_space and writers space_for

Design A: epic_read_root through read_space and epic_write_root through space_for, with a table of which caller uses which.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: The migration gate would rewrite the shared epic root from every workspace, and epic journals miss the locator change

New R14 and Design A: own_feature says not-own for the epic root; fr migrate artifacts commits its migrations through fr.epic.root; search_roots adds the epic root for every placement-bound path, so journals/** reaches it.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R9 reads merged.yaml only in the local worktree; nothing says an unreadable closed.yaml fails closed

R9 reads at the ref and in the worktree and fails closed; R8 refuses an unparseable closed.yaml naming it; Design C.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R8's 'checks what it checks today' includes checks that are meaningless off repo

R8 lists the checks that apply off repo and the preview text; Design B drops the default-branch and _unclean checks there.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: R6 and Design B disagree on what save checks

R6 now names the epic's own checks only (no ready, no repo-wide spec keys), matching Design B.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: journal_cmd: _anchor_problem does not exist, and append_journal's relation to apply_record is unspecified

Design B names _orphan_refusal and states the entry is validated and rendered as fr.record.apply does, with the checks re-run on every attempt's tip (R5).

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: EPICS_DIR names both the epic root and the epic kind directory

The root constant is EPIC_ROOT_DIR; README_FILE is its own constant; section G corrected.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The S3 section does not tell S3 that R12 changes its R48, its Test Plan comparison and its rehearsal

Section G names S3's R48 amendment, the rehearsal and Test Plan additions, and that _live_path keys on KIND_DIRS.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: The spec settles the epic's Q1 but does not say the epic itself records the answer

New R16 and Design F: D37 added to the epic with an imported journal entry, Q1 removed.

<!-- fr:journal kind=finding scope=spec id=s17-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s17 -->
### s17-resolved · finding [fixed] · resolves s17: R4 checks whether the slug is taken without fetching the placement branch first

R4 checks the slug on the fetched tip (every write fetches first, R3); the design shape marks materialise unchanged.

<!-- fr:journal kind=finding scope=spec id=s18-resolved created=2026-12-09T12:20:05+00:00 state=fixed resolves=s18 -->
### s18-resolved · finding [fixed] · resolves s18: Row fr-branch-readme cites R14, but neither it nor its verification line checks docs/epics.md

The README row cites R15 only; R17 (docs/epics.md) is held by fr docs check, stated under Verification.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-09T12:20:08+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  archive-leaves-epics: none
  epics-quiet-concurrency: none
  epics-quiet-delivered: none
  epics-quiet-verbs: none
  fr-branch-readme: none
  move-one-done-state: none
row_kinds:
  archive-leaves-epics: none
  epics-quiet-concurrency: none
  epics-quiet-delivered: none
  epics-quiet-verbs: candidate
  fr-branch-readme: none
  move-one-done-state: none
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-09-epics-off-repo-p2 created=2026-12-09T12:22:16+00:00 -->
### phase-split-2026-12-09-epics-off-repo-p2 · decision · ask: the move (R11-R13, R15) is its own ask, reviewable apart from the epic root's verbs

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-09-epics-off-repo-p1 created=2026-12-09T12:22:19+00:00 -->
### tier-2026-12-09-epics-off-repo-p1 · decision · hard: phase 1 changes the concurrency path every epic-root writer relies on (take-back, rebuild, migration gate)

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-09-epics-off-repo-p2 created=2026-12-09T12:22:22+00:00 -->
### tier-2026-12-09-epics-off-repo-p2 · decision · hard: phase 2 changes fr placement move, the migration every repo's cut-over runs
