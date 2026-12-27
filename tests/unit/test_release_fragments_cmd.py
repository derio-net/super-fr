"""`fr release fragments --from-json FILE`: the check before the tag places each merged PR on
`fr` with the driver's code, from the activity pages its script read (spec
2026-12-batch-release-fragment-pin R5)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import release_cmd
from typer.testing import CliRunner

from tests.unit.release_fragments_support import Sandbox, merged


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Sandbox:
    sandbox = Sandbox(tmp_path / "clone")
    monkeypatch.chdir(sandbox.root)

    def no_forge(*_a: object, **_k: object) -> None:
        raise AssertionError("fr release fragments reached a forge")

    monkeypatch.setattr(release_cmd, "client_for_target", no_forge)
    return sandbox


def _run(box: Sandbox, doc: dict[str, Any]) -> Any:
    path = box.root.parent / "fragments.json"
    path.write_text(json.dumps(doc))
    return CliRunner().invoke(app, ["release", "fragments", "--from-json", str(path)])


def _doc(box: Sandbox, prs: list[dict[str, Any]], cap: str, **kw: Any) -> dict[str, Any]:
    return {
        "schema": 1,
        "fr_commit": cap,
        "pages": kw.get("pages", box.pages()),
        "prs": prs,
        "earlier": kw.get("earlier", {p["headRefName"]: [] for p in prs}),
    }


def _five(box: Sandbox) -> list[str]:
    return [box.fr(f"2026-12-20T1{h}:00:00Z") for h in range(5)]


def test_the_placed_prs_are_printed(box: Sandbox) -> None:
    commits = _five(box)
    earlier = {"feat/a": [merged(1, "2026-12-20T10:30:00Z")]}
    prs = [merged(2, "2026-12-20T13:30:00Z"), merged(3, "2026-12-20T09:00:00Z", head="feat/b")]
    result = _run(box, _doc(box, prs, commits[-1], earlier=earlier))
    assert result.exit_code == 0, result.output
    doc = json.loads(result.stdout)
    assert doc["schema"] == 1
    two, three = doc["prs"]
    assert (two["number"], two["frCommit"], two["frPrevious"]) == (2, commits[3], commits[0])
    assert three["frCommit"] is None  # merged before fr existed


def test_a_refusal_exits_1_naming_the_pr(box: Sandbox) -> None:
    commits = _five(box)
    result = _run(box, _doc(box, [merged(5, "the day before")], commits[-1]))
    assert result.exit_code == 1
    assert "PR #5" in result.output


def test_pages_that_end_before_the_oldest_merge_are_a_refusal(box: Sandbox) -> None:
    commits = _five(box)
    pages = box.pages()[:-1]  # the script stopped a page early
    result = _run(box, _doc(box, [merged(5, "2026-12-20T10:30:00Z")], commits[-1], pages=pages))
    assert result.exit_code == 1, result.output
    assert "PR #5" in result.output
    assert "did not exist" not in result.output


def test_a_log_of_more_pages_than_an_approval_reads_is_read_whole(box: Sandbox) -> None:
    """Review p1-r29: the release's own page limit, not the 30 of the other readers."""
    first = box.fr("2026-12-20T10:00:00Z")
    last = [box.fr(f"2026-12-20T11:{n:02d}:00Z") for n in range(31)][-1]
    pages = box.pages(per_page=1)
    assert len(pages) == 32
    prs = [merged(5, "2026-12-20T10:30:00Z")]
    result = _run(box, _doc(box, prs, last, pages=pages))
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["prs"][0]["frCommit"] == first


@pytest.mark.parametrize(
    "doc",
    [
        "not json",
        {"schema": 2},
        {"schema": 1, "fr_commit": "a" * 40, "pages": [], "prs": "x", "earlier": {}},
        {"schema": 1, "fr_commit": None, "pages": [], "prs": [], "earlier": {}},
        {"schema": 1, "fr_commit": "a" * 40, "pages": [{"entries": []}], "prs": [],
         "earlier": {}},
        {"schema": 1, "fr_commit": "a" * 40, "pages": [], "prs": [], "earlier": {"h": "x"}},
    ],
)  # fmt: skip
def test_a_malformed_file_exits_2(box: Sandbox, doc: object) -> None:
    path = box.root.parent / "fragments.json"
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
    result = CliRunner().invoke(app, ["release", "fragments", "--from-json", str(path)])
    assert result.exit_code == 2, result.output
