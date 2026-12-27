"""A sandbox clone with `fr` and `main` and the push log of `fr` as the forge would record it,
for the tests of where a release reads each PR's change fragment (spec
2026-12-batch-release-fragment-pin)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from fr.ghclient import HeadChange
from fr.placement.pushlog import PushLog
from fr.release_fragments import RepoGit

ZERO = "0" * 40
BOT = "github-actions[bot]"


def run_git(repo: Path, *args: str, when: str | None = None, who: str | None = None) -> str:
    env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else {}
    if who:
        env |= {"GIT_AUTHOR_NAME": who, "GIT_COMMITTER_NAME": who}
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo, capture_output=True, text=True, check=True, env={**os.environ, **env},
    )  # fmt: skip
    return done.stdout.strip()


class Sandbox:
    """A clone with `fr` and `main`, and the moves of `fr` (newest first)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        run_git(root, "init", "-q", "-b", "main")
        run_git(root, "config", "user.email", "t@example.com")
        run_git(root, "config", "user.name", "t")
        run_git(root, "commit", "-q", "--allow-empty", "-m", "root", when="2026-12-01T00:00:00Z")
        self.moves: list[HeadChange] = []

    def fr(self, pushed: str, files: dict[str, str | None] | None = None, dated: str = "") -> str:
        """A commit on `fr` pushed at *pushed*, its committer date *dated* (else the same);
        a file given None is removed."""
        if run_git(self.root, "branch", "--list", "fr"):
            run_git(self.root, "checkout", "-q", "fr")
        else:
            run_git(self.root, "checkout", "-q", "--orphan", "fr")
        for rel, text in (files or {"log": pushed}).items():
            path = self.root / rel
            if text is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        run_git(self.root, "add", "-A")
        run_git(self.root, "commit", "-q", "--allow-empty", "-m", "fr", when=dated or pushed)
        sha = run_git(self.root, "rev-parse", "HEAD")
        before = self.moves[0].after if self.moves else ZERO
        self.moves.insert(0, HeadChange(pushed, before, sha, False))
        run_git(self.root, "checkout", "-q", "main")
        return sha

    def main(self, subject: str, body: str = "", *, bot: bool = False) -> str:
        message = subject + (f"\n\n{body}" if body else "")
        run_git(self.root, "commit", "-q", "--allow-empty", "-m", message,
                who=BOT if bot else None)  # fmt: skip
        return run_git(self.root, "rev-parse", "HEAD")

    def log(self) -> PushLog:
        return PushLog(list(self.moves))

    def git(self) -> RepoGit:
        return RepoGit(self.root, "main")

    def pages(self, per_page: int = 2) -> list[dict[str, Any]]:
        """The moves as raw pages of the forge's activity log, newest first."""
        entries = [
            {"id": i, "timestamp": m.at, "before": m.before, "after": m.after,
             "ref": "refs/heads/fr",
             "activity_type": "branch_creation" if m.before == ZERO else "push"}
            for i, m in enumerate(self.moves)
        ]  # fmt: skip
        chunks = [entries[i : i + per_page] for i in range(0, len(entries), per_page)]
        return [
            {"entries": chunk, "next": f"c{n + 1}" if n + 1 < len(chunks) else None}
            for n, chunk in enumerate(chunks)
        ]


def merged(number: int, at: str, head: str = "feat/a", **extra: Any) -> dict[str, Any]:
    return {"number": number, "headRefName": head, "isCrossRepository": False,
            "mergedAt": at, **extra}  # fmt: skip


FRAG = "schema_version: 1\nbump: {bump}\nsummary: {summary}\n"


def feature(branch: str, fork: str | None = None) -> str:
    from fr.artifacts.feature_kind import FeatureFile, render_feature

    return render_feature(FeatureFile(fr_schema=1, branch=branch, fork=fork))


def fragment(bump: str = "patch", summary: str = "s") -> str:
    return FRAG.format(bump=bump, summary=summary)
