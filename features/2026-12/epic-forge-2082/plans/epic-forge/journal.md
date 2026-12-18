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

<!-- fr:journal kind=review scope=plan id=epic-grouped-lens-history created=2026-12-18T11:20:12+00:00 -->
### epic-grouped-lens-history · review · Historical grouped review only: 24 fixed findings; fr could not observe the group

The grouped dispatch receipt was not readable by fr (refused: EpicDocsLens names no subagent this session dispatched). Historical round from private pending record b200b3141d below; these are the original reviewers and their findings, not the separately dispatched formal returns. All 24 were fixed before individual dispatch.

EpicDocsLens (11), EpicErrorsLens (7) and EpicSecurityLens (6) reviewed the feature against 458fbf54656e. Shared corrections in 1064f9adba and shape 4f06941b5d. Advisory caller tests: 1043 passed, two failed (archive fixture origin and forge-write ownership). Fixed both and reran the affected CLI, publication, dispatch, undispatch and write gate checks: 233 passed. Ruff check and formatting green for 17 files, mypy for ten modules; 36 documentation pages current. No live publication of an epic or claim of an operator walk.

Original grouped dispatches: docs-accuracy=EpicDocsLens,errors=EpicErrorsLens,security=EpicSecurityLens

l-docs-accuracy-r1 | in | Document stealth online-check refusal for epics with parent issue numbers.
EpicDocsLens: docs/epics.md:250 omits the online check in stealth.
fixed: 1064f9adba: Explain why an issue-backed chart under stealth needs check --offline; no tracking URL is exposed.

l-docs-accuracy-r2 | in | Archiving changes the rendered link and leaves a published index failing an unrepairable named check.
EpicDocsLens: A named repo check after archival renders a link that publication never wrote.
fixed: 1064f9adba: Compare using the original live link from Layout, still reading the archived content. The named CLI test verifies acceptance, refusal to republish and detection of a changed block.

l-docs-accuracy-r3 | in | Remove the stale unconditional manual-close remedy for mismatched trackers.
EpicDocsLens: docs/gate-backfill.md:174 recommends closing a mismatched tracker without a child check.
fixed: 1064f9adba: Give the same reconciliation remedy as gatebackfill/apply.py rather than authorizing a close.

l-docs-accuracy-r4 | in | Backfill dry-run invalid-decision guidance still recommends manual issue closure without checking children.
EpicDocsLens: Invalid tick and na decisions print an unchecked close instruction.
fixed: 1064f9adba: Remove the hint from gatebackfill/render.py. Both invalid decisions now receive alternatives without any close instruction or command.

l-docs-accuracy-r5 | in | Explain that a blocked duplicate prevents the entire adoption entry before any write.
EpicDocsLens: The guide omits the preflight of duplicates before adoption.
fixed: 1064f9adba: Document that a blocked duplicate stops the entry before PR label and adoption writes when comments are enabled; covered by test_duplicate_parent_blocks_adoption_before_any_write.

l-docs-accuracy-r6 | in | Document omission of blocked discharged trackers from the dry-run close plan.
EpicDocsLens: An ineligible discharged tracker is not included in the dry-run plan.
fixed: 1064f9adba: Explain the omission and note, then repeat the dry run after the blocker clears. The close-plan tests exercise held and eligible trackers.

l-docs-accuracy-r7 | in | Distinguish per-phase undispatch checks and partial success from apply's full preflight.
EpicDocsLens: The dispatch guide conflates apply and undispatch preflight.
fixed: 1064f9adba: Distinguish apply checking the whole set from undispatch checking each phase and retaining a failed field while others may clear.

l-docs-accuracy-r8 | in | Document that the 10,000-issue fallback scan cap also blocks known-ID refresh and online check.
EpicDocsLens: Known IDs trigger the 10,000-issue limit on non-native forges.
fixed: 1064f9adba: Use direct issue reads for refresh, check and verification, and explain the remaining cap on discovery. See l-errors-r2.

l-docs-accuracy-r9 | in | Qualify GitLab publication support because subgroup origins are rejected.
EpicDocsLens: Publication accepts two-part repository identities only.
fixed: 1064f9adba: State the GitLab subgroup restriction explicitly. No change to identity grammar.

l-docs-accuracy-r10 | in | Correct fallback child-link ordering in the shape and document accepted short parent references.
EpicDocsLens: The shape puts every plain link after ID persistence and the guide omits short references.
fixed: 1064f9adba: Show plain parent lines at creation and later reconciliation. Document recognition of matching Part of #n lines.

l-docs-accuracy-r11 | in | Correct the one-line-per-problem promise for multiline index drift diagnostics.
EpicDocsLens: Drift output can span several lines.
fixed: 1064f9adba: Replace the one-line promise with the multiline diff and exit statuses.

l-errors-r1 | in | List-contained fences can hide a subsequent real closing keyword from delivery.
EpicErrorsLens: The close scanner treated a list fence as a document fence after the list ended.
fixed: 1064f9adba: Track quote and list boundaries, including indentation, and process the first outside line as prose. Tests cover ordered, nested, indented and continuation examples.

l-errors-r2 | in | Capped discovery scans strand fallback publication even with all IDs saved.
EpicErrorsLens: Known fallback issue reads used the capped discovery scan.
fixed: 1064f9adba: Reserve scans for missing IDs. Reuse the single-issue reader with exact identity and shape validation; regression tests disallow scans and reject wrong, ambiguous and unreadable results before writes.

l-errors-r3 | in | Malformed REST create responses bypass uncertain-create recovery guidance.
EpicErrorsLens: Malformed REST create JSON bypassed uncertain-create guidance.
fixed: 1064f9adba: Translate JSON decoding errors to GhError. The create boundary reports the role and marker for reconciliation without retrying.

l-errors-r4 | in | Admission misreports invalid triage configuration as an access failure.
EpicErrorsLens: Invalid triage configuration was reported as missing access.
fixed: 1064f9adba: Return an actionable configuration-specific refusal naming the triage file and default ref, not the contents of invalid YAML.

l-errors-r5 | in | Child-read failures silently downgrade generated references without an actionable diagnostic.
EpicErrorsLens: A failed child read silently downgraded the brief and could omit its issue.
fixed: 1064f9adba: Keep Refs and no issue anchor, but retain a safe failure category and print the warning outside the worker brief. The timeout test verifies both the warning and absence of the private request.

l-errors-r6 | in | Publication can install an index whose identifiers its own reader rejects.
EpicErrorsLens: Unicode decimal suffixes passed the chart parser but not the machine index.
fixed: 1064f9adba: Use the same ASCII identifier grammar for rendering and reading, and parse the generated block before any mutation. Exercise a non-ASCII suffix with zero writes.

l-errors-r7 | in | Non-atomic identity persistence can truncate the epic after issue creation.
EpicErrorsLens: Direct writes could truncate the only chart after issue creation.
fixed: 1064f9adba: Write and restore IDs with the existing atomic text helper on both placement paths. A simulated replacement failure leaves the original bytes intact and retry recovers rather than duplicates.

l-security-r1 | in | Publication accepts a different forge host when no host is explicitly declared.
EpicSecurityLens: Project URL validation ignored the inferred forge host.
fixed: 1064f9adba: Bind the returned web hostname to the resolved checkout host even with no declaration. Matching slug on a different host refuses before any write.

l-security-r2 | in | Authored epic fields can inject trusted debt-digest markers into published issues.
EpicSecurityLens: Debt and acceptance control markers in authored fields could become trusted issue text.
fixed: 1064f9adba: Reject fr control comments in authored content before creation. Tests inject both digest markers in Builds and assert no writes.

l-security-r3 | in | Markdown list fences can conceal real closing keywords from the delivery gate.
EpicSecurityLens: An unterminated list fence concealed a real parent closing instruction.
fixed: 1064f9adba: Use the container boundary fix and regression cases from l-errors-r1; fenced examples stay inert and a closing instruction outside the item is visible.

l-security-r4 | in | GitLab and Gitea run admission discard configured trusted authors.
EpicSecurityLens: Plain-forge run admission skipped configured trusted authors.
fixed: 1064f9adba: Read reviewed trust from the configuration space default ref, never the feature checkout, for a valid index on a fallback forge. Exercise configured and branch-only authors and invalid config.

l-security-r5 | in | Publication timeout errors expose issue titles and bodies through CLI arguments.
EpicSecurityLens: Timeout messages could echo the entire issue title and body.
fixed: 1064f9adba: Report write failure categories and recovery identities, not request arguments. Create and edit timeout tests protect both submitted and preexisting author text.

l-security-r6 | in | Reconciliation diffs print unredacted forge-controlled terminal content.
EpicSecurityLens: Live index diffs exposed credentials and terminal controls.
fixed: 1064f9adba: Apply credential redaction and hidden-character replacement only to displayed lines. Both sides are sanitized while comparison remains exact and bounded.

<!-- fr:journal kind=review scope=plan id=epic-lens-review created=2026-12-18T11:20:12+00:00 -->
### epic-lens-review · review · Individual re-dispatch: docs-accuracy, errors and security

Three separately observed reviews: EpicDocsReceipt (6), EpicErrorsReceipt (6), EpicSecurityReceipt (5). All 17 in scope; fixed in 642dab5936. Advisory verification: 1058 passed, 1 skipped and one bare HTTP 429 diagnostic failed; after correcting classification, 514 passed including that case, plus 42 verdict tests with NO_COLOR unset only for that file. Ruff and format passed on 26 files, mypy on 12 source files, 36 docs current. Offline epics.sh passed using the worktree venv, not candidate evidence.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r12 · finding [open] (reviewer: in scope) · A quiet refresh with complete IDs can overwrite a newer published index using stale local content.

Individual review EpicDocsReceipt: A quiet refresh with complete IDs can overwrite a newer published index using stale local content.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r13 · finding [open] (reviewer: in scope) · Online check reads the parent rather than directly verifying every named child issue.

Individual review EpicDocsReceipt: Online check reads the parent rather than directly verifying every named child issue.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r14 · finding [open] (reviewer: in scope) · Repo index comparison uses the last-fetched default ref, not the current remote file.

Individual review EpicDocsReceipt: Repo index comparison uses the last-fetched default ref, not the current remote file.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r15 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r15 · finding [open] (reviewer: in scope) · Gate-pass documentation still promises closure and discharge commands for every tracker despite child guards.

Individual review EpicDocsReceipt: Gate-pass documentation still promises closure and discharge commands for every tracker despite child guards.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r16 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r16 · finding [open] (reviewer: in scope) · Gate-pass comments carry non-closing issue references while live console guidance can authorize manual closure.

Individual review EpicDocsReceipt: Gate-pass comments carry non-closing issue references while live console guidance can authorize manual closure.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r17 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r17 · finding [open] (reviewer: in scope) · Quiet and stealth PR text reports blocked issues as settled instead of rendering the shape's non-closing references.

Individual review EpicDocsReceipt: Quiet and stealth PR text reports blocked issues as settled instead of rendering the shape's non-closing references.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · A commit timeout after HEAD advances restores the old chart and blocks publication recovery.

Individual review EpicErrorsReceipt: A commit timeout after HEAD advances restores the old chart and blocks publication recovery.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · Independent child reads let delivery silently waive an owed close or recommend a contradictory render.

Individual review EpicErrorsReceipt: Independent child reads let delivery silently waive an owed close or recommend a contradictory render.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · Batch dispatch discards the reason a failed epic-index check removed the issue anchor.

Individual review EpicErrorsReceipt: Batch dispatch discards the reason a failed epic-index check removed the issue anchor.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-errors-r11 · finding [open] (reviewer: in scope) · Live discharge guidance hides failed child checks behind a bare Refs line.

Individual review EpicErrorsReceipt: Live discharge guidance hides failed child checks behind a bare Refs line.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-errors-r12 · finding [open] (reviewer: in scope) · Incomplete REST issue records escape admission and publication error handling during projection.

Individual review EpicErrorsReceipt: Incomplete REST issue records escape admission and publication error handling during projection.

<!-- fr:journal kind=finding scope=plan id=l-errors-r13 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-errors-r13 · finding [open] (reviewer: in scope) · The new forge failure classifier reports rate limits as permission or generic failures.

Individual review EpicErrorsReceipt: The new forge failure classifier reports rate limits as permission or generic failures.

<!-- fr:journal kind=finding scope=plan id=l-security-r7 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-security-r7 · finding [open] (reviewer: in scope) · GitHub publication validates the destination host only after creating an issue when all IDs are missing.

Individual review EpicSecurityReceipt: GitHub publication validates the destination host only after creating an issue when all IDs are missing.

<!-- fr:journal kind=finding scope=plan id=l-security-r8 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-security-r8 · finding [open] (reviewer: in scope) · Credential-bearing authored epic fields reach published issue titles and bodies without preflight rejection.

Individual review EpicSecurityReceipt: Credential-bearing authored epic fields reach published issue titles and bodies without preflight rejection.

<!-- fr:journal kind=finding scope=plan id=l-security-r9 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-security-r9 · finding [open] (reviewer: in scope) · Line-by-line reconciliation redaction exposes multiline token parameter values.

Individual review EpicSecurityReceipt: Line-by-line reconciliation redaction exposes multiline token parameter values.

<!-- fr:journal kind=finding scope=plan id=l-security-r10 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-security-r10 · finding [open] (reviewer: in scope) · REST relationship validation rejects legitimate inferred GitHub Enterprise hosts.

Individual review EpicSecurityReceipt: REST relationship validation rejects legitimate inferred GitHub Enterprise hosts.

<!-- fr:journal kind=finding scope=plan id=l-security-r11 created=2026-12-18T11:20:12+00:00 state=open review_scope=in -->
### l-security-r11 · finding [open] (reviewer: in scope) · Fallback parent detection misses conflicting GitLab subgroup-qualified references.

Individual review EpicSecurityReceipt: Fallback parent detection misses conflicting GitLab subgroup-qualified references.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-docs-accuracy-r12 -->
### l-docs-accuracy-r12-resolved · finding [fixed] · resolves l-docs-accuracy-r12: A quiet refresh with complete IDs can overwrite a newer published index using stale local content.

642dab5936: Compare the complete quiet chart with the newly fetched blob before planning, even without ID writes. A second clone publishing a newer brief now leaves the forge unchanged.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-docs-accuracy-r13 -->
### l-docs-accuracy-r13-resolved · finding [fixed] · resolves l-docs-accuracy-r13: Online check reads the parent rather than directly verifying every named child issue.

642dab5936: Distinguish direct refresh reads from checking the parent and its native child list, and explain why plain child lines remain unchecked.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-docs-accuracy-r14 -->
### l-docs-accuracy-r14-resolved · finding [fixed] · resolves l-docs-accuracy-r14: Repo index comparison uses the last-fetched default ref, not the current remote file.

642dab5936: Document repo comparison against the last-fetched default branch and the fetch before reconciliation, unlike the automatic quiet fetch.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r15-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-docs-accuracy-r15 -->
### l-docs-accuracy-r15-resolved · finding [fixed] · resolves l-docs-accuracy-r15: Gate-pass documentation still promises closure and discharge commands for every tracker despite child guards.

642dab5936: Describe how held tracker closure and discharge guidance are retried independently of a successful pass.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r16-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-docs-accuracy-r16 -->
### l-docs-accuracy-r16-resolved · finding [fixed] · resolves l-docs-accuracy-r16: Gate-pass comments carry non-closing issue references while live console guidance can authorize manual closure.

642dab5936: Distinguish durable Refs text from console-only manual closure guidance after a live check.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r17-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-docs-accuracy-r17 -->
### l-docs-accuracy-r17-resolved · finding [fixed] · resolves l-docs-accuracy-r17: Quiet and stealth PR text reports blocked issues as settled instead of rendering the shape's non-closing references.

642dab5936: Quiet and stealth report the resolved journal entry and Refs, not an unverified claim that an issue closed. The quiet test also rejects closing keywords.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: A commit timeout after HEAD advances restores the old chart and blocks publication recovery.

642dab5936: Inspect HEAD before rollback; never undo an acknowledged or uncertain commit. Test post-commit failure with and without readable HEAD, followed by recovery without duplication.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: Independent child reads let delivery silently waive an owed close or recommend a contradictory render.

642dab5936: Use one delivery-scoped set of child decisions for rendering and both live gates; warn on failed checks. Tests flip availability in both orders and require precisely one decision.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-errors-r10 -->
### l-errors-r10-resolved · finding [fixed] · resolves l-errors-r10: Batch dispatch discards the reason a failed epic-index check removed the issue anchor.

642dab5936: Print the refusal outside the worker brief when the index cannot be verified; test an absent author and keep the ordinary leaf anchor.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-errors-r11 -->
### l-errors-r11-resolved · finding [fixed] · resolves l-errors-r11: Live discharge guidance hides failed child checks behind a bare Refs line.

642dab5936: Keep the issue reference and report the live reason to the operator only. Tests distinguish a blocked parent, failed check and eligible issue without leaking diagnostics into comments.

<!-- fr:journal kind=finding scope=plan id=l-errors-r12-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-errors-r12 -->
### l-errors-r12-resolved · finding [fixed] · resolves l-errors-r12: Incomplete REST issue records escape admission and publication error handling during projection.

642dab5936: Validate the requested REST number before projection and reject malformed fields as forge errors. Tests cover missing, mismatched and malformed data.

<!-- fr:journal kind=finding scope=plan id=l-errors-r13-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-errors-r13 -->
### l-errors-r13-resolved · finding [fixed] · resolves l-errors-r13: The new forge failure classifier reports rate limits as permission or generic failures.

642dab5936: Use the adapter rate-limit classification before generic 403 handling and keep responses private. Test GitHub 403 and GitLab 429.

<!-- fr:journal kind=finding scope=plan id=l-security-r7-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-security-r7 -->
### l-security-r7-resolved · finding [fixed] · resolves l-security-r7: GitHub publication validates the destination host only after creating an issue when all IDs are missing.

642dab5936: Use the same typed publication project read through both GitHub transports before mutation. Verify the canonical URL against the checkout and preserve host and permission checks. Tests cover wrong host and wrong repository before the first create.

<!-- fr:journal kind=finding scope=plan id=l-security-r8-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-security-r8 -->
### l-security-r8-resolved · finding [fixed] · resolves l-security-r8: Credential-bearing authored epic fields reach published issue titles and bodies without preflight rejection.

642dab5936: Refuse authored fields the shared redactor would change before rendering or publishing. Title, child and multiline brief cases assert no mutations.

<!-- fr:journal kind=finding scope=plan id=l-security-r9-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-security-r9 -->
### l-security-r9-resolved · finding [fixed] · resolves l-security-r9: Line-by-line reconciliation redaction exposes multiline token parameter values.

642dab5936: Redact complete display copies before diffing. Tests keep continuation values and hidden characters out of reconciliation diagnostics without relaxing byte comparisons.

<!-- fr:journal kind=finding scope=plan id=l-security-r10-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-security-r10 -->
### l-security-r10-resolved · finding [fixed] · resolves l-security-r10: REST relationship validation rejects legitimate inferred GitHub Enterprise hosts.

642dab5936: Validate REST relationship URLs on inferred Enterprise hosts without passing an inferred host as GH_HOST. The test accepts the Enterprise parent and refuses the SaaS URL.

<!-- fr:journal kind=finding scope=plan id=l-security-r11-resolved created=2026-12-18T11:20:12+00:00 state=fixed resolves=l-security-r11 -->
### l-security-r11-resolved · finding [fixed] · resolves l-security-r11: Fallback parent detection misses conflicting GitLab subgroup-qualified references.

642dab5936: Recognize subgroup-qualified Part of references as conflicting, without extending publication identity grammar. The fallback test preserves short same-repo references and ordinary prose.
