"""A copy of a state directory acts on nothing (derio-net/super-fr#2417 R6, R7).

Every command that writes the forge, a runner session, the queue, a claim or the drive lease
exits 2 from a directory that is not the scope's confirmed writer, with or without a state
repo, before it reaches any of these, and names `fr triage state writer`. Its dry run still
runs. The scope's `publish:` and `alert:` commands run only from a confirmed writer.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import (
    triage_batch_cmd,
    triage_cmd,
    triage_drive_cmd,
    triage_queue_cmd,
)
from fr.triage import gitseam
from fr.triage.model import Scope, legacy_state_dir, state_dir
from fr.triage.scope_config import scope_id
from typer.testing import CliRunner

from tests.unit.triage_board_fixtures import busy
from tests.unit.triage_writer import confirm_writer

SCOPE = Scope(kind="repo", target="example-org/widgets")
REFUSED = "fr does not sync or act from it"

ACTS: dict[str, list[str]] = {
    "batch create": ["batch", "create", "f-new", "--title", "t", "--issue", "widgets#9"],
    "batch edit": ["batch", "edit", "e-next", "--title", "t2"],
    "batch cancel": ["batch", "cancel", "e-next"],
    "batch dispatch": ["batch", "dispatch", "e-next"],
    "batch replace": ["batch", "replace", "b-draft", "--reason", "r"],
    "batch adopt": ["batch", "adopt", "e-next", "--tab", "t", "--branch", "b"],
    "batch merge": ["batch", "merge"],
    "batch drive": ["batch", "drive", "--once"],
    "claim sync": ["claim", "sync"],
    "claim take": ["claim", "take", "widgets#13", "--batch", "e-next"],
    "claim release": ["claim", "release", "widgets#13"],
    "scope retire": ["scope", "retire", "s-12345678"],
    "clean-labels": ["clean-labels"],
    "queue retry": ["queue", "retry"],
    "queue release": ["queue", "release", "--retry"],
    "lease take": ["lease", "take"],
    "drive failures --file": ["drive", "failures", "--file"],
}
"""Each acting command with its `--yes` left off: the test adds it."""

ALWAYS: dict[str, list[str]] = {
    "queue add": ["queue", "add", "--pr", "11"],
    "queue remove": ["queue", "remove", "--pr", "11"],
    "drive record": ["drive", "record", "--outbox", "OUTBOX", "--result", "RESULT"],
    "drive pass": ["drive", "pass", "--outbox", "OUTBOX"],
}
"""The commands that act whatever their options say."""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def _never(*_a: Any, **_k: Any) -> Any:
    raise AssertionError("a copy reached the forge, a runner or the state remote")


@pytest.fixture(autouse=True)
def nothing_reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """The forge, every runner and every git push fail the test when reached."""
    for module, name in (
        (triage_cmd, "make_forge"),
        (triage_cmd, "make_visibility_client"),
        (triage_cmd, "state_remote"),
        (triage_batch_cmd, "make_client"),
        (triage_batch_cmd, "load_runner"),
        (triage_queue_cmd, "make_client"),
        (triage_drive_cmd, "make_failures_client"),
        (gitseam, "push_ref_cas"),
    ):
        monkeypatch.setattr(module, name, _never)


def _copy(tmp_path: Path, *, state_repo: bool) -> Path:
    """A whole copy of the scope's confirmed state directory, in a clone of its own."""
    facts, judged = busy()
    ws = tmp_path / "live"
    _git(tmp_path, "init", "--quiet", str(ws))
    live = confirm_writer(ws / "state", SCOPE)
    (live / "facts.json").write_text(json.dumps(facts.to_json()))
    (live / "judgements.yaml").write_text(
        yaml.safe_dump(judged.model_dump(mode="json", by_alias=True, exclude_none=True))
    )
    if state_repo:
        (live / "scope-durable.yaml").write_text(f"state_repo: {SCOPE.target}\n")
    shutil.copytree(ws, tmp_path / "copy", symlinks=True)
    return tmp_path / "copy" / "state"


def _run(args: list[str], copy: Path, tmp_path: Path) -> Any:
    outbox, result = tmp_path / "outbox.json", tmp_path / "result.json"
    result.write_text('{"results": []}')
    swapped = [str(outbox) if a == "OUTBOX" else str(result) if a == "RESULT" else a for a in args]
    return CliRunner().invoke(app, ["triage", *swapped, "--repo", SCOPE.target, "--dir", str(copy)])


@pytest.mark.parametrize("state_repo", [True, False], ids=["state-repo", "local"])
@pytest.mark.parametrize("name", [*ACTS, *ALWAYS])
def test_an_acting_command_in_a_copy_exits_2_naming_the_writer_command(
    tmp_path: Path, name: str, state_repo: bool
) -> None:
    copy = _copy(tmp_path, state_repo=state_repo)
    before = (copy / "judgements.yaml").read_bytes()
    args = [*ACTS[name], "--yes"] if name in ACTS else ALWAYS[name]

    result = _run(args, copy, tmp_path)

    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    assert REFUSED in flat
    assert f"fr triage state writer --repo {SCOPE.target} --dir {copy} --yes" in flat
    assert (copy / "judgements.yaml").read_bytes() == before


def test_replace_yes_in_a_copy_takes_no_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(target: Path) -> Any:
        raise AssertionError("a copy took the replacement lock")

    monkeypatch.setattr(triage_batch_cmd, "replacement_scope_lock", locked)
    copy = _copy(tmp_path, state_repo=True)

    result = _run(["batch", "replace", "e-next", "--reason", "r", "--yes"], copy, tmp_path)

    assert result.exit_code == 2, result.output
    assert REFUSED in " ".join(result.output.split())


def test_replace_yes_first_moves_clone_held_state_and_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R2, whichever command comes first: the state of an older fr, still in a clone, and no
    cache yet. `batch replace --yes` moves it into the cache, which confirms itself, and goes
    on to its own checks, as before this change."""
    from fr.triage.state_writer import refusal

    clone = tmp_path / "clone"
    _git(tmp_path, "init", "--quiet", "--initial-branch=main", str(clone))
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(clone, "config", k, v)
    (clone / "a.txt").write_text("a\n")
    _git(clone, "add", ".")
    _git(clone, "commit", "--quiet", "-m", "seed")
    old = clone / ".fr" / "triage-state" / SCOPE.name
    old.mkdir(parents=True)
    (old / "judgements.yaml").write_text("schema: 6\ntiers: [{n: 1, title: Now}]\nissues: {}\n")
    monkeypatch.chdir(clone)
    cache = legacy_state_dir(SCOPE)
    assert not cache.exists()

    result = CliRunner().invoke(
        app, ["triage", "batch", "replace", "nosuch", "--reason", "r", "--yes",
              "--repo", SCOPE.target],
    )  # fmt: skip

    flat = " ".join(result.output.split())
    assert REFUSED not in flat, result.output
    assert (cache / "judgements.yaml").is_file(), result.output
    assert refusal(cache, scope_id(SCOPE)) is None


@pytest.mark.parametrize("state_repo", [True, False], ids=["state-repo", "local"])
def test_cancel_orphaned_writes_its_local_event_from_a_copy(
    tmp_path: Path, state_repo: bool
) -> None:
    """`batch cancel --orphaned --yes` writes only the local event, so it does not act: it
    retires a batch whose repo left the scope in a copy too, and reaches no forge."""
    from fr.triage.model import load_judgements

    from tests.unit.test_triage_left_scope_verbs import _state as left_scope_state

    ws = tmp_path / "live"
    _git(tmp_path, "init", "--quiet", str(ws))
    live = confirm_writer(ws / "state", SCOPE)
    left_scope_state(live, ["example-org/other-only"])  # batch `a` holds other#1
    if state_repo:
        (live / "scope-durable.yaml").write_text(f"state_repo: {SCOPE.target}\n")
    shutil.copytree(ws, tmp_path / "copy", symlinks=True)
    copy = tmp_path / "copy" / "state"

    result = _run(["batch", "cancel", "a", "--orphaned", "--yes"], copy, tmp_path)

    assert result.exit_code == 0, result.output
    assert REFUSED not in " ".join(result.output.split()), result.output
    events = load_judgements(copy / "judgements.yaml").batches[0].events
    assert [e.kind for e in events] == ["dispatch", "cancel"]
    assert [e.kind for e in load_judgements(live / "judgements.yaml").batches[0].events] == [
        "dispatch"
    ]


def test_check_json_in_a_copy_keeps_stdout_json_and_says_the_notice_once_on_stderr(
    tmp_path: Path,
) -> None:
    """R4: the notice is on stderr, so a copy's `check --json` stays machine-readable."""
    copy = _copy(tmp_path, state_repo=True)

    result = _run(["check", "--json"], copy, tmp_path)

    assert result.exit_code == 0, result.output
    assert isinstance(json.loads(result.stdout), dict), result.stdout
    assert result.stderr.count("nothing was fetched or pushed") == 1, result.stderr
    assert "fr triage state writer" in " ".join(result.stderr.split())


def test_drive_failures_without_file_reads_the_ledger_from_a_copy(tmp_path: Path) -> None:
    copy = _copy(tmp_path, state_repo=False)

    result = _run(["drive", "failures"], copy, tmp_path)

    assert result.exit_code == 0, result.output
    assert "no driver failures recorded" in result.output


# ---------------------------------------------------------------- R7: publish and alert


def _publishing(state: Path, marker: Path) -> None:
    (state / "scope.yaml").write_text(
        yaml.safe_dump({"publish": ["sh", "-c", f"echo published >> {marker}"]})
    )


@pytest.mark.parametrize("state_repo", [True, False], ids=["state-repo", "local"])
def test_a_copy_never_publishes_and_the_exit_is_unchanged(tmp_path: Path, state_repo: bool) -> None:
    copy = _copy(tmp_path, state_repo=state_repo)
    marker = tmp_path / "published"
    _publishing(copy, marker)

    result = _run(["batches", "--publish"], copy, tmp_path)

    assert result.exit_code == 0, result.output
    assert not marker.exists()
    flat = " ".join(result.output.split())
    assert flat.count("could not publish the board") == 1
    assert "fr triage state writer" in flat


def test_a_confirmed_directory_publishes(tmp_path: Path) -> None:
    copy = _copy(tmp_path, state_repo=False)
    confirm_writer(copy, SCOPE)
    marker = tmp_path / "published"
    _publishing(copy, marker)

    result = _run(["batches", "--publish"], copy, tmp_path)

    assert result.exit_code == 0, result.output
    assert marker.read_text() == "published\n"


def test_the_default_directory_publishes_with_no_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, judged = busy()
    nowhere = tmp_path / "nowhere"
    nowhere.mkdir()
    monkeypatch.chdir(nowhere)
    default = state_dir(SCOPE)  # the cache, made a repository on its first use
    (default / "facts.json").write_text(json.dumps(facts.to_json()))
    (default / "judgements.yaml").write_text(
        yaml.safe_dump(judged.model_dump(mode="json", by_alias=True, exclude_none=True))
    )
    marker = tmp_path / "published"
    _publishing(default, marker)

    result = CliRunner().invoke(app, ["triage", "batches", "--publish", "--repo", SCOPE.target])

    assert result.exit_code == 0, result.output
    assert marker.read_text() == "published\n"


@pytest.mark.parametrize("confirmed", [False, True])
def test_the_alert_command_runs_only_from_a_confirmed_directory(
    tmp_path: Path, confirmed: bool
) -> None:
    from fr.commands.triage_drive_loop import _notices
    from fr.triage.errors import TriageError

    copy = _copy(tmp_path, state_repo=False)
    if confirmed:
        confirm_writer(copy, SCOPE)
    (copy / "scope.yaml").write_text(yaml.safe_dump({"alert": ["true"]}))

    sid, alert = _notices(SCOPE, copy)

    assert sid == scope_id(SCOPE)
    if confirmed:
        assert callable(alert())
    else:
        with pytest.raises(TriageError, match="not a confirmed state directory"):
            alert()
