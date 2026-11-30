"""`HostTesterState`: the tester walker's host-side record (spec 2026-11-29-tester-gate-walker
R17): step start times, snapshot files and the instances finished, outside every checkout."""

from __future__ import annotations

import json
import re
import stat
from pathlib import Path

import pytest
from fr.tester import state as tstate
from fr.tester.state import HostTesterState


def _state(tmp_path: Path) -> HostTesterState:
    return HostTesterState(tmp_path / "state" / "run-1.json")


def test_state_path_honours_FR_TESTER_GATE_DIR(  # noqa: N802 — the variable's own name
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FR_TESTER_GATE_DIR", str(tmp_path / "gate"))
    assert tstate.tester_state_dir() == tmp_path / "gate"
    path = tstate.tester_state_path(tmp_path, "run-1")
    assert path.parent.parent == tmp_path / "gate"
    assert path.name == "run-1.json"
    monkeypatch.delenv("FR_TESTER_GATE_DIR")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert tstate.tester_state_dir() == tmp_path / "xdg" / "fr" / "tester-gate"


def test_a_step_start_is_saved_once_and_kept(tmp_path: Path) -> None:
    state = _state(tmp_path)
    assert state.started(2) is None
    first = state.start(2)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", first)
    assert state.start(2) == first  # a rerun keeps the first walk's time
    assert state.started(2) == first
    assert _state(tmp_path).started(2) == first  # it is on disk
    assert state.path.stat().st_mode & 0o777 == 0o600


def test_a_snapshot_is_written_0600(tmp_path: Path) -> None:
    state = _state(tmp_path)
    saved = state.save_snapshot(3, "db", "rows: 4\n")
    assert saved.read_text() == "rows: 4\n"
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600
    assert state.snapshot(3, "db") == saved
    assert state.snapshot(3, "other") is None


def test_reset_step_forgets_start_and_snapshots(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.start(3)
    saved = state.save_snapshot(3, "db", "x")
    state.start(4)
    state.reset_step(3)
    assert state.started(3) is None
    assert state.snapshot(3, "db") is None
    assert not saved.exists()
    assert state.started(4) is not None  # another step is untouched


def test_instances_done_round_trip(tmp_path: Path) -> None:
    state = _state(tmp_path)
    assert state.passed() == set()
    assert state.finished() == set()
    state.mark_passed("tester@staging")
    assert state.passed() == {"tester@staging"}
    state.mark_finished("tester@staging")
    assert _state(tmp_path).finished() == {"tester@staging"}
    assert _state(tmp_path).passed() == {"tester@staging"}


def test_an_unreadable_file_refuses(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.path.parent.mkdir(parents=True)
    state.path.write_text("{not json")
    with pytest.raises(tstate.TesterStateError) as caught:
        state.started(1)
    assert str(state.path) in str(caught.value)
    assert "--reset-step" not in str(caught.value)  # it would refuse on this very file
    state.path.write_text(json.dumps(["a list"]))
    with pytest.raises(tstate.TesterStateError):
        state.finished()


def test_a_missing_snapshot_refuses(tmp_path: Path) -> None:
    state = _state(tmp_path)
    saved = state.save_snapshot(5, "db", "x")
    saved.unlink()
    with pytest.raises(tstate.TesterStateError) as caught:
        state.snapshot(5, "db")
    assert str(saved) in str(caught.value)
    assert "--reset-step 5" in str(caught.value)


@pytest.mark.parametrize(
    "body", [{"passed": "x"}, {"started": []}, {"finished": {}}, {"snapshots": {"1": []}}]
)
def test_a_wrong_typed_known_section_refuses_and_is_never_overwritten(
    tmp_path: Path, body: dict[str, object]
) -> None:
    state = _state(tmp_path)
    state.path.parent.mkdir(parents=True)
    state.path.write_text(json.dumps(body))
    with pytest.raises(tstate.TesterStateError):
        state.start(1)
    with pytest.raises(tstate.TesterStateError):
        state.mark_passed("tester")
    assert json.loads(state.path.read_text()) == body


def test_forget_instance_clears_passed_and_finished(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.mark_passed("tester")
    state.mark_finished("tester")
    state.mark_passed("tester@prod")
    state.forget_instance("tester")
    assert state.passed() == {"tester@prod"} and state.finished() == set()
