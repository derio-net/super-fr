<!-- fr:journal-schema=6 -->
# Journal: 2026-12-epic-forge-2082--epic-forge

<!-- fr:journal kind=decision scope=plan id=integration-stop created=2026-12-17T14:53:30+00:00 -->
### integration-stop · decision · Landed S4 and separate operator clearance required before phase 2

No shared file edits, publication or live mutation. Phase 1 has six new paths only. Refresh both path inventories before changing product code.

<!-- fr:journal kind=discovery scope=plan id=p1-boundaries created=2026-12-17T15:14:59+00:00 phase=1 -->
### p1-boundaries · discovery · index block uses _find_block_range shared by extract, patch, and check (phase 1)

A single `_find_block_range(text, slug) -> (start, end) | None` helper
provides the byte-level block position used by `extract_block`, `patch_index`
and internally by `check_index`. This keeps the boundary parser in one place
and means all three functions raise `IndexBlockError` on the same malformed
conditions (open with no close, nested open marker). CRLF is handled by
stripping `\r` from each line's right side before comparing against the
fixed markers; the original bytes are preserved in the returned slice and in
the patched result.

<!-- fr:journal kind=discovery scope=plan id=p1-unsupported created=2026-12-17T15:14:59+00:00 phase=1 -->
### p1-unsupported · discovery · NativeSnapshot.children=None is 'unsupported', empty tuple is 'supported, no children' (phase 1)

The distinction between an unsupported forge (forge adapter explicitly reports
no native sub-issue capability; `children=None`) and a supported forge with no
children (`children=()`) is load-bearing: `close_verdict` skips the native
check only for `None`, and `admission_verdict` skips the children check only
for `None`. Unknown child state (`IssueState.UNKNOWN`) within a supported
snapshot blocks close just as `OPEN` does — unknown cannot authorize closure
(R16). Tests in `test_issue_relations.py` cover all four cases explicitly.

<!-- fr:journal kind=discovery scope=plan id=p1-crlf created=2026-12-17T15:14:59+00:00 phase=1 -->
### p1-crlf · discovery · fill_issue_ref uses CRLF-aware section regex with \r? before $ (phase 1)

`re.search(r'(?m)^## Sub-features[ \t]*\r?$', text)` correctly matches both
LF and CRLF line endings. The plain `$` in multiline mode matches before `\n`
but leaves `\r` on the line, causing the regex to fail on CRLF input.
Identified during the green run; fixed with the `\r?` anchor.

<!-- fr:journal kind=discovery scope=plan id=p1-default-branch created=2026-12-17T15:14:59+00:00 phase=1 -->
### p1-default-branch · discovery · plan_publication branch-safety check only blocks when IDs are missing (phase 1)

The DEFAULT / UNKNOWN / DETACHED branch refusal is conditional: it only fires
when at least one sub-feature issue (or the epic parent issue) is absent and
needs to be created and persisted. When all IDs are already in the epic file,
a re-run on any branch is allowed for index refresh and link attachment.
This avoids blocking `fr epic publish` for the common re-check/update case.

<!-- fr:journal kind=decision scope=plan id=queue-priority created=2026-12-17T15:14:59+00:00 -->
### queue-priority · decision · Separate #2054 reservations from any future integration

Approved base preparation only after clean P1 checkpoint: private main e0413fc79e9d, non-rewriting merge, stop on drift, conflict or refusal. No publication.
Hold integration pending final coordination. Exclude triage/queue_exec.py, triage/wave_queue.py, git.py, placement/unconverted.py, acceptance/fold.py, CI and queue-build and CI-quiet-reads tests. Defer docs/explainers/fr-{triage,acceptance}.md and docs/reference/acceptance-matrix.md to #2054 and reconcile currency on approved latest base.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r1 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r1 · finding [open] (reviewer: in scope) · Model trusted recovery and persistence before creating missing issues. (phase 1)

EpicCoreReview (plain-text report) p1-r1: Model trusted recovery and persistence before creating missing issues.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r2 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r2 · finding [open] (reviewer: in scope) · Reject duplicate, self-linked, invalid and foreign issue identities. (phase 1)

EpicCoreReview (plain-text report) p1-r2: Reject duplicate, self-linked, invalid and foreign issue identities.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r3 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r3 · finding [open] (reviewer: in scope) · Refuse incomplete or identity-mismatched relationship snapshots. (phase 1)

EpicCoreReview (plain-text report) p1-r3: Refuse incomplete or identity-mismatched relationship snapshots.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r4 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r4 · finding [open] (reviewer: in scope) · Check existing child parentage before proposing parent creation. (phase 1)

EpicCoreReview (plain-text report) p1-r4: Check existing child parentage before proposing parent creation.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r5 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r5 · finding [open] (reviewer: in scope) · Plan index initialization, drift refusal and unchanged replay distinctly. (phase 1)

EpicCoreReview (plain-text report) p1-r5: Plan index initialization, drift refusal and unchanged replay distinctly.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r6 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r6 · finding [open] (reviewer: in scope) · Make fallback references idempotent and reject conflicting parent text. (phase 1)

EpicCoreReview (plain-text report) p1-r6: Make fallback references idempotent and reject conflicting parent text.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r7 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r7 · finding [open] (reviewer: in scope) · Support parent front-matter identity persistence. (phase 1)

EpicCoreReview (plain-text report) p1-r7: Support parent front-matter identity persistence.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r8 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r8 · finding [open] (reviewer: in scope) · Edit the parsed child row exactly and reparse the result. (phase 1)

EpicCoreReview (plain-text report) p1-r8: Edit the parsed child row exactly and reparse the result.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r9 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r9 · finding [open] (reviewer: in scope) · Reject ambiguous, foreign and partial index boundaries. (phase 1)

EpicCoreReview (plain-text report) p1-r9: Reject ambiguous, foreign and partial index boundaries.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r10 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r10 · finding [open] (reviewer: in scope) · Validate the complete machine payload and known dependency graph. (phase 1)

EpicCoreReview (plain-text report) p1-r10: Validate the complete machine payload and known dependency graph.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r11 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r11 · finding [open] (reviewer: in scope) · Require exactly one machine line inside a complete block. (phase 1)

EpicCoreReview (plain-text report) p1-r11: Require exactly one machine line inside a complete block.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r12 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r12 · finding [open] (reviewer: in scope) · Distinguish a missing live index from a matching index. (phase 1)

EpicCoreReview (plain-text report) p1-r12: Distinguish a missing live index from a matching index.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r13 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r13 · finding [open] (reviewer: in scope) · Canonicalize same-repository references in rendered data. (phase 1)

EpicCoreReview (plain-text report) p1-r13: Canonicalize same-repository references in rendered data.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r14 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r14 · finding [open] (reviewer: in scope) · Reject reserved marker injection through the epic title. (phase 1)

EpicCoreReview (plain-text report) p1-r14: Reject reserved marker injection through the epic title.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r15 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r15 · finding [open] (reviewer: in scope) · Bound reconciliation diff output. (phase 1)

EpicCoreReview (plain-text report) p1-r15: Bound reconciliation diff output.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r16 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r16 · finding [open] (reviewer: in scope) · Preserve the protected parent in generated Refs. (phase 1)

EpicCoreReview (plain-text report) p1-r16: Preserve the protected parent in generated Refs.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r17 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### core-review-p1-r17 · finding [open] (reviewer: in scope) · Refuse closure on unknown supported issue state. (phase 1)

EpicCoreReview (plain-text report) p1-r17: Refuse closure on unknown supported issue state.

<!-- fr:journal kind=finding scope=plan id=p1b-r1 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### p1b-r1 · finding [open] (reviewer: in scope) · Authored epic content can inject a recovery marker and cause adoption of an unrelated trusted issue. (phase 1)

PhaseOneWitness p1b-r1: Authored epic content can inject a recovery marker and cause adoption of an unrelated trusted issue.

<!-- fr:journal kind=finding scope=plan id=p1b-r2 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### p1b-r2 · finding [open] (reviewer: in scope) · Contradictory native parent and child reads can suppress a missing link or schedule a duplicate attachment. (phase 1)

PhaseOneWitness p1b-r2: Contradictory native parent and child reads can suppress a missing link or schedule a duplicate attachment.

<!-- fr:journal kind=finding scope=plan id=p1b-r3 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### p1b-r3 · finding [open] (reviewer: in scope) · Publication preflight proposes a cyclic attachment when the proposed parent is already a child of the member. (phase 1)

PhaseOneWitness p1b-r3: Publication preflight proposes a cyclic attachment when the proposed parent is already a child of the member.

<!-- fr:journal kind=finding scope=plan id=p1b-r4 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### p1b-r4 · finding [open] (reviewer: in scope) · Parent ID insertion breaks valid indented YAML front matter. (phase 1)

PhaseOneWitness p1b-r4: Parent ID insertion breaks valid indented YAML front matter.

<!-- fr:journal kind=finding scope=plan id=p1b-r5 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### p1b-r5 · finding [open] (reviewer: in scope) · Rendering duplicate canonical child references produces an index the machine reader rejects. (phase 1)

PhaseOneWitness p1b-r5: Rendering duplicate canonical child references produces an index the machine reader rejects.

<!-- fr:journal kind=finding scope=plan id=p1b-r6 created=2026-12-17T15:25:45+00:00 phase=1 state=open review_scope=in -->
### p1b-r6 · finding [open] (reviewer: in scope) · Unsupported-forge fallback mistakes ordinary prose beginning Part of for a conflicting parent reference. (phase 1)

PhaseOneWitness p1b-r6: Unsupported-forge fallback mistakes ordinary prose beginning Part of for a conflicting parent reference.

<!-- fr:journal kind=review scope=plan id=p1-independent-review created=2026-12-17T15:25:45+00:00 phase=1 -->
### p1-independent-review · review · Index, publication replay and parent decisions: 23 findings addressed (phase 1)

EpicCoreReview returned 17 findings as plain text; the reviewer role could not emit the required fenced evidence. Recorded each with its original id in the body. PhaseOneWitness independently reviewed the corrected implementation and returned six more findings. All fixed in the same six paths. Earlier discoveries about _find_block_range and heading regex are superseded by find_index and parsed row coordinates. Scoped checks: 84 passed; Ruff and mypy clean. No adapter or installed walk evidence.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r1-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r1 -->
### core-review-p1-r1-resolved · finding [fixed] · resolves core-review-p1-r1: Model trusted recovery and persistence before creating missing issues. (phase 1)

Require a complete per-role scan and one trusted exact marker; SaveIssue precedes dependent actions. Test each create-to-save interruption.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r2-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r2 -->
### core-review-p1-r2-resolved · finding [fixed] · resolves core-review-p1-r2: Reject duplicate, self-linked, invalid and foreign issue identities. (phase 1)

Canonical positive IDs, case-normalized repo, unique members including parent; invalid and foreign refs refuse.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r3-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r3 -->
### core-review-p1-r3-resolved · finding [fixed] · resolves core-review-p1-r3: Refuse incomplete or identity-mismatched relationship snapshots. (phase 1)

Every existing ID needs matching readable non-PR evidence of the promised capability; missing, wrong and unknown snapshots refuse.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r4-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r4 -->
### core-review-p1-r4-resolved · finding [fixed] · resolves core-review-p1-r4: Check existing child parentage before proposing parent creation. (phase 1)

Test child parentage before returning even the first create, including no parent ID.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r5-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r5 -->
### core-review-p1-r5-resolved · finding [fixed] · resolves core-review-p1-r5: Plan index initialization, drift refusal and unchanged replay distinctly. (phase 1)

Validate live drift before proposing actions, distinguish initialization and replacement, and leave an empty plan on replay.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r6-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r6 -->
### core-review-p1-r6-resolved · finding [fixed] · resolves core-review-p1-r6: Make fallback references idempotent and reject conflicting parent text. (phase 1)

Read fallback lines from child evidence; accept one correct parent, refuse conflicts and skip duplicates on replay.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r7-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r7 -->
### core-review-p1-r7-resolved · finding [fixed] · resolves core-review-p1-r7: Support parent front-matter identity persistence. (phase 1)

Persist parent in front matter, preserving comments, existing null fields and CRLF, and reparse.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r8-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r8 -->
### core-review-p1-r8-resolved · finding [fixed] · resolves core-review-p1-r8: Edit the parsed child row exactly and reparse the result. (phase 1)

Use parsed row line and issue span, not a heading search. Fenced example, indentation and trailing bytes are covered.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r9-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r9 -->
### core-review-p1-r9-resolved · finding [fixed] · resolves core-review-p1-r9: Reject ambiguous, foreign and partial index boundaries. (phase 1)

One marker stream across the entire body: refuse duplicate, nested, foreign, orphan or incomplete blocks.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r10-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r10 -->
### core-review-p1-r10-resolved · finding [fixed] · resolves core-review-p1-r10: Validate the complete machine payload and known dependency graph. (phase 1)

Strict base64, UTF-8 and closed JSON shape; reject duplicate keys, invalid IDs, unknown dependencies and cycles.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r11-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r11 -->
### core-review-p1-r11-resolved · finding [fixed] · resolves core-review-p1-r11: Require exactly one machine line inside a complete block. (phase 1)

Exactly one data line inside one complete block is required even for admission evidence.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r12-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r12 -->
### core-review-p1-r12-resolved · finding [fixed] · resolves core-review-p1-r12: Distinguish a missing live index from a matching index. (phase 1)

Report missing index at check; only patch can initialize an unmarked body.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r13-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r13 -->
### core-review-p1-r13-resolved · finding [fixed] · resolves core-review-p1-r13: Canonicalize same-repository references in rendered data. (phase 1)

Render same-repo issues as #N in both readable and encoded forms.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r14-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r14 -->
### core-review-p1-r14-resolved · finding [fixed] · resolves core-review-p1-r14: Reject reserved marker injection through the epic title. (phase 1)

Check the whole rendered human section including the title for reserved markers.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r15-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r15 -->
### core-review-p1-r15-resolved · finding [fixed] · resolves core-review-p1-r15: Bound reconciliation diff output. (phase 1)

Bound displayed unified diff by lines and characters with explicit truncation.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r16-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r16 -->
### core-review-p1-r16-resolved · finding [fixed] · resolves core-review-p1-r16: Preserve the protected parent in generated Refs. (phase 1)

Use Refs of the protected parent; blocking children remain separate and named.

<!-- fr:journal kind=finding scope=plan id=core-review-p1-r17-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=core-review-p1-r17 -->
### core-review-p1-r17-resolved · finding [fixed] · resolves core-review-p1-r17: Refuse closure on unknown supported issue state. (phase 1)

Refuse an unknown supported snapshot even without children. Unsupported is explicitly unchecked.

<!-- fr:journal kind=finding scope=plan id=p1b-r1-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=p1b-r1 -->
### p1b-r1-resolved · finding [fixed] · resolves p1b-r1: Authored epic content can inject a recovery marker and cause adoption of an unrelated trusted issue. (phase 1)

Reject recovery markers in authored rendering and inside an existing index during adoption.

<!-- fr:journal kind=finding scope=plan id=p1b-r2-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=p1b-r2 -->
### p1b-r2-resolved · finding [fixed] · resolves p1b-r2: Contradictory native parent and child reads can suppress a missing link or schedule a duplicate attachment. (phase 1)

Refuse either disagreement between exhaustive native children and the child parent lookup before writes.

<!-- fr:journal kind=finding scope=plan id=p1b-r3-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=p1b-r3 -->
### p1b-r3-resolved · finding [fixed] · resolves p1b-r3: Publication preflight proposes a cyclic attachment when the proposed parent is already a child of the member. (phase 1)

Check both known reverse edges before planning an attachment.

<!-- fr:journal kind=finding scope=plan id=p1b-r4-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=p1b-r4 -->
### p1b-r4-resolved · finding [fixed] · resolves p1b-r4: Parent ID insertion breaks valid indented YAML front matter. (phase 1)

Carry the mapping indentation through parent insertion and verify LF and CRLF.

<!-- fr:journal kind=finding scope=plan id=p1b-r5-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=p1b-r5 -->
### p1b-r5-resolved · finding [fixed] · resolves p1b-r5: Rendering duplicate canonical child references produces an index the machine reader rejects. (phase 1)

Reject canonical duplicates including qualified and bare spellings at render.

<!-- fr:journal kind=finding scope=plan id=p1b-r6-resolved created=2026-12-17T15:25:45+00:00 phase=1 state=fixed resolves=p1b-r6 -->
### p1b-r6-resolved · finding [fixed] · resolves p1b-r6: Unsupported-forge fallback mistakes ordinary prose beginning Part of for a conflicting parent reference. (phase 1)

Match issue references, not ordinary Part of prose. Reject duplicate and conflicting references.

<!-- fr:journal kind=decision scope=plan id=transport-only created=2026-12-17T17:45:35+00:00 phase=2 -->
### transport-only · decision · Private phase 2 task 1 only: both transports, guard classifications, tests and cleared captures (phase 2)

S4 landed, both inventories reconciled; t4d explicitly cleared T1 only. No partial phase completion, T2 stays pending including all CLI generation; no publication. Use only public derio-net/super-fr reads for fixtures. No other external actions.

<!-- fr:journal kind=discovery scope=plan id=p2-native-transports created=2026-12-17T17:59:45+00:00 phase=2 -->
### p2-native-transports · discovery · Native GitHub operations: private T1 checkpoint 0247cf5ebf only (phase 2)

EpicTransports returned blocked before T2. Both clients implement list_sub_issues, parent_issue and attach_sub_issue; preview and stealth block the write. Only the specific no-parent 404 for a readable issue denotes absence. Counts and GraphQL cursor progress detect short reads. No reparent or retry. Task review found REST needed to confirm the edge after POST, now covered on both outcomes. Public captures: six REST and four GraphQL, including four anonymous REST GETs; byte and privacy checks passed. No live mutations.

<!-- fr:journal kind=decision scope=plan id=p2-stop-before-publication created=2026-12-17T17:59:45+00:00 phase=2 -->
### p2-stop-before-publication · decision · Operator hold before P2.T2; no phase completion, generation or publication (phase 2)

Checkpoint 0247cf5ebf: scoped pytest --fr-ended (both clients, REST contracts and isolation, host, archive preview, write and issue-read policy, issue relations) 295 passed, one APFS skip. Ruff lint and format clean on 11 files; mypy clean on nine. Advisory only. Resume P2.T2 only after separate clearance including cli.md and renewed path reconciliation; the full review-phase, P3 and delivery remain pending.

<!-- fr:journal kind=discovery scope=plan id=p2-all-state-recovery created=2026-12-17T18:30:09+00:00 phase=2 -->
### p2-all-state-recovery · discovery · Scan all issue states independently of batch support (phase 2)

Closed issues carrying a unique trusted marker are adopted without reopening, even past page one. Incomplete and ambiguous reads block creation. The placement callback persists only the ID; retries never replay forge writes. Private T2 checkpoint 02760701d4, #2093 note preserved. Merged-base T1: 295 passed, one APFS skip. T2: 268 passed including both host-trust checks. Offline epics.sh passed using this workspace venv in a disposable credential-free fixture. No install or live mutation. Protected candidate walk remains owed for all three P2 rows. Hold before phase 3 and publication.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · A guessed conventional branch can authorize ID commits on the actual product default branch. (phase 2)

EpicPhaseTwoReview: With origin/main present, default release and no origin HEAD, a conventional-name fallback authorized writes.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · GitLab and Gitea publication skips write authorization, and Gitea accepts unknown issue availability. (phase 2)

EpicPhaseTwoReview: A user able to create but not edit could strand a child before the parent edit fails.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · Lossy body projections can erase author text or hide recovery evidence on malformed forge responses. (phase 2)

EpicPhaseTwoReview: A fresh REST issue without body was treated as blank. Malformed falsey fallback bodies hid markers.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · Deterministically unsavable YAML issue fields are discovered only after creating the issue. (phase 2)

EpicPhaseTwoReview: Aliased and duplicate null parent fields can parse but cannot be safely edited.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Indirect native parent cycles are not rejected before creating and committing other issues. (phase 2)

EpicPhaseTwoReview: A proposed parent may be below a charted child through another project.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · Publication uses the SSH remote hostname instead of the canonical forge web base for links and create validation. (phase 2)

EpicPhaseTwoReview: Enterprise aliases and HTTP Gitea web ports gave incorrect links and uncertain create acknowledgements.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Quiet online checks require a writer worktree and fail on detached reader snapshots. (phase 2)

EpicPhaseTwoReview: The comparison requested the writer home even when it needed only the tracking ref.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-17T18:43:44+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Render and publication preview can migrate and commit stale artifacts before reaching their no-write paths. (phase 2)

EpicPhaseTwoReview: The root migration callback ran before the new preview verbs.

<!-- fr:journal kind=review scope=plan id=p2-independent-review created=2026-12-17T18:43:44+00:00 phase=2 -->
### p2-independent-review · review · Forge transport and publication review: eight findings addressed (phase 2)

EpicPhaseTwoReview raised p2-r1 through p2-r8, all in scope, repaired at 4a4fcd465b. Scoped pytest --fr-ended: 81 publication and host cases plus 599 related CLI, trigger, adapter and contract cases passed; APFS skipped one archive filename case. Ruff lint/format clean and mypy clean for seven product files. Wider test typing reported 83 unrelated existing diagnostics across five files. Docs check: 36 current. Offline advisory epics.sh passed using the workspace venv in a disposable fixture. Protected candidate evidence remains owed. No publication or phase 3 authorization.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: A guessed conventional branch can authorize ID commits on the actual product default branch. (phase 2)

Require positive origin HEAD or checkout-bound CI evidence matching the verified remote ref for ID saves. Both repo and quiet regression cases leave the forge untouched.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: GitLab and Gitea publication skips write authorization, and Gitea accepts unknown issue availability. (phase 2)

Require explicitly enabled issues and project write evidence from the guarded GitLab project endpoint or Gitea repository. Real-adapter denials, positive previews, GitLab unknown-host refusal before process launch and separate unsupported batch reads passed.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: Lossy body projections can erase author text or hide recovery evidence on malformed forge responses. (phase 2)

Validate raw presence and string or null before projecting REST view and scans, GitLab descriptions and Gitea bodies. Missing and false fresh reads refuse the edit; null initializes. Corrupt fallback scans refuse creation.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: Deterministically unsavable YAML issue fields are discovered only after creating the issue. (phase 2)

Exercise the same insertion and reparse in memory for every missing ID before applying the plan. Both uneditable sources refuse before creation.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Indirect native parent cycles are not rejected before creating and committing other issues. (phase 2)

Follow parent reads to the root, tracking charted, recovered and visited identities. Charted ancestors, repeated nodes and failed reads stop before mutation; unrelated ancestry succeeds.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: Publication uses the SSH remote hostname instead of the canonical forge web base for links and create validation. (phase 2)

Use declared host over SSH alias and fallback project web identity for rendering and issue URL validation. Enterprise alias and HTTP Gitea non-default web port exercised through the CLI.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Quiet online checks require a writer worktree and fail on detached reader snapshots. (phase 2)

Resolve snapshot-relative paths and fetch the quiet ref through the product repository. Detached online check verified links without creating a worktree.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-17T18:43:44+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Render and publication preview can migrate and commit stale artifacts before reaching their no-write paths. (phase 2)

Classify only epic render and publish without an effective --yes under existing dry-run refusals. Root CLI tests verified unchanged stale files and HEAD in interactive, CI and noninteractive contexts, option boundaries, real apply and other verbs still migrating.

<!-- fr:journal kind=discovery scope=plan id=p3-owed-guidance created=2026-12-17T19:41:21+00:00 phase=3 -->
### p3-owed-guidance · discovery · Choosing Closes or Refs off the default branch needs a child read (phase 3)

The inherited owed-close-at-merge row promises no off-default close. The older 2026-11-15-owed-archive-side-effects spec also said no forge call (lines 77 and 233). Under R16 the child check supersedes that no-read expectation, not the mutation ban. The off-default scenario records the exact read for example-org/widgets#1; open or unknown children require Refs, and the default-branch leaf still closes exactly once.

<!-- fr:journal kind=discovery scope=plan id=p3-private-proof created=2026-12-17T19:41:21+00:00 phase=3 -->
### p3-private-proof · discovery · Local proof of the parent invariant; protected candidate walk still owed (phase 3)

EpicClosure returned blocked on environment-specific ANSI comparisons and the parent-owned verification. After 23 red T1 and 24 red T2 tests the private implementation is a046038405, documentation stamps 62770db69c. Other scoped files: 1,839 passed and one skipped. Inherited NO_COLOR removed ANSI in five captures (37/42); all 42 passed with only NO_COLOR unset in that pytest subprocess. Inherited omp identity overrode the Claude fixtures (280/287: two session, two model and three transcript mismatches); the authorized isolated CLI pytest subprocess started with PI_SESSION_ID, PI_SESSION_FILE and FR_HARNESS unset and passed 287/287. Host workflow unchanged. A combined 460s invocation timed out; results are from the complete split files. Ruff check and format: 56 files; mypy: 23 product files; docs check: 36 current. Nine local advisory scenarios passed in disposable credential-free repos with file-only git, including both privacy-denied pairs and private membership, gates and the last child. No installed candidate or live forge evidence. Acceptance epic-close-invariant remains walk-owed.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-17T19:41:21+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

One native child verdict handles holds, transport preconditions and safe close guidance. Caller preflight still precedes its first issue write.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-17T19:41:21+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

Shared live admission uses intake author trust and the validated index. Owed and brief generation and the live PR check distinguish any child from an open one, using normalized references.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · Live PR inherited the fork identity (phase 3)

EpicPhaseThreeReview: deliver.py:400,433 looked up bare and GH- references in origin even when the explicit PR URL names upstream.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · Enterprise host alias hid same-forge URL (phase 3)

EpicPhaseThreeReview: deliver.py:439-446 treated linked issues on the configured host as foreign when origin was an SSH alias.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · Shared keyword repair could propose closing a parent (phase 3)

EpicPhaseThreeReview: deliver.py:382-400 proposed a new closing keyword on the tail of a shared list without checking that issue.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · Quoted fences outlived their quote (phase 3)

EpicPhaseThreeReview: pr_body.py:277-294 skipped a later unquoted closing keyword after a fence inside a block quote.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · Incidental verbs and finding states blocked nonclosing mentions (phase 3)

EpicPhaseThreeReview: pr_body.py:326-328 matched any keyword anywhere on a reference line, including a trailing fixed status.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · Adopted issue discharge text authorized an unchecked close (phase 3)

EpicPhaseThreeReview: trackers.py:285 and close.py:470-479 used static close-by-hand guidance for a kept or already-passed issue.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · A stale singleton brief recommended an inadmissible issue (phase 3)

EpicPhaseThreeReview: batch_dispatch.py:829-834 checked child eligibility but not a trusted live index before recommending --issue.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r8 · finding [open] (reviewer: in scope) · Plain forge admission failed at the recovery scan cap (phase 3)

EpicPhaseThreeReview: guards.py:33-39 scanned a whole GitLab or Gitea project and refused ordinary leaves in projects at the scan cap.

<!-- fr:journal kind=finding scope=plan id=p3-r9 created=2026-12-17T19:57:44+00:00 phase=3 state=open review_scope=in -->
### p3-r9 · finding [open] (reviewer: in scope) · Invalid zero issue crashed owed guidance (phase 3)

EpicPhaseThreeReview: journal_cmd.py:905 and pr_body.py:954 received zero from own_issue and could fail after recording a discharge.

<!-- fr:journal kind=review scope=plan id=p3-independent-review created=2026-12-17T19:57:44+00:00 phase=3 -->
### p3-independent-review · review · Independent review of R16–R17: nine in scope, all fixed (phase 3)

EpicPhaseThreeReview examined the implementation from 35f0d062a9 to 62770db69c. Verified the nine returned findings against the spec and callers. Corrected in d445f29d7b. Post-fix local pytest over 22 affected files: 1,069 passed, one skipped. All 42 verdict checks passed separately with only NO_COLOR unset in pytest, the fixture host matching its PR; assertions and byte captures unchanged. Five affected advisory scenarios passed in file-only disposable fixtures: owed-close-at-merge, triage-claims-expired/held, cloud-triage-privacy-guard, printed-commands-run. Ruff on 21 files and mypy on ten modules clean, 36 docs current. No driver, live forge, queue, CI or shared writes. Protected candidate walk owed; operator hold before further workflow activity or publication.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: Live PR inherited the fork identity (phase 3)

d445f29d7b: Use the explicit PR repository for bare references; only a branch or number falls back to origin. Upstream parent with a childless fork counterpart now refuses both forms.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: Enterprise host alias hid same-forge URL (phase 3)

d445f29d7b: Target the resolved forge host before the origin hostname. The fixture checks the real GHE URL against the same parent and refuses a mismatched PR host before any child lookup.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: Shared keyword repair could propose closing a parent (phase 3)

d445f29d7b: Preflight the proposed corrections through the live verdict, deduplicated with the actual closes. Both same-line and wrapped tails name the blocking child and give Refs, never an unsafe repair.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: Quoted fences outlived their quote (phase 3)

d445f29d7b: Track quote depth at fence entry; leaving the quote ends that block before looking at the current line. Nested and blank-line cases exercise real closing refs.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: Incidental verbs and finding states blocked nonclosing mentions (phase 3)

d445f29d7b: Use the same immediately preceding keyword test as the shared-keyword rule, preserving real references below the render marker. Refs, a rendered finding and prose do not perform child queries.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: Adopted issue discharge text authorized an unchecked close (phase 3)

d445f29d7b: Durable guidance uses Refs. Only the live same-repo check in the guarded console path can suggest a manual close. Tests cover a leaf, all-closed children, an open child, unknown child state and failed reads, with no adopted close.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: A stale singleton brief recommended an inadmissible issue (phase 3)

d445f29d7b: After the native check, the single-member brief uses the same index and trust rule as admission. A trusted or unreadable author prevents --issue, unlike an untrusted author; explicit close eligibility is separate.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r8 -->
### p3-r8-resolved · finding [fixed] · resolves p3-r8: Plain forge admission failed at the recovery scan cap (phase 3)

d445f29d7b: Use the issue-specific GitLab or Gitea endpoint with identity, state, body, PR and author validation. Cases beyond 10,000, malformed records, trusted indexes, untrusted authors and unknown-host denial preserve the unsupported batch capability.

<!-- fr:journal kind=finding scope=plan id=p3-r9-resolved created=2026-12-17T19:57:44+00:00 phase=3 state=fixed resolves=p3-r9 -->
### p3-r9-resolved · finding [fixed] · resolves p3-r9: Invalid zero issue crashed owed guidance (phase 3)

d445f29d7b: The shared own_issue parser refuses nonpositive or unrepresentable numbers and malformed URLs. Short, qualified and URL zero references record the discharge but trigger no forge call or PR close.
