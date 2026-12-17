"""`fr.triage.release_facts`: what the release facts read from git (spec
2026-12-09-gates-and-queue R35a, R56)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.triage.gitseam import Checkout
from fr.triage.release_facts import logged_prs


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()  # fmt: skip


def _commit(clone: Path, name: str, subject: str, author: str = "dev") -> None:
    (clone / name).write_text(subject + "\n")
    _git(clone, "add", "-A")
    _git(clone, "-c", f"user.name={author}", "-c", "user.email=a@example.invalid",
         "commit", "-q", "-m", subject)  # fmt: skip


def test_a_commit_is_never_dropped_by_its_author_or_subject(tmp_path: Path) -> None:
    """Security review p9 (MEDIUM): a PR's landing named like the release bot, or titled like a
    release, still counts. Dropping it by name or subject hid a gated PR from release gating."""
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "init", "-q", "-b", "main", str(clone))
    _git(clone, "remote", "add", "origin", str(origin))
    _commit(clone, "seed", "seed")
    _commit(clone, "a", "Merge pull request #7 from fork/topic", author="github-actions[bot]")
    _commit(clone, "b", "release: v1.2.0 (#8)")
    _commit(clone, "c", "feat: plain (#9)")
    _commit(clone, "d", "release: v1.2.1")  # a release commit names no PR: nothing to count
    _git(clone, "push", "-q", "origin", "main")
    _git(clone, "fetch", "-q", "origin")
    assert set(logged_prs(Checkout(clone), None, "main")) == {7, 8, 9}
