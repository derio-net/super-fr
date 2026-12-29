"""`paths.moved_space`: for a block, a product checkout's artifacts are in another checkout of
the placement branch (spec 2026-12-batch-epic-write-isolation, "Where build reads"). Real quiet
and stealth fixtures; the other checkout is a detached linked worktree, as an epic write's is."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.placement import merged, own

from tests.unit.epic_root_repos import FEATURE, Placed, placed, placement_worktree
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

KINDS = [paths.QUIET, paths.STEALTH]


@contextmanager
def _moved(fixture: Placed, tmp_path: Path) -> Iterator[Path]:
    """The placement root in a private checkout, *fixture*'s space being there."""
    private = (tmp_path / "private").resolve()
    shared = placement_worktree(fixture)
    git(shared, "worktree", "add", "-q", "--detach", str(private), "HEAD")
    root = private / fixture.prefix if fixture.prefix else private
    space = paths.ArtifactSpace(fixture.placement, root, None)
    ref = f"refs/remotes/origin/{fixture.branch}"
    with paths.moved_space(fixture.root, space, private, ref):
        yield root


def _answers(root: Path) -> dict[str, Path]:
    return {
        "writer space": paths.space_for(root).root,
        "reader space": paths.read_space(root).root,
        "writer layout": layout_for(root).root,
        "reader layout": layout_for(root, read_only=True).root,
        "epic": layout_for(root, read_only=True).path("epic", "demo").parents[2],
    }


@pytest.mark.parametrize("kind", KINDS)
def test_every_lookup_answers_in_the_private_checkout_and_then_as_before(
    kind: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    before = _answers(fixture.root)
    with _moved(fixture, tmp_path) as root:
        assert set(_answers(fixture.root).values()) == {root}
        assert paths.placement_space(fixture.root).root == before["writer space"]
    assert _answers(fixture.root) == before


@pytest.mark.parametrize("kind", KINDS)
def test_an_exception_ends_the_move(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    before = _answers(fixture.root)
    with pytest.raises(KeyboardInterrupt), _moved(fixture, tmp_path):
        raise KeyboardInterrupt
    assert _answers(fixture.root) == before


@pytest.mark.parametrize("kind", KINDS)
def test_an_answer_held_before_the_move_is_not_used(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    with paths.one_reader_layout():
        held = layout_for(fixture.root, read_only=True)
        with _moved(fixture, tmp_path) as root:
            assert layout_for(fixture.root, read_only=True).root == root
        assert layout_for(fixture.root, read_only=True) is held


@pytest.mark.parametrize("kind", KINDS)
def test_a_ci_event_does_not_name_another_place(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"head": {"ref": "feat/x", "repo": None}}}))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    with _moved(fixture, tmp_path) as root:
        assert set(_answers(fixture.root).values()) == {root}


@pytest.mark.parametrize("kind", KINDS)
def test_a_detached_product_checkout_is_moved_too(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    placement_worktree(fixture)
    with _moved(fixture, tmp_path) as root:
        git(fixture.root, "checkout", "-q", "--detach")
        assert set(_answers(fixture.root).values()) == {root}


@pytest.mark.parametrize("kind", KINDS)
def test_the_private_checkout_knows_its_pushed_ref(kind: str, tmp_path: Path) -> None:
    """It is on no branch, so git cannot say which remote branch it stands for."""
    fixture = placed(kind, tmp_path)
    ref = f"refs/remotes/origin/{fixture.branch}"
    with _moved(fixture, tmp_path) as root:
        checkout = root.parent if fixture.prefix else root
        features = [root / FEATURE, root / f"{FEATURE}-2"]
        assert own.pushed_name(kind, checkout) == ref
        assert own.pushed_ref(kind, root) == (checkout, ref)
        assert merged.pushed_ref(features[0], kind) == (checkout, ref)
        assert merged.pushed_refs(features, kind) == dict.fromkeys(features, (checkout, ref))


def test_another_product_checkout_is_not_moved(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    other = tmp_path / "second"
    git(fixture.root, "worktree", "add", "-q", "-b", "feat/second", str(other))
    before = paths.space_for(other).root
    with _moved(fixture, tmp_path) as root:
        assert paths.space_for(other).root == before != root
