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

from tests.unit.settings_repo import feature_id_of, feature_path, git, plant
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
    ("run", "status", "<run>"),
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
forge. `<run>` is the run of another feature that is on the placement branch. Each must answer
(exit 0, or 1 for a finding): a usage error would prove nothing."""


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
    _another_run(space.root)
    assert not (space.root / feature_path("q")).exists()
    return root, space.root


def _another_run(wt: Path) -> None:
    """Another branch's feature `o` with a run, published on `fr`, as its own run left it."""
    from fr.artifacts.registry import ARTIFACT_KINDS

    version = ARTIFACT_KINDS["run"].current_version
    plant(wt, "o", "feat/o", {"runs/o/run.yaml": (
        f"schema_version: {version}\nrun: {feature_id_of('o')}\nworkflow: fr-debugging@1\n"
        "branch: feat/o\nstarted: '2026-12-08T09:00:00Z'\ncursor: review\nsteps:\n"
        "  debug: {state: done}\n  review: {state: running}\n"
    )})  # fmt: skip
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "chore(fr): o")
    git(wt, "push", "-q", "origin", "fr")


@pytest.fixture
def fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """The same product on a host where no fr command has run yet: `origin/fr` holds `o`'s
    run, and there is no fr worktree: (the product, where the fr worktree would be)."""
    from fr.artifacts.paths import space_for

    monkeypatch.setenv("HOME", str(tmp_path / "seed-home"))
    root = quiet_repo_both(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    seeded = space_for(root).root
    _another_run(seeded)
    git(root, "worktree", "remove", "--force", str(seeded))
    git(root, "branch", "-D", "fr")
    git(root, "fetch", "-q", "origin")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    wt = space_for(root, create=False).root
    assert not wt.exists()
    return root, wt


def state(root: Path, wt: Path) -> State:
    there = wt.exists()
    return State(
        fr_head=git(wt, "rev-parse", "HEAD").strip() if there else "",
        fr_status=git(wt, "status", "--porcelain", "--untracked-files=all") if there else "",
        product_head=git(root, "rev-parse", "HEAD").strip(),
        product_status=git(root, "status", "--porcelain", "--untracked-files=all"),
        remote=git(root, "ls-remote", "origin"),
        branches=git(root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"),
    )


def _argv(argv: tuple[str, ...]) -> list[str]:
    return [feature_id_of("o") if a == "<run>" else a for a in argv]


@pytest.mark.parametrize("argv", READS, ids=" ".join)
def test_a_read_writes_nothing_on_a_branch_with_no_feature(
    quiet: tuple[Path, Path], argv: tuple[str, ...]
) -> None:
    root, wt = quiet
    before = state(root, wt)
    result = runner.invoke(app, _argv(argv))
    assert result.exit_code in (0, 1), (argv, result.output, result.exception)
    assert state(root, wt) == before, (argv, result.output)
    assert not (wt / feature_path("q")).exists(), (argv, result.output)


@pytest.mark.parametrize("argv", READS, ids=" ".join)
def test_a_read_writes_nothing_on_a_host_with_no_fr_worktree(
    fresh: tuple[Path, Path], argv: tuple[str, ...]
) -> None:
    root, wt = fresh
    before = state(root, wt)
    result = runner.invoke(app, _argv(argv))
    assert result.exit_code in (0, 1), (argv, result.output, result.exception)
    assert state(root, wt) == before, (argv, result.output)
    assert not wt.exists(), (argv, result.output)


def test_paths_prints_where_the_feature_would_go_and_says_it_is_not_there(
    quiet: tuple[Path, Path],
) -> None:
    root, wt = quiet
    result = runner.invoke(app, ["settings", "paths", "--json"])
    assert result.exit_code == 0, result.output
    stdout = result.stdout
    got = json.loads(stdout)
    feature = wt / feature_path("q")
    # t8 item 5: no path is named for a feature that is not there, so nothing can be written
    # into a directory no feature owns (it would wedge every later fr write on the host)
    for key in ("FR_FEATURE", "FR_FEATURE_DIR", "FR_SPEC_FILE", "FR_PLANS_DIR", "FR_RUNS_DIR"):
        assert key in got and got[key] == "", (key, got)
    assert not feature.exists()
    said = " ".join(result.stderr.split())
    assert "no feature" in said and "fr run start" in said and "feat/q" in said
    assert "empty" in said and "isolation up" not in said
    assert result.stderr.startswith("# ")  # a comment: `eval` of stdout and stderr runs nothing
    quiet_form = runner.invoke(app, ["settings", "paths", "--json", "--no-create"])
    assert quiet_form.exit_code == 0 and quiet_form.stderr == ""  # the hooks' form says nothing


def test_paths_says_nothing_extra_once_the_feature_is_there(quiet: tuple[Path, Path]) -> None:
    from fr.artifacts.layout import layout_for

    root, wt = quiet
    assert layout_for(root).start() == feature_id_of("q")  # a command that starts work
    result = runner.invoke(app, ["settings", "paths", "--json"])
    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    got = json.loads(result.stdout)
    assert got["FR_FEATURE"] == feature_id_of("q")
    assert got["FR_SPEC_FILE"] == str(wt / feature_path("q") / "spec.md")


def test_paths_names_no_feature_on_a_host_with_no_fr_worktree(fresh: tuple[Path, Path]) -> None:
    root, wt = fresh
    result = runner.invoke(app, ["settings", "paths", "--json"])
    assert result.exit_code == 0, result.output
    got = json.loads(result.stdout)
    assert got["FR_FEATURE_DIR"] == "" and got["FR_SPEC_FILE"] == ""
    assert "fr run start" in result.stderr
    assert not wt.exists()
