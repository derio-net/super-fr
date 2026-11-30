<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-replay-board-layout

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-11-30T20:33:08+00:00 -->
### repro-1 · repro · History replay board overflows, columns do not collapse, no counts

Render history.html at a desktop width: the replay board (12 columns at a fixed 150px each, ~1900px) sits in History's 1040px main and scrolls sideways; its column headers are plain h3s with no toggle and no count. Batches shows a toggle and a count per column and lets its board use the full width (gh#1842).

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-11-30T20:33:13+00:00 -->
### root-cause-1 · root-cause · The replay board is a second, script-built copy of the board columns

history.py's REPLAY_SCRIPT builds its own div.replay-col columns (flex 0 0 150px) instead of the Batches column markup; the column CSS, toggle and collapse script live only inside kanban_render.py, and History inherits BASE_CSS main max-width 1040px. So the replay has neither the Batches width rules nor the toggle nor the count. Fix: move the column markup, CSS and collapse script into one shared component (components.py), render the replay's columns server-side through it, let the replay section use the full page width, and have the replay script fill each column body and its count.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-11-30T20:49:31+00:00 state=fixed -->
### fix-1 · finding [fixed] · One board-column component for Batches and the History replay

components.py gains BOARD_CSS, COLUMN_SCRIPT (frColumns: toggles kept per scope and per
board, `count(col, n, settle)`) and `board_column()`. kanban_render's `_column` and CSS use
them; the replay renders its 12 columns server-side through `board_column` and its script
fills each `.col-body` and calls `frColumns.count`, so a column the viewer never toggled
folds when empty. History keeps its 1040px reading width except for `#replay`.
Pinned first by tests/unit/test_triage_board_columns.py (red on the missing component).
Checked in a headless browser on the live state: page scroll width equals the viewport at
1440, 1200, 900 and 390px on History; the toggle folds Done; counts follow the slider.
