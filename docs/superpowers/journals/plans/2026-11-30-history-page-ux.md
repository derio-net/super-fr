<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-page-ux

<!-- fr:journal kind=lens scope=plan id=lens-security-1 created=2026-11-30T10:59:52+00:00 lens=security step=plan -->
### lens-security-1 · lens · The replay embeds batch titles in a JSON script block and inserts server-rendered panel HTML from script

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-11-30T10:59:52+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · The column rebuild has many edge cases and the replay's interaction has no browser test, only data tests and a parse check

<!-- fr:journal kind=discovery scope=plan id=p1-wave-counts created=2026-11-30T11:21:49+00:00 phase=1 -->
### p1-wave-counts · discovery · A finished wave can hold a batch counted in none of merged/cancelled/other (phase 1)

finished_waves also counts a batch with an archived close-out event as terminal whatever its stage (e.g. dispatched), so a row's three counts may sum to less than the wave's batch count. wave_rows counts by derived stage only (merged/partial, cancelled, abandoned/obsolete/left-scope).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a stub module and a fragment: nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

the scope filter was already extracted into scope_queues as part of the green step

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the report_table and wave_block extraction was part of the change; no leftover duplication

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-30T11:21:49+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

history.py's helpers were written split (_wave_cells, _wave_detail) from the start
