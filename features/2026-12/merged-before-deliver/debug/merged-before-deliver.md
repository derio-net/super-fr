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
