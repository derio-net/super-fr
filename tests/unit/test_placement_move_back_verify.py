"""What verify asks of a copy back into the product before anything is pushed (spec
2026-12-12-fr-branch-layout R22; lens l-tests-r1).

`move_check.to_product` (a whole repository, quiet -> repo) and `move_check.run_to_product` (one
stealth run -> repo) each name what is wrong with a copy. Here a copy is made wrong on purpose,
in each way one of them names, and the move refuses with that line and switches nothing.

Every repository here is a local sandbox; nothing reaches a network or a forge.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import KIND_DIRS, space_for
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import move, move_back, quiet, stealth

from tests.unit import test_placement_move as base
from tests.unit.settings_repo import git, make_repo, write_own
from tests.unit.stealth_repo import make_tracking

_home = base._home

SPEC = f"{KIND_DIRS['spec']}/{base.SPEC_A}-design.md"
COPY = "chore(fr): move fr artifacts to the repo placement"


def _quiet(tmp_path: Path) -> Path:
    root = base.repo_with_artifacts(tmp_path)
    base._run(root, "quiet")
    base._land(root, "chore/fr-placement-move-to-quiet")
    return root


def _back(monkeypatch: pytest.MonkeyPatch, edit: Callable[[move_back.Back], None]) -> None:
    """What the move carries back, and so its copy, changed by *edit*."""
    real = move_back.whole

    def wrong(*args: Any, **kw: Any) -> move_back.Back:
        out = real(*args, **kw)
        edit(out)
        return out

    monkeypatch.setattr(move_back, "whole", wrong)


def _copy(monkeypatch: pytest.MonkeyPatch, edit: Callable[[dict[str, Any]], None]) -> None:
    """The copy's commit alone changed by *edit*: what the move carries stays right."""
    real = move._commit_tree

    def wrong(root: Path, parent: Any, gone: Any, puts: Any, message: str, *rest: Any) -> str:
        if message.startswith(COPY):
            puts = dict(puts)
            edit(puts)
        return real(root, parent, gone, puts, message, *rest)

    monkeypatch.setattr(move, "_commit_tree", wrong)


def _drop_spec(files: dict[str, Any]) -> None:
    del files[SPEC]


def _change_spec(files: dict[str, Any]) -> None:
    files[SPEC] = ("100644", b"# not what merged\n")


def _plant(files: dict[str, Any]) -> None:
    files["src/planted.py"] = ("100644", b"x = 1\n")


def _carry_nobodys(back: move_back.Back) -> None:
    rel = f"{KIND_DIRS['spec']}/2026-03-03-nobody-design.md"
    back.files[rel] = ("100644", b"# nobody\n")
    back.of[rel] = rel


def _carry_less(back: move_back.Back) -> None:
    del back.files[SPEC]


@pytest.mark.parametrize(
    ("how", "says"),
    [
        (lambda mp: _copy(mp, _plant), r"src/planted\.py: no feature has it, and the copy changes"),
        (lambda mp: _copy(mp, _drop_spec), "alpha-design.md: the copy does not have it"),
        (lambda mp: _copy(mp, _change_spec), r"alpha-design\.md: it is not as .* was at"),
        (lambda mp: _back(mp, _carry_nobodys), "nobody-design.md: its path finds nothing"),
        (lambda mp: _back(mp, _carry_less), "spec.md: the product does not get it"),
    ],
    ids=["planted", "dropped", "changed", "nobody's", "left out"],
)
def test_a_wrong_copy_back_into_the_product_is_refused_and_nothing_switches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: Callable[[Any], None], says: str
) -> None:
    root = _quiet(tmp_path)
    how(monkeypatch)
    with pytest.raises(move.MoveError, match=f"verify refused.*{says}"):
        base._run(root, "repo")
    assert not git(base._origin(root), "branch", "--list", move.COPY_BRANCH).strip()
    assert quiet.read_switch(root) is not None


# --- one run --------------------------------------------------------------------------------


def _run_ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str, Path]:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    root, bare = make_repo(tmp_path), make_tracking(tmp_path)
    ref = stealth.parse_ref(f"{bare}@main")
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/s", stealth=ref).worktree
    write_own(ws, {"runs/s/run.yaml": "run: r-s\nbranch: feat/s\n", "spec.md": "# s\n"})
    git(stealth.tracking_root(space_for(ws)), "push", "-q", "origin", "HEAD:main")
    (run,) = layout_for(ws).held("run")
    return ws, run, bare


@pytest.mark.parametrize(
    ("edit", "says"),
    [
        (lambda files: files.update({k: (m, b"# other\n") for k, (m, _) in files.items()
                                     if k.startswith(KIND_DIRS["spec"])}),
         "its content is another than spec.md had"),
        (lambda files: [files.pop(k) for k in list(files) if k.startswith(KIND_DIRS["spec"])],
         "spec.md: the product does not get it"),
    ],
    ids=["changed", "left out"],
)  # fmt: skip
def test_a_wrong_copy_of_one_run_is_refused_and_the_run_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit: Callable[[dict[str, Any]], None],
    says: str,
) -> None:  # fmt: skip
    ws, run, bare = _run_ws(tmp_path, monkeypatch)
    real = move._run_back

    def wrong(ctx: Any) -> dict[str, Any]:
        out = dict(real(ctx))
        edit(out)
        return out

    monkeypatch.setattr(move, "_run_back", wrong)
    held = git(bare, "rev-parse", "main")
    with pytest.raises(move.MoveError, match=f"verify refused.*{says}"):
        base._run(ws, "repo", run=run)
    assert git(bare, "rev-parse", "main") == held
    assert space_for(ws).placement == "stealth"
