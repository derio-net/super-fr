"""CI's fr commands read a quiet repo from fetched refs on a detached checkout, with no
worktree (spec 2026-12-03-metadata-off-product-branch R24).

A forge's checkout action leaves a detached HEAD, an empty HOME and no `fr` worktree. The
commands CI runs must answer there as they do in a workspace of the same repo, create no
worktree, and refuse (naming the ref and the fetch) when `origin/fr` or `origin/fr-config`
was not fetched. Every repo is a local sandbox with a bare origin.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.settings_repo import git
from tests.unit.test_placement_merged import ROW, Product, _home, _row, quiet

__all__ = ["_home", "quiet"]


@pytest.fixture
def ci(quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    """(workspace, ci checkout, ci home): a fresh clone with full history at a detached
    commit, an empty HOME, `CI=true`."""
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/a")  # the workspace of the merged feature
    workspace = quiet.root
    origin = git(workspace, "remote", "get-url", "origin").strip()
    clone = tmp_path / "ci" / "widgets"
    clone.parent.mkdir()
    git(clone.parent, "clone", "-q", origin, str(clone))
    git(clone, "config", "user.name", "t")
    git(clone, "config", "user.email", "t@example.invalid")
    git(clone, "checkout", "-q", "--detach", "origin/main")
    home = tmp_path / "ci-home"
    home.mkdir()
    return workspace, clone, home


def _run(cwd: Path, home: Path | None, argv: list[str]) -> tuple[int, str]:
    env: dict[str, str | None] = {**os.environ, "FR_REPO_ROOT": str(cwd)}
    if home is not None:
        # The CI checkout runs with the CLI-entry migration gate LIVE (review p7-r1): it
        # resolves the artifact space before any command, and must not refuse a detached
        # checkout. (The suite's autouse skip hides it; the workspace is the baseline.)
        env["FR_SKIP_MIGRATION"] = None
        env.update({"HOME": str(home), "CI": "true"})
    runner = CliRunner()
    prev = Path.cwd()
    os.chdir(cwd)
    try:
        result = runner.invoke(app, argv, env=env)
    finally:
        os.chdir(prev)
    out = result.output
    if result.exception is not None and not isinstance(result.exception, SystemExit):
        import traceback

        out += "".join(traceback.format_exception(result.exception))
    return result.exit_code, out


def _norm(out: str, *roots: Path) -> str:
    """*out* with every root, and every other absolute path, made one token: where a
    command printed its files is not what is compared."""
    for root in roots:
        for spelling in {str(root), str(root.resolve())}:
            out = out.replace(spelling, "<root>")
    out = re.sub(r"(?<![\w.~<>-])/[^\s\"'`)\]:,]+", "<path>", out)
    out = re.sub(r"<root>(?:/[^\s\"'`)\]:,]*)?", "<path>", out)
    out = re.sub(r'"generated_at": "[^"]*"', '"generated_at": "<time>"', out)
    # The old switch's copy (`settings.yaml` at the `fr` branch's root, read before fr 9.2)
    # is validated where a worktree holds it; a checkout with none counts one artifact less.
    out = re.sub(r"of \d+ artifact\(s\)", "of N artifact(s)", out)
    return re.sub(r"\d+ artifact\(s\) checked", "N artifact(s) checked", out).strip()


def _commands(sha: str, facts: Path) -> list[list[str]]:
    return [
        ["validate", "artifacts", "--strict"],  # CI's own default is the lenient one below
        ["validate", "artifacts", "--allow-migratable"],
        ["acceptance", "check"],
        ["acceptance", "summary"],
        ["acceptance", "report", "--link-mode", "github", "--ref", sha],
        ["acceptance", "pages-check"],
        ["docs", "check"],
        ["release", "status", "--from-json", str(facts), "--json"],
        ["debt", "--json", "--offline"],
        ["debt", "issue"],  # CI also runs it with --yes, which writes to the forge
    ]


def _argv_id(argv: list[str]) -> str:
    return " ".join(argv[:3])


@pytest.fixture
def facts(tmp_path: Path) -> Path:
    path = tmp_path / "facts.json"
    path.write_text(json.dumps({"prs": [], "tags": [], "hold": None}))
    return path


@pytest.mark.parametrize("index", range(10), ids=lambda i: str(i))
def test_each_ci_command_answers_as_in_a_workspace_with_no_worktree(
    ci: tuple[Path, Path, Path], facts: Path, index: int
) -> None:
    workspace, clone, home = ci
    sha = git(clone, "rev-parse", "HEAD").strip()
    argv = _commands(sha, facts)[index]
    want_code, want_out = _run(workspace, None, argv)
    got_code, got_out = _run(clone, home, argv)
    assert got_code == want_code, (argv, got_out)
    assert _norm(got_out, clone, home) == _norm(want_out, workspace, home), argv
    assert not (home / ".cache/fr/worktrees").exists(), "CI made a worktree"
    assert len(git(clone, "worktree", "list").splitlines()) == 1, "CI left a linked worktree"


ARTIFACT_READERS = (0, 1, 2, 3, 4, 8)
"""The `_commands` that read fr's artifacts (the others read settings or the forge alone)."""


@pytest.mark.parametrize("index", ARTIFACT_READERS, ids=lambda i: str(i))
def test_an_unfetched_artifact_branch_refuses_naming_the_ref_and_the_fetch(
    ci: tuple[Path, Path, Path], facts: Path, index: int
) -> None:
    """The branch is gone from the checkout's refs: the answer is a refusal, never "no
    artifacts" (R3). A missing `origin/fr-config` is tested below, on the post-9.2 shape: before
    fr 9.2 the old switch copy on `origin/fr` still names quiet."""
    _, clone, home = ci
    git(clone, "update-ref", "-d", "refs/remotes/origin/fr")
    sha = git(clone, "rev-parse", "HEAD").strip()
    code, out = _run(clone, home, _commands(sha, facts)[index])
    assert code == 2, out
    flat = " ".join(out.split())
    assert "origin/fr" in flat and "git fetch origin fr" in flat, out
    assert not (home / ".cache/fr/worktrees").exists()


def test_the_archive_sweep_is_a_no_op_on_a_quiet_ci_checkout(
    ci: tuple[Path, Path, Path],
) -> None:
    _, clone, home = ci
    before = git(clone, "for-each-ref").strip()
    code, out = _run(clone, home, ["debt", "archive-pr", "--yes"])
    assert code == 0, out
    assert "skipped: nothing to archive" in out
    assert git(clone, "for-each-ref").strip() == before  # no branch, no push
    assert not (home / ".cache/fr/worktrees").exists()


def test_the_layout_guard_copies_nothing_in_a_workspace_and_reads_a_detached_checkout(
    ci: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`require_migrated_layout` runs before `fr status`, `plan`, `pickup` and `apply`: in a
    workspace it asks `space_for` and copies nothing; only a detached checkout with no
    `fr` worktree (CI) is served a snapshot (review p7-r7)."""
    from fr.artifacts import paths
    from fr.commands.common import require_migrated_layout

    workspace, clone, home = ci
    copies: list[Path] = []
    real = paths._snapshot
    monkeypatch.setattr(paths, "_snapshot", lambda root: copies.append(root) or real(root))
    # the workspace's own `fr` worktree is not on this host yet: the guard makes it (its
    # writer path), it does not copy the branch to a temporary folder
    fr_worktree = paths.space_for(workspace, create=False).root
    if fr_worktree.is_dir():
        git(workspace, "worktree", "remove", "--force", str(fr_worktree))
    require_migrated_layout(workspace)
    assert copies == [], "a workspace's layout guard copied origin/fr"
    monkeypatch.setenv("HOME", str(home))
    require_migrated_layout(clone)
    assert copies == [clone]
    assert len(git(clone, "worktree", "list").splitlines()) == 1


def test_an_in_flight_feature_with_a_test_plan_does_not_fail_every_other_pr(
    ci: tuple[Path, Path, Path], quiet: Product
) -> None:
    """The staleness guard judges the merged features' specs against the fold, and the
    branch's own; an unmerged feature on `origin/fr` has rows nobody folded yet (review
    p7-r2)."""
    _, clone, home = ci
    spec = quiet.feature_root("b") / f"{ARTIFACT_ROOT}/specs/2026-01-02-b-design.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# b\n\n## Test Plan\n\n1. [unit] b works\n")
    quiet.feature("b")
    git(quiet.root, "checkout", "-q", "feat/a")
    quiet.fr_commit("b", "chore(fr): b's spec")
    git(clone, "fetch", "-q", "origin")
    code, out = _run(clone, home, ["acceptance", "check"])
    assert "staleness" not in out, out
    assert "2026-01-02-b" not in out, out


def _post_9_2_shape(clone: Path, *, config_fetched: bool) -> None:
    """The CI clone as a repo made after fr 9.2 leaves it: `origin/fr` holds features and
    ledger only (no root `settings.yaml`), the switch lives on `origin/fr-config`."""
    tree = git(clone, "ls-tree", "origin/fr")
    keep = "".join(
        line + "\n" for line in tree.splitlines() if not line.endswith("\tsettings.yaml")
    )
    new_tree = subprocess.run(
        ["git", "mktree"], cwd=clone, input=keep, capture_output=True, text=True, check=True
    ).stdout.strip()
    commit = git(clone, "commit-tree", new_tree, "-m", "post 9.2 fr branch").strip()
    git(clone, "update-ref", "refs/remotes/origin/fr", commit)
    if not config_fetched:
        git(clone, "update-ref", "-d", "refs/remotes/origin/fr-config")


@pytest.mark.parametrize("index", ARTIFACT_READERS, ids=lambda i: str(i))
def test_an_unfetched_configuration_branch_refuses_naming_the_ref_and_the_fetch(
    ci: tuple[Path, Path, Path], facts: Path, index: int
) -> None:
    """A repo made after fr 9.2 names quiet only on `origin/fr-config`. With that branch
    missing from the fetch, the checkout would read as `repo` and every artifact reader
    would find nothing: it refuses instead (review p7-r3)."""
    _, clone, home = ci
    _post_9_2_shape(clone, config_fetched=False)
    sha = git(clone, "rev-parse", "HEAD").strip()
    code, out = _run(clone, home, _commands(sha, facts)[index])
    assert code == 2, out
    flat = " ".join(out.split())
    assert "origin/fr-config" in flat and "git fetch origin fr-config" in flat, out


def test_a_fetched_configuration_branch_reads_the_post_9_2_shape_as_quiet(
    ci: tuple[Path, Path, Path], facts: Path
) -> None:
    _, clone, home = ci
    _post_9_2_shape(clone, config_fetched=True)
    sha = git(clone, "rev-parse", "HEAD").strip()
    code, out = _run(clone, home, _commands(sha, facts)[2])
    assert "git fetch origin" not in out, out
    assert "alpha-spins" in out, out  # the merged feature's row is read from origin/fr


def test_a_refusal_where_the_worktree_is_here_is_raised_not_read_as_a_snapshot(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r9: `read_space` swallowed every refusal of `space_for`, R23's sticky one
    among them, and read the `origin/fr` snapshot in silence. Only a missing worktree (a CI
    checkout) falls through; a refusal where the `fr` worktree is here is raised."""
    from fr.artifacts import paths
    from fr.settings import SettingsError

    quiet.feature("a", rows=[_row(ROW)])
    git(quiet.root, "checkout", "-q", "feat/a")
    assert paths.read_space(quiet.root).feature == "feat__a"  # the live space, as before

    def sticky(root: Path, *, create: bool = True) -> paths.ArtifactSpace:
        raise paths.sticky_refusal("repo", "quiet", str(root / ".fr-isolation"))

    monkeypatch.setattr(paths, "space_for", sticky)
    with pytest.raises(SettingsError, match="repo"):
        paths.read_space(quiet.root)


def test_an_unreadable_origin_fr_tree_refuses_rather_than_reading_no_artifacts(
    ci: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r11: a failed `ls-tree` of origin/fr read as "holds no artifacts", so the
    checkout read as `repo` with nothing in it."""
    import fr.placement.quiet as quiet_mod

    _, clone, _home = ci
    _post_9_2_shape(clone, config_fetched=False)
    real = quiet_mod._git

    def failing(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if args[:1] == ("ls-tree",):
            return subprocess.CompletedProcess(["git", *args], 128, "", "fatal: bad object")
        return real(root, *args)

    monkeypatch.setattr(quiet_mod, "_git", failing)
    problem = quiet_mod.unfetched_configuration(clone)
    assert problem is not None and "bad object" in str(problem)
