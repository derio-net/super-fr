"""The scope's charts as they landed (spec 2027-01-batch-roadmap-priority R18), over real git
fixtures of the quiet and the `repo` placement: nothing is fetched or written, and a repo that
cannot be read says why, never "no chart"."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.triage import charts
from fr.triage.model import Facts

from tests.unit.epic_helpers import EPIC, git_repo, write_epic
from tests.unit.epic_root_repos import (
    EPIC_REL,
    commit_placement,
    placed,
    placement_worktree,
    push_from,
    second_clone,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

REPO = "acme/widgets"
OTHER = "acme/gadgets"
PUBLISHED = EPIC.replace("fr_schema: 1", f"fr_schema: 1\nissue: {REPO}#10")


@pytest.fixture(autouse=True)
def _fresh() -> None:
    charts.forget()


def _facts(*repos: str) -> Facts:
    return Facts(
        scope=repos[0], kind="repo" if len(repos) == 1 else "group",
        collected_at="2027-01-01T00:00:00Z", repos=list(repos), issues=[],
    )  # fmt: skip


def _state(*clones: Path) -> list[str]:
    """Every ref, worktree and working-tree change of *clones*: what a read must leave as is."""
    out = []
    for clone in clones:
        out += [
            git(clone, "for-each-ref", "--format=%(refname) %(objectname)"),
            git(clone, "worktree", "list", "--porcelain"),
        ]
        if git(clone, "rev-parse", "--is-bare-repository").strip() == "false":
            out.append(git(clone, "status", "--porcelain", "--untracked-files=all"))
    return out


def _tip_date(clone: Path, ref: str) -> str:
    return git(clone, "show", "-s", "--format=%cI", ref).strip()


def _landed_repo(tmp_path: Path, origin: str | None = None) -> tuple[Path, Path]:
    """A `repo`-placement clone whose charts landed on a local bare `main`: one live chart, one
    archived, one that cannot be parsed and one that is not UTF-8; then an unlanded edit."""
    root = git_repo(tmp_path / "work")
    write_epic(root, "live", PUBLISHED)
    write_epic(root, "old", EPIC, archived=True)
    write_epic(root, "broken", "no front matter\n")
    write_epic(root, "bytes").write_bytes(EPIC.encode() + b"\xff\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charts")
    bare = tmp_path / "landed.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(root, "remote", "add", "origin", str(bare))
    git(root, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "main")
    if origin is not None:
        git(root, "remote", "set-url", "origin", origin)
    write_epic(root, "draft", EPIC)  # not landed: never read
    return root, bare


def test_the_repo_placement_tells_each_kind_of_chart_apart(tmp_path: Path) -> None:
    root, _ = _landed_repo(tmp_path)
    before = _state(root)
    [(repo, got)] = charts.read_charts(_facts(REPO), {REPO: root}).items()
    assert repo == REPO and got.unread is None and got.charts is not None
    assert sorted(got.charts.charts) == ["live", "old"]
    assert got.charts.charts["live"].epic.issue == f"{REPO}#10"
    assert got.charts.closed == {"old"}
    assert sorted(got.charts.unread) == ["broken", "bytes"]
    assert "UTF-8" in got.charts.unread["bytes"]
    assert got.committed_at == _tip_date(root, "origin/main")
    assert _state(root) == before


def test_the_quiet_placement_reads_the_branch_at_its_fetched_tip(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    root = fixture.root
    epic_root = paths.epic_write_root(root)
    commit_placement(fixture, {epic_root / EPIC_REL: PUBLISHED, epic_root / "done/epic.md": EPIC})
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {"done/closed.yaml": "- epic: done\n  closed: '2026-12-01'\n"})
    wt = placement_worktree(fixture)
    bad = epic_root / "bad/epic.md"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(EPIC.encode() + b"\xff\n")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "bad")
    git(wt, "pull", "-q", "--no-rebase", "--no-edit", "origin", fixture.branch)
    git(wt, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    git(wt, "fetch", "-q", "origin")
    push_from(other, fixture, {"late/epic.md": EPIC})  # pushed, never fetched here
    before = _state(root, wt, fixture.remote)
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.unread is None and got.charts is not None
    assert sorted(got.charts.charts) == ["demo", "done"]
    assert got.charts.closed == {"done"}
    assert sorted(got.charts.unread) == ["bad"]
    assert got.committed_at == _tip_date(wt, f"origin/{fixture.branch}")
    assert _state(root, wt, fixture.remote) == before


def test_a_repo_with_no_clone_says_so(tmp_path: Path) -> None:
    root, _ = _landed_repo(tmp_path)
    got = charts.read_charts(_facts(REPO, OTHER), {REPO: root})
    assert got[REPO].charts is not None
    assert got[OTHER].charts is None and "no clone" in (got[OTHER].unread or "")


def test_a_missing_ref_says_why(tmp_path: Path) -> None:
    root = git_repo(tmp_path / "work")
    write_epic(root, "live", PUBLISHED)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charts")  # committed, never landed: no remote branch
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is None and "fetched" in (got.unread or "")


def test_a_quiet_branch_that_is_gone_says_why(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    commit_placement(fixture, {paths.epic_write_root(fixture.root) / EPIC_REL: EPIC})
    git(fixture.root, "update-ref", "-d", f"refs/remotes/origin/{fixture.branch}")
    got = charts.read_charts(_facts(REPO), {REPO: fixture.root})[REPO]
    assert got.charts is None and "names no commit" in (got.unread or "")


def test_a_git_failure_says_why(tmp_path: Path) -> None:
    root, _ = _landed_repo(tmp_path)
    tip = git(root, "rev-parse", "origin/main").strip()
    obj = root / ".git" / "objects" / tip[:2] / tip[2:]
    obj.chmod(0o644)
    obj.write_bytes(b"not an object")
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is None and "failed" in (got.unread or "")


def test_a_second_read_at_the_same_tip_reads_no_chart_and_a_moved_tip_reads_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, bare = _landed_repo(tmp_path)
    reads: list[Path] = []
    real = charts.landed
    monkeypatch.setattr(charts, "landed", lambda r, v, **kw: reads.append(r) or real(r, v, **kw))
    first = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    again = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert len(reads) == 1 and again == first
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(bare), str(other))
    write_epic(other, "next", EPIC)
    git(other, "add", "-A")
    git(other, "-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "next")
    git(other, "push", "-q", "origin", "HEAD:main")
    git(root, "fetch", "-q", "origin")
    moved = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert len(reads) == 2 and moved.charts is not None and "next" in moved.charts.charts


@pytest.mark.parametrize(
    ("origin", "read"),
    [
        (f"https://github.com/{REPO}.git", True),
        (f"git@github.com:{OTHER}.git", False),
    ],
)
def test_a_hand_run_command_reads_the_clone_it_runs_in_only_for_a_scope_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, origin: str, read: bool
) -> None:
    root, _ = _landed_repo(tmp_path, origin)
    monkeypatch.chdir(root)
    got = charts.read_charts(_facts(REPO), None)[REPO]
    assert (got.charts is not None) is read
    if not read:
        assert "no clone" in (got.unread or "")


def test_a_hand_run_command_outside_a_clone_reads_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    got = charts.read_charts(_facts(REPO), None)[REPO]
    assert got.charts is None and "no clone" in (got.unread or "")


def test_reading_fetches_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, _ = _landed_repo(tmp_path)
    calls: list[list[str]] = []
    real = subprocess.run

    def run(args, *a, **kw):  # type: ignore[no-untyped-def]
        if isinstance(args, list | tuple):
            calls.append([str(x) for x in args])
        return real(args, *a, **kw)

    monkeypatch.setattr(subprocess, "run", run)
    charts.read_charts(_facts(REPO), {REPO: root})
    assert not [c for c in calls if "fetch" in c or "push" in c], calls


def _quiet_with_chart(tmp_path: Path):  # type: ignore[no-untyped-def]
    fixture = placed(paths.QUIET, tmp_path)
    epic_root = paths.epic_write_root(fixture.root)
    commit_placement(fixture, {epic_root / EPIC_REL: PUBLISHED})
    return fixture, epic_root / "demo" / "closed.yaml"


def test_an_uncommitted_closed_record_is_not_landed(tmp_path: Path) -> None:
    fixture, record = _quiet_with_chart(tmp_path)
    record.write_text("- epic: demo\n  closed: '2026-12-01'\n")
    got = charts.read_charts(_facts(REPO), {REPO: fixture.root})[REPO]
    assert got.charts is not None and got.charts.closed == frozenset()
    record.unlink()
    charts.forget()
    assert charts.read_charts(_facts(REPO), {REPO: fixture.root})[REPO].charts.closed == set()  # type: ignore[union-attr]


def test_an_undecodable_worktree_file_reads_no_less(tmp_path: Path) -> None:
    fixture, record = _quiet_with_chart(tmp_path)
    record.write_bytes(b"- epic: demo\n  closed: '\xff'\n")
    got = charts.read_charts(_facts(REPO, OTHER), {REPO: fixture.root})
    assert got[REPO].charts is not None and "demo" in got[REPO].charts.charts


def test_a_clone_that_is_not_there_says_so(tmp_path: Path) -> None:
    got = charts.read_charts(_facts(REPO), {REPO: tmp_path / "gone"})[REPO]
    assert (
        got.charts is None and "gone" in (got.unread or "") and "fetched" not in (got.unread or "")
    )


def test_a_directory_that_is_no_clone_gives_gits_reason(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    got = charts.read_charts(_facts(REPO), {REPO: plain})[REPO]
    assert got.charts is None and "no remote, or none fetched" not in (got.unread or "")
    assert got.unread
