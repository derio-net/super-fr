"""The board column the Batches board and the History replay share (gh#1842): one markup
function, one stylesheet and one collapse script, so the two boards cannot drift apart."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from fr.triage import history, kanban_render
from fr.triage.components import BOARD_CSS, COLUMN_SCRIPT, board_column
from fr.triage.fragments import Entry, Resolved
from fr.triage.history import GENERATED, REPLAY_SCRIPT, render_history

from tests.unit.triage_board_fixtures import batch, dispatch, facts, issue, j, judgements

AT = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def test_a_column_has_a_toggle_a_count_and_a_body_it_controls() -> None:
    col = board_column("done", "Done <x>", 3, "BODY")
    assert col.startswith('<section class="col" data-column="done"><h2>')
    assert (
        '<button type="button" class="coltoggle" aria-expanded="true" aria-controls="col-done">'
        in col
    )
    assert "Done &lt;x&gt;</button>" in col
    assert '<span class="count">3</span>' in col
    assert '<div class="col-body" id="col-done">BODY</div></section>' in col


def test_an_empty_column_starts_collapsed() -> None:
    col = board_column("running", "Running", 0, "")
    assert '<section class="col collapsed"' in col
    assert 'aria-expanded="false"' in col


def test_the_id_prefix_keeps_two_boards_on_one_page_apart() -> None:
    col = board_column("done", "Done", 1, "", id_prefix="replay-col-")
    assert 'aria-controls="replay-col-done"' in col and 'id="replay-col-done"' in col


def test_both_pages_carry_the_one_stylesheet_and_the_one_script() -> None:
    assert BOARD_CSS in kanban_render.CSS
    assert BOARD_CSS in history.CSS
    assert COLUMN_SCRIPT in kanban_render.SCRIPT
    # The Batches page's own column rules and toggle wiring live only in the shared pieces.
    own = kanban_render.CSS.replace(BOARD_CSS, "")
    assert ".col.collapsed" not in own and "button.coltoggle" not in own
    assert "button.coltoggle" not in kanban_render.SCRIPT.replace(COLUMN_SCRIPT, "")


def test_the_board_fills_the_width_in_the_wide_layout_and_stacks_on_a_phone() -> None:
    wide = re.search(r"@media \(min-width: 1101px\) \{(.*?)\n\}", BOARD_CSS, re.S)
    assert wide and ".board { display: flex; }" in wide.group(1)
    assert ".col { flex: 1 1 0;" in wide.group(1)
    assert "@media (max-width: 1100px)" in BOARD_CSS and "@media (max-width: 720px)" in BOARD_CSS
    # A column never forces its own width: no fixed column width anywhere.
    assert "min-width: 0" in BOARD_CSS
    assert not re.search(r"\.col[^{]*\{[^}]*flex: 0 0 1[0-9]{2}px", BOARD_CSS)


def test_the_script_keeps_each_board_under_its_own_key_and_guards_storage() -> None:
    assert '"fr-triage:" + scope + ":" + kind + ":" + col.dataset.column' in COLUMN_SCRIPT
    assert '(board && board.dataset.columns) || "col"' in COLUMN_SCRIPT
    for m in re.finditer(r"localStorage\.(getItem|setItem)", COLUMN_SCRIPT):
        before = COLUMN_SCRIPT[: m.start()]
        assert before.rfind("try {") > before.rfind("}"), m.group(0)


def _history() -> str:
    f = facts([issue(1)])
    jd = judgements({"widgets#1": j()}, [batch("a", [1], wave=1, events=[dispatch("a")])])
    resolved = Resolved(order=[Entry(g) for g in GENERATED], fragments={})
    return render_history(f, jd, snapshots=[], resolved=resolved, rendered_at=AT)


def test_the_replay_board_is_built_from_the_shared_columns() -> None:
    page = _history()
    replay = page[page.index('<section id="replay"') :]
    board = re.search(r'<div class="board" id="replay-board"([^>]*)>', replay)
    assert board, "the replay board is the shared .board"
    assert 'data-columns="replay-col"' in board.group(1)
    assert 'data-scope="' in board.group(1)
    cols = re.findall(
        r'<section class="col[^"]*" data-column="([^"]+)"><h2><button type="button" '
        r'class="coltoggle"[^>]*>[^<]*</button> <span class="count">0</span></h2>',
        replay,
    )
    assert len(cols) == 12
    # The script-built column of #1831 is gone: no element carries the old class.
    assert 'class="replay-col' not in page
    assert ".replay-col" not in history.CSS and "flex: 0 0 150px" not in history.CSS


def test_the_replay_script_fills_each_column_body_and_its_count() -> None:
    assert "frColumns.count(" in REPLAY_SCRIPT
    assert ".col-body" in REPLAY_SCRIPT
    assert 'createElement("div");\n    col.className = "replay-col"' not in REPLAY_SCRIPT
    page = _history()
    # The column script is loaded before the replay script reads it.
    assert page.index("var frColumns") < page.index(REPLAY_SCRIPT[:40])


def test_the_replay_section_is_not_held_to_the_reading_width() -> None:
    css = history.CSS
    assert "main { max-width: none;" in css
    assert "main > :not(.wide) { max-width: 1040px;" in css
    assert '<section id="replay" class="wide">' in _history()


def test_settle_follows_the_count_only_for_a_column_the_viewer_never_toggled() -> None:
    # A viewer's fold or open is kept (as on Batches); otherwise an empty column folds.
    assert 'if (settle && was !== "1" && was !== "0") { set(col, n === 0); }' in COLUMN_SCRIPT
