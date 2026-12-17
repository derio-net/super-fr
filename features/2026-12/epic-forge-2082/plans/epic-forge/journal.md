<!-- fr:journal-schema=5 -->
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
