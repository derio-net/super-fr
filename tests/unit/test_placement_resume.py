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
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.artifacts.trigger import ensure_artifacts_current
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import convert_run, drift, move, quiet, resume, stealth
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit import test_placement_move as base
from tests.unit import test_placement_move_safety as safety
from tests.unit.settings_repo import git, make_repo, write_own
from tests.unit.stealth_repo import make_tracking
from tests.unit.test_placement_convert_refuses import Repo
from tests.unit.test_placement_move_push_gate import FakePrompt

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


# --- p7-r5: a run's move is finished where the run is ---------------------------------------


def _stopped_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str = "remove"
) -> tuple[Path, Path, Path, str]:
    """(clone, the run's workspace, tracking repository, run): its move to quiet stopped before
    *step*."""
    root, ws, tracking, _top = safety._stealth_run(tmp_path, monkeypatch)
    (run,) = layout_for(ws).held("run")

    def killed(ctx: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setitem(move.STEP_FUNCS, step, killed)
        with pytest.raises(KeyboardInterrupt):
            base._run(ws, "quiet", run=run)
    return root, ws, tracking, run


def _placement(ws: Path) -> Any:
    from fr.isolation.marker import marker_at

    return (marker_at(ws) or {}).get("placement")


@pytest.mark.parametrize("step", ["copy", "switch", "remove"])
@pytest.mark.parametrize("where", ["the base clone", "another workspace", "another stealth run"])
def test_a_stopped_run_is_finished_in_its_own_workspace_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, where: str
) -> None:
    root, ws, tracking, run = _stopped_run(tmp_path, monkeypatch, step)
    ref = stealth.parse_ref(f"{tmp_path / 'track.git'}@main")
    other = root
    if where != "the base clone":
        other = (
            HostWorktreeTarget(root)
            .up(
                profile=None, branch="feat/o",
                stealth=ref if where == "another stealth run" else None,
            )
            .worktree
        )  # fmt: skip
    state, said = move.state_path(root).read_text(), _placement(other)
    held = git(tracking, "ls-remote", "origin", "main")
    argv = ("placement", "move", "--to", "quiet", "--run", run)
    assert not resume.finishes_the_move(other, argv)
    with pytest.raises(move.MoveError) as refused:
        base._run(other, "quiet", run=run)
    assert str(ws.resolve()) in str(refused.value) and "nothing was done" in str(refused.value)
    with pytest.raises(move.MoveError, match="in progress") as refused:
        base._run(other, "quiet")  # another move: it says where the first one is finished
    assert f"in the workspace {ws.resolve()}" in str(refused.value)
    assert (_placement(other), move.state_path(root).read_text()) == (said, state)
    assert git(tracking, "ls-remote", "origin", "main") == held

    assert resume.finishes_the_move(ws, argv)
    base._run(ws, "quiet", run=run)
    assert _placement(ws) == "quiet" and not move.state_path(root).exists()


@pytest.mark.parametrize("step", ["copy", "remove"])
def test_a_state_without_its_workspace_is_judged_by_the_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    """An older fr wrote it. The run's own workspace says so while it is stealth; after the switch
    nothing tells it from another, so it is asked for."""
    root, ws, _tracking, run = _stopped_run(tmp_path, monkeypatch, step)
    path = move.state_path(root)
    state = json.loads(path.read_text())
    del state["workspace"]
    path.write_text(json.dumps(state))
    with pytest.raises(move.MoveError, match="does not say in which workspace"):
        base._run(root, "quiet", run=run)
    if step == "remove":
        with pytest.raises(move.MoveError, match="does not say in which workspace"):
            base._run(ws, "quiet", run=run)
        path.write_text(json.dumps({**state, "workspace": str(ws.resolve())}))
    base._run(ws, "quiet", run=run)
    assert _placement(ws) == "quiet" and not path.exists()


def test_a_state_without_its_workspace_is_not_another_stealth_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, ws, tracking, run = _stopped_run(tmp_path, monkeypatch, "copy")
    path = move.state_path(root)
    state = json.loads(path.read_text())
    del state["workspace"]
    path.write_text(json.dumps(state))
    ref = stealth.parse_ref(f"{tmp_path / 'track.git'}@main")
    other = HostWorktreeTarget(root).up(profile=None, branch="feat/o", stealth=ref).worktree
    held = git(tracking, "ls-remote", "origin", "main")
    with pytest.raises(SettingsError):
        base._run(other, "quiet", run=run)
    assert _placement(other) == "stealth"
    assert git(tracking, "ls-remote", "origin", "main") == held
    assert json.loads(path.read_text()) == state
    base._run(ws, "quiet", run=run)
    assert _placement(ws) == "quiet"


@pytest.mark.parametrize("step", ["switch", "remove"])
def test_a_workspace_that_is_gone_is_made_again_and_the_run_is_not_lost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    root, ws, _tracking, run = _stopped_run(tmp_path, monkeypatch, step)
    git(root, "worktree", "remove", "--force", str(ws))
    with pytest.raises(move.MoveError, match="is gone") as refused:
        base._run(root, "quiet", run=run)
    (line,) = re.findall(r"`fr isolation up ([^`]+)`", str(refused.value))
    ref = f"{tmp_path / 'track.git'}@main"
    switched = step == "remove"
    assert shlex.split(line) == [*([] if switched else ["--stealth", ref]), "--branch", "feat/s"]
    again = HostWorktreeTarget(root).up(
        profile=None, branch="feat/s", stealth=None if switched else stealth.parse_ref(ref)
    )
    assert again.worktree.resolve() == ws.resolve()
    assert _placement(ws) == ("quiet" if switched else "stealth")
    base._run(ws, "quiet", run=run)
    assert _placement(ws) == "quiet" and not move.state_path(root).exists()
    assert "run.yaml" in git(base._origin(root), "ls-tree", "-r", "--name-only", "fr")


def test_a_run_is_not_removed_while_its_branch_does_not_have_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """To the repo placement the run is a commit of the workspace's branch, which may be gone with
    the workspace."""
    root, bare = make_repo(tmp_path), make_tracking(tmp_path)
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    ref = stealth.parse_ref(f"{bare}@main")
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/s", stealth=ref).worktree
    write_own(ws, {"runs/s/run.yaml": "run: r-s\nbranch: feat/s\n"})
    git(stealth.tracking_root(paths.space_for(ws)), "push", "-q", "origin", "HEAD:main")
    (run,) = layout_for(ws).held("run")

    def killed(ctx: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setitem(move.STEP_FUNCS, "remove", killed)
        with pytest.raises(KeyboardInterrupt):
            base._run(ws, "repo", run=run)
    tip, held = git(ws, "rev-parse", "HEAD").strip(), git(bare, "rev-parse", "main")
    git(ws, "reset", "-q", "--hard", "origin/main")
    with pytest.raises(move.MoveError, match="nothing was removed"):
        base._run(ws, "repo", run=run)
    assert git(bare, "rev-parse", "main") == held
    git(ws, "reset", "-q", "--hard", tip)
    base._run(ws, "repo", run=run)
    assert git(bare, "rev-parse", "main") != held and not move.state_path(ws).exists()


# --- p7-r4, p7-r8: what the default branch got after the copy --------------------------------

SPECS, PLANS = paths.KIND_DIRS["spec"], paths.KIND_DIRS["plan"]
NEW = {
    f"{SPECS}/2026-06-01-late-design.md": "# late\n",
    f"{base.FRAG}/2026-06-01-late.yaml": base._fragment("2026-06-01-late", [base._row("late")], []),
}


def _late_then_finish(
    root: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, str], *, step: str
) -> list[str]:
    """Move to quiet; *files* reach the default branch just before *step* is done."""
    real = move.STEP_FUNCS[step]

    def landed(ctx: Any) -> None:
        monkeypatch.setitem(move.STEP_FUNCS, step, real)
        base._merge(root, "feat/late", files)
        real(ctx)

    monkeypatch.setitem(move.STEP_FUNCS, step, landed)
    return base._run(root, "quiet")


def _follow(root: Path, out: list[str]) -> Path:
    """Do what the move printed, word by word, in a new workspace; merge it; that workspace."""
    (text,) = [line for line in out if line.startswith("to carry it:")]
    (branch,) = re.findall(r"`fr isolation up --branch (\S+)`", text)
    ws = HostWorktreeTarget(root).up(profile=None, branch=branch).worktree
    for line in text.splitlines()[1:-1]:
        argv = shlex.split(line)
        if argv[0] == "git":
            base.tick()
            git(ws, *argv[1:])
        else:
            assert argv == ["fr", "placement", "migrate-branch"]
            drift.migrate_branch(ws, emit=out.append)
    git(ws, "push", "-q", "-u", "origin", branch)
    base._land(root, branch)
    return Path(ws)


def test_what_came_after_the_copy_is_named_and_what_is_printed_carries_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = base.repo_with_artifacts(tmp_path)
    (changed,) = [p for p in git(root, "ls-files", base.FRAG).split() if "alpha" in p]
    more = base._fragment("2026-01-01-alpha", [base._row("a-row"), base._row("a-more")], [])
    out = _late_then_finish(root, monkeypatch, {**NEW, changed: more}, step="remove")
    said = "\n".join(out)
    assert all(rel in said for rel in (*NEW, changed)), said
    base._land(root, "chore/fr-placement-move-to-quiet")
    here = git(root, "ls-tree", "-r", "--name-only", "origin/main").split()
    assert {*NEW, changed} <= set(here)  # not removed: nothing else has them
    assert [p for p in here if p.startswith(f"{paths.ARTIFACT_ROOT}/")] == [next(iter(NEW))]

    _follow(root, out)
    here = git(root, "ls-tree", "-r", "--name-only", "origin/main").split()
    assert not {*NEW, changed} & set(here)
    git(root, "fetch", "-q", "origin")
    quiet.fast_forward(root)
    layout = layout_for(root, read_only=True)
    # found by its old name, in the feature of the branch that carried it
    assert base._holder(layout, "2026-06-01-late-design") == "2026-06-carry-late-artifacts"
    fr = git(base._origin(root), "ls-tree", "-r", "--name-only", "fr")
    assert f"evidence/changed-elsewhere/{changed.removeprefix('docs/')}" in fr
    assert "'late'" in str(base._fold_key(root))


def test_a_file_that_only_moved_after_the_copy_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = base.repo_with_artifacts(tmp_path)
    listed = git(root, "ls-files", SPECS).split()
    rel = listed[0]
    to = f"{base.SPECS_ARCHIVED}/{rel.rpartition('/')[2]}"
    real = move.STEP_FUNCS["remove"]

    def archived(ctx: Any) -> None:
        base.tick()
        (root / to).parent.mkdir(parents=True, exist_ok=True)
        git(root, "mv", rel, to)
        git(root, "commit", "-qm", "chore: archive")
        git(root, "push", "-q", "origin", "main")
        real(ctx)

    monkeypatch.setitem(move.STEP_FUNCS, "remove", archived)
    out = base._run(root, "quiet")
    assert not [line for line in out if "not removed" in line], out
    branch = "refs/remotes/origin/chore/fr-placement-move-to-quiet"
    git(root, "fetch", "-q", "origin")
    assert to not in git(root, "ls-tree", "-r", "--name-only", branch).split()


def test_configuration_that_came_after_the_copy_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = base.repo_with_artifacts(tmp_path)
    late = {".fr/workflows/late.yaml": "x: 1\n"}
    out = _late_then_finish(root, monkeypatch, late, step="remove")
    assert [line for line in out if ".fr/workflows/late.yaml" in line and "not removed" in line], (
        out
    )


def test_to_stealth_the_same_move_again_carries_what_came_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(move, "_prompt", FakePrompt)
    root, bare = base.repo_with_artifacts(tmp_path), make_tracking(tmp_path)
    ref = f"{bare}@main"
    real = move.STEP_FUNCS["remove"]

    def landed(ctx: Any) -> None:
        monkeypatch.setitem(move.STEP_FUNCS, "remove", real)
        base._merge(root, "feat/late", NEW)
        real(ctx)

    monkeypatch.setitem(move.STEP_FUNCS, "remove", landed)
    out = base._run(root, "stealth", tracking=ref)
    assert all(rel in "\n".join(out) for rel in NEW), out
    assert [line for line in out if "once the pull request below is merged" in line], out
    base._land(root, "chore/fr-placement-move-to-stealth")
    base._run(root, "stealth", tracking=ref)
    tree = git(bare, "ls-tree", "-r", "--name-only", "main")
    assert "features/2026-06/late/spec.md" in tree


@pytest.mark.parametrize("what", ["a new feature", "a file that was copied"])
def test_the_same_command_finishes_when_the_source_changed_after_the_push(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    root = _stopped_after_the_push(tmp_path, monkeypatch)
    origin = base._origin(root)
    published = git(origin, "rev-parse", "fr").strip()
    (changed,) = [p for p in git(root, "ls-files", base.FRAG).split() if "alpha" in p]
    more = base._fragment("2026-01-01-alpha", [base._row("a-row"), base._row("a-more")], [])
    files = NEW if what == "a new feature" else {changed: more, **NEW}
    base._merge(root, "feat/late", files)
    done = _cli(root, monkeypatch, "placement", "move", "--to", "quiet")
    assert done.exit_code == 0, done.output
    assert quiet.read_switch(root) is not None and not move.state_path(root).exists()
    git(origin, "merge-base", "--is-ancestor", published, "fr")  # on top of it, never replaced
    tree = git(origin, "ls-tree", "-r", "--name-only", "fr")
    if what == "a new feature":
        assert "features/2026-06/late/spec.md" in tree and "not removed" not in done.output
    else:
        assert git(origin, "rev-parse", "fr").strip() == published
        said = "".join(done.output.split())
        assert all(rel in said for rel in files), done.output


def test_a_branch_that_is_in_the_way_is_put_aside_by_the_printed_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An `fr` that an earlier move left, with this clone's branch and worktree of it."""
    root = _stopped_after_the_push(tmp_path, monkeypatch)
    origin = base._origin(root)
    old = git(origin, "rev-parse", "fr").strip()
    move.state_path(root).unlink()
    (changed,) = [p for p in git(root, "ls-files", base.FRAG).split() if "alpha" in p]
    more = base._fragment("2026-01-01-alpha", [base._row("a-row"), base._row("a-more")], [])
    base._merge(root, "feat/late", {changed: more})
    with pytest.raises(move.MoveError, match="already holds") as refused:
        base._run(root, "quiet")
    commands = re.findall(r"`(git [^`]+)`", str(refused.value))
    assert len(commands) == 4, str(refused.value)
    for line in commands:
        git(root, *shlex.split(line)[1:])
    base._run(root, "quiet")
    assert quiet.read_switch(root) is not None
    assert git(origin, "rev-parse", "fr-before").strip() == old


def test_a_tracking_branch_that_is_in_the_way_is_left_by_the_printed_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(move, "_prompt", FakePrompt)
    root, bare = base.repo_with_artifacts(tmp_path), make_tracking(tmp_path)
    ref = f"{bare}@main"
    publish = move._publish

    def killed(ctx: Any) -> None:
        publish(ctx)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(move, "_publish", killed)
        with pytest.raises(KeyboardInterrupt):
            base._run(root, "stealth", tracking=ref)
    (changed,) = [p for p in git(root, "ls-files", base.FRAG).split() if "alpha" in p]
    more = base._fragment("2026-01-01-alpha", [base._row("a-row"), base._row("a-more")], [])
    base._merge(root, "feat/late", {changed: more})
    base._run(root, "stealth", tracking=ref)  # its own copy: the same command finishes
    base._land(root, "chore/fr-placement-move-to-stealth")
    with pytest.raises(move.MoveError, match="already holds") as refused:
        base._run(root, "stealth", tracking=ref)
    for line in re.findall(r"`((?:git|rm) [^`]+)`", str(refused.value)):
        subprocess.run(shlex.split(line), check=True, cwd=root)
    base._run(root, "stealth", tracking=f"{bare}@main-again")
    tree = git(bare, "ls-tree", "-r", "--name-only", "main-again")
    assert "acceptance.yaml" in tree


def test_a_feature_that_became_live_is_not_published_to_the_tracking_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p7-r9: asked just before the push, not only when the move starts."""
    monkeypatch.setattr(move, "_prompt", FakePrompt)
    root, bare = base.repo_with_artifacts(tmp_path), make_tracking(tmp_path)
    base._run(root, "quiet")
    base._land(root, "chore/fr-placement-move-to-quiet")
    before = git(bare, "rev-parse", "main")
    real = move.STEP_FUNCS["verify"]

    def live(at: Path) -> None:
        raise move.MoveError("a feature is live")

    def then_live(ctx: Any) -> None:
        real(ctx)
        monkeypatch.setattr(move, "refuse_live_quiet", live)

    monkeypatch.setitem(move.STEP_FUNCS, "verify", then_live)
    with pytest.raises(move.MoveError, match="a feature is live"):
        base._run(root, "stealth", tracking=f"{bare}@main")
    assert git(bare, "rev-parse", "main") == before


def test_the_carry_commands_move_a_file_named_like_a_pattern_and_no_other(tmp_path: Path) -> None:
    """A name is data, never a pathspec (lens l-security-r1): `a*.md` carries that file, not
    every file its pattern matches."""
    repo = make_repo(tmp_path)
    copied = git(repo, "rev-parse", "HEAD").strip()
    for name in ("a*.md", "ab.md"):
        (repo / name).write_text(name)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "later")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    steps = move.carry_commands(copied, "refs/remotes/origin/main", ["a*.md"])
    assert steps is not None
    reset, checkout, commit, *_ = steps
    for line in (reset, checkout, commit):
        git(repo, *shlex.split(line)[1:])  # as `_follow` runs them
    assert git(repo, "show", "--name-only", "--format=", "HEAD").split() == ["a*.md"]
    git(repo, "reset", "-q", "--hard", "refs/remotes/origin/main")
    (rm,) = [s for s in steps if " rm " in s]
    git(repo, *shlex.split(rm)[1:])
    assert git(repo, "diff", "--cached", "--name-only").split() == ["a*.md"]
