"""l-security-r1: row text fr publishes to the forge renders as text, never as markup.

Under quiet an acceptance row, a journal's owed entry and a plan name are read from the
unreviewed `fr` branch, and the debt issue, the acceptance digest, the Markdown report and
its PR comment re-post them as Markdown. Every such cell is one code span, so a mention,
link, image, HTML tag or autolink in it is shown as written and never rendered."""

from __future__ import annotations

import re
from pathlib import Path

from fr.debt.model import (
    AcceptanceDebt,
    ArchivablePlan,
    DebtReport,
    DebtRow,
    OwedItem,
    PlanDebt,
    SourceStatus,
)
from fr.debt.render import acceptance_section, markdown, parse_figures
from fr.inert import inert_cell, inert_span, inert_url

from tests.unit.acceptance_helpers import MATRIX_HEADER, make_repo, row, write_matrix_fragments

NASTY = (
    "@victim see [here](https://evil.example/x) ![t](https://evil.example/p.png) "
    "<img src=https://evil.example/q.png> https://evil.example www.evil.example "
    "<https://evil.example/a> `tick` x\\|@pipe-break"
)


def _cells(line: str) -> list[str]:
    """A GFM table row's cells, split as cmark-gfm does: a backslash escapes the next
    character, so only an unescaped `|` ends a cell."""
    cells, cur, i = [], "", 0
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            cur += body[i : i + 2]
            i += 2
            continue
        if ch == "|":
            cells.append(cur.strip())
            cur = ""
        else:
            cur += ch
        i += 1
    if cur.strip():
        cells.append(cur.strip())
    return cells


def _one_span(cell: str) -> bool:
    """Whether *cell* (after cmark-gfm's `\\|` unescape) is exactly one code span."""
    cell = cell.replace("\\|", "|")
    m = re.fullmatch(r"(`+) (.*) \1", cell, flags=re.DOTALL)
    if not m:
        return False
    fence = len(m.group(1))
    return all(len(run) != fence for run in re.findall(r"`+", m.group(2)))


def _report() -> DebtReport:
    rows = (DebtRow(id="r-1", status="not-implemented", acceptance=NASTY, notes=NASTY),)
    return DebtReport(
        acceptance=AcceptanceDebt(by_status={"not-implemented": 1}, rows=rows),
        plans=PlanDebt(archivable=(ArchivablePlan(name=NASTY, command=f"fr archive {NASTY}"),)),
        owed=(OwedItem(key="spec:x", source="journal", title=NASTY, how=NASTY),),
        sources={"matrix": SourceStatus(state="read")},
        generated_at="2026-12-10T00:00:00+00:00",
    )


def _table_rows(md: str) -> list[list[str]]:
    out = []
    for line in md.splitlines():
        if line.startswith("|") and not line.startswith("|---") and "| --- |" not in line:
            out.append(_cells(line))
    return out


def test_every_debt_issue_cell_is_one_code_span() -> None:
    md = markdown(_report())
    rows = [r for r in _table_rows(md) if any("evil" in c for c in r)]
    assert len(rows) == 3  # the acceptance row, the plan, the owed item
    for cells in rows:
        assert len(cells) in (3, 4), cells  # the pipe break did not add a cell
        for c in cells:
            assert _one_span(c), c
    assert parse_figures(md) is not None  # the figures block still round-trips


def test_the_digest_section_is_inert_too() -> None:
    section = acceptance_section(_report().acceptance)
    (cells,) = [r for r in _table_rows(section) if any("evil" in c for c in r)]
    assert len(cells) == 4 and all(_one_span(c) for c in cells)


def test_inert_helpers() -> None:
    assert inert_span("") == ""
    assert inert_span("a\n`b`") == "`` a `b` ``"
    assert inert_cell("a\\|b") == "` a\\\\\\|b `"  # an even run, then the escaped pipe
    assert _one_span(inert_cell(NASTY))
    assert inert_cell("x" * 300, limit=10) == "` xxxxxxxxx… `"
    assert inert_url("https://h.example/a b>c|d") == "https://h.example/a%20b%3Ec%7Cd"


def test_the_markdown_report_renders_row_text_inert(tmp_path: Path) -> None:
    from fr.acceptance.fold import load_effective
    from fr.acceptance.report import LinkBuilder, render_markdown

    root = make_repo(tmp_path, row(id="a"))
    nasty = NASTY.replace("\\", "\\\\").replace('"', '\\"')
    evil = (
        row(id="a", status="not-implemented")
        .replace('"Operator can do X"', f'"{nasty}"')
        .replace('"Cap"', f'"{nasty}"')
        .replace('notes: "n"', f'notes: "{nasty}"')
    )
    write_matrix_fragments(root, MATRIX_HEADER + evil)
    links = LinkBuilder(
        mode="github",
        ref="main",
        root=root,
        out_dir=root / "docs" / "acceptance",
        sibling_root="..",
        org="derio-net",
        own_repo="own",
        probe=False,
    )
    md = render_markdown(load_effective(root), links, stamp="s")
    heading = next(line for line in md.splitlines() if line.startswith("## 01"))
    assert _one_span(heading.split(" · ", 1)[1])
    (cells,) = [r for r in _table_rows(md) if any("evil" in c for c in r)]
    assert len(cells) == 5, cells
    assert _one_span(cells[0])
    assert "[`" in cells[1]  # a ref's link text is a code span
    items = [line for line in md.splitlines() if line.startswith("- **")]
    assert items and all(line.startswith("- **` a `**") for line in items)
    assert all("_`` @victim" in line for line in items)  # the note: one span, italic
