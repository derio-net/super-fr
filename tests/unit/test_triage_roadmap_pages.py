"""Roadmap written with Overview and Issues, and linked from them (spec
2027-01-batch-roadmap-priority R1, R4, R10, R17). Every state directory is under tmp_path; the
charts are handed in, so nothing reads a clone or a forge."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_cmd
from fr.triage import charts as charts_mod
from fr.triage import roadmap as roadmap_mod
from fr.triage.components import page
from fr.triage.model import FACTS_SCHEMA
from typer.testing import CliRunner

from tests.unit.test_triage_roadmap import _chart, _charts
from tests.unit.triage_board_fixtures import REPO, busy

AT = datetime(2027, 1, 2, 9, 30, tzinfo=UTC)
SECRET = "secret-draft-9f3"
SECRET_TITLE = "Nobody ranked this 7c1"


def _state(tmp_path: Path, **feature: Any) -> Path:
    """busy()'s state at judgements schema 23, its rank-2 feature carrying *feature*."""
    state = tmp_path / "state"
    state.mkdir()
    f, jd = busy()
    (state / "facts.json").write_text(json.dumps(f.to_json()), encoding="utf-8")
    data = jd.model_dump(mode="json", by_alias=True, exclude_none=True)
    data["schema"] = 23
    second = next(x for x in data["features"] if x["rank"] == 2)
    second.update(feature)
    if "epic" in feature:
        del second["ids"]
    (state / "judgements.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    return state


def _write(state: Path, **kw: Any) -> None:
    triage_cmd.write_overview(
        triage_cmd._scope(REPO, None), state, now=AT, warn=kw.pop("warn", lambda m: None),
        ci_none=frozenset(), **kw,
    )  # fmt: skip


def _read(state: Path, key: str) -> str:
    return (state / page(key).file).read_text(encoding="utf-8")


def _unpublished(monkeypatch: pytest.MonkeyPatch, issue: str | None = None) -> None:
    """The scope's charts hold one chart nobody ranked or published by its name; it names
    *issue* as its epic."""
    read = _charts({SECRET: _chart(issue, (("S1", None),), title=SECRET_TITLE)}, repo=REPO)
    monkeypatch.setattr(charts_mod, "read_charts", lambda facts, checkouts: read)


def test_overview_writes_roadmap_and_every_page_links_it_second(tmp_path: Path) -> None:
    state = _state(tmp_path)
    older = (
        "<!DOCTYPE html>\n<html><body><main>\n"
        f'<nav class="pages" aria-label="Triage pages"><a href="{page("overview").file}">'
        f'Overview</a><a href="{page("history").file}" aria-current="page">History</a></nav>\n'
        "</main></body></html>\n"
    )
    (state / page("history").file).write_text(older, encoding="utf-8")
    _write(state)
    roadmap_link = f'<a href="{page("roadmap").file}"'
    for key in ("overview", "roadmap", "issues", "history"):
        text = _read(state, key)
        nav = re.search(r'<nav class="pages".*?</nav>', text)
        assert nav is not None, key
        links = re.findall(r'href="([^"]+)"', nav[0])
        assert links[:2] == [page("overview").file, page("roadmap").file], (key, links)
        assert roadmap_link in nav[0]
    assert "<h1>Roadmap</h1>" in _read(state, "roadmap")


def test_the_charts_are_read_and_the_initiatives_built_once_per_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    reads: list[object] = []
    builds: list[object] = []
    real_read, real_init = charts_mod.read_charts, roadmap_mod._Builder.__init__

    def read(facts: Any, checkouts: Any) -> Any:
        reads.append(checkouts)
        return real_read(facts, checkouts)

    def build(self: Any, *a: Any) -> None:
        builds.append(a)
        real_init(self, *a)

    monkeypatch.setattr(charts_mod, "read_charts", read)
    monkeypatch.setattr(roadmap_mod._Builder, "__init__", build)
    clones = {REPO: tmp_path / "clone"}
    _write(state, checkouts=clones)
    assert reads == [clones] and len(builds) == 1


def test_next_up_leaves_out_a_parked_initiative_and_links_each_row_to_its_card(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path, parked="waits for the redesign")
    _write(state)
    overview, roadmap = _read(state, "overview"), _read(state, "roadmap")
    next_up = re.search(r'<details id="next-up".*?</details>', overview, re.S)
    assert next_up is not None
    assert "Second feature" not in next_up[0]
    links = re.findall(rf'href="{re.escape(page("roadmap").file)}#([^"]+)"', next_up[0])
    assert links == ["initiative-first-feature"]
    assert f'id="{links[0]}"' in roadmap
    assert 'id="initiative-second-feature"' in roadmap, "parking hides no card"


@pytest.mark.parametrize("ranked", [False, True], ids=["unranked", "epic-ranked-by-its-issue"])
def test_a_chart_nobody_ranked_or_published_is_named_on_roadmap_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ranked: bool
) -> None:
    state = _state(tmp_path, **({"epic": "widgets#9"} if ranked else {}))
    if ranked:
        facts = json.loads((state / "facts.json").read_text(encoding="utf-8"))
        facts["schema"] = FACTS_SCHEMA
        facts["other_parents"] = {
            f"{REPO}#9": {"state": "open", "complete": True, "children": {f"{REPO}#12": "open"}}
        }
        (state / "facts.json").write_text(json.dumps(facts), encoding="utf-8")
    inputs = {p.name: p.read_bytes() for p in state.iterdir()}
    _unpublished(monkeypatch, f"{REPO}#9" if ranked else None)
    result = CliRunner().invoke(app, ["triage", "overview", "--repo", REPO, "--dir", str(state)])
    assert result.exit_code == 0, result.output
    assert SECRET in _read(state, "roadmap")
    assert ranked or SECRET_TITLE in _read(state, "roadmap")
    if ranked:
        link = re.search(
            r'href="roadmap\.html#([^"]+)">Second feature</a>', _read(state, "overview")
        )
        assert link is not None
        card = re.search(rf'<article class="init" id="initiative-widgets-{SECRET}".*?</article>',
                         _read(state, "roadmap"), re.S)  # fmt: skip
        assert card is not None and f'id="{link[1]}"' in card[0], "the link opens the right card"
    snapshots = list((state / "snapshots").iterdir())
    assert snapshots, "the command stored a snapshot"
    for path in sorted(p for p in state.rglob("*") if p.is_file()):
        if path.name == page("roadmap").file:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        assert SECRET not in text and SECRET_TITLE not in text, path
    for name, data in inputs.items():
        assert (state / name).read_bytes() == data, f"{name} was written"


def test_the_old_address_of_the_ranked_features_lands_on_a_line_that_links_to_roadmap(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    _write(state)
    issues = _read(state, "issues")
    line = re.search(r'<p id="ranked-features"[^>]*>.*?</p>', issues)
    assert line is not None
    assert f'<a href="{page("roadmap").file}">' in line[0]
    assert issues.index('id="ranked-features"') > issues.index('id="prs"'), "at the end"
    assert "Ranked features" not in issues and "data-feature=" not in issues


@pytest.mark.parametrize("key", ["overview", "issues"])
def test_a_manifest_naming_the_features_is_told_that_roadmap_owns_them(
    tmp_path: Path, key: str
) -> None:
    state = _state(tmp_path)
    folder = state / key
    folder.mkdir()
    (folder / "manifest.yaml").write_text("sections: [features]\n", encoding="utf-8")
    warned: list[str] = []
    _write(state, warn=warned.append)
    note = "manifest names `features`, which is now on the Roadmap page; skipped"
    assert note in _read(state, key)
    assert any(note in w for w in warned)


def test_a_clone_that_cannot_be_read_never_fails_the_page_write(tmp_path: Path) -> None:
    state = _state(tmp_path)
    plain = tmp_path / "not-a-clone"
    plain.mkdir()
    for clone, why in ((tmp_path / "missing", str(tmp_path / "missing")),
                       (plain, "not a git repository")):  # fmt: skip
        _write(state, checkouts={REPO: clone})
        roadmap = _read(state, "roadmap")
        assert f"The charts of {REPO} were not read" in roadmap
        assert why in roadmap
