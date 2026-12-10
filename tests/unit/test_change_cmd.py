"""`fr change add` (spec 2026-12-09-quiet-cutover R54): the fragment of a feature.

Under quiet it is the `change-fragment` artifact in the feature's root on the `fr` branch;
under `repo` it is the `.changes/<branch-slug>.yaml` an author writes today. Every repo is a
local sandbox with a bare origin.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from fr.placement import quiet
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

runner = CliRunner()
REL = KIND_DIRS["change"]


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    return home


def _add(root: Path, monkeypatch: pytest.MonkeyPatch, *args: str):
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.chdir(root)
    return runner.invoke(app, ["change", "add", *args])


@pytest.fixture
def quiet_repo(tmp_path: Path) -> Path:
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/a")
    return root


def _origin_fr(root: Path, rel: str) -> str:
    origin = Path(git(root, "remote", "get-url", "origin").strip())
    return git(origin, "show", f"fr:{rel}")


def _origin_fr_missing(root: Path, rel: str) -> bool:
    import subprocess

    origin = Path(git(root, "remote", "get-url", "origin").strip())
    done = subprocess.run(["git", "cat-file", "-e", f"fr:{rel}"], cwd=origin, capture_output=True)
    return done.returncode != 0


def test_quiet_writes_commits_and_pushes_the_fragment_in_the_feature_root(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    res = _add(quiet_repo, monkeypatch, "--bump", "minor", "--summary", "one line")
    assert res.exit_code == 0, res.output
    rel = f"features/feat__a/{REL}/feat__a.yaml"
    frwt = quiet.worktree_path(quiet_repo)
    assert yaml.safe_load((frwt / rel).read_text()) == {
        "schema_version": 1,
        "bump": "minor",
        "summary": "one line",
    }
    assert rel in git(frwt, "show", "--name-only", "--format=", "HEAD")
    assert yaml.safe_load(_origin_fr(quiet_repo, rel))["summary"] == "one line"
    assert not (quiet_repo / ".changes").exists()
    assert git(quiet_repo, "status", "--porcelain").strip() == ""


def test_a_second_add_replaces_the_fragment_and_says_so(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "first").exit_code == 0
    res = _add(quiet_repo, monkeypatch, "--bump", "major", "--summary", "second")
    assert res.exit_code == 0, res.output
    assert "replaced" in res.output
    rel = f"features/feat__a/{REL}/feat__a.yaml"
    assert yaml.safe_load(_origin_fr(quiet_repo, rel)) == {
        "schema_version": 1, "bump": "major", "summary": "second",
    }  # fmt: skip


def test_branch_writes_another_branchs_fragment_for_a_fork(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    res = _add(
        quiet_repo, monkeypatch, "--bump", "patch", "--summary", "from a fork",
        "--branch", "contrib/fix-x",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    rel = f"features/contrib__fix-x/{REL}/contrib__fix-x.yaml"
    assert yaml.safe_load(_origin_fr(quiet_repo, rel))["summary"] == "from a fork"


def test_a_forks_head_is_filed_under_its_owner_never_as_a_branch_here(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p5-r1: `--branch <owner>:<branch>` files the fragment under `<owner>..<id>`, an id no
    branch of this repository can have (no branch holds `..`)."""
    res = _add(
        quiet_repo, monkeypatch, "--bump", "patch", "--summary", "from a fork",
        "--branch", "alice:feat/a",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    rel = f"features/alice..feat__a/{REL}/alice..feat__a.yaml"
    assert yaml.safe_load(_origin_fr(quiet_repo, rel))["summary"] == "from a fork"
    assert _origin_fr_missing(quiet_repo, f"features/feat__a/{REL}/feat__a.yaml")


@pytest.mark.parametrize("key", ["-bad:feat/a", "a.b:feat/a", "alice:../x", "alice:a:b"])
def test_a_bad_fork_head_is_refused(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    res = _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "x", "--branch", key)
    assert res.exit_code == 2, res.output


@pytest.mark.parametrize("branch", ["../evil", "a b", "-x", "a/../b", "x.lock"])
def test_an_unsafe_branch_name_is_refused(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, branch: str
) -> None:
    res = _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "x", "--branch", branch)
    assert res.exit_code == 2, res.output
    assert "cannot name a feature root" in res.output
    assert not (quiet.worktree_path(quiet_repo) / "features" / "evil").exists()


@pytest.mark.parametrize(
    ("bump", "summary"),
    [("huge", "x"), ("patch", ""), ("patch", "   "), ("patch", "two\nlines")],
)
def test_a_bad_bump_or_summary_is_refused(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, bump: str, summary: str
) -> None:
    res = _add(quiet_repo, monkeypatch, "--bump", bump, "--summary", summary)
    assert res.exit_code == 2, res.output
    assert not (quiet.worktree_path(quiet_repo) / "features" / "feat__a" / REL).exists()


def test_repo_placement_writes_the_changes_file_an_author_writes_today(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    git(root, "checkout", "-q", "-b", "feat/a-b")
    res = _add(root, monkeypatch, "--bump", "patch", "--summary", "fix it")
    assert res.exit_code == 0, res.output
    assert (root / ".changes" / "feat-a-b.yaml").read_text() == "bump: patch\nsummary: fix it\n"
    again = _add(root, monkeypatch, "--bump", "minor", "--summary", "now more")
    assert "replaced" in again.output
    assert (root / ".changes" / "feat-a-b.yaml").read_text() == "bump: minor\nsummary: now more\n"
    assert git(root, "log", "-1", "--format=%s").strip() == "seed"  # no commit made


# --- containment: no write follows a link out of the root (p5-sec-1, p5-sec-2) ------------


def _plant_link_dir(frwt: Path, outside: Path, fid: str) -> None:
    froot = frwt / "features" / fid
    froot.mkdir(parents=True, exist_ok=True)
    link = froot / KIND_DIRS["change"]
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside, target_is_directory=True)


def test_quiet_refuses_a_symlinked_change_directory(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    _plant_link_dir(quiet.worktree_path(quiet_repo), outside, "feat__a")
    res = _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "x")
    assert res.exit_code == 2, res.output
    assert list(outside.iterdir()) == []


def test_quiet_refuses_a_symlinked_target_file(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_text("keep\n")
    d = quiet.worktree_path(quiet_repo) / "features" / "feat__a" / REL
    d.mkdir(parents=True)
    (d / "feat__a.yaml").symlink_to(victim)
    res = _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "x")
    assert res.exit_code == 2, res.output
    assert victim.read_text() == "keep\n"


def test_migrate_branch_refuses_a_symlinked_change_directory(tmp_path: Path) -> None:
    from tests.unit.test_placement_drift import _drifted_with_changes_fragment, drift

    root, ws = _drifted_with_changes_fragment(tmp_path, "bump: minor\nsummary: x\n")
    quiet.ensure_worktree(ws)
    outside = tmp_path / "outside"
    outside.mkdir()
    _plant_link_dir(quiet.worktree_path(ws), outside, "feat__live")
    with pytest.raises(Exception, match="symlink|leaves"):
        drift.migrate_branch(ws, emit=lambda _: None)
    assert list(outside.iterdir()) == []


def test_migrate_branch_refuses_a_symlinked_target_file(tmp_path: Path) -> None:
    from tests.unit.test_placement_drift import _drifted_with_changes_fragment, drift

    root, ws = _drifted_with_changes_fragment(tmp_path, "bump: minor\nsummary: x\n")
    quiet.ensure_worktree(ws)
    victim = tmp_path / "victim.txt"
    victim.write_text("keep\n")
    d = quiet.worktree_path(ws) / "features" / "feat__live" / REL
    d.mkdir(parents=True)
    (d / "feat__live.yaml").symlink_to(victim)
    with pytest.raises(Exception, match="symlink|leaves"):
        drift.migrate_branch(ws, emit=lambda _: None)
    assert victim.read_text() == "keep\n"


def test_stealth_target_is_checked_before_any_write(tmp_path: Path) -> None:
    """The stealth writer takes the same containment check (p5-sec-1)."""
    from fr.artifacts.paths import ArtifactSpace
    from fr.change import write
    from fr.settings import SettingsError

    root = tmp_path / "space"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    _plant_link_dir(root, outside, "feat__a")
    space = ArtifactSpace("stealth", root, "feat__a")
    from fr.change import model

    with pytest.raises(SettingsError, match="symlink|leaves|plain"):
        write._stealth(root, space, "feat__a", model.dump(model.Fragment("patch", "x")))
    assert list(outside.iterdir()) == []


def test_quiet_refuses_a_symlinked_feature_root(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    quiet.ensure_worktree(quiet_repo)
    outside = tmp_path / "outside"
    outside.mkdir()
    (quiet.worktree_path(quiet_repo) / "features").mkdir(exist_ok=True)
    (quiet.worktree_path(quiet_repo) / "features" / "feat__a").symlink_to(
        outside, target_is_directory=True
    )
    res = _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "x")
    assert res.exit_code == 2, res.output
    assert list(outside.iterdir()) == []


def test_migrate_branch_refuses_a_symlinked_feature_root(tmp_path: Path) -> None:
    from tests.unit.test_placement_drift import _drifted_with_changes_fragment, drift

    root, ws = _drifted_with_changes_fragment(tmp_path, "bump: minor\nsummary: x\n")
    quiet.ensure_worktree(ws)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep\n")
    feats = quiet.worktree_path(ws) / "features"
    feats.mkdir(exist_ok=True)
    (feats / "feat__live").symlink_to(outside, target_is_directory=True)
    with pytest.raises(Exception, match="symlink|leaves|owned|not a"):
        drift.migrate_branch(ws, emit=lambda _: None)
    assert sorted(p.name for p in outside.iterdir()) == ["keep.txt"]
    assert (outside / "keep.txt").read_text() == "keep\n"


# p5-r9: under quiet the add pushes `fr` alone, which starts no run on the PR: fr re-runs the
# head's failed `change-fragment` job, best effort.


class _Forge:
    def __init__(self, checks: list[dict[str, object]], fail: Exception | None = None) -> None:
        self.checks = checks
        self.fail = fail
        self.reran: list[int] = []

    def open_pr_in_repo(self, repo: str, branch: str) -> dict[str, object] | None:
        if self.fail is not None:
            raise self.fail
        return {"number": 7} if branch == "feat/a" else None

    def pr_view(self, repo: str, pr: int) -> dict[str, object]:
        return {"head_oid": "a" * 40}

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, object]]:
        return self.checks

    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        self.reran.append(run_id)


def _check(name: str, conclusion: str, run: int) -> dict[str, object]:
    path = ".github/workflows/ci.yml@refs/pull/7"
    return {"name": name, "status": "completed", "conclusion": conclusion, "run_id": run,
            "run_event": "pull_request", "run_path": path}  # fmt: skip


def test_the_failed_change_fragment_job_of_the_heads_pr_is_re_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import ci_request

    monkeypatch.setattr("fr._hosts.origin_slug", lambda _root: "org/demo")
    forge = _Forge([_check("change-fragment", "failure", 11), _check("lint", "failure", 12),
                    _check("change-fragment", "success", 13)])  # fmt: skip
    line = ci_request.rerun_failed_gate(tmp_path, "feat/a", client=forge)
    assert forge.reran == [11]
    assert line is not None and "PR #7" in line and "11" in line
    assert ci_request.rerun_failed_gate(tmp_path, "feat/none", client=forge) is None


def test_a_forge_refusal_is_a_line_never_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import ci_request
    from fr.ghclient import UnsupportedForgeOperation

    monkeypatch.setattr("fr._hosts.origin_slug", lambda _root: "org/demo")
    forge = _Forge([], fail=UnsupportedForgeOperation("rerun", "tea"))
    line = ci_request.rerun_failed_gate(tmp_path, "feat/a", client=forge)
    assert line is not None and "gh run rerun" in line


def test_add_under_quiet_asks_for_the_re_run_and_still_succeeds(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def rerun(_root: Path, branch: str, **_kw: object) -> str:
        asked.append(branch)
        return "warning: could not re-run it"

    monkeypatch.setattr("fr.ci_request.rerun_failed_gate", rerun)
    res = _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "x")
    assert res.exit_code == 0, res.output
    assert asked == ["feat/a"] and "could not re-run it" in res.output
