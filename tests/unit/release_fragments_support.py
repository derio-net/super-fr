"""A sandbox clone with `fr` and `main` and the push log of `fr` as the forge would record it,
for the tests of where a release reads each PR's change fragment (spec
2026-12-batch-release-fragment-pin)."""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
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

    def main(self, subject: str, body: str = "", *, bot: bool = False, when: str = "") -> str:
        message = subject + (f"\n\n{body}" if body else "")
        run_git(self.root, "commit", "-q", "--allow-empty", "-m", message, when=when or None,
                who=BOT if bot else None)  # fmt: skip
        return run_git(self.root, "rev-parse", "HEAD")

    def release(
        self, version: str, fr_commit: str, landed: list[int] | None, *, when: str = ""
    ) -> str:
        """The queue's release commit of the slot that held the PRs *landed* (none: a release-only
        train's), or with None one made by a release program that does not record them."""
        record = {"previous": run_git(self.root, "rev-parse", "HEAD"), "only": landed == []}
        said = " ".join(f"#{n}" for n in landed or []) or "none"
        trailer = "" if landed is None else f"landed: {said}\n"
        body = f"fr-commit: {fr_commit}\n{trailer}last-final: v1.0.0\nwaited: none\n" + (
            "fr-queue-v1: " + json.dumps(record, separators=(",", ":"))
        )
        return self.main(f"release: v{version}", body, bot=True, when=when)

    def log(self) -> PushLog:
        return PushLog(list(self.moves))

    def git(self) -> RepoGit:
        return RepoGit(self.root, "main")

    def pages(self, per_page: int = 2) -> list[dict[str, Any]]:
        """The moves as raw pages of the forge's activity log, newest first."""
        chunks = activity_chunks(self.moves, per_page)
        return [
            {"entries": chunk, "next": f"c{n + 1}" if n + 1 < len(chunks) else None}
            for n, chunk in enumerate(chunks)
        ]


def activity_chunks(moves: list[HeadChange], per_page: int = 2) -> list[list[dict[str, Any]]]:
    """*moves* (newest first) as the entries of the forge's activity log, *per_page* a page."""
    entries = [
        {"id": i, "timestamp": m.at, "before": m.before, "after": m.after,
         "ref": "refs/heads/fr", "activity_type": "branch_creation" if m.before == ZERO else "push"}
        for i, m in enumerate(moves)
    ]  # fmt: skip
    return [entries[i : i + per_page] for i in range(0, len(entries), per_page)]


def gh_reads(
    moves: list[HeadChange], earlier: dict[str, list[dict[str, Any]]]
) -> Callable[[list[str]], subprocess.CompletedProcess[str]]:
    """`gh` as the check before the tag reads it: `fr`'s activity log, paged by its Link
    cursor, and the PRs merged from each head."""
    chunks = activity_chunks(moves)

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        if args[:2] == ["api", "-i"]:
            route = args[-1]
            index = int(route.rsplit("after=c", 1)[1]) if "after=c" in route else 0
            link = (f'Link: <https://api.github.com/x?after=c{index + 1}>; rel="next"\r\n'
                    if index + 1 < len(chunks) else "")  # fmt: skip
            out = f"HTTP/2.0 200 OK\r\n{link}\r\n{json.dumps(chunks[index])}"
            return subprocess.CompletedProcess(args, 0, out, "")
        if args[:2] == ["pr", "list"] and "--head" in args:
            head = args[args.index("--head") + 1]
            return subprocess.CompletedProcess(args, 0, json.dumps(earlier.get(head, [])), "")
        return subprocess.CompletedProcess(args, 0, "[]", "")

    return read


def place_in_process(repo: Path, path: Path) -> list[dict[str, Any]]:
    """`fr release fragments --from-json PATH` run in this process, as the script runs it."""
    from fr.cli import app
    from release_program import ReleaseError  # type: ignore[import-not-found]
    from typer.testing import CliRunner

    cwd = Path.cwd()
    os.chdir(repo)
    try:
        result = CliRunner().invoke(app, ["release", "fragments", "--from-json", str(path)])
    finally:
        os.chdir(cwd)
    if result.exit_code != 0:
        raise ReleaseError(f"where fr stood for the merged PRs cannot be told: {result.output}")
    prs: list[dict[str, Any]] = json.loads(result.stdout)["prs"]
    return prs


def merged(number: int, at: str, head: str = "feat/a", **extra: Any) -> dict[str, Any]:
    return {"number": number, "headRefName": head, "isCrossRepository": False,
            "mergedAt": at, **extra}  # fmt: skip


FRAG = "schema_version: 1\nbump: {bump}\nsummary: {summary}\n"


def feature(branch: str, fork: str | None = None) -> str:
    from fr.artifacts.feature_kind import FeatureFile, render_feature

    return render_feature(FeatureFile(fr_schema=1, branch=branch, fork=fork))


def fragment(bump: str = "patch", summary: str = "s") -> str:
    return FRAG.format(bump=bump, summary=summary)
