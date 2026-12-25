"""The `owed` journal kind and its fold (spec 2026-10-11-debt-engine §E, R20).

An `owed` entry records an action the operator owes. It folds apart from
findings: an open owed entry never fails `fr journal check`, and a resolution
record naming an owed entry never reads as an open finding.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import ARTIFACT_KINDS, MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.structure import validate_journal
from fr.cli import app
from fr.journal.model import (
    JournalEntry,
    JournalParseError,
    append_journal_entry,
    journal_path,
    open_finding_ids,
    open_owed_ids,
    owed_body,
    owed_fields,
    owed_filed_as,
    parse_journal,
    resolution_entry,
    serialize_entry,
)
from typer.testing import CliRunner

runner = CliRunner()
KEY = "spec:2026-10-11-x#step1"


def _owed(eid: str = "test-plan-step-1", key: str = KEY) -> JournalEntry:
    return JournalEntry(
        kind="owed",
        scope="spec",
        id=eid,
        created="2026-10-11T10:00:00+00:00",
        title="Test Plan step 1 owed",
        body=owed_body(
            what="dispatch the workflow",
            why="needs main",
            how="fr journal resolve --scope spec --slug 2026-10-11-x --id test-plan-step-1 "
            '--state fixed --note "<evidence>"',
            key=key,
        ),
    )


def _record(target: JournalEntry, taken: set[str], **kw: object) -> JournalEntry:
    return resolution_entry(
        target=target,
        scope="spec",
        taken=taken,
        created="2026-10-11T11:00:00+00:00",
        body=str(kw.pop("body", "note")),
        **kw,  # type: ignore[arg-type]
    )


def _roundtrip(entries: list[JournalEntry]) -> list[JournalEntry]:
    return parse_journal("# Journal: x\n\n" + "\n".join(serialize_entry(e) for e in entries))


def test_an_owed_entry_parses_and_carries_its_fields() -> None:
    (entry,) = _roundtrip([_owed()])
    assert entry.kind == "owed"
    assert entry.state is None
    fields = owed_fields(entry)
    assert fields["owed_key"] == KEY
    assert fields["what"] == "dispatch the workflow"
    assert fields["why"] == "needs main"
    assert fields["how"].startswith("fr journal resolve")


def test_an_owed_entry_carries_no_state() -> None:
    with pytest.raises(ValueError):
        JournalEntry(
            kind="owed", scope="spec", id="o", created="c", title="t", state="open", body=""
        )


def test_owed_body_refuses_a_key_of_the_wrong_shape() -> None:
    for bad in ("nope", "spec:x", "spec:x#step1 -->", "-x", "plan:x#step1"):
        with pytest.raises(ValueError):
            owed_body(what="w", why="y", how="h", key=bad)


def test_open_finding_ids_ignores_records_naming_an_owed_entry() -> None:
    owed = _owed()
    filed = _record(owed, {owed.id}, state="open", filed_as="derio-net/super-fr#12")
    entries = _roundtrip([owed, filed])
    assert open_finding_ids(entries) == []
    assert open_owed_ids(entries) == ["test-plan-step-1"]


def test_filed_as_is_still_owed_and_names_its_issue() -> None:
    owed = _owed()
    filed = _record(owed, {owed.id}, state="open", filed_as="derio-net/super-fr#12")
    entries = _roundtrip([owed, filed])
    assert entries[1].filed_as == "derio-net/super-fr#12"
    assert owed_filed_as(entries) == {"test-plan-step-1": "derio-net/super-fr#12"}
    assert open_owed_ids(entries) == ["test-plan-step-1"]


def test_filed_as_is_validated_by_tracked_by_re() -> None:
    owed = _owed()
    for bad in ("not a ref", "-x", "derio-net/super-fr#12 extra"):
        with pytest.raises(ValueError):
            _record(owed, {owed.id}, state="open", filed_as=bad)


def test_filed_as_only_on_an_open_record() -> None:
    owed = _owed()
    with pytest.raises(ValueError):
        _record(owed, {owed.id}, state="fixed", filed_as="#3")


def test_a_fixed_record_closes_the_owed_entry() -> None:
    owed = _owed()
    filed = _record(owed, {owed.id}, state="open", filed_as="#12")
    fixed = _record(owed, {owed.id, filed.id}, state="fixed", body="ran it: green")
    entries = _roundtrip([owed, filed, fixed])
    assert open_owed_ids(entries) == []
    assert open_finding_ids(entries) == []


def test_a_finding_still_folds_beside_an_owed_entry() -> None:
    owed = _owed()
    finding = JournalEntry(
        kind="finding", scope="spec", id="f1", created="c", title="bug", state="open"
    )
    assert open_finding_ids(_roundtrip([owed, finding])) == ["f1"]


# --- fr journal check / render --------------------------------------------


def _repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def _write(root: Path, entries: list[JournalEntry], slug: str = "2026-10-11-x") -> Path:
    path = journal_path(root, "spec", slug)
    for e in entries:
        append_journal_entry(path, slug, e)
    return path


def test_journal_check_passes_with_an_open_owed_entry_and_lists_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    _write(root, [_owed()])
    monkeypatch.chdir(root)
    res = runner.invoke(app, ["journal", "check", "--scope", "spec", "--slug", "2026-10-11-x"])
    assert res.exit_code == 0, res.output
    assert "1 owed action(s) open: test-plan-step-1" in res.output


def test_journal_render_shows_owed_entries_in_their_own_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    finding = JournalEntry(kind="decision", scope="spec", id="d1", created="c", title="a decision")
    _write(root, [finding, _owed()])
    monkeypatch.chdir(root)
    res = runner.invoke(app, ["journal", "render", "--scope", "spec", "--slug", "2026-10-11-x"])
    assert res.exit_code == 0, res.output
    head, sep, owed_block = res.output.partition("## Owed actions")
    assert sep, res.output
    assert "d1" in head and "test-plan-step-1" not in head
    assert "test-plan-step-1" in owed_block


# --- the journal kind 1 -> 2 ----------------------------------------------


def test_the_journal_kind_moved_past_version_two() -> None:
    # 3 since `op` (spec 2026-10-22-fr-ops §D), 4 since `lens` (2026-11-12-review-lenses).
    assert ARTIFACT_KINDS["journal"].current_version >= 2


def test_the_journal_kind_is_reachable_from_version_one() -> None:
    chain = MIGRATIONS.chain("journal", 1)
    assert [m.from_version for m in chain][:1] == [1]
    assert [m.to_version for m in chain][:1] == [2]
    assert chain[0].fn.__module__ == "fr.artifacts.journal_owed"


def test_the_journal_migration_is_stamp_only(tmp_path: Path) -> None:
    path = tmp_path / f"{ARTIFACT_ROOT}/journals/plans/p.md"
    path.parent.mkdir(parents=True)
    body = (
        "# Journal: p\n\n"
        "<!-- fr:journal kind=discovery scope=plan id=d1 created=2026-01-01T00:00:00 -->\n"
        "### d1 · discovery · t\n\nbody\n"
    )
    path.write_text(body)
    report = run_migrations(tmp_path, dry_run=False)
    assert report.ok, report.failed
    current = ARTIFACT_KINDS["journal"].current_version
    assert ARTIFACT_KINDS["journal"].read_version(path) == current
    text = path.read_text()
    assert text == f"<!-- fr:journal-schema={current} -->\n" + body
    # The stamp stays readable: the journal still parses to the same entries.
    assert [e.id for e in parse_journal(text)] == ["d1"]


def test_an_old_stamp_journal_with_an_owed_entry_is_refused(tmp_path: Path) -> None:
    path = tmp_path / f"{ARTIFACT_ROOT}/journals/specs/2026-10-11-x.md"
    path.parent.mkdir(parents=True)
    path.write_text("<!-- fr:journal-schema=1 -->\n# Journal: x\n\n" + serialize_entry(_owed()))
    before = path.read_bytes()
    problems = validate_journal(path)
    assert any("owed" in p and "schema 1" in p for p in problems), problems
    report = run_migrations(tmp_path, dry_run=False)
    assert not report.ok
    assert path.read_bytes() == before, "a refused journal is left byte-identical"


def test_a_new_journal_is_written_at_the_current_stamp(tmp_path: Path) -> None:
    path = journal_path(tmp_path, "spec", "2026-10-11-x")
    append_journal_entry(path, "2026-10-11-x", _owed())
    assert ARTIFACT_KINDS["journal"].read_version(path) == ARTIFACT_KINDS["journal"].current_version
    assert validate_journal(path) == []
    assert [e.id for e in parse_journal(path.read_text())] == ["test-plan-step-1"]


def test_an_owed_entry_without_its_key_fails_the_validator(tmp_path: Path) -> None:
    path = journal_path(tmp_path, "spec", "x")
    bare = JournalEntry(kind="owed", scope="spec", id="o1", created="c", title="t", body="x")
    append_journal_entry(path, "x", bare)
    problems = validate_journal(path)
    assert any("owed_key" in p for p in problems), problems


def test_a_hand_written_owed_state_is_a_parse_error() -> None:
    text = (
        "<!-- fr:journal kind=owed scope=spec id=o1 created=c state=open -->\n### o1 · owed · t\n"
    )
    with pytest.raises(JournalParseError):
        parse_journal(text)


# --- the record engine (record kind 9 carries the live JournalKind) --------


def _add(root: Path, *args: str):  # noqa: ANN202
    from fr.commands import journal_cmd

    return runner.invoke(
        app,
        ["journal", "add", "--scope", "spec", "--slug", "2026-10-11-x", "--kind", "owed", *args],
    ), journal_cmd


def test_journal_add_writes_an_owed_entry_through_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import journal_cmd

    monkeypatch.setattr(journal_cmd, "_orphan_refusal", lambda *a, **k: None)
    root = _repo(tmp_path)
    monkeypatch.chdir(root)
    body = owed_body(what="w", why="y", how="h", key=KEY)
    res, _ = _add(root, "--id", "o1", "--title", "owed", "--body", body)
    assert res.exit_code == 0, res.output
    entries = parse_journal(journal_path(root, "spec", "2026-10-11-x").read_text())
    assert [(e.id, e.kind) for e in entries] == [("o1", "owed")]


def test_journal_add_refuses_an_owed_entry_without_a_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import journal_cmd

    monkeypatch.setattr(journal_cmd, "_orphan_refusal", lambda *a, **k: None)
    root = _repo(tmp_path)
    monkeypatch.chdir(root)
    res, _ = _add(root, "--id", "o1", "--title", "owed", "--body", "no key here")
    assert res.exit_code == 2, res.output
    assert "owed_key" in res.output
    assert not journal_path(root, "spec", "2026-10-11-x").exists()


# --- review p3-r5 / p3-r7 -------------------------------------------------


@pytest.mark.parametrize("bad", ["https://x.example/\x1b[2J", "https://x.example/é"])
def test_filed_as_must_be_printable_ascii(bad: str) -> None:
    owed = _owed()
    with pytest.raises(ValueError):
        _record(owed, {owed.id}, state="open", filed_as=bad)


def test_appending_an_owed_entry_to_an_archived_unstamped_journal_stamps_it(
    tmp_path: Path,
) -> None:
    from fr.journal.model import archived_journal_path

    path = archived_journal_path(tmp_path, "spec", "2026-10-11-x")
    path.parent.mkdir(parents=True)
    path.write_text("<!-- fr:journal-schema=1 -->\n# Journal: x\n")
    append_journal_entry(path, "2026-10-11-x", _owed())
    assert ARTIFACT_KINDS["journal"].read_version(path) == ARTIFACT_KINDS["journal"].current_version
    assert path.read_text().count("fr:journal-schema=") == 1
    assert validate_journal(path) == []


# --- owed entries of one Test Plan step (#1819) ---------------------------------------


def _ran(eid: str) -> JournalEntry:
    return JournalEntry(
        kind="discovery", scope="spec", id=eid, created="2026-10-11T12:00:00+00:00",
        title="Test Plan step 1: ran", body="Step: s\n\nEvidence: green",
    )  # fmt: skip


def test_a_step_owed_twice_is_open_only_in_its_later_entry() -> None:
    first, second = _owed("test-plan-step-1"), _owed("test-plan-step-1-2")
    entries = _roundtrip([first, second])
    assert open_owed_ids(entries) == ["test-plan-step-1-2"]


def test_discharging_the_later_entry_leaves_none_open() -> None:
    first, second = _owed("test-plan-step-1"), _owed("test-plan-step-1-2")
    fixed = _record(second, {first.id, second.id}, state="fixed", body="ran it")
    assert open_owed_ids(_roundtrip([first, second, fixed])) == []


def test_the_later_entry_takes_the_earlier_ones_filing_unless_it_has_its_own() -> None:
    first, second = _owed("test-plan-step-1"), _owed("test-plan-step-1-2")
    filed = _record(first, {first.id}, state="open", filed_as="derio-net/super-fr#12")
    entries = _roundtrip([first, filed, second])
    assert owed_filed_as(entries)["test-plan-step-1-2"] == "derio-net/super-fr#12"
    own = _record(second, {first.id, filed.id, second.id}, state="open",
                  filed_as="derio-net/super-fr#13")  # fmt: skip
    entries = _roundtrip([first, filed, second, own])
    assert owed_filed_as(entries)["test-plan-step-1-2"] == "derio-net/super-fr#13"


def test_a_step_owed_again_after_its_discharge_is_open_with_no_issue() -> None:
    first = _owed("test-plan-step-1")
    filed = _record(first, {first.id}, state="open", filed_as="derio-net/super-fr#12")
    fixed = _record(first, {first.id, filed.id}, state="fixed", body="ran it")
    again = _owed("test-plan-step-1-2")
    entries = _roundtrip([first, filed, fixed, again])
    assert open_owed_ids(entries) == ["test-plan-step-1-2"]
    assert "test-plan-step-1-2" not in owed_filed_as(entries)


def test_three_owed_entries_of_which_the_first_was_filed() -> None:
    first, second, third = (_owed(f"test-plan-step-1{s}") for s in ("", "-2", "-3"))
    filed = _record(first, {first.id}, state="open", filed_as="derio-net/super-fr#12")
    entries = _roundtrip([first, filed, second, third])
    assert open_owed_ids(entries) == ["test-plan-step-1-3"]
    assert owed_filed_as(entries)["test-plan-step-1-3"] == "derio-net/super-fr#12"


def test_the_first_of_three_owed_entries_is_refused_in_favour_of_the_last() -> None:
    from fr.journal.file import plan_filing

    ids = ["test-plan-step-1", "test-plan-step-1-2", "test-plan-step-1-3"]
    plan = plan_filing(_roundtrip([_owed(i) for i in ids]), ids[:1])
    (refusal,) = plan.refusals
    assert "superseded by test-plan-step-1-3" in refusal


def test_a_step_filed_twice_holds_both_issues() -> None:
    from fr.journal.model import owed_issues

    first, second = _owed("test-plan-step-1"), _owed("test-plan-step-1-2")
    entries = _roundtrip([
        first, _record(first, {first.id}, state="open", filed_as="derio-net/super-fr#7"),
        second, _record(second, {second.id}, state="open", filed_as="derio-net/super-fr#8"),
    ])  # fmt: skip
    assert owed_issues(entries)[second.id] == ["derio-net/super-fr#8", "derio-net/super-fr#7"]
    assert owed_filed_as(entries)[second.id] == "derio-net/super-fr#8"


@pytest.mark.parametrize("key", ["issue:derio-net/super-fr#5", "row:r-widget"])
def test_owed_entries_with_the_same_issue_or_row_key_stay_two(key: str) -> None:
    first, second = _owed("owed-a", key), _owed("owed-b", key)
    filed = _record(first, {first.id}, state="open", filed_as="derio-net/super-fr#12")
    entries = _roundtrip([first, filed, second])
    assert open_owed_ids(entries) == ["owed-a", "owed-b"]
    assert "owed-b" not in owed_filed_as(entries)


def test_an_owed_entry_after_a_ran_one_is_open() -> None:
    entries = _roundtrip([_ran("test-plan-step-1"), _owed("test-plan-step-1-2")])
    assert open_owed_ids(entries) == ["test-plan-step-1-2"]


def test_filing_the_earlier_entry_names_the_one_that_superseded_it() -> None:
    from fr.journal.file import plan_filing

    first, second = _owed("test-plan-step-1"), _owed("test-plan-step-1-2")
    plan = plan_filing(_roundtrip([first, second]), ["test-plan-step-1"])
    (refusal,) = plan.refusals
    assert "superseded by test-plan-step-1-2" in refusal
    assert plan.owed == ()


def _owed_twice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A repository on a branch whose spec journal owes step 1 twice, filed at the first."""
    root = _repo(tmp_path)

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    first, second = _owed("test-plan-step-1"), _owed("test-plan-step-1-2")
    filed = _record(first, {first.id}, state="open", filed_as="derio-net/super-fr#12")
    path = _write(root, [first, filed, second])
    git("add", "-A")
    git("commit", "-qm", "seed")
    git("checkout", "-qb", "feat/x")
    monkeypatch.chdir(root)
    return root, path


def test_resolving_a_superseded_owed_entry_is_refused_and_leaves_the_issue_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import journal_cmd

    discharged: list[object] = []
    monkeypatch.setattr(journal_cmd, "discharge_filed", lambda *a: discharged.append(a))
    _, path = _owed_twice(tmp_path, monkeypatch)
    before = path.read_bytes()
    argv = ["journal", "resolve", "--scope", "spec", "--slug", "2026-10-11-x", "--state", "fixed",
            "--note", "ran it", "--id"]  # fmt: skip

    res = runner.invoke(app, [*argv, "test-plan-step-1"])

    assert res.exit_code == 2, res.output
    assert "superseded by test-plan-step-1-2" in " ".join(res.output.split())
    assert path.read_bytes() == before and discharged == []

    res = runner.invoke(app, [*argv, "test-plan-step-1-2"])
    assert res.exit_code == 0, res.output
    assert open_owed_ids(parse_journal(path.read_text())) == [] and len(discharged) == 1


@pytest.mark.parametrize("may_discharge", [True, False], ids=["a verb", "a step record"])
@pytest.mark.parametrize("how", ["resolves", "filed_as"])
def test_no_record_resolves_or_files_a_superseded_owed_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, may_discharge: bool, how: str
) -> None:
    from fr.record import apply as engine
    from fr.record.model import JournalItem, Resolution, StepRecord

    root, path = _owed_twice(tmp_path, monkeypatch)
    before = path.read_bytes()
    if how == "resolves":
        record = StepRecord(
            resolves=(Resolution(id="test-plan-step-1", state="fixed", body="ran it"),)
        )
    else:
        filing = {"kind": "finding", "id": "r1", "title": "resolves it", "body": "Filed.",
                  "state": "open", "resolves": "test-plan-step-1",
                  "filed_as": "derio-net/super-fr#13"}  # fmt: skip
        record = StepRecord(journal=(JournalItem.model_validate(filing),))
    target = engine.RecordTarget(
        journal_scope="spec", journal_slug="2026-10-11-x", journal_file=path,
        message="m", discharges_owed=may_discharge,
    )  # fmt: skip
    with pytest.raises(engine.RecordRefusedError, match="superseded by test-plan-step-1-2"):
        engine.apply_record(root, None, record, target=target)
    assert path.read_bytes() == before
