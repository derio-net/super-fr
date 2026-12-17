<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-omp-parent-path--batch-omp-parent-path

<!-- fr:journal kind=hypothesis scope=debug id=89c289621053 created=2026-12-17T20:05:44+00:00 -->
### 89c289621053 · hypothesis · A NUL in the parent filename escapes child validation

The header passes the nonempty string check. Path.resolve can raise ValueError, which the OSError handler does not catch. Exercise subagent_model with a valid child model and only parentSession malformed.

<!-- fr:journal kind=repro scope=debug id=440bfd4df173 created=2026-12-17T20:07:02+00:00 -->
### 440bfd4df173 · repro · Child lookup raises ValueError on an embedded NUL

Run the bounded pytest tier on tests/unit/test_run_observed_omp.py::test_a_child_with_a_nul_in_its_parent_path_is_unobservable. With the captured child pointing to its true parent plus NUL and a suffix, OmpSession.child raised ValueError: lstat: embedded null character in path.

<!-- fr:journal kind=root-cause scope=debug id=3e1663875d52 created=2026-12-17T20:07:14+00:00 -->
### 3e1663875d52 · root-cause · The shared child validator handles only OSError during parent resolution

Path.resolve rejects an embedded NUL with ValueError at omp_store.py:521 before comparing identities. The current telemetry wrapper already translates that exception to an unknown model, but direct session readers lack its protection. Reject an unresolvable parent at the shared comparison.

<!-- fr:journal kind=finding scope=debug id=parent-path created=2026-12-17T20:09:43+00:00 state=fixed -->
### parent-path · finding [fixed] · Reject malformed parent paths at child validation

Handle ValueError alongside OSError only around the path comparison. The new session regression uses a real parent filename followed by NUL and a suffix; the existing model regression checks that observation returns None and retains the claim.

<!-- fr:journal kind=review scope=debug id=parent-path-review created=2026-12-17T20:14:43+00:00 -->
### parent-path-review · review · OmpParentRecheck confirmed the usage fix with no new findings

ParentPathReview identified d-r1 in prose but omitted the required fenced block. That finding is recorded as rejected-child-usage below. OmpParentRecheck independently confirmed the fix, unknown model, preserved token counts, nested walk and unreadable-file behavior.

<!-- fr:journal kind=finding scope=debug id=rejected-child-usage created=2026-12-17T20:14:43+00:00 state=open review_scope=in -->
### rejected-child-usage · finding [open] (reviewer: in scope) · ParentPathReview d-r1 — usage reports attribute an unverified child's model after its NUL-containing parent path is rejected

Returning None leaves the cost incomplete, but the directory walk then reads the same child and attributes its messages to the dispatch.

<!-- fr:journal kind=finding scope=debug id=rejected-child-usage-resolved created=2026-12-17T20:14:43+00:00 state=fixed resolves=rejected-child-usage -->
### rejected-child-usage-resolved · finding [fixed] · resolves rejected-child-usage: ParentPathReview d-r1 — usage reports attribute an unverified child's model after its NUL-containing parent path is rejected

Commit 43bb3a5e96 excludes rejected dispatches from attribution after checking readability. The new regression verifies that the parent retains tokens but no child messages or exact cost. The bounded tier passed 125 tests including nested and unreadable transcripts, model and child lookup.
