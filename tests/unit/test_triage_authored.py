"""Authored dates on fragments (spec 2026-12-batch-origins-freshness R16).

A manifest entry and a fold-group member take `authored: YYYY-MM-DD`; every page with
fragments shows it above the fragment. Architecture names a missing date; the other pages
say nothing, and a manifest without the key renders their bytes as before. Fictional scope.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_cmd
from fr.commands.triage_history_cmd import write_history
from fr.triage.errors import TriageError
from fr.triage.fragments import Entry, Resolved, resolve_manifest, splice
from fr.triage.origins import OriginsFacts, write_facts
from typer.testing import CliRunner

from tests.unit.triage_board_fixtures import busy

REPO = "example-org/widgets"
NOW = datetime(2026, 12, 31, 8, 41, tzinfo=UTC)
DATED = '<p class="meta authored">Authored <time datetime="2026-12-11">2026-12-11</time></p>'
UNDATED = '<p class="meta authored" data-undated>Authorship date not recorded</p>'
MANIFEST = """sections:
  - {fragment: dated.html, authored: 2026-12-11}
  - undated.html
  - fold: Notes
    entries:
      - {fragment: member.html, authored: '2026-12-11'}
      - plain.html
"""
# page key -> the command that writes it
PAGES = {
    "overview": ["overview"],
    "issues": ["overview"],
    "origins": ["origins", "render"],
    "architecture": ["architecture", "render"],
    "history": ["history", "render"],
}


def _state(tmp_path: Path) -> Path:
    state = tmp_path / "state"
    state.mkdir(parents=True)
    f, jd = busy()
    (state / "facts.json").write_text(json.dumps(f.to_json()), encoding="utf-8")
    (state / "judgements.yaml").write_text(
        yaml.safe_dump(jd.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    write_facts(
        state / "origins-facts.json",
        OriginsFacts(scope=REPO, since="2026-09-01", collected_at="2026-12-01T00:00:00Z",
                     issues=[]),
    )  # fmt: skip
    return state


def _fragments(folder: Path, manifest: str) -> None:
    folder.mkdir()
    (folder / "manifest.yaml").write_text(manifest, encoding="utf-8")
    for name in ("dated", "undated", "member", "plain"):
        (folder / f"{name}.html").write_text(f"<p>{name.upper()}</p>", encoding="utf-8")


def _render(state: Path, key: str) -> str:
    result = CliRunner().invoke(app, ["triage", *PAGES[key], "--repo", REPO, "--dir", str(state)])
    assert result.exit_code == 0, result.output
    return (state / f"{key}.html").read_text(encoding="utf-8")


def _above(page: str, name: str) -> str:
    """What the page shows between the fragment's wrapper and its content."""
    found = re.search(
        rf'<section class="fragment" data-fragment="{name}">(.*?)<div class="scroll">', page
    )
    assert found, name
    return found.group(1)


@pytest.mark.parametrize("key", list(PAGES))
def test_a_dated_entry_and_a_dated_group_member_show_the_date_on_every_page(
    tmp_path: Path, key: str
) -> None:
    state = _state(tmp_path)
    _fragments(state / key, MANIFEST)
    page = _render(state, key)
    assert _above(page, "dated.html") == DATED
    assert _above(page, "member.html") == DATED  # inside the fold, above its fragment
    fold = re.search(r'<details id="fragment-notes" class="fold">.*?</details>', page, re.S)
    assert fold and DATED in fold.group(0)
    undated = UNDATED if key == "architecture" else ""
    assert _above(page, "undated.html") == undated
    assert _above(page, "plain.html") == undated


def test_a_manifest_without_the_key_renders_the_fragment_as_before() -> None:
    resolved = Resolved(order=[Entry("a.html")], fragments={"a.html": "<p>a</p>"})
    assert splice(resolved, {}) == [
        '<section class="fragment" data-fragment="a.html"><div class="scroll"><p>a</p></div>'
        "</section>"
    ]
    assert splice(resolved, {}, undated="Authorship date not recorded")[0] == (
        f'<section class="fragment" data-fragment="a.html">{UNDATED}<div class="scroll">'
        "<p>a</p></div></section>"
    )


def test_the_same_manifest_with_and_without_a_mapping_renders_the_same_bytes(
    tmp_path: Path,
) -> None:
    pages = []
    for name, manifest in (
        ("a", "sections: [dated.html]\n"),
        ("b", "sections: [{fragment: dated.html}]\n"),
    ):
        state = _state(tmp_path / name)
        _fragments(state / "history", manifest)
        out = write_history(
            triage_cmd._scope(REPO, None), state, now=NOW, warn=lambda m: None
        ).path  # fmt: skip
        pages.append(out.read_text(encoding="utf-8").replace(str(state), "S"))
    assert pages[0] == pages[1] and "authored" not in pages[0]


@pytest.mark.parametrize(
    ("entry", "says"),
    [
        ("{fragment: a.html, authored: soon}", "`authored:` of a.html must be a date"),
        ("{fragment: a.html, authored: '2026-13-40'}", "`authored:` of a.html must be a date"),
        ("{fragment: a.html, authored: 2026-13-40}", "not a valid manifest"),
        ("{fragment: a.html, authored: 2026-12-11T10:00:00}", "`authored:` of a.html"),
        ("{fold: G, entries: [{fragment: a.html, authored: someday}]}", "`authored:` of a.html"),
        ("{fold: G, entries: [{fragment: a.html, collapsed: true}]}", "unknown key collapsed"),
        ("{fold: G, entries: [{fragment: a.html, title: A}]}", "unknown key title"),
    ],
)
def test_a_bad_date_or_key_is_refused_by_name(tmp_path: Path, entry: str, says: str) -> None:
    folder = tmp_path / "architecture"
    folder.mkdir()
    (folder / "manifest.yaml").write_text(f"sections:\n  - {entry}\n", encoding="utf-8")
    (folder / "a.html").write_text("<p>a</p>", encoding="utf-8")
    with pytest.raises(TriageError, match=re.escape(says)) as caught:
        resolve_manifest(folder, ("summary",))
    assert "manifest.yaml" in str(caught.value)


def test_the_entry_and_the_member_read_the_same_date(tmp_path: Path) -> None:
    folder = tmp_path / "history"
    _fragments(folder, MANIFEST)
    resolved = resolve_manifest(folder, ())
    dated, _, group = resolved.order
    assert dated.authored == date(2026, 12, 11)
    assert [m.authored for m in group.group] == [date(2026, 12, 11), None]
