"""A gate workspace acting for a feature may be a devcontainer (spec
2026-12-01-gate-blockers-shared R13a).

`fr isolation up --acts-for` in devcontainer mode records the artifact checkout's absolute
path in the marker and the state and bind-mounts it at that path; inside the container
(simulated: HOME elsewhere) the quiet and stealth spaces resolve under the recorded path,
only while R13 holds and only when it is that placement's checkout for this repo.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ArtifactSpace, space_for
from fr.isolation.local import LocalWorktreeDevcontainerTarget
from fr.isolation.types import IsolationError, load_state
from fr.placement import quiet, stealth
from fr.settings import SettingsError

from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo
from tests.unit.stealth_repo import make_tracking, stealth_home
from tests.unit.test_isolation_acts_for import _owner, _quiet, _up
from tests.unit.test_isolation_acts_for import _worktree_target as _worktree_target  # noqa: F401

__all__ = ["stealth_home"]


def _marker(worktree: Path) -> dict[str, Any]:
    return json.loads((worktree / ".fr-isolation").read_text())


def _rewrite(worktree: Path, *, state: bool = True, **keys: Any) -> None:
    """Rewrite the marker's *keys*; an `artifact_checkout` goes to the isolation state too
    (as `up` writes both), unless *state* is False."""
    from fr.isolation.types import save_state

    data = _marker(worktree)
    data.update(keys)
    for k, v in list(data.items()):
        if v is None:
            data.pop(k)
    (worktree / ".fr-isolation").write_text(json.dumps(data))
    if state and "artifact_checkout" in keys:
        recorded = load_state(worktree, data["branch"])
        assert recorded is not None
        value = keys["artifact_checkout"]
        save_state(
            recorded.model_copy(
                update={"artifact_checkout": Path(value) if value is not None else None}
            )
        )


@pytest.fixture(autouse=True)
def _on_the_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """No container evidence unless a test says so (review p5b-r1)."""
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: False)


def _in_container(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A container: its evidence present, and HOME as it sees it (the $HOME-derived fr
    worktree path is not there)."""
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    home = tmp_path / "container-home"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    stealth.reset_caches()


# ------------------------------------------------------------ 1, 2: record and mount


class _Runner:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **k: Any) -> Any:
        """`devcontainer` is recorded and succeeds; git runs for real."""
        from types import SimpleNamespace

        from fr.isolation.runner import subprocess_runner

        if argv[:1] != ["devcontainer"]:
            return subprocess_runner(argv, **k)
        self.calls.append(list(argv))
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _profile(repo: Path) -> None:
    dc = repo / ".devcontainer" / "ops"
    dc.mkdir(parents=True)
    (dc / "devcontainer.json").write_text("{}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "profile")
    git(repo, "push", "-q", "origin", "main")


def _mounts(argv: list[str]) -> list[str]:
    return [a.removeprefix("--mount=") for a in argv if a.startswith("--mount=")]


def test_up_acting_for_a_feature_in_devcontainer_mode_records_and_mounts_the_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt = _quiet(tmp_path)
    _profile(repo)
    runner = _Runner()
    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_spawn_gc", lambda self: None)
    state = LocalWorktreeDevcontainerTarget(repo, runner=runner).up(
        profile="ops", branch="chore/ops-x", acts_for="feat/x"
    )
    want = fr_wt.resolve()
    assert state.artifact_checkout is not None and state.artifact_checkout.resolve() == want
    saved = load_state(repo, "chore/ops-x")
    assert saved is not None and saved.artifact_checkout == state.artifact_checkout
    assert Path(_marker(state.worktree)["artifact_checkout"]).resolve() == want
    (up,) = [c for c in runner.calls if c[:2] == ["devcontainer", "up"]]
    mount = f"type=bind,source={state.artifact_checkout},target={state.artifact_checkout}"
    assert mount in _mounts(up)
    # the fr worktree's .git names a dir inside the git common dir, which is mounted at the
    # same path too: the worktree resolves in the container as on the host
    gitdir = Path((fr_wt / ".git").read_text().split(":", 1)[1].strip())
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    assert gitdir.resolve().is_relative_to(common.resolve())
    assert any(
        m == f"type=bind,source={c},target={c}" for c in (common, common.resolve())
        for m in _mounts(up)
    )  # fmt: skip


def test_no_mount_without_acts_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, fr_wt = _quiet(tmp_path)
    _profile(repo)
    runner = _Runner()
    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_spawn_gc", lambda self: None)
    state = LocalWorktreeDevcontainerTarget(repo, runner=runner).up(profile="ops", branch="feat/y")
    assert state.artifact_checkout is None
    assert "artifact_checkout" not in _marker(state.worktree)
    (up,) = [c for c in runner.calls if c[:2] == ["devcontainer", "up"]]
    assert not [m for m in _mounts(up) if str(fr_wt) in m or str(fr_wt.resolve()) in m]


# ------------------------------------------- 3: in-container resolution, quiet


def _quiet_gate_ws(tmp_path: Path) -> tuple[Path, Path, Path]:
    """(repo, fr worktree, a host-worktree ops workspace acting for feat/x)."""
    repo, fr_wt = _quiet(tmp_path)
    res = _up(repo, "chore/ops-x", "--acts-for", "feat/x")
    assert res.exit_code == 0, res.output  # type: ignore[attr-defined]
    state = load_state(repo, "chore/ops-x")
    assert state is not None
    return repo, fr_wt, state.worktree


def test_in_a_container_quiet_resolves_under_the_recorded_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    _in_container(monkeypatch, tmp_path)
    assert not quiet.worktree_path(ws).exists()  # $HOME-derived: not there in the container
    assert space_for(ws) == ArtifactSpace("quiet", fr_wt, feature_id_of("x"))
    assert not quiet.worktree_path(ws).exists()  # and nothing was created there


def test_a_commit_in_the_recorded_mount_does_not_run_product_hooks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.commit import commit_paths

    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    _in_container(monkeypatch, tmp_path)
    hook = repo / ".git/hooks/prepare-commit-msg"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    note = space_for(ws).root / feature_path("x") / "note"
    note.write_text("from the mount")
    outcome = commit_paths(ws, [note], "chore(fr): mounted note")
    assert outcome.committed, outcome.reason
    assert git(fr_wt, "show", f"HEAD:{note.relative_to(fr_wt)}") == "from the mount"


def test_a_recorded_path_that_is_not_this_repos_fr_worktree_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    (tmp_path / "other").mkdir()
    home = os.environ["HOME"]
    monkeypatch.setenv("HOME", str(tmp_path / "other-home"))  # its own fr worktree path
    other_repo, other_fr = _quiet(tmp_path / "other")
    monkeypatch.setenv("HOME", home)
    plain = tmp_path / "plain"
    plain.mkdir()
    _in_container(monkeypatch, tmp_path)
    for bad in (other_fr, plain):
        _rewrite(ws, target="devcontainer", artifact_checkout=str(bad))
        with pytest.raises(SettingsError, match="artifact checkout"):
            space_for(ws)


def test_a_recorded_checkout_on_another_branch_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    git(fr_wt, "checkout", "-q", "-b", "not-fr")
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="artifact checkout"):
        space_for(ws)


def test_a_recorded_path_with_acts_for_failing_r13_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _owner(fr_wt, "x", "feat/other")  # the feature's `branch` is no longer feat/x
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="R13"):
        space_for(ws)


def test_a_devcontainer_acting_for_a_feature_with_no_recorded_path_refuses_in_the_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=None)
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="fr isolation down --branch chore/ops-x"):
        space_for(ws)


def test_on_the_host_a_devcontainer_with_no_recorded_path_resolves_as_before(
    tmp_path: Path,
) -> None:
    """Review p5b-r5: the refusal is the container's; the host (and its hooks) derive."""
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=None)
    assert space_for(ws) == ArtifactSpace("quiet", fr_wt, feature_id_of("x"))


def test_a_missing_recorded_path_is_never_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    gone = tmp_path / "gone" / "fr"
    _rewrite(ws, target="devcontainer", artifact_checkout=str(gone))
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="artifact checkout"):
        space_for(ws)
    assert not gone.exists() and not quiet.worktree_path(ws).exists()


def test_a_host_worktree_acting_for_a_feature_is_unchanged(tmp_path: Path) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    assert "artifact_checkout" not in _marker(ws)
    assert space_for(ws) == ArtifactSpace("quiet", fr_wt, feature_id_of("x"))


# ------------------------------------------ 3: in-container resolution, stealth


def test_stealth_never_reads_a_recorded_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p5b-r2: a stealth gate workspace is never a devcontainer, so stealth_space
    never reads `artifact_checkout`, even with container evidence."""
    repo = make_repo(tmp_path)
    track = make_tracking(tmp_path)
    ref = stealth.parse_ref(f"{track}@main")
    wt = stealth.ensure_worktree(repo, ref)
    _owner(wt / "local--origin", "s", "feat/s")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "owner")
    git(wt, "push", "-q", "origin", "main")
    res = _up(repo, "chore/ops-s", "--stealth", ref.text, "--acts-for", "feat/s")
    assert res.exit_code == 0, res.output  # type: ignore[attr-defined]
    state = load_state(repo, "chore/ops-s")
    assert state is not None
    ws = state.worktree
    second = tmp_path / "second-clone"
    git(tmp_path, "clone", "-q", "-b", "main", str(track), str(second))
    _rewrite(ws, target="devcontainer", artifact_checkout=str(second))
    assert space_for(ws) == ArtifactSpace("stealth", wt / "local--origin", feature_id_of("s"))
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="tracking worktree"):
        space_for(ws)  # the derived clone, which is not there: never the recorded one


def test_up_acting_for_a_feature_under_stealth_refuses_in_devcontainer_mode(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    track = make_tracking(tmp_path)
    ref = stealth.parse_ref(f"{track}@main")
    runner = _Runner()
    with pytest.raises(IsolationError, match="FR_ISOLATION_TARGET=worktree"):
        LocalWorktreeDevcontainerTarget(repo, runner=runner).up(
            profile="ops", branch="chore/ops-s", stealth=ref, acts_for="feat/s"
        )
    assert load_state(repo, "chore/ops-s") is None and runner.calls == []
    assert not stealth.worktree_path(repo, ref).exists()


def test_repo_placement_never_reads_a_recorded_path(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    assert os.environ["FR_ISOLATION_TARGET"] == "worktree"
    assert space_for(repo).placement == "repo"


# --------------------- the host never takes the container-writable marker's word (review)


def test_on_the_host_a_marker_naming_another_directory_is_ignored(
    tmp_path: Path,
) -> None:
    """The marker sits in the workspace, which the container can write: with no container
    evidence (the host) the recorded path is never used, whatever it names."""
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _rewrite(ws, target="devcontainer", artifact_checkout=str(elsewhere))
    assert space_for(ws) == ArtifactSpace("quiet", fr_wt, feature_id_of("x"))


def test_on_the_host_a_missing_fr_worktree_is_derived_again_never_the_recorded_path(
    tmp_path: Path,
) -> None:
    """Review p5b-r1: a derived checkout that is missing is no sign of a container; the
    host derives and re-creates it, and the recorded path stays unread."""
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    git(fr_wt, "add", "-A")
    git(fr_wt, "commit", "-qm", "owner")
    git(fr_wt, "push", "-q", "origin", "fr")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _rewrite(ws, target="devcontainer", artifact_checkout=str(elsewhere))
    git(repo, "worktree", "remove", "--force", str(fr_wt))
    assert not fr_wt.exists()
    assert space_for(ws) == ArtifactSpace("quiet", quiet.worktree_path(ws), feature_id_of("x"))
    assert quiet.worktree_path(ws).is_dir()  # ensure_worktree, as before R13a
    assert list(elsewhere.iterdir()) == []


def test_on_the_host_a_marker_naming_the_derived_checkout_resolves_there(
    tmp_path: Path,
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    assert space_for(ws) == ArtifactSpace("quiet", quiet.worktree_path(ws), feature_id_of("x"))


def test_in_a_container_a_marker_the_state_disagrees_with_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))  # marker and state
    _rewrite(ws, state=False, artifact_checkout=str(tmp_path))  # the marker alone moves
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="isolation state"):
        space_for(ws)


# --------------- the host never mounts a container-writable state value (l-security-r2)


def _dc_ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any, _Runner]:
    """(target, its state) for a quiet devcontainer acting for feat/x, with a fake runner."""
    repo, fr_wt = _quiet(tmp_path)
    _profile(repo)
    runner = _Runner()
    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_spawn_gc", lambda self: None)
    target = LocalWorktreeDevcontainerTarget(repo, runner=runner)
    state = target.up(profile="ops", branch="chore/ops-x", acts_for="feat/x")
    runner.calls.clear()
    return target, state, runner


@pytest.mark.parametrize("tampered", ["ssh", "comma"])
@pytest.mark.parametrize("how", ["rebuild", "resume"])
def test_a_tampered_state_value_never_reaches_the_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tampered: str, how: str
) -> None:
    from fr.isolation.types import IsolationError, save_state

    target, state, runner = _dc_ws(tmp_path, monkeypatch)
    bad = Path(os.environ["HOME"]) / ".ssh" if tampered == "ssh" else (
        tmp_path / "x,readonly=false,source=" / "fr"
    )  # fmt: skip
    state = state.model_copy(update={"artifact_checkout": bad})
    save_state(state)
    monkeypatch.setattr(
        LocalWorktreeDevcontainerTarget, "_ps_pairs_strict", lambda self, s: [("cid", "exited")]
    )
    with pytest.raises(IsolationError) as caught:
        if how == "rebuild":
            target.rebuild(state)
        else:
            target._ensure_running(state)
    assert str(bad) in str(caught.value)
    assert not [c for c in runner.calls if c[:2] == ["devcontainer", "up"]]


def test_a_rebuild_mounts_the_recomputed_fr_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target, state, runner = _dc_ws(tmp_path, monkeypatch)
    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_ps_pairs_strict", lambda self, s: [])
    target.rebuild(state)
    (up,) = [c for c in runner.calls if c[:2] == ["devcontainer", "up"]]
    want = quiet.worktree_path(state.repo_root).resolve()
    assert f"type=bind,source={want},target={want}" in _mounts(up)


def test_a_state_without_acts_for_mounts_nothing_whatever_it_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.isolation.types import save_state

    target, state, runner = _dc_ws(tmp_path, monkeypatch)
    state = state.model_copy(update={"acts_for": None, "artifact_checkout": tmp_path})
    save_state(state)
    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_ps_pairs_strict", lambda self, s: [])
    target.rebuild(state)
    (up,) = [c for c in runner.calls if c[:2] == ["devcontainer", "up"]]
    assert not [m for m in _mounts(up) if str(tmp_path) in m and ".git" not in m]


def test_an_unreadable_isolation_state_is_named_never_read_as_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r3: a state that cannot be read is said, not taken as recording nothing."""
    from fr.isolation.types import state_path

    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    state_path(repo, "chore/ops-x").write_text("{not json")
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="cannot be read"):
        space_for(ws)


def test_an_unreadable_cursor_is_named_in_the_acts_for_problem(tmp_path: Path) -> None:
    """l-errors-r3: a cursor that cannot be read is named, not read as "plan slugs: none"."""
    from fr.artifacts.clean_layout import clean_over

    space = tmp_path / "space"
    _owner(space, "x", "feat/x", slug="other")
    bad = space / feature_path("x") / "runs" / "run-2" / "run.yaml"
    bad.parent.mkdir()
    bad.write_text("run: [unclosed\n")
    why = quiet.acts_for_problem(
        "quiet", "chore/ops-x", "feat/x", lambda: clean_over(space, "quiet", product=tmp_path)
    )
    assert why is not None and "run-2/run.yaml" in why and "cannot be read" in why


# ------------------------------------------- gh#2001: the configuration worktree too


def test_up_acting_for_a_feature_mounts_the_configuration_worktree_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt = _quiet(tmp_path)
    _profile(repo)
    runner = _Runner()
    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "_spawn_gc", lambda self: None)
    LocalWorktreeDevcontainerTarget(repo, runner=runner).up(
        profile="ops", branch="chore/ops-x", acts_for="feat/x"
    )
    (up,) = [c for c in runner.calls if c[:2] == ["devcontainer", "up"]]
    config = quiet.config_worktree_path(repo).resolve()
    assert config == fr_wt.resolve().parent / "fr-config"
    assert (config / ".fr/settings.yaml").is_file()
    assert f"type=bind,source={config},target={config}" in _mounts(up)


def test_in_a_container_the_configuration_is_read_beside_the_recorded_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.config.space import quiet_config_space

    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    config = quiet.ensure_config_worktree(repo)
    assert config is not None
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    _in_container(monkeypatch, tmp_path)
    space = quiet_config_space(ws)
    assert space.checkout.resolve() == config.resolve()
    assert (space.dir / "settings.yaml").is_file()
    assert quiet.ensure_config_worktree(ws) == space.checkout


def test_in_a_container_an_unmounted_configuration_worktree_is_never_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A container made before the mount existed: named, with the way to get it."""
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    config = fr_wt.parent / "fr-config"
    if config.exists():
        git(repo, "worktree", "remove", "--force", str(config))
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="fr isolation rebuild"):
        quiet.ensure_config_worktree(ws)
    assert not config.exists()
    assert not (tmp_path / "container-home/.cache").exists()


def test_a_recorded_siblings_other_checkout_is_not_the_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, fr_wt, ws = _quiet_gate_ws(tmp_path)
    config = quiet.ensure_config_worktree(repo)
    assert config is not None
    git(config, "checkout", "-q", "-b", "someone-elses")
    _rewrite(ws, target="devcontainer", artifact_checkout=str(fr_wt))
    _in_container(monkeypatch, tmp_path)
    with pytest.raises(SettingsError, match="fr-config"):
        quiet.ensure_config_worktree(ws)
