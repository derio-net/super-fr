"""The Overview and Issues split and the footer's command (spec 2026-11-18-triage-pages-ux
R4; §B, §C). Every input is an in-memory fixture; nothing is read from disk."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.triage import render as render_mod
from fr.triage.fragments import Entry, Resolved, resolve_manifest
from fr.triage.render import (
    FILTER_BAR,
    ISSUES_GENERATED,
    ISSUES_MOVED,
    OVERVIEW_GENERATED,
    OVERVIEW_MOVED,
    render_issues,
    render_overview,
)

from tests.unit.triage_board_fixtures import busy

AT = datetime(2026, 11, 18, 9, 30, tzinfo=UTC)
OVERVIEW_IDS = (
    "needs-you-now", "waves", "next-up", "other-waves", "since-last-report", "batches",
)  # fmt: skip


def _ids(page: str) -> list[str]:
    body = page[page.index('<p class="goal">') :]
    return re.findall(r'<(?:section|details)[^>]*\bid="([a-z-]+)"', body)


def test_overview_holds_the_decisions_only() -> None:
    assert OVERVIEW_GENERATED == ("needs", "waves", "next-up", "other-waves", "since", "batches")
    page = render_overview(*busy(), rendered_at=AT)
    top = [i for i in _ids(page) if i in {
        "since-last-report", "needs-you-now", "next-up", "waves", "other-waves", "batches", "prs",
        "debt", "backlog-by-tier", "ranked-features", "parked", "possible-duplicates",
    }]  # fmt: skip
    assert top == list(OVERVIEW_IDS)
    assert 'class="stage-filter"' in page
    assert FILTER_BAR not in page
    assert "STAGE_FILTER_SCRIPT" not in page and render_mod.STAGE_FILTER_SCRIPT in page
    assert not hasattr(render_mod, "FOLD_SCRIPT") and not hasattr(render_mod, "render")


def test_the_issues_page_holds_the_lists_only() -> None:
    assert ISSUES_GENERATED == (
        "possible-duplicates", "backlog", "features", "parked", "awaiting-live",
        "closed-in-progress", "patterns", "debt", "prs",
    )  # fmt: skip
    page = render_issues(*busy(), rendered_at=AT)
    ids = _ids(page)
    for gone in OVERVIEW_IDS:
        assert gone not in ids
    assert "backlog-by-tier" in ids and "prs" in ids and "debt" in ids
    assert FILTER_BAR in page and 'class="stage-filter"' not in page
    assert '<a href="issues.html" aria-current="page">Issues</a>' in page
    assert 'class="goal">What is open, and how is it ranked?<' in page


def test_each_page_names_the_others_sections_as_moved() -> None:
    assert OVERVIEW_MOVED == dict.fromkeys(ISSUES_GENERATED, "issues")
    assert ISSUES_MOVED == dict.fromkeys(OVERVIEW_GENERATED, "overview")


def test_an_overview_manifest_naming_prs_gets_the_issues_note(tmp_path: Path) -> None:
    (tmp_path / "manifest.yaml").write_text("sections: [prs, since]\n", encoding="utf-8")
    resolved = resolve_manifest(tmp_path, OVERVIEW_GENERATED, OVERVIEW_MOVED)
    page = render_overview(*busy(), resolved=resolved, rendered_at=AT)
    assert "manifest names `prs`, which is now on the Issues page; skipped" in page
    assert 'id="prs"' not in page


# ------------------------------------------------------------- the footer's command


def _overview(at: datetime) -> str:
    return render_overview(*busy(), rendered_at=at)


def _issues(at: datetime) -> str:
    return render_issues(*busy(), rendered_at=at)


def _board(at: datetime) -> str:
    from fr.triage.kanban import build_board
    from fr.triage.kanban_render import render_board

    f, jd = busy()
    return render_board(
        build_board(f, jd, {}), scope_args=["--repo", "x/y"], rendered_at=at, refresh=0, notes=[]
    )


def _origins(at: datetime) -> str:
    from fr.triage.origins import Origins, OriginsFacts, render_origins

    facts = OriginsFacts(
        scope="example-org/widgets", since="2026-09-01", collected_at="2026-11-18T08:00:00Z",
        issues=[],
    )  # fmt: skip
    return render_origins(facts, Origins(), scope="example-org--widgets", rendered_at=at)


def _architecture(at: datetime) -> str:
    from fr.triage.architecture import GENERATED, render_architecture

    from tests.unit.test_triage_architecture import _subsystems

    f, jd = busy()
    return render_architecture(
        f, jd, subsystems=_subsystems(), measured={},
        resolved=Resolved(order=[Entry(g) for g in GENERATED]), rendered_at=at,
    )  # fmt: skip


def _history(at: datetime) -> str:
    from fr.triage.history import GENERATED, render_history

    f, jd = busy()
    return render_history(
        f, jd, snapshots=[], resolved=Resolved(order=[Entry(g) for g in GENERATED]),
        rendered_at=at,
    )  # fmt: skip


RENDERERS: dict[str, Callable[[datetime], str]] = {
    "overview": _overview,
    "issues": _issues,
    "batches": _board,
    "origins": _origins,
    "architecture": _architecture,
    "history": _history,
}


@pytest.mark.parametrize("name", ["overview", "issues", "batches"])
def test_each_footer_names_the_command_by_its_new_name(name: str) -> None:
    """R1, R2: a page names the command that writes it by its one name."""
    footer = RENDERERS[name](AT).rsplit("<footer", 1)[1]
    want = "fr triage batches" if name == "batches" else "fr triage overview"
    assert want in footer
    assert "fr triage board" not in footer and "fr triage render" not in footer


def test_every_section_of_overview_and_issues_is_an_h2() -> None:
    """Spec 2026-12-batch-triage-shell R4: a page's own sections share one heading level, so
    one size; a fold inside a section (a tier, a repo's debt) is no heading of the page."""
    for page in (render_overview(*busy(), rendered_at=AT), render_issues(*busy(), rendered_at=AT)):
        depth, plain, seen = 0, [], 0
        for tag in re.finditer(r"<details([^>]*)>(<summary>.{0,4})?|</details>", page):
            if tag[0] == "</details>":
                depth -= 1
                continue
            if depth == 0 and 'class="fold"' in tag[1]:
                seen += 1
                if tag[2] != "<summary><h2>":
                    plain.append(tag[1])
            depth += 1
        assert seen >= 5 and plain == []
