<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-replay-board-layout

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-11-30T20:33:08+00:00 -->
### repro-1 · repro · History replay board overflows, columns do not collapse, no counts

Render history.html at a desktop width: the replay board (12 columns at a fixed 150px each, ~1900px) sits in History's 1040px main and scrolls sideways; its column headers are plain h3s with no toggle and no count. Batches shows a toggle and a count per column and lets its board use the full width (gh#1842).
