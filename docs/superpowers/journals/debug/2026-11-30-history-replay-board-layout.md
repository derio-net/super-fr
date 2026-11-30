<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-replay-board-layout

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-11-30T20:33:08+00:00 -->
### repro-1 · repro · History replay board overflows, columns do not collapse, no counts

Render history.html at a desktop width: the replay board (12 columns at a fixed 150px each, ~1900px) sits in History's 1040px main and scrolls sideways; its column headers are plain h3s with no toggle and no count. Batches shows a toggle and a count per column and lets its board use the full width (gh#1842).

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-11-30T20:33:13+00:00 -->
### root-cause-1 · root-cause · The replay board is a second, script-built copy of the board columns

history.py's REPLAY_SCRIPT builds its own div.replay-col columns (flex 0 0 150px) instead of the Batches column markup; the column CSS, toggle and collapse script live only inside kanban_render.py, and History inherits BASE_CSS main max-width 1040px. So the replay has neither the Batches width rules nor the toggle nor the count. Fix: move the column markup, CSS and collapse script into one shared component (components.py), render the replay's columns server-side through it, let the replay section use the full page width, and have the replay script fill each column body and its count.
