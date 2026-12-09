"""No archive moves an epic or its journal (spec 2026-12-09-epics-off-repo R10; plan phase 1,
task 7), reproducing #1957 on a real git repository under `repo`: a feature branch that
added a journal entry to a live epic's journal and edited the epic had both moved below
`implemented/` by `fr archive --branch`."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts import paths
from fr.closeout import branch_artifacts
from fr.triage.gitseam import Worktree

SPEC = f"{paths.KIND_DIRS['spec']}/2026-10-01-x-design.md"
PLAN = f"{paths.KIND_DIRS['plan']}/2026-10-01-x"
PLAN_JOURNAL = f"{paths.KIND_DIRS['journal-plans']}/2026-10-01-x.md"
EPIC = f"{paths.KIND_DIRS['epic']}/demo.md"
EPIC_JOURNAL = f"{paths.KIND_DIRS['journal-epics']}/demo.md"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _merged_branch(tmp_path: Path) -> Path:
    bare = tmp_path / "origin.git"
    _git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(bare))
    work = tmp_path / "work"
    _git(tmp_path, "clone", "--quiet", str(bare), str(work))
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(work, "config", k, v)
    _git(work, "checkout", "--quiet", "-b", "main")
    for rel, text in ((EPIC, "epic\n"), (EPIC_JOURNAL, "journal\n")):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    _git(work, "add", "--all")
    _git(work, "commit", "--quiet", "-m", "seed: a live epic")
    _git(work, "push", "--quiet", "origin", "main")
    _git(work, "checkout", "--quiet", "-b", "feat/x")
    files = {
        SPEC: "spec\n",
        f"{PLAN}/_meta.yaml": "p\n",
        PLAN_JOURNAL: "j\n",
        EPIC: "epic, edited\n",
        EPIC_JOURNAL: "journal\nan entry\n",
    }
    for rel, text in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    _git(work, "add", "--all")
    _git(work, "commit", "--quiet", "-m", "feature")
    _git(work, "push", "--quiet", "origin", "feat/x")
    _git(work, "checkout", "--quiet", "main")
    _git(work, "merge", "--quiet", "--no-ff", "-m", "merge", "feat/x")
    _git(work, "push", "--quiet", "origin", "main")
    return work


def test_branch_artifacts_never_yields_an_epic_or_its_journal(tmp_path: Path) -> None:
    work = _merged_branch(tmp_path)
    found = {a.path.as_posix() for a in branch_artifacts(work, [SPEC, EPIC, EPIC_JOURNAL])}
    assert found == {SPEC}


def test_the_archive_moves_the_feature_and_leaves_the_epic_live(tmp_path: Path) -> None:
    work = _merged_branch(tmp_path)
    moves = Worktree(work).archive_moves("feat/x", "origin/main")
    assert moves is not None and sorted(moves) == sorted([PLAN_JOURNAL, PLAN, SPEC])
    assert (work / EPIC).is_file() and (work / EPIC_JOURNAL).is_file()
