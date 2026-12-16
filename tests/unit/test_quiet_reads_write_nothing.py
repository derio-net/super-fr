"""A read writes nothing under quiet (gh#2056).

`fr settings paths --shell` used to start the branch's feature on the shared `fr` branch: it
wrote a `feature.yaml` and committed it in the fr worktree, which the next fr write of any
session on the host then pushed. Every command fr documents as a read is run here on a quiet
branch that has no feature yet, and none of them may move the `fr` branch, the fr worktree,
the product checkout or the origin.

Every repo here is a clone of a LOCAL bare origin: nothing touches the network.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, feature_path, git
from tests.unit.test_placement_quiet import quiet_repo_both

runner = CliRunner()

READS: tuple[tuple[str, ...], ...] = (
    ("settings", "paths", "--shell"),
    ("settings", "paths", "--json"),
    ("settings", "paths", "--shell", "--no-create"),
    ("settings", "show", "--json"),
    ("settings", "check"),
    ("status",),
    ("acceptance", "status"),
    ("acceptance", "status", "--brief"),
    ("run", "status"),
    ("pickup", "--branch", "feat/q"),
    ("debt", "--offline"),
    ("lenses", "list"),
    ("docs", "status"),
    ("validate", "artifacts"),
    ("services",),
    ("isolation", "status"),
)
"""The commands fr documents as reads (`fr.artifacts.trigger.READ_ONLY_COMMANDS`, `fr settings`,
`fr status`, `fr acceptance status`, `fr run status`, `fr pickup`), in forms that need no
forge. A read that refuses here is fine; one that writes is the defect."""


@dataclass(frozen=True)
class State:
    """Everything a write could move."""

    fr_head: str
    fr_status: str
    product_head: str
    product_status: str
    remote: str
    branches: str


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A quiet product on `feat/q`, whose fr worktree exists (another branch's run made it)
    and holds no feature for `feat/q`: (the product, the fr worktree)."""
    from fr.artifacts.paths import space_for

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = quiet_repo_both(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    space = space_for(root)  # the worktree, as a run started on another branch leaves it
    assert (space.root / ".git").exists()
    assert not (space.root / feature_path("q")).exists()
    return root, space.root


def state(root: Path, wt: Path) -> State:
    return State(
        fr_head=git(wt, "rev-parse", "HEAD").strip(),
        fr_status=git(wt, "status", "--porcelain", "--untracked-files=all"),
        product_head=git(root, "rev-parse", "HEAD").strip(),
        product_status=git(root, "status", "--porcelain", "--untracked-files=all"),
        remote=git(root, "ls-remote", "origin"),
        branches=git(root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"),
    )


@pytest.mark.parametrize("argv", READS, ids=" ".join)
def test_a_read_writes_nothing_on_a_branch_with_no_feature(
    quiet: tuple[Path, Path], argv: tuple[str, ...]
) -> None:
    root, wt = quiet
    before = state(root, wt)
    result = runner.invoke(app, list(argv))
    assert result.exit_code in (0, 1, 2), (argv, result.output, result.exception)
    assert state(root, wt) == before, (argv, result.output)
    assert not (wt / feature_path("q")).exists(), (argv, result.output)


def test_paths_prints_where_the_feature_would_go_and_says_it_is_not_there(
    quiet: tuple[Path, Path],
) -> None:
    root, wt = quiet
    result = runner.invoke(app, ["settings", "paths", "--json"])
    assert result.exit_code == 0, result.output
    stdout = result.stdout
    got = json.loads(stdout)
    feature = wt / feature_path("q")
    assert got["FR_FEATURE"] == feature_id_of("q")
    assert got["FR_FEATURE_DIR"] == str(feature)
    assert got["FR_SPEC_FILE"] == str(feature / "spec.md")
    assert not feature.exists()
    said = " ".join(result.stderr.split())
    assert "no feature" in said and "fr run start" in said and "feat/q" in said
    assert "do not exist" in said and "isolation up" not in said
    assert result.stderr.startswith("# ")  # a comment: `eval` of stdout and stderr runs nothing
    quiet_form = runner.invoke(app, ["settings", "paths", "--json", "--no-create"])
    assert quiet_form.exit_code == 0 and quiet_form.stderr == ""  # the hooks' form says nothing


def test_paths_says_nothing_extra_once_the_feature_is_there(quiet: tuple[Path, Path]) -> None:
    from fr.artifacts.layout import layout_for

    root, wt = quiet
    assert layout_for(root).start() == feature_id_of("q")  # a command that starts work
    result = runner.invoke(app, ["settings", "paths", "--shell"])
    assert result.exit_code == 0, result.output
    assert result.stderr == "" or "no feature" not in result.stderr
