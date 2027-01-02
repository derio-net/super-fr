"""The Overview and Issues split and the footer's command (spec 2026-11-18-triage-pages-ux
R4; §B, §C). Every input is an in-memory fixture; nothing is read from disk."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.triage import render as render_mod
from fr.triage.filters import FILTER_SCRIPT
from fr.triage.fragments import Entry, Resolved, resolve_manifest
from fr.triage.render import (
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
    assert '<div class="fbar" role="search" aria-label="Filter the batches"' in page
    assert 'class="fbar-sort"' not in page, "no sort on Overview"
    assert render_mod.MERGE_ORDER_SCRIPT + FILTER_SCRIPT in page
    assert not hasattr(render_mod, "FOLD_SCRIPT") and not hasattr(render_mod, "render")


def test_the_issues_page_holds_the_lists_only() -> None:
    assert ISSUES_GENERATED == (
        "possible-duplicates", "backlog", "closed-in-progress", "patterns", "debt", "prs",
    )  # fmt: skip
    page = render_issues(*busy(), rendered_at=AT)
    ids = _ids(page)
    for gone in OVERVIEW_IDS:
        assert gone not in ids
    assert "backlog-by-tier" in ids and "prs" in ids and "debt" in ids and "parked" in ids
    assert '<div class="fbar" role="search" aria-label="Filter the issues"' in page
    assert '<div class="fbar" role="search" aria-label="Filter the pull requests"' in page
    assert 'class="fbar-sort"' in page and render_mod.MERGE_ORDER_SCRIPT not in page
    assert '<a href="issues.html" aria-current="page">Issues</a>' in page
    assert 'class="goal">What is open, and how is it ranked?<' in page


def test_each_page_names_the_others_sections_as_moved() -> None:
    """Parked and Awaiting live are groups of the issue list now; an Overview manifest that
    names them still hears they are on Issues (spec 2027-01-batch-issue-filters R13), and one
    of either page that names the features hears they are on Roadmap (roadmap-priority R17)."""
    issues = dict.fromkeys((*ISSUES_GENERATED, "parked", "awaiting-live"), "issues")
    assert OVERVIEW_MOVED == {**issues, "features": "roadmap"}
    assert ISSUES_MOVED == {**dict.fromkeys(OVERVIEW_GENERATED, "overview"), "features": "roadmap"}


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
    from fr.triage.operations_render import render_operations

    f, jd = busy()
    return render_operations(
        build_board(f, jd, {}), scope_args=["--repo", "x/y"], rendered_at=at, refresh=0, notes=[]
    )


def _origins(at: datetime) -> str:
    from fr.triage.origins import ForgeGap, Origins, OriginsFacts, render_origins

    facts = OriginsFacts(
        scope="example-org/widgets", since="2026-09-01", collected_at="2026-11-18T08:00:00Z",
        issues=[],
    )  # fmt: skip
    return render_origins(
        facts, Origins(), scope="example-org--widgets", rendered_at=at,
        forge=ForgeGap("missing"), scope_args=["--repo", "example-org/widgets"],
    )  # fmt: skip


def _architecture(at: datetime) -> str:
    from fr.triage.architecture import GENERATED, render_architecture

    from tests.unit.test_triage_architecture import _subsystems

    f, jd = busy()
    return render_architecture(
        f, jd, subsystems=_subsystems(), measurement=None,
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
    "operations": _board,
    "origins": _origins,
    "architecture": _architecture,
    "history": _history,
}


@pytest.mark.parametrize("name", ["overview", "issues", "operations"])
def test_each_footer_names_the_command_by_its_new_name(name: str) -> None:
    """R1, R2: a page names the command that writes it by its one name."""
    footer = RENDERERS[name](AT).rsplit("<footer", 1)[1]
    want = "fr triage operations" if name == "operations" else "fr triage overview"
    assert want in footer
    assert "fr triage board" not in footer and "fr triage render" not in footer


def _page_folds(page: str) -> dict[str, bool]:
    """Each fold no other fold holds: its id, and whether its title is an h2."""
    depth, out = 0, {}
    for tag in re.finditer(r"<details([^>]*)>(<summary>.{0,4})?|</details>", page):
        if tag[0] == "</details>":
            depth -= 1
            continue
        if depth == 0 and 'class="fold"' in tag[1]:
            out[re.findall(r'id="([^"]+)"', tag[1])[0]] = tag[2] == "<summary><h2>"
        depth += 1
    return out


def test_every_section_of_overview_and_issues_is_an_h2(tmp_path: Path) -> None:
    """Spec 2026-12-batch-triage-shell R4: a page's own sections share one heading level, so
    one size; a fold inside a section (a tier, a repo's debt) is no heading of the page. The
    scope's own collapsed fragments and fold groups are sections of the page too."""
    from tests.unit.test_triage_fold_marks import _issues as issues_but_debt

    (tmp_path / "manifest.yaml").write_text(
        "sections:\n  - needs\n  - fragment: x.html\n    collapsed: true\n    title: A note\n"
        "  - fold: Old notes\n    entries: [y.html]\n",
        encoding="utf-8",
    )
    for n in "xy":
        (tmp_path / f"{n}.html").write_text(f"<p>note {n}</p>", encoding="utf-8")
    resolved = resolve_manifest(tmp_path, OVERVIEW_GENERATED, OVERVIEW_MOVED)

    overview = _page_folds(render_overview(*busy(), rendered_at=AT))
    issues = _page_folds(render_issues(*busy(), rendered_at=AT)) | _page_folds(issues_but_debt())
    authored = _page_folds(render_overview(*busy(), resolved=resolved, rendered_at=AT))
    assert set(overview) == set(OVERVIEW_IDS)
    assert set(issues) == {
        "possible-duplicates", "backlog-by-tier", "closed-in-progress", "patterns", "debt", "prs",
    }  # fmt: skip
    assert {"fragment-x-html", "fragment-old-notes"} <= set(authored)
    assert [i for f in (overview, issues, authored) for i, h2 in f.items() if not h2] == []
