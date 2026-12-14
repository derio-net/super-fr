"""A stopped move goes on with the same command, and with no other (spec
2026-12-12-fr-branch-layout R23, #1986).

A move to quiet that stopped between its push of `fr` and its switch leaves a repository whose
`origin/fr` holds artifacts while nothing says quiet. Every reader refuses that state, the
artifact gate with them, and the command that finishes the move was refused too. While the
move's state file is there the gate lets that one command through, with the options it was
started with; every other command is refused as before.

Every repository here is a local sandbox; nothing reaches a network or a forge.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import paths
from fr.artifacts.trigger import ensure_artifacts_current
from fr.cli import app
from fr.placement import convert_run, move, quiet
from typer.testing import CliRunner

from tests.unit import test_placement_move as base
from tests.unit.settings_repo import git
from tests.unit.test_placement_convert_refuses import Repo

_home = base._home


def _cli(root: Path, monkeypatch: pytest.MonkeyPatch, *argv: str) -> Any:
    monkeypatch.chdir(root)
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    monkeypatch.setattr("sys.argv", ["fr", *argv])
    return CliRunner().invoke(app, list(argv))


def _stopped_after_the_push(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A move to quiet killed when `fr` was pushed and nothing said quiet yet."""
    root = base.repo_with_artifacts(tmp_path)

    def killed(ctx: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(move, "_carry_config", killed)
        with pytest.raises(KeyboardInterrupt):
            base._run(root, "quiet")
    assert git(base._origin(root), "branch", "--list", "fr").strip()
    assert quiet.read_switch(root) is None
    return root


def test_the_stopped_move_goes_on_with_the_same_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _stopped_after_the_push(tmp_path, monkeypatch)
    done = _cli(root, monkeypatch, "placement", "move", "--to", "quiet")
    assert done.exit_code == 0, done.output
    assert quiet.read_switch(root) is not None
    assert not move.state_path(root).exists()


@pytest.mark.parametrize(
    "argv",
    [
        ("placement", "migrate-branch"),
        ("placement", "convert"),
        ("placement", "move", "--to", "repo"),
        ("placement", "move", "--to", "stealth", "--tracking", "x/y@main"),
        ("placement", "move", "--to", "quiet", "--run", "r-1"),
        ("journal", "check", "--scope", "spec", "--slug", "x"),
        ("acceptance", "check"),
    ],
    ids=" ".join,
)
def test_every_other_command_is_still_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argv: tuple[str, ...]
) -> None:
    root = _stopped_after_the_push(tmp_path, monkeypatch)
    state = move.state_path(root).read_text()
    tip = git(base._origin(root), "rev-parse", "fr")
    done = _cli(root, monkeypatch, *argv)
    assert done.exit_code == 2, done.output
    assert "origin/fr holds fr's artifacts" in " ".join(done.output.split())
    assert move.state_path(root).read_text() == state
    assert git(base._origin(root), "rev-parse", "fr") == tip


@pytest.mark.parametrize("text", [None, "{", "[]", '{"to": "repo"}'])
def test_without_a_state_that_says_so_the_move_is_refused_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str | None
) -> None:
    """The state file is what tells a stopped move from a clone that did not fetch the switch."""
    root = _stopped_after_the_push(tmp_path, monkeypatch)
    path = move.state_path(root)
    path.unlink() if text is None else path.write_text(text)
    done = _cli(root, monkeypatch, "placement", "move", "--to", "quiet")
    assert done.exit_code == 2, done.output
    assert "origin/fr holds fr's artifacts" in " ".join(done.output.split())


@pytest.mark.parametrize(
    "tail", [("--to=quiet",), ("--to", "quiet", "--keep-config-from-branch", "a")]
)
def test_the_gate_reads_the_options_as_they_are_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tail: tuple[str, ...]
) -> None:
    root = _stopped_after_the_push(tmp_path, monkeypatch)
    said: list[str] = []
    ensure_artifacts_current(
        argv=["placement", "move", *tail], invoked_subcommand="placement", env={},
        repo_root=root, err=said.append,
    )  # fmt: skip
    assert said == []


@pytest.mark.parametrize("text", ["{", "[]", '{"to": "quiet"}', '{"to": "up", "done": []}'])
def test_a_state_that_cannot_be_read_is_refused_by_name(tmp_path: Path, text: str) -> None:
    root = base.repo_with_artifacts(tmp_path)
    path = move.state_path(root)
    path.write_text(text)
    with pytest.raises(move.MoveError, match="cannot read the state of the move") as refusal:
        base._run(root, "quiet")
    assert str(path) in str(refusal.value) and path.read_text() == text
    assert not git(base._origin(root), "branch", "--list", "fr").strip()


def test_another_move_is_told_the_whole_command_that_finishes_the_first(tmp_path: Path) -> None:
    root = base.repo_with_artifacts(tmp_path)
    state = {"to": "stealth", "from": "repo", "tracking": "x/y z@main", "run": None, "done": []}
    move.state_path(root).write_text(json.dumps(state))
    with pytest.raises(move.MoveError, match="--to stealth --tracking 'x/y z@main'"):
        base._run(root, "quiet")
    move.state_path(root).write_text(json.dumps({**state, "tracking": "x\x1b[2J@main"}))
    with pytest.raises(move.MoveError, match="the command it was started with") as refusal:
        base._run(root, "quiet")
    assert "\x1b" not in str(refusal.value)


def test_a_move_that_stopped_before_its_push_left_nothing_to_refuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the copy step makes is named by no branch: the repository is as it was."""
    root = base.repo_with_artifacts(tmp_path)

    def killed(ctx: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setitem(move.STEP_FUNCS, "verify", killed)
        with pytest.raises(KeyboardInterrupt):
            base._run(root, "quiet")
    assert json.loads(move.state_path(root).read_text())["done"] == ["copy"]
    assert not git(base._origin(root), "branch", "--list", "fr").strip()
    done = _cli(root, monkeypatch, "placement", "move", "--to", "quiet")
    assert done.exit_code == 0, done.output
    assert quiet.read_switch(root) is not None


def _elsewhere(root: Path, tmp_path: Path, files: dict[str, str], start: bool) -> str:
    """Another machine pushes *files* to `fr`; *start* when nothing is there yet."""
    other = tmp_path / "another"
    if start:
        git(tmp_path, "init", "-q", "-b", "fr", str(other))
        git(other, "remote", "add", "origin", str(base._origin(root)))
    else:
        git(tmp_path, "clone", "-q", "-b", "fr", str(base._origin(root)), str(other))
    for rel, text in files.items():
        (other / rel).parent.mkdir(parents=True, exist_ok=True)
        (other / rel).write_text(text)
    git(other, "add", "-A")
    git(other, "-c", "user.name=a", "-c", "user.email=a@example.invalid", "commit", "-qm", "theirs")
    git(other, "push", "-q", "origin", "fr")
    return git(other, "rev-parse", "HEAD").strip()


def test_what_came_to_the_destination_meanwhile_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The copy was made when there was no `fr`; another machine made one since."""
    root = base.repo_with_artifacts(tmp_path)

    def killed(ctx: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setitem(move.STEP_FUNCS, "switch", killed)
        with pytest.raises(KeyboardInterrupt):
            base._run(root, "quiet")
    theirs = "features/2026-10/theirs"
    entry = "fr_schema: 1\nbranch: feat/theirs\nbase: null\nheads: []\n"
    pushed = _elsewhere(root, tmp_path, {f"{theirs}/feature.yaml": entry}, start=True)
    done = _cli(root, monkeypatch, "placement", "move", "--to", "quiet")
    assert done.exit_code == 0, done.output
    assert "copying again" in done.output
    origin = base._origin(root)
    git(origin, "merge-base", "--is-ancestor", pushed, "fr")
    assert git(origin, "show", f"fr:{theirs}/feature.yaml") == entry
    assert "features/2026-01/alpha/acceptance.yaml" in git(
        origin, "ls-tree", "-r", "--name-only", "fr"
    )


def test_a_destination_with_a_feature_that_cannot_be_read_is_refused(tmp_path: Path) -> None:
    root = base.repo_with_artifacts(tmp_path)
    broken = "features/2026-10/theirs/feature.yaml"
    pushed = _elsewhere(root, tmp_path, {broken: "branch: [\n"}, start=True)
    with pytest.raises(move.MoveError, match="nothing was written") as refusal:
        base._run(root, "quiet")
    assert broken in str(refusal.value)
    assert git(base._origin(root), "rev-parse", "fr").strip() == pushed


def _as_an_older_fr_left_it(root: Path, *done: str) -> None:
    path = move.state_path(root)
    state = json.loads(path.read_text()) if path.is_file() else {}
    old = {"to": "quiet", "from": "repo", "tracking": None, "run": None, "done": list(done)}
    path.write_text(json.dumps({**{k: v for k, v in state.items() if k != "layout"}, **old}))


def test_a_copy_that_an_older_fr_pushed_in_the_old_layout_is_refused_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing reads that copy yet, and this fr writes none beside it: the operator is told how
    to put it away, and then the same command goes on."""
    root = base.repo_with_artifacts(tmp_path)
    old = f"features/moved__2026-01-01-alpha/{paths.KIND_DIRS['spec']}/2026-01-01-alpha-design.md"
    pushed = _elsewhere(root, tmp_path, {old: "# alpha\n"}, start=True)
    git(root, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    _as_an_older_fr_left_it(root, "copy")
    done = _cli(root, monkeypatch, "placement", "move", "--to", "quiet")
    assert done.exit_code == 2 and "old layout" in done.output, done.output
    assert "fr-before" in done.output, done.output
    origin = base._origin(root)
    assert git(origin, "rev-parse", "fr").strip() == pushed
    git(origin, "branch", "-m", "fr", "fr-before")  # what the refusal says
    again = _cli(root, monkeypatch, "placement", "move", "--to", "quiet")
    assert again.exit_code == 0, again.output
    assert "moved__" not in git(origin, "ls-tree", "-r", "--name-only", "fr")


# --- the conversion ------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["_made", "_push", "_catch_up"])
def test_a_stopped_conversion_goes_on_with_the_same_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    """Killed while it builds, at its push, and after it: the same command passes the gate and
    ends. Until the push the branch is as it was, so every writer is still refused."""
    repo = Repo(tmp_path)
    tip = repo.tip()

    def killed(*_: object, **__: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(convert_run, step, killed)
        with pytest.raises(KeyboardInterrupt):
            repo.convert()
    assert (repo.tip() == tip) is (step != "_catch_up")
    other = _cli(repo.product, monkeypatch, "acceptance", "init")
    said = " ".join(other.output.split())
    assert ("fr placement convert" in said) is (step != "_catch_up"), other.output
    again = _cli(repo.product, monkeypatch, "placement", "convert", "--yes")
    assert again.exit_code == 0, again.output
    assert ("is converted" if step != "_catch_up" else "nothing to do") in again.output
    assert not [p for p in git(repo.origin, "ls-tree", "-r", "--name-only", "fr").splitlines()
                if "__" in p]  # fmt: skip
