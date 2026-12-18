"""The `epic` journal scope, its two decision tokens and journal version 5
(spec 2026-11-29-epics-architect R5, Design B).

An epic journal lives at `journals/epics/<slug>.md`. Version 5 adds two header tokens,
valid only on an epic-scope `decision`: `supersedes=<entry id>` and
`imported=<scope>:<slug>#<entry id>`; and `input` is valid on an epic-scope `discovery`
as well as a spec-scope one.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.cli import app
from fr.journal.model import (
    JournalEntry,
    archived_journal_path,
    journal_path,
    parse_journal,
    serialize_entry,
)
from typer.testing import CliRunner

CREATED = "2026-11-30T00:00:00+00:00"
runner = CliRunner()


def _entry(**over: object) -> JournalEntry:
    fields: dict[str, object] = {
        "kind": "decision",
        "scope": "epic",
        "id": "d3",
        "created": CREATED,
        "title": "two staffings",
    }
    fields.update(over)
    return JournalEntry(**fields)  # type: ignore[arg-type]


def test_the_epic_journal_paths(tmp_path: Path) -> None:
    assert journal_path(tmp_path, "epic", "x") == (
        tmp_path / f"{ARTIFACT_ROOT}/journals/epics/x.md"
    )
    assert archived_journal_path(tmp_path, "epic", "x") == (
        tmp_path / f"{ARTIFACT_ROOT}/implemented/journals/epics/x.md"
    )


@pytest.mark.parametrize(
    "token",
    [
        {"supersedes": "d2"},
        {"imported": "spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1"},
    ],
)
def test_an_epic_decision_round_trips_with_its_token(token: dict[str, str]) -> None:
    entry = _entry(**token)
    text = serialize_entry(entry)
    ((name, value),) = token.items()
    assert f" {name}={value}" in text.splitlines()[0]
    (back,) = parse_journal(text)
    assert back == entry


@pytest.mark.parametrize("token", ["supersedes", "imported"])
@pytest.mark.parametrize(
    "where", [{"kind": "discovery"}, {"scope": "plan", "phase": 1}, {"scope": "spec"}]
)
def test_the_tokens_are_refused_off_an_epic_decision(token: str, where: dict[str, object]) -> None:
    value = "d2" if token == "supersedes" else "spec:s#e1"
    with pytest.raises(ValueError, match=f"`{token}`"):
        _entry(**{token: value}, **where)


@pytest.mark.parametrize(
    "value",
    [
        "s#e1",  # no scope
        "nope:s#e1",  # an unknown scope
        "spec:s",  # no entry id
        "spec:#e1",  # no slug
        "spec:s#e 1",  # whitespace
    ],
)
def test_an_ill_formed_imported_value_is_refused(value: str) -> None:
    with pytest.raises(ValueError, match="`imported`"):
        _entry(imported=value)


@pytest.mark.parametrize("scope", ["spec", "plan", "debug", "epic"])
def test_imported_accepts_each_journal_scope(scope: str) -> None:
    assert _entry(imported=f"{scope}:a-slug#an-entry").imported == f"{scope}:a-slug#an-entry"


def test_supersedes_must_name_another_entry() -> None:
    with pytest.raises(ValueError, match="`supersedes`"):
        _entry(supersedes="d3")
    with pytest.raises(ValueError, match="`supersedes`"):
        _entry(supersedes="d 2")


def test_input_is_valid_on_an_epic_discovery_and_still_not_on_a_plan_one() -> None:
    entry = _entry(kind="discovery", id="brief", input=True)
    assert entry.input
    with pytest.raises(ValueError, match="`input` is only valid"):
        _entry(kind="discovery", scope="plan", phase=1, input=True)


def _repo(tmp_path: Path, *, epic: str | None = "x") -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    if epic is not None:
        epics = tmp_path / f"{ARTIFACT_ROOT}/epics"
        epics.mkdir(parents=True)
        (epics / f"{epic}.md").write_text("---\nfr_schema: 1\n---\n# X\n")
    return tmp_path


def test_journal_add_refuses_an_epic_entry_for_an_epic_that_does_not_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A typo'd slug must not start a journal nothing reads (review p1-r4)."""
    root = _repo(tmp_path)
    monkeypatch.chdir(root)
    res = runner.invoke(
        app,
        ["journal", "add", "--scope", "epic", "--slug", "y", "--kind", "decision"]
        + ["--id", "d1", "--title", "t"],
    )
    assert res.exit_code == 2, res.output
    out = " ".join(res.output.split())
    assert "no epic named 'y'" in out and "Known: x" in out
    assert not (root / f"{ARTIFACT_ROOT}/journals/epics/y.md").exists()


def test_journal_add_takes_an_epic_brief_before_the_epic_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path, epic=None)
    monkeypatch.chdir(root)
    res = runner.invoke(
        app,
        ["journal", "add", "--scope", "epic", "--slug", "y", "--kind", "discovery"]
        + ["--id", "brief", "--title", "t", "--input"],
    )
    assert res.exit_code == 0, res.output
    (entry,) = parse_journal((root / f"{ARTIFACT_ROOT}/journals/epics/y.md").read_text())
    assert entry.input is True


def test_the_imported_grammar_follows_the_scope_list() -> None:
    """The regex is built from `JournalScope`, never a second list (review p1-r5)."""
    from typing import get_args

    from fr.journal.model import IMPORTED_RE, JournalScope

    for scope in get_args(JournalScope):
        assert IMPORTED_RE.match(f"{scope}:s#e1")
    assert not IMPORTED_RE.match("nope:s#e1")


def test_journal_add_writes_an_epic_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    monkeypatch.chdir(root)
    res = runner.invoke(
        app,
        ["journal", "add", "--scope", "epic", "--slug", "x", "--kind", "decision"]
        + ["--id", "d1", "--title", "t"],
    )
    assert res.exit_code == 0, res.output
    path = root / f"{ARTIFACT_ROOT}/journals/epics/x.md"
    (entry,) = parse_journal(path.read_text())
    assert entry.scope == "epic" and entry.id == "d1"


def test_journal_add_takes_supersedes_and_imported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    monkeypatch.chdir(root)
    base = ["journal", "add", "--scope", "epic", "--slug", "x", "--kind", "decision"]
    first = runner.invoke(app, base + ["--id", "d1", "--title", "t", "--imported", "spec:s#e1"])
    assert first.exit_code == 0, first.output
    second = runner.invoke(app, base + ["--id", "d2", "--title", "u", "--supersedes", "d1"])
    assert second.exit_code == 0, second.output
    entries = parse_journal((root / f"{ARTIFACT_ROOT}/journals/epics/x.md").read_text())
    assert [(e.id, e.imported, e.supersedes) for e in entries] == [
        ("d1", "spec:s#e1", None),
        ("d2", None, "d1"),
    ]


def test_an_unknown_scope_still_exits_two_naming_the_four(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    monkeypatch.chdir(root)
    res = runner.invoke(
        app,
        ["journal", "add", "--scope", "nope", "--slug", "x", "--kind", "decision"]
        + ["--id", "d1", "--title", "t"],
    )
    assert res.exit_code == 2
    out = " ".join(res.output.split())
    for scope in ("spec", "plan", "debug", "epic"):
        assert scope in out


# --- journal 4 -> 5, stamp only ---------------------------------------------------

_BODY = (
    "# Journal: p\n\n"
    "<!-- fr:journal kind=discovery scope=plan id=d1 created=2026-01-01T00:00:00 -->\n"
    "### d1 · discovery · t\n\nbody\n"
)


def test_the_journal_kind_is_at_version_five() -> None:

    # 5 -> 6 is the gate-name hop (tests/unit/test_migration_gate_names.py)
    assert ARTIFACT_KINDS["journal"].current_version >= 5


def test_journal_four_to_five_is_registered_and_stamp_only(tmp_path: Path) -> None:
    from fr.artifacts import run_migrations

    path = tmp_path / f"{ARTIFACT_ROOT}/journals/plans/p.md"
    path.parent.mkdir(parents=True)
    path.write_text("<!-- fr:journal-schema=4 -->\n" + _BODY)
    report = run_migrations(tmp_path, dry_run=False)
    assert report.ok, report.failed
    current = ARTIFACT_KINDS["journal"].current_version
    assert path.read_text() == f"<!-- fr:journal-schema={current} -->\n" + _BODY


@pytest.mark.parametrize(
    "entry",
    [
        _entry(id="e1"),
        _entry(id="e1", supersedes="d2", scope="epic"),
        _entry(id="e1", imported="spec:s#x"),
    ],
    ids=["epic-scope", "supersedes", "imported"],
)
def test_the_hop_refuses_a_version_four_journal_holding_epic_material(
    tmp_path: Path, entry: JournalEntry
) -> None:
    from fr.artifacts import run_migrations
    from fr.artifacts.structure import validate_journal

    path = tmp_path / f"{ARTIFACT_ROOT}/journals/epics/p.md"
    path.parent.mkdir(parents=True)
    path.write_text("<!-- fr:journal-schema=4 -->\n# Journal: p\n\n" + serialize_entry(entry))
    before = path.read_bytes()
    report = run_migrations(tmp_path, dry_run=False)
    assert not report.ok
    assert "e1" in " ".join(str(f) for f in report.failed)
    assert path.read_bytes() == before
    assert any("e1" in p and "schema 5" in p for p in validate_journal(path))


def test_the_journal_chain_from_one_reaches_five_hop_by_hop() -> None:
    from fr.artifacts import ARTIFACT_KINDS, MIGRATIONS

    chain = MIGRATIONS.chain("journal", 1)
    assert [(m.from_version, m.to_version) for m in chain][:4] == [(1, 2), (2, 3), (3, 4), (4, 5)]
    assert chain[-1].to_version == ARTIFACT_KINDS["journal"].current_version
    assert MIGRATIONS.chain("journal", 4)[0].fn.__module__ == "fr.artifacts.journal_epic_scope"


def test_appending_epic_material_to_a_version_four_journal_stamps_it_five(
    tmp_path: Path,
) -> None:
    from fr.journal.model import append_journal_entry

    path = tmp_path / "j.md"
    path.write_text("<!-- fr:journal-schema=4 -->\n" + _BODY)
    append_journal_entry(path, "p", _entry(id="e1", supersedes="d1"))
    current = ARTIFACT_KINDS["journal"].current_version
    assert path.read_text().startswith(f"<!-- fr:journal-schema={current} -->\n")
