"""Origins withholds outsiders' titles (spec 2026-11-30-forge-text-redaction R5).

Fictional names only (`example-org/widgets`, `maintainer`, `outsider`).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.triage.errors import ForgeError
from fr.triage.model import Scope
from fr.triage.origins import (
    FACTS_READS,
    FACTS_SCHEMA,
    ForgeGap,
    collect_origins,
    load_origins,
    load_origins_facts,
    parse_since,
    render_origins,
    write_facts,
)
from typer.testing import CliRunner

from tests.unit.triage_origins_fixtures import (
    MAINTAINER,
    REPO,
    SINCE,
    OriginsForge,
    classification_yaml,
)

NOW = datetime(2026, 9, 10, tzinfo=UTC)
WITHHELD = "title withheld"


def _collect(forge: OriginsForge, **kw: Any) -> Any:
    return collect_origins(forge, Scope("repo", REPO), since=parse_since(SINCE), now=NOW, **kw)


def _issue(facts: Any, n: int) -> Any:
    return next(i for i in facts.issues if i.number == n)


def test_the_origins_issue_list_asks_for_author_and_association() -> None:
    from fr import gh

    fields = gh.ORIGINS_ISSUE_LIST_FIELDS.split(",")
    assert "author" in fields and "authorAssociation" in fields


def test_associations_are_read_for_every_state_at_the_issue_limit() -> None:
    forge = OriginsForge()
    for raw in forge.issues:
        raw["author"] = {"login": "outsider"}
    forge.associations = {3: "MEMBER", 1: "CONTRIBUTOR"}
    facts = _collect(forge, issue_limit=777)
    assert forge.association_calls == [("all", 777)]
    assert _issue(facts, 3).title == "Widget defect 3"  # MEMBER, closed or not
    assert _issue(facts, 1).title == ""  # CONTRIBUTOR
    assert _issue(facts, 2).title == ""  # association unread


def test_a_failed_association_read_withholds_and_does_not_fail() -> None:
    forge = OriginsForge()
    for raw in forge.issues:
        raw["author"] = {"login": "outsider"}
    forge.association_error = ForgeError("boom")
    facts = _collect(forge)
    assert all(i.title == "" for i in facts.issues)


def test_no_association_read_when_every_issue_is_admitted_by_login() -> None:
    forge = OriginsForge()
    _collect(forge)
    assert forge.association_calls == []


def test_issue_titles_follow_intake() -> None:
    forge = OriginsForge()
    by = {
        1: ("outsider", "CONTRIBUTOR"),
        2: ("outsider", "OWNER"),
        3: ("outsider", "NONE"),
        4: ("github-actions", "NONE"),
    }
    for raw in forge.issues:
        n = raw["number"]
        if n in by:
            raw["author"] = {"login": by[n][0], "is_bot": by[n][0] == "github-actions"}
    forge.associations = {n: a for n, (_, a) in by.items()}
    forge.issues[3]["body"] = "<!-- fr-technical-debt -->\nfigures"
    forge.issues[2]["labels"] = [{"name": "ready-fr"}]
    facts = _collect(forge)
    assert _issue(facts, 1).title == ""
    assert _issue(facts, 2).title != ""
    assert _issue(facts, 3).title == ""  # ready-fr with no admit marker, author NONE
    assert _issue(facts, 4).title != ""  # the debt bot with its marker
    forge.issues[3]["author"] = {"login": "github-actions", "is_bot": False}
    assert _issue(_collect(forge), 4).title == ""  # a person of that name (super-fr#1853)


def test_pr_titles_follow_the_claim_trust_set() -> None:
    forge = OriginsForge()
    forge.config_body = 'pr_authors: ["release-bot[bot]"]\n'
    forge.prs[0]["author"] = {"login": "outsider"}  # merged, closes 1
    forge.prs[1]["author"] = {"login": "app/release-bot"}  # merged, closes 2 and 10
    forge.prs[2]["author"] = {"login": "outsider"}
    facts = _collect(forge)
    merged = {p.number: p for p in facts.prs}
    assert merged[301].title == ""
    assert merged[302].title == "Widget change 302"
    assert [c.title for c in _issue(facts, 1).closing_prs] == [""]
    assert [c.title for c in _issue(facts, 2).closing_prs] == ["Widget change 302"]


def test_a_pr_with_no_author_keeps_no_title() -> None:
    forge = OriginsForge()
    del forge.prs[0]["author"]
    assert {p.number: p.title for p in _collect(forge).prs}[301] == ""


def test_an_unreadable_viewer_refuses() -> None:
    forge = OriginsForge()

    def boom() -> str:
        raise ForgeError("no viewer")

    forge.viewer_login = boom  # type: ignore[method-assign]
    with pytest.raises(ForgeError):
        _collect(forge)


def test_facts_are_schema_2_and_read_1_and_2(tmp_path: Path) -> None:
    assert FACTS_SCHEMA == 2 and FACTS_READS == (1, 2)
    path = tmp_path / "f.json"
    write_facts(path, _collect(OriginsForge()))
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == 2
    assert load_origins_facts(path).issues[0].title == "Widget defect 1"


def test_schema_1_facts_load_with_every_title_empty(tmp_path: Path) -> None:
    path = tmp_path / "f.json"
    write_facts(path, _collect(OriginsForge()))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["schema"] = 1
    path.write_text(json.dumps(data), encoding="utf-8")
    facts = load_origins_facts(path)
    assert all(i.title == "" for i in facts.issues)
    assert all(p.title == "" for p in facts.prs)
    assert all(c.title == "" for i in facts.issues for c in i.closing_prs)
    assert any(i.closing_prs for i in facts.issues)


def test_schema_3_facts_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "f.json"
    write_facts(path, _collect(OriginsForge()))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["schema"] = 3
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(Exception, match="schema"):
        load_origins_facts(path)


def test_the_page_says_a_title_is_withheld_where_it_would_be(tmp_path: Path) -> None:
    forge = OriginsForge()
    for raw in forge.issues:
        raw["author"] = {"login": "outsider"}
    for pr in forge.prs:
        pr["author"] = {"login": "outsider"}
    facts = _collect(forge)
    (tmp_path / "origins.yaml").write_text(classification_yaml(), encoding="utf-8")
    origins = load_origins(tmp_path / "origins.yaml")
    page = render_origins(
        facts, origins, scope="example-org--widgets", rendered_at=NOW,
        forge=ForgeGap("missing"), scope_args=["--repo", "example-org/widgets"],
    )  # fmt: skip
    assert page.count(WITHHELD) >= 15  # the issue table alone has one per issue
    assert '<td class="wrap"></td>' not in page
    # leaderboard rows and the naming lists show the note as well
    assert "Widget change 301" not in page and "Widget defect 3<" not in page
    board = page[page.index('id="pr-leaderboards"') :]
    assert WITHHELD in board


def test_cli_collect_round_trip_keeps_trusted_titles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import fr.commands.triage_cmd as triage_cmd

    forge = OriginsForge()
    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    r = CliRunner().invoke(
        app,
        ["triage", "origins", "collect", "--repo", REPO, "--dir", str(tmp_path), "--since", SINCE],
    )
    assert r.exit_code == 0, r.output
    data = json.loads((tmp_path / "origins-facts.json").read_text(encoding="utf-8"))
    assert data["issues"][0]["title"] == "Widget defect 1"
    assert MAINTAINER == forge.viewer
