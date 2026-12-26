"""The commit a merged PR landed with, its landing baseline (spec 2026-12-batch-landing-evidence
R3-R6, R10).

Under quiet and stealth it is the placement branch's commit when the PR merged, which the forge's
push log of that branch tells (`fr.placement.pushlog`); under `repo` it is the PR's merge commit
on the default branch. The driver keeps what it found in `judgements.yaml` (`BaselineRecord`), so
a PR's commit is told once, while the log still reaches back to it; a kept record is checked
again each time it is used. What cannot be told is `Unknown`, and the gate stays with its walker.

Pure of the CLI: no `typer`, no `fr.commands`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

from fr.artifacts import paths
from fr.artifacts.layout import repo_rel
from fr.artifacts.view import ArtifactView
from fr.ghclient import HeadChange, UnsupportedForgeOperation
from fr.placement.pushlog import At, PushLog, PushLogReadError
from fr.settings import SettingsError
from fr.triage.gitseam import Checkout, repo_of_url
from fr.triage.model import BaselineRecord
from fr.triage.timestamps import parse_aware

RETIRED_MATRIX = repo_rel("acceptance", "matrix.yaml")
"""The single acceptance matrix file of before the fragments: a ledger no longer reads it."""


class LandedPr(NamedTuple):
    """What the forge says of one merged PR: its head branch, its merged head and merge commit
    (`pr_view`), and its merge time (`mergedAt`, as `collect` read it; None when unread)."""

    repo: str
    number: int
    branch: str
    head: str
    merge_commit: str
    merged_at: str | None


@dataclass(frozen=True)
class Baseline:
    """A merged PR's landing baseline: the record of where its run was read."""

    record: BaselineRecord
    branch: str = ""
    """The PR's head branch as the forge names it now, which its run cursor names: never kept."""

    @property
    def commit(self) -> str:
        assert self.record.commit is not None  # a record with a reason is never a baseline
        return self.record.commit

    @property
    def feature(self) -> str | None:
        """The feature that owned the branch at the commit, by its id there (None under
        `repo`)."""
        return self.record.feature


@dataclass(frozen=True)
class Unknown:
    """Why a merged PR's baseline cannot be told. *record* is the record to keep when no later
    read can tell it either; None when one may, or when a record is kept already."""

    why: str
    record: BaselineRecord | None = None
    runs: tuple[str, ...] = ()
    """The runs on the branch, when more than one could be the PR's (`fr gate pass --run`)."""
    by_hand: bool = True
    """Whether `fr gate pass` may pass its gates here (stealth: the walker alone)."""


class Cannot(NamedTuple):
    """Why a fact of a commit cannot be told; *final* when no later read can tell it."""

    why: str
    final: bool
    runs: tuple[str, ...] = ()


def log_source(view: ArtifactView) -> tuple[str | None, str]:
    """`(remote, branch)`: the repository whose push log tells where *view*'s placement branch
    was, and that branch. The remote is None under quiet (the product's own repository, `fr`),
    and the tracking repository's `origin` under stealth."""
    from fr.placement import stealth

    branch = (view.ref or "").removeprefix("refs/remotes/origin/")
    return (stealth.origin_url(view.repo) if view.placement == paths.STEALTH else None), branch


def forge_url(remote: str) -> str | None:
    """`https://<host>/<owner>/<name>` of a remote URL (https, ssh or scp-like), as a forge
    client is made for; None for a local path."""
    slug = repo_of_url(remote)
    if slug is None:
        return None
    host = urlsplit(remote).hostname if "://" in remote else remote.split("@", 1)[-1].split(":")[0]
    return f"https://{host}/{slug}" if host else None


def push_log(read: Callable[[], Iterator[HeadChange]]) -> PushLog:
    """The push log *read* answers, every failure of the forge a reason that may pass."""
    from fr.hostclient import FORGE_ERRORS

    def moves() -> Iterator[HeadChange]:
        try:
            yield from read()
        except UnsupportedForgeOperation as exc:
            raise PushLogReadError(f"the forge keeps no push log: {exc}") from exc
        except FORGE_ERRORS as exc:
            raise PushLogReadError(str(exc)) from exc
        except (OSError, ValueError) as exc:
            raise PushLogReadError(str(exc)) from exc

    return PushLog(moves())


def _git_ok(root: Path, *args: str) -> bool:
    from fr.git import GitUnavailableError, git_answer

    try:
        return git_answer(root, *args).returncode == 0
    except GitUnavailableError:
        return False


def _names_pr(recorded: object, repo: str, number: int) -> bool:
    want = f"/{repo}/pull/{number}".lower()
    return isinstance(recorded, str) and recorded.rstrip("/").lower().endswith(want)


def landed_run(docs: Iterable[object], branch: str, repo: str, number: int) -> str | Cannot:
    """The run that delivered PR *repo*#*number*, among the run cursors *docs* (parsed, live
    and archived): the one whose cursor records this PR, in its `pr` or in what a step emitted
    as `pr`; when none does, the only run on *branch*, if it records no other PR. Anything else
    cannot be told (final: the cursors are read at a commit, which never changes)."""
    from fr.artifacts.emitted import emitted_in

    runs: dict[str, list[object]] = {}
    for doc in docs:
        if isinstance(doc, dict) and doc.get("branch") == branch and doc.get("run"):
            recorded = [p for p in (doc.get("pr"), *emitted_in(doc, "pr")) if p is not None]
            runs.setdefault(str(doc["run"]), []).extend(recorded)
    ours = sorted(r for r, prs in runs.items() if any(_names_pr(p, repo, number) for p in prs))
    if len(ours) == 1:
        return ours[0]
    names = tuple(sorted(runs))
    if ours:
        return Cannot(f"more than one run on branch {branch} records PR #{number}", True, names)
    if len(runs) == 1 and not next(iter(runs.values())):
        return names[0]
    if not runs:
        return Cannot(f"no run cursor names branch {branch}", True)
    return Cannot(
        f"no run on branch {branch} records PR #{number}, and the branch has "
        f"{'another' if len(runs) == 1 else 'more than one'} run",
        True,
        names,
    )


def _read_at(
    checkout: Checkout, view: ArtifactView, pr: LandedPr, commit: str
) -> tuple[str | None, str] | Cannot:
    """`(feature, run)` read at *commit*, or why they cannot be: final when the commit was
    read and holds no answer (it never changes), not when the read itself failed."""
    from fr.triage.errors import TriageError
    from fr.triage.ledger import read_cursors

    try:
        feature = None
        if view.placement != paths.REPO:
            feature = view.feature_of(pr.branch, commit=commit)
            if feature is None:
                return Cannot(f"no feature owned branch {pr.branch} at {commit[:12]}", True)
        docs = [d for _, d in read_cursors(checkout, commit, branch=pr.branch, view=view,
                                           landed=commit)]  # fmt: skip
        retired = view.placement == paths.REPO and (
            view.show("acceptance", "matrix.yaml", branch=pr.branch, commit=commit) is not None
        )
    except (SettingsError, TriageError) as exc:
        return Cannot(f"what was there at {commit[:12]} cannot be read ({exc})", False)
    if retired:
        return Cannot(f"the merge commit {commit[:12]} keeps its rows in {RETIRED_MATRIX}", True)
    run = landed_run(docs, pr.branch, pr.repo, pr.number)
    return run if isinstance(run, Cannot) else (feature, run)


def _held(view: ArtifactView, checkout: Checkout, commit: str) -> str | None:
    """Why *commit* is no baseline here: not in the clone, or no ancestor of the fetched tip
    it is read below; None when it is one."""
    if view.placement == paths.REPO:
        root, tip = checkout.path, f"origin/{checkout.default_branch()}"
        where = "the default branch"
    else:
        try:
            root, tip, where = view.repo, view.tip(), f"the fetched {view.ref}"
        except SettingsError as exc:
            return str(exc)
    if not _git_ok(root, "cat-file", "-e", f"{commit}^{{commit}}"):
        return f"commit {commit[:12]} is not in the clone"
    if not _git_ok(root, "merge-base", "--is-ancestor", commit, tip):
        return f"commit {commit[:12]} is not on {where}"
    return None


def _same_time(one: str, two: str | None) -> bool:
    return parse_aware(one) is not None and parse_aware(one) == parse_aware(two)


def _checked(
    checkout: Checkout, view: ArtifactView, pr: LandedPr, kept: BaselineRecord
) -> Baseline | Unknown:
    """*kept* when it is this PR's and still holds; else why not (the record stays)."""
    for field, mine in (("merged head", kept.head == pr.head),
                        ("merge time", _same_time(kept.merged_at, pr.merged_at)),
                        ("merge commit", kept.merge_commit == pr.merge_commit),
                        ("placement", kept.placement == view.placement)):  # fmt: skip
        if not mine:
            return Unknown(f"the kept baseline of {pr.repo}#{pr.number} names another {field}")
    if kept.commit is None:
        assert kept.reason is not None
        return Unknown(kept.reason, runs=tuple(kept.runs))
    if (why := _held(view, checkout, kept.commit)) is not None:
        return Unknown(f"the kept baseline does not hold: {why}")
    read = _read_at(checkout, view, pr, kept.commit)
    if isinstance(read, Cannot):
        return Unknown(f"the kept baseline does not hold: {read.why}", runs=read.runs)
    if read != (kept.feature, kept.run):
        return Unknown(
            f"the kept baseline names feature {kept.feature} and run {kept.run}, but "
            f"{kept.commit[:12]} holds {read[0]} and {read[1]}"
        )
    return Baseline(kept, pr.branch)


def find_baseline(
    checkout: Checkout,
    view: ArtifactView,
    pr: LandedPr,
    *,
    kept: BaselineRecord | None,
    log: Callable[[], PushLog],
) -> Baseline | Unknown:
    """*pr*'s landing baseline: *kept*, the record the driver keeps for it, when it holds;
    else under `repo` the merge commit, and under quiet and stealth the commit that *log*,
    the push log of `log_source(view)`, says the placement branch was at when the PR merged.
    *log* is asked only when no record is kept."""
    if not pr.head or not pr.merge_commit or not pr.branch:
        return Unknown(
            f"the forge names no merged head, merge commit or head branch of PR #{pr.number}"
        )
    if kept is not None:
        return _checked(checkout, view, pr, kept)
    if pr.merged_at is None:
        return Unknown("the merge time is not known")

    def record(
        commit: str | None,
        feature: str | None = None,
        run: str | None = None,
        reason: str | None = None,
        runs: tuple[str, ...] = (),
    ) -> BaselineRecord:
        return BaselineRecord.model_validate({
            "repo": pr.repo, "pr": pr.number, "head": pr.head, "merge_commit": pr.merge_commit,
            "merged_at": pr.merged_at, "placement": view.placement, "commit": commit,
            "feature": feature, "run": run, "reason": reason, "runs": list(runs),
        })  # fmt: skip

    if view.placement == paths.REPO:
        commit = pr.merge_commit
    else:
        try:
            tip = view.tip()
        except SettingsError as exc:
            return Unknown(str(exc))
        told = log().at(pr.merged_at, tip)
        if not isinstance(told, At):
            return Unknown(told.why, record(None, reason=told.why) if told.final else None)
        commit = told.commit
    if (why := _held(view, checkout, commit)) is not None:
        return Unknown(why)
    read = _read_at(checkout, view, pr, commit)
    if isinstance(read, Cannot):
        kept_reason = record(None, reason=read.why, runs=read.runs) if read.final else None
        return Unknown(read.why, kept_reason, runs=read.runs)
    feature, run = read
    return Baseline(record(commit, feature, run), pr.branch)
