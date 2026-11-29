"""`fr.settle.pending`: the first-pending record behind settle's exit-75 cap (R11, R12)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr.settle import pending

T0 = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def _file(home: Path) -> Path:
    return home / ".cache" / "fr" / "settle" / "o--r.json"


def test_the_cap_is_45_minutes() -> None:
    assert pending.PENDING_CAP_SECONDS == 45 * 60


def test_the_first_note_returns_zero_and_writes_the_cache(home: Path) -> None:
    assert pending.note("o/r", "feat/x", "abc", now=T0) == 0
    data = json.loads(_file(home).read_text())
    assert data == {"feat/x": {"head": "abc", "since": T0.isoformat()}}


def test_a_later_note_on_the_same_head_returns_the_seconds_waited(home: Path) -> None:
    pending.note("o/r", "feat/x", "abc", now=T0)
    assert pending.note("o/r", "feat/x", "abc", now=T0 + timedelta(seconds=600)) == 600
    since = json.loads(_file(home).read_text())["feat/x"]["since"]
    assert since == T0.isoformat()


def test_a_new_head_starts_a_new_count(home: Path) -> None:
    pending.note("o/r", "feat/x", "abc", now=T0)
    later = T0 + timedelta(hours=2)
    assert pending.note("o/r", "feat/x", "def", now=later) == 0
    assert json.loads(_file(home).read_text())["feat/x"]["head"] == "def"


def test_clear_removes_the_branch_and_keeps_the_others(home: Path) -> None:
    pending.note("o/r", "feat/x", "abc", now=T0)
    pending.note("o/r", "feat/y", "abc", now=T0)
    pending.clear("o/r", "feat/x")
    assert set(json.loads(_file(home).read_text())) == {"feat/y"}


def test_clear_with_no_cache_is_a_no_op(home: Path) -> None:
    pending.clear("o/r", "feat/x")
    assert not _file(home).exists()


@pytest.mark.parametrize(
    "text", ["{not json", "[1, 2]", '{"feat/x": {"head": 1}}', '{"feat/x": {"head": "abc"}}']
)
def test_a_corrupt_cache_reads_as_empty_and_is_rewritten(home: Path, text: str) -> None:
    _file(home).parent.mkdir(parents=True)
    _file(home).write_text(text)
    assert pending.note("o/r", "feat/x", "abc", now=T0) == 0
    assert json.loads(_file(home).read_text())["feat/x"] == {
        "head": "abc",
        "since": T0.isoformat(),
    }


def test_a_malformed_entry_drops_alone_and_warns_naming_the_file(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Lens l-errors-r2 / l-tests-r4: one bad entry never empties the whole cache."""
    _file(home).parent.mkdir(parents=True)
    _file(home).write_text(
        json.dumps(
            {
                "feat/y": {"head": "def", "since": T0.isoformat()},
                "feat/x": {"head": 1},
            }
        )
    )

    assert pending.note("o/r", "feat/x", "abc", now=T0 + timedelta(minutes=5)) == 0

    data = json.loads(_file(home).read_text())
    assert data["feat/y"] == {"head": "def", "since": T0.isoformat()}
    assert data["feat/x"]["head"] == "abc"
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "warning" in err and str(_file(home)) in err


def test_a_wholly_corrupt_cache_warns_naming_the_file(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _file(home).parent.mkdir(parents=True)
    _file(home).write_text("{not json")

    pending.note("o/r", "feat/x", "abc", now=T0)

    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "warning" in err and str(_file(home)) in err


def test_a_missing_cache_reads_as_empty_without_a_warning(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pending.note("o/r", "feat/x", "abc", now=T0)
    assert capsys.readouterr().err == ""


def test_the_write_is_atomic(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[Path] = []
    real = pending.write_text_atomic

    def spy(path: Path, text: str) -> None:
        calls.append(path)
        real(path, text)

    monkeypatch.setattr(pending, "write_text_atomic", spy)
    pending.note("o/r", "feat/x", "abc", now=T0)
    pending.clear("o/r", "feat/x")
    assert calls == [_file(home), _file(home)]


def _blocked_cache(home: Path) -> None:
    """A file where `~/.cache/fr` should be a directory: no cache dir can be created."""
    (home / ".cache").mkdir()
    (home / ".cache" / "fr").write_text("not a directory\n")


def test_note_with_an_uncreatable_cache_warns_and_applies_no_cap(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review p3-r5: the advisory cap never breaks the verb."""
    _blocked_cache(home)

    assert pending.note("o/r", "feat/x", "abc", now=T0) == 0.0

    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "warning" in err and "no pending cap" in err


def test_clear_with_a_failing_write_warns_and_is_a_no_op(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pending.note("o/r", "feat/x", "abc", now=T0)
    before = _file(home).read_text()

    def refuse(path: Path, text: str) -> None:
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(pending, "write_text_atomic", refuse)
    pending.clear("o/r", "feat/x")

    assert _file(home).read_text() == before
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "Read-only file system" in err
    # Lens l-errors-r3: the old record stays, so the warning names the file, says a
    # stale record may remain and to delete it, never "no pending cap applies".
    assert str(_file(home)) in err
    assert "stale record may remain" in err and "delete it" in err
    assert "no pending cap applies" not in err
