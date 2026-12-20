<!-- fr:journal-schema=6 -->
# Journal: 2026-12-merged-before-deliver--merged-before-deliver

<!-- fr:journal kind=repro scope=debug id=early-merge created=2026-12-20T08:24:03+00:00 -->
### early-merge · repro · A merged run cannot resolve its last step

Synthetic recipe: push a quiet debugging cursor with debug and review done and deliver running, merge its product branch, then run fr archive --branch feat/a and fr pickup --run <id>. The existing archive writes only a merge cache; pickup requires a done deliver. The merged cursor cannot be edited.

<!-- fr:journal kind=root-cause scope=debug id=missing-closure created=2026-12-20T08:24:14+00:00 -->
### missing-closure · root-cause · The archive cache records a feature merge, not a run outcome

Archive returns early on a cache hit. The owed sweep skips cached features and excludes planless unfinished deliveries. Pickup requires deliver done. No reader can distinguish an explicitly retired run from one still waiting for delivery without a separate record.

<!-- fr:journal kind=finding scope=debug id=explicit-closure created=2026-12-20T08:31:36+00:00 state=fixed -->
### explicit-closure · finding [fixed] · Record administrative closure separately from verified delivery

Fixes #2124. Explicit archive checks the landing against frozen and pushed ownership, cursor bytes and workflow prerequisites. A separate merged_before_deliver item does not modify any merge or close-out record, or certify tests, review or gates. Pickup and status consume the same predicate. No isolation or gate changes.
Synthetic regression in tests/unit/test_merged_before_deliver.py covers conversion, deleted branches, cached close-out, repeated archive, stale notes and changed cursors. The six-file focused run passed 154 tests with --fr-ended; Ruff and mypy passed.

<!-- fr:journal kind=review scope=debug id=early-merge-review created=2026-12-20T08:50:51+00:00 -->
### early-merge-review · review · Separate-context review of the archive and run readers

EarlyMergeReview reviewed b352d4e451e21e3ef4ddba3683327047c76e7039 against 7505b2f546ef0aa46cdd5306b306079192dd8e86. Six in-scope findings, d-r1 through d-r6. None out of scope. The operator's independent synthetic review also exercised exact bytes, missing files, archived and moved records, flat phases, gate decisions, and concurrent placement writers. No gate or delivery evidence is inferred from this administrative record.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-20T08:50:51+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · A cached PR can corroborate an unrelated merge

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-20T08:50:51+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · Local done edits bypass the frozen cursor check

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-20T08:50:51+00:00 state=open review_scope=in -->
### d-r3 · finding [open] (reviewer: in scope) · An uncommitted matching note looks closed to archive

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-20T08:50:51+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · Reusing a branch strands the older run

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-20T08:50:51+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · Missing group members are not prerequisites

<!-- fr:journal kind=finding scope=debug id=d-r6 created=2026-12-20T08:50:51+00:00 state=open review_scope=in -->
### d-r6 · finding [open] (reviewer: in scope) · Repeated full-tree reads on status

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-20T08:50:51+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: A cached PR can corroborate an unrelated merge

Archive checks the exact PR, recorded head and landing with the forge for non-ancestor merges. A cached PR and a mismatched successor both refuse in test_archive_rechecks_squash_record. Reads need the pushed record and matching tuple.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-20T08:50:51+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: Local done edits bypass the frozen cursor check

Compare actual frozen and pushed cursor blobs before deciding even the normal pickup handoff. Covered by the pending and done edit cases, missing cursor and whitespace controls.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-20T08:50:51+00:00 state=fixed resolves=d-r3 -->
### d-r3-resolved · finding [fixed] · resolves d-r3: An uncommitted matching note looks closed to archive

Refuse dirty records, bind the commit to its checked worktree and publish without replay on another tip. Covered by flow ledger, stale cache, and competing quiet and stealth writers.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-20T08:50:51+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: Reusing a branch strands the older run

The older run advises its exact feature id if its branch now selects a newer feature. The reused-branch test closes only the old run and leaves the new feature alone.

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-20T08:50:51+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: Missing group members are not prerequisites

Validate all expected flat or grouped unit keys and states against the frozen and pushed plan, never the editable plan. Also refuse open prior attempts and unsubstantiated gate decisions. Tested with missing reviews, manual retag, no deliver, full group, flat phase and actual no-questions decisions.

<!-- fr:journal kind=finding scope=debug id=d-r6-resolved created=2026-12-20T08:50:51+00:00 state=fixed resolves=d-r6 -->
### d-r6-resolved · finding [fixed] · resolves d-r6: Repeated full-tree reads on status

Status now shares one pushed layout, batches frozen commits and reads run blobs together for the candidate set. It no longer creates a placement view per candidate. Converted, archived and repeated status checks exercise that reader.
