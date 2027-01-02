"""Which state directory may write the scope's state branch (derio-net/super-fr#2417 R1-R3,
R10): `.state-writer` names the directory it lies in, and only that directory on disk is the
scope's writer. A copy, a moved directory, another scope's record or a broken file confirms
nothing; the scope's default directory confirms itself once; `fr triage state writer` reads
and writes it, and reaches no remote.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import triage_cmd
from fr.triage import state_sync
from fr.triage.model import Scope, legacy_state_dir
from fr.triage.scope_config import scope_id
from fr.triage.state_ref import BASE_FILE, REF_FILES, ref_entries, ref_name
from fr.triage.state_writer import (
    WRITER_FILE,
    confirm,
    refusal,
    self_confirms,
    writer_command,
    writer_refusal,
)
from typer.testing import CliRunner

SCOPE = Scope(kind="repo", target="o/r")


def _state(path: Path) -> Path:
    path.mkdir(parents=True)
    (path / "judgements.yaml").write_text("schema: 6\n")
    return path


@pytest.fixture
def sid() -> str:
    return scope_id(SCOPE)


# ----------------------------------------------------------------------- R1: the record


def test_a_confirmed_directory_is_the_writer_by_its_path_and_through_a_link(
    tmp_path: Path, sid: str
) -> None:
    state = _state(tmp_path / "state")
    confirm(state, sid)
    link = tmp_path / "link"
    link.symlink_to(state)

    assert refusal(state, sid) is None
    assert refusal(link, sid) is None
    assert refusal(tmp_path / "state" / ".." / "state", sid) is None


def test_a_full_copy_is_no_writer_with_the_original_present_or_deleted(
    tmp_path: Path, sid: str
) -> None:
    state = _state(tmp_path / "state")
    confirm(state, sid)
    copy = tmp_path / "copy"
    shutil.copytree(state, copy, symlinks=True)

    reason = refusal(copy, sid)
    assert reason is not None and "copy" in reason and str(state.resolve()) in reason

    shutil.rmtree(state)
    assert refusal(copy, sid) is not None


def test_a_moved_directory_is_no_writer(tmp_path: Path, sid: str) -> None:
    state = _state(tmp_path / "state")
    confirm(state, sid)
    moved = tmp_path / "moved"
    os.rename(state, moved)

    assert refusal(moved, sid) is not None


def test_another_scopes_record_is_no_writer(tmp_path: Path, sid: str) -> None:
    state = _state(tmp_path / "state")
    confirm(state, "s-00000000")

    reason = refusal(state, sid)
    assert reason is not None and "another scope" in reason


@pytest.mark.parametrize(
    "body", ["", "not json", "[]", '{"path": 1, "scope": "s"}', '{"scope": "s"}']
)
def test_a_malformed_record_is_a_reason_never_an_exception(
    tmp_path: Path, sid: str, body: str
) -> None:
    state = _state(tmp_path / "state")
    (state / WRITER_FILE).write_text(body)

    reason = refusal(state, sid)
    assert reason is not None and "not valid" in reason


def test_an_unreadable_record_is_a_reason_never_an_exception(tmp_path: Path, sid: str) -> None:
    state = _state(tmp_path / "state")
    (state / WRITER_FILE).mkdir()  # reading it fails whoever runs the test

    reason = refusal(state, sid)
    assert reason is not None and "cannot be read" in reason


def test_a_missing_record_is_no_writer(tmp_path: Path, sid: str) -> None:
    state = _state(tmp_path / "state")

    reason = refusal(state, sid)
    assert reason is not None and WRITER_FILE in reason and str(state) in reason


def test_confirm_never_creates_a_directory(tmp_path: Path, sid: str) -> None:
    from fr.triage.errors import TriageError

    with pytest.raises(TriageError):
        confirm(tmp_path / "absent", sid)
    assert not (tmp_path / "absent").exists()


def test_the_record_is_the_real_path_and_the_scope_id(tmp_path: Path, sid: str) -> None:
    state = _state(tmp_path / "state")
    link = tmp_path / "link"
    link.symlink_to(state)
    confirm(link, sid)

    data = json.loads((state / WRITER_FILE).read_text())
    assert data == {"path": str(state.resolve()), "scope": sid}


# ------------------------------------------------------------- R2: the default directory


def test_the_default_directory_confirms_itself_once(sid: str) -> None:
    default = _state(legacy_state_dir(SCOPE))

    assert writer_refusal(SCOPE, default) is None
    first = (default / WRITER_FILE).read_bytes()
    assert writer_refusal(SCOPE, default) is None
    assert (default / WRITER_FILE).read_bytes() == first


def test_the_default_directory_confirms_itself_through_another_name(
    tmp_path: Path, sid: str
) -> None:
    default = _state(legacy_state_dir(SCOPE))
    link = tmp_path / "named-by-dir"
    link.symlink_to(default)

    assert writer_refusal(SCOPE, link) is None
    assert refusal(default, sid) is None


def test_a_custom_directory_never_confirms_itself(tmp_path: Path) -> None:
    custom = _state(tmp_path / "custom")

    assert writer_refusal(SCOPE, custom) is not None
    assert not (custom / WRITER_FILE).exists()


def test_a_missing_default_directory_is_never_created(sid: str) -> None:
    default = legacy_state_dir(SCOPE)

    assert writer_refusal(SCOPE, default) is not None
    assert not default.exists()


def test_a_default_directory_whose_record_names_another_place_stays_refused(
    tmp_path: Path, sid: str
) -> None:
    default = _state(legacy_state_dir(SCOPE))
    (default / WRITER_FILE).write_text(json.dumps({"path": str(tmp_path), "scope": sid}))

    assert writer_refusal(SCOPE, default) is not None
    assert json.loads((default / WRITER_FILE).read_text())["path"] == str(tmp_path)


def test_a_default_directory_whose_base_names_another_scope_is_not_confirmed(sid: str) -> None:
    default = _state(legacy_state_dir(SCOPE))
    base = {"sha": "a" * 40, "remote": "r", "ref": ref_name("s-00000000")}
    (default / BASE_FILE).write_text(json.dumps(base))

    assert not self_confirms(SCOPE, default)
    reason = writer_refusal(SCOPE, default)
    assert reason is not None and ref_name("s-00000000") in reason
    assert f"would start a new branch, {ref_name(sid)}" in reason
    assert not (default / WRITER_FILE).exists()


def test_a_default_directory_whose_base_names_the_legacy_ref_confirms_itself(sid: str) -> None:
    """An older default directory, last synced with `refs/fr/triage/<scope-id>`, is still
    this scope's after the upgrade."""
    from fr.triage.state_ref import legacy_ref_name

    default = _state(legacy_state_dir(SCOPE))
    base = {"sha": "a" * 40, "remote": "r", "ref": legacy_ref_name(sid)}
    (default / BASE_FILE).write_text(json.dumps(base))

    assert writer_refusal(SCOPE, default) is None
    assert refusal(default, sid) is None


def test_a_default_directory_whose_base_is_malformed_is_refused(sid: str) -> None:
    default = _state(legacy_state_dir(SCOPE))
    (default / BASE_FILE).write_text("{bad")

    reason = writer_refusal(SCOPE, default)

    assert reason is not None and f"its {BASE_FILE} is not valid" in reason
    assert not (default / WRITER_FILE).exists()


def test_a_record_that_cannot_be_written_is_a_reason(
    sid: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import state_writer

    def full(path: Path, text: str, **_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(state_writer, "write_text_atomic", full)
    default = _state(legacy_state_dir(SCOPE))

    reason = writer_refusal(SCOPE, default)

    assert reason is not None and "cannot be written" in reason and "No space left" in reason
    assert not (default / WRITER_FILE).exists()


def test_a_record_whose_path_goes_through_a_link_is_accepted(tmp_path: Path, sid: str) -> None:
    """The record is compared with `os.path.samefile`, never as a string: another spelling
    of the same directory still matches."""
    state = _state(tmp_path / "state")
    link = tmp_path / "link"
    link.symlink_to(state)
    (state / WRITER_FILE).write_text(json.dumps({"path": str(link), "scope": sid}))

    assert refusal(state, sid) is None


def test_a_default_directory_whose_base_cannot_be_read_says_so(sid: str) -> None:
    default = _state(legacy_state_dir(SCOPE))
    (default / BASE_FILE).mkdir()  # reading it fails whoever runs the test

    reason = writer_refusal(SCOPE, default)

    assert reason is not None and f"its {BASE_FILE} cannot be read" in reason
    assert "may start a new branch" in reason
    assert not (default / WRITER_FILE).exists()


def test_the_notice_names_another_scopes_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    """A command that only reads, run in a default directory whose base names another scope's
    branch (a home copied to another host), says so in its one notice and fetches nothing."""
    from fr.triage.model import state_dir

    def refuse(state_repo: str) -> str:
        raise AssertionError("the state branch was fetched")

    monkeypatch.setattr(triage_cmd, "state_remote", refuse)
    nowhere = Path(os.environ["HOME"]) / "nowhere"
    nowhere.mkdir()
    monkeypatch.chdir(nowhere)
    default = state_dir(SCOPE)
    (default / "scope-durable.yaml").write_text("state_repo: o/r\n")
    base = {"sha": "a" * 40, "remote": "r", "ref": ref_name("s-00000000")}
    (default / BASE_FILE).write_text(json.dumps(base))

    result = CliRunner().invoke(app, ["triage", "batch", "list", "--repo", "o/r"])

    flat = " ".join(result.output.split())
    assert result.exit_code == 0, result.output
    assert flat.count("nothing was fetched or pushed") == 1
    assert ref_name("s-00000000") in flat and "would start a new branch" in flat


@pytest.mark.parametrize("base", ["a" * 40, '{"sha": "abc", "remote": "r"}'])
def test_a_default_directory_whose_base_names_no_ref_confirms_itself(base: str) -> None:
    default = _state(legacy_state_dir(SCOPE))
    (default / BASE_FILE).write_text(base)

    assert writer_refusal(SCOPE, default) is None


def test_the_default_directory_of_a_copied_home_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A home copied to another host: its host id (and so its scope id) differs. A record the
    original wrote names the old place and scope; one written before this release is absent,
    and the base names the old scope's branch."""
    default = _state(legacy_state_dir(SCOPE))
    old_sid = scope_id(SCOPE)
    assert writer_refusal(SCOPE, default) is None
    (default / BASE_FILE).write_text(
        json.dumps({"sha": "a" * 40, "remote": "r", "ref": ref_name(old_sid)})
    )
    home = Path(os.environ["HOME"])
    other = tmp_path / "other-home"
    shutil.copytree(home, other, symlinks=True)
    monkeypatch.setenv("HOME", str(other))
    monkeypatch.setenv("FR_HOST_ID", "0123456789abcdef")
    copied = legacy_state_dir(SCOPE)
    assert copied != default and (copied / WRITER_FILE).exists()

    assert writer_refusal(SCOPE, copied) is not None
    (copied / WRITER_FILE).unlink()  # a copy taken before this release first used it
    assert writer_refusal(SCOPE, copied) is not None
    assert not (copied / WRITER_FILE).exists()


# ---------------------------------------------------------------------- the command text


def test_the_command_names_the_scope_and_a_custom_directory_shell_quoted(tmp_path: Path) -> None:
    custom = _state(tmp_path / "my state")

    assert writer_command(SCOPE, custom) == (
        f"fr triage state writer --repo o/r --dir '{custom}' --yes"
    )
    assert writer_command(Scope(kind="org", target="o"), custom).startswith(
        "fr triage state writer --org o --dir"
    )


def test_the_command_for_the_default_directory_names_no_dir() -> None:
    default = _state(legacy_state_dir(SCOPE))

    assert writer_command(SCOPE, default) == "fr triage state writer --repo o/r --yes"


# ---------------------------------------------------------------- R3: the verb


@pytest.fixture
def no_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(state_repo: str) -> str:
        raise AssertionError("fr triage state writer reached a remote")

    monkeypatch.setattr(triage_cmd, "state_remote", refuse)


def _verb(*args: str) -> Any:
    return CliRunner().invoke(app, ["triage", "state", "writer", "--repo", "o/r", *args])


def test_the_verb_says_why_a_copy_is_not_a_writer_and_confirms_it_with_yes(
    tmp_path: Path, no_remote: None, sid: str
) -> None:
    state = _state(tmp_path / "state")
    (state / "scope-durable.yaml").write_text("state_repo: o/r\n")
    confirm(state, sid)
    copy = tmp_path / "copy"
    shutil.copytree(state, copy)

    shown = _verb("--dir", str(copy))
    assert shown.exit_code == 1, shown.output
    assert str(state.resolve()) in shown.output
    assert f"--dir {copy} --yes" in shown.output
    assert refusal(copy, sid) is not None

    done = _verb("--dir", str(copy), "--yes")
    assert done.exit_code == 0, done.output
    assert refusal(copy, sid) is None
    assert refusal(state, sid) is None  # a second confirmed directory undoes nothing

    again = _verb("--dir", str(copy))
    assert again.exit_code == 0, again.output
    assert "is the confirmed state directory" in again.output


@pytest.mark.parametrize("yes", [(), ("--yes",)], ids=["read", "yes"])
def test_the_verb_refuses_a_directory_that_does_not_exist(
    tmp_path: Path, no_remote: None, yes: tuple[str, ...]
) -> None:
    result = _verb("--dir", str(tmp_path / "absent"), *yes)

    assert result.exit_code == 2, result.output
    assert "not a directory" in result.output
    assert "--yes`" not in result.output  # no confirm command that cannot work
    assert not (tmp_path / "absent").exists()


@pytest.mark.parametrize("yes", [(), ("--yes",)], ids=["read", "yes"])
def test_the_verb_says_a_missing_default_directory_is_made_and_confirms_itself(
    no_remote: None, yes: tuple[str, ...]
) -> None:
    result = _verb(*yes)

    flat = " ".join(result.output.split())
    assert result.exit_code == 2, result.output
    assert "does not exist yet" in flat and "confirms itself" in flat
    assert not legacy_state_dir(SCOPE).exists()


def test_the_verb_names_another_scopes_branch(no_remote: None) -> None:
    default = _state(legacy_state_dir(SCOPE))
    base = {"sha": "a" * 40, "remote": "r", "ref": ref_name("s-00000000")}
    (default / BASE_FILE).write_text(json.dumps(base))

    result = _verb()

    flat = " ".join(result.output.split())
    assert result.exit_code == 1, result.output
    assert ref_name("s-00000000") in flat and "would start a new branch" in flat
    assert "confirms itself" not in flat


def test_the_verb_says_the_default_directory_confirms_itself(no_remote: None) -> None:
    _state(legacy_state_dir(SCOPE))

    result = _verb()

    assert result.exit_code == 0, result.output
    assert "confirms itself" in result.output


# ------------------------------------------------------------- R10: it stays on the host


def test_the_record_rides_on_no_ref_and_no_export(tmp_path: Path, sid: str) -> None:
    state = _state(tmp_path / "state")
    confirm(state, sid)

    assert WRITER_FILE not in REF_FILES
    assert WRITER_FILE not in ref_entries(state)
    assert WRITER_FILE not in {rel for rel, _ in state_sync.durable_entries(state)}
    report = state_sync.export_state(state, tmp_path / "repo", SCOPE.name, owner=sid)
    assert WRITER_FILE not in report.copied
    assert not (tmp_path / "repo" / SCOPE.name / WRITER_FILE).exists()
