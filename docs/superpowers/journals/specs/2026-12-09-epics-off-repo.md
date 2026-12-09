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
