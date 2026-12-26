"""A forge and a driver over sandbox repositories, for the driver's real landing reads (spec
2026-12-batch-landing-evidence R5, R8): `SandboxForge` answers `pr_view` from what it is told
and `branch_moves` from a sandbox branch's own commits, pushed one a minute from 10:00;
`LandingDriver` is the driver surface `LandingMixin`, `SnapshotMixin._gated_rows` and
`triage_drive_loose._read` read."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fr.ghclient import HeadChange
from fr.triage.batch import save_baselines
from fr.triage.model import Facts, GatedUnread, Issue, PullRequest
from fr.triage.wave_driver_landing import LandingMixin
from fr.triage.wave_driver_snapshot import SnapshotMixin

from tests.unit.settings_repo import git

ZERO = "0" * 40


def stamp(minute: int) -> str:
    return f"2026-12-20T10:{minute:02d}:00Z"


def pushes(root: Path, ref: str) -> list[str]:
    """The first-parent commits of *ref* in *root*, oldest first."""
    return git(root, "rev-list", "--first-parent", "--reverse", ref).split()


def log_of(commits: list[str]) -> list[HeadChange]:
    """A push log of *commits* pushed one a minute from 10:00, newest first."""
    befores = [ZERO, *commits[:-1]]
    return [
        HeadChange(stamp(n), before, after, False)
        for n, (before, after) in enumerate(zip(befores, commits, strict=True))
    ][::-1]


def merged_after(root: Path, ref: str) -> str:
    """A merge time half a minute after the last push of *ref* so far."""
    return stamp(len(pushes(root, ref)) - 1).replace(":00Z", ":30Z")


class SandboxForge:
    """`pr_view` answers *views* (an exception there is raised); `branch_moves` reads *ref* of
    the repository at *log_root*. Every call is recorded."""

    def __init__(self, log_root: Path, ref: str, views: dict[int, Any]) -> None:
        self.log_root, self.ref, self.views = log_root, ref, views
        self.calls: list[tuple[Any, ...]] = []

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.calls.append(("pr_view", repo, number))
        view = self.views[number]
        if isinstance(view, Exception):
            raise view
        return dict(view)

    def branch_moves(self, repo: str, branch: str) -> Iterator[HeadChange]:
        self.calls.append(("branch_moves", repo, branch))
        yield from log_of(pushes(self.log_root, self.ref))

    def asked(self, kind: str) -> list[tuple[Any, ...]]:
        return [c for c in self.calls if c[0] == kind]


class LandingDriver(LandingMixin, SnapshotMixin):
    """One pass of a driver over the clone *checkout* and the forge *forge*."""

    named = False

    def __init__(self, checkout: Any, forge: SandboxForge, target: Path) -> None:
        self._push_logs: dict[Any, Any] = {}
        self._found_baselines: dict[Any, Any] = {}
        self._merged_prs: dict[Any, Any] = {}
        self._unread: dict[str, str] = {}
        self._ledger_rows: dict[Any, Any] = {}
        self.checkout_, self.forge, self.target = checkout, forge, target
        self.reported: list[str] = []
        self.made: list[str] = []
        self.ports: Any = SimpleNamespace(make_client=self._made, save_baselines=save_baselines)

    def _made(self, url: str) -> SandboxForge:
        self.made.append(url)
        return self.forge

    def client(self, facts: Any, repo: str) -> Any:
        return self.forge

    def _fetched_reader(self, repo: str) -> Any:
        return self.checkout_

    def path_of(self, repo: str) -> Path:
        return Path(self.checkout_.path)

    def _report_once(self, key: str, message: str) -> bool:
        self.reported.append(message)
        return True


def merged_pr(
    number: int,
    branch: str,
    merged_at: str | None,
    repo: str = "t/t",
    labels: list[str] | None = None,
) -> PullRequest:
    return PullRequest(repo=repo, number=number, title="t", state="MERGED", is_draft=False,
                       url=f"https://github.com/{repo}/pull/{number}", head_ref=branch,
                       merged_at=merged_at, labels=["gate:tester"] if labels is None else labels,
                       cross_repo=False)  # fmt: skip


def facts_of(
    *gated: PullRequest,
    unread: tuple[str, ...] = (),
    linked: tuple[PullRequest, ...] = (),
    judged: tuple[PullRequest, ...] = (),
) -> Facts:
    """Facts as collect files them: the gate-labelled merged PRs *gated*, the same PRs (or
    others) as an issue's links (*linked*, which collect files with no labels) and as a
    judgement's (*judged*), both filed first, and the repos whose gated lists were not read."""
    issues = [
        Issue(repo=p.repo, number=1000 + n, title="t", state="open", url="u", prs=[p])
        for n, p in enumerate(linked)
    ]
    return Facts(
        scope="t/t", kind="repo", collected_at="2026-12-20T00:00:00Z", repos=["t/t"],
        issues=issues, judged_prs=list(judged), gated_prs=list(gated),
        gated_unread=[GatedUnread(repo=r, why="cut") for r in unread],
    )  # fmt: skip
