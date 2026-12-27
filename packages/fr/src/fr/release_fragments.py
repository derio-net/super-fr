"""Where `fr` stood for each PR a release reads (spec 2026-12-batch-release-fragment-pin R1
to R3, R5).

A release reads a merged PR's change fragment as `fr` stood just before the merge, by the
forge's push log, never by a date written in a commit. `place` puts two keys on each PR's
record: `frCommit`, the commit to read the fragment at (None: `fr` did not exist yet), and
`frPrevious`, where `fr` stood at the previous merge from the same head (absent when there is
none), whose text the fragment must not still have to count. `frPreviousCut` beside it says
that the log does not reach that merge, and `frPrevious` is the oldest commit it knows.
`scripts/changes.py` reads them.

A PR that the forge closed without marking it merged has no merge time from the forge: its
record is dated by its landing commit, whose clock is the driver's, and says so
(`landingDated`). The release that landed it read its fragment at the `fr` commit it recorded,
so it is placed there; which PRs a release landed is what its commit says (`landed: #12 #13`,
written by `scripts/release_program.py`), never the shape of the history: a PR can land with no
release, and the next slot's release then holds it too. The date decides for any other.

The driver (`fr.triage.release_facts`) and the check before the tag (`fr release fragments`)
both call `place`, so they give the same answer for the same history. It imports no command
module, no typer and no console.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from fr.git import GitUnavailableError, git_answer
from fr.placement.pushlog import At, PushLog, Untold
from fr.queue_slot import RELEASE_SUBJECT
from fr.triage.timestamps import parse_aware

RELEASE_BOT = "github-actions[bot]"
"""The release bot's name, as `scripts/release_program.py`'s `BOT_NAME`."""
_FR_COMMIT = re.compile(r"^fr-commit: (\S+)\s*$", re.MULTILINE)
_LANDED = re.compile(r"^landed: (none|#\d+(?: #\d+)*)$", re.MULTILINE)
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
WAY_OUT = (
    "a final tag set by hand on a later commit of the default branch ends the release's need "
    "to read back this far"
)


class PlaceError(Exception):
    """Where `fr` stood for a PR cannot be told: the release is not made and the check does
    not tag. The message names the PR and why; *cause*, when given, is why in words that do not
    change from read to read."""

    def __init__(self, number: object, why: str, cause: str = "") -> None:
        super().__init__(f"PR #{number}: {why}")
        self.number = number
        self.cause = cause


class FirstRelease(NamedTuple):
    """The first release commit that holds a PR's landing."""

    fr_commit: str
    landed: frozenset[int]
    """The PRs of its slot, as it says itself; none for one made before it did."""


class ReleaseGit(Protocol):
    """The git reads `place` needs of one clone."""

    def is_ancestor(self, older: str, newer: str) -> bool: ...

    def first_release(self, landing: str) -> FirstRelease | None: ...


class RepoGit:
    """`ReleaseGit` over the clone at *root*, whose default branch's tip is *tip*."""

    def __init__(self, root: Path, tip: str) -> None:
        self.root = root
        self.tip = tip
        self._firsts: dict[str, FirstRelease | None] = {}

    def _run(self, *args: str) -> Any:
        try:
            return git_answer(self.root, *args)
        except GitUnavailableError as exc:
            raise PlaceGitError(f"git could not run: {exc}") from exc

    def is_ancestor(self, older: str, newer: str) -> bool:
        done = self._run("merge-base", "--is-ancestor", older, newer)
        if done.returncode not in (0, 1):
            raise PlaceGitError(
                f"git cannot tell whether {older[:12]} is before {newer[:12]}: "
                f"{done.stderr.strip()}"
            )
        return bool(done.returncode == 0)

    def first_release(self, landing: str) -> FirstRelease | None:
        """The first release commit on the default branch's first-parent line that holds
        *landing*; None when none holds it yet, or it records no `fr-commit:`."""
        if landing not in self._firsts:
            done = self._run(
                "log", "-z", "--first-parent", "--ancestry-path", "--reverse",
                "--format=%an%x01%cn%x01%B", f"{landing}..{self.tip}",
            )  # fmt: skip
            if done.returncode != 0:
                raise PlaceGitError(
                    f"git cannot read the release commits after {landing[:12]}: "
                    f"{done.stderr.strip()}"
                )
            self._firsts[landing] = _first_of(done.stdout.split("\0"))
        return self._firsts[landing]


class PlaceGitError(Exception):
    """git could not answer a read `place` needs."""


def _first_of(commits: Sequence[str]) -> FirstRelease | None:
    for commit in commits:
        author, _, rest = commit.partition("\x01")
        committer, _, body = rest.partition("\x01")
        subject = body.split("\n", 1)[0].strip()
        if author == committer == RELEASE_BOT and RELEASE_SUBJECT.fullmatch(subject):
            found = _FR_COMMIT.search(body)
            said = found.group(1) if found else "none"
            return None if said == "none" else FirstRelease(said, _landed(body))
    return None


def _landed(body: str) -> frozenset[int]:
    found = _LANDED.findall(body)  # the trailers come last, after the notes
    return frozenset(int(n) for n in re.findall(r"\d+", found[-1])) if found else frozenset()


def head_key(pr: Mapping[str, Any]) -> str | None:
    """The key a merged PR's fragment is filed under, as `scripts/changes.py`'s `head_key`:
    its head branch, `<owner>:<branch>` from a fork, None when the record cannot tell."""
    head = pr.get("headRefName")
    if not isinstance(head, str) or not head:
        return None
    cross = pr.get("isCrossRepository")
    if cross is False:
        return head
    owner = pr.get("headRepositoryOwner")
    login = owner.get("login") if isinstance(owner, Mapping) else None
    if cross is True and isinstance(login, str) and _OWNER.fullmatch(login):
        return f"{login}:{head}"
    return None


def place(
    prs: Sequence[Mapping[str, Any]],
    earlier: Mapping[str, Sequence[Mapping[str, Any]]],
    cap: str,
    log: PushLog,
    git: ReleaseGit,
    *,
    unlanded: Collection[int] = (),
) -> list[dict[str, Any]]:
    """Each of *prs* with `frCommit` and, when an earlier PR merged from its head (*earlier*:
    head branch -> the PRs merged from it), `frPrevious`. *cap* is the release's `fr` commit:
    no fragment is read later than it, nor later than the `fr-commit:` of the first release
    commit that holds the PR's `landing`; one marked `landingDated` is read at that commit
    when the release says it landed the PR.
    The PRs in *unlanded* (a slot's own) are read at *cap*. Raises `PlaceError` naming the PR
    when where `fr` stood cannot be told, and `PlaceGitError` when git cannot answer."""
    out: list[dict[str, Any]] = []
    for pr in prs:
        number = pr.get("number")
        record = dict(pr)
        commit = cap if number in unlanded else _commit(pr, cap, log, git)
        record["frCommit"] = commit
        if commit is not None:
            limited = number not in unlanded
            previous = _previous(pr, prs, earlier, cap, log, git, limited=limited)
            if previous is not None:
                record["frPrevious"] = previous.commit
                if previous.cut:
                    record["frPreviousCut"] = True
        out.append(record)
    return out


def _commit(pr: Mapping[str, Any], cap: str, log: PushLog, git: ReleaseGit) -> str | None:
    number = pr.get("number")
    read = _read_by_its_release(pr, git)
    if read is not None:
        return _capped(number, At(read), cap, "the release's", git)
    merged = pr.get("mergedAt")
    got = log.before(merged if isinstance(merged, str) else None)
    if isinstance(got, Untold):
        if got.absent:
            return None
        why = f"where fr stood at its merge cannot be told: {got.why}"
        raise PlaceError(number, f"{why}; {WAY_OUT}" if got.oldest else why, got.cause)
    commit = _capped(number, got, cap, "the release's", git)
    first = _first_release(pr, git)
    if first is not None:
        commit = _capped(number, At(commit), first.fr_commit, "its first release's", git)
    return commit


def _first_release(pr: Mapping[str, Any], git: ReleaseGit) -> FirstRelease | None:
    landing = pr.get("landing")
    return git.first_release(landing) if isinstance(landing, str) and landing else None


def _read_by_its_release(pr: Mapping[str, Any], git: ReleaseGit) -> str | None:
    """The `fr` commit the release that landed *pr* read its fragment at, for a PR dated by its
    landing commit; None for any other, and when no release says it landed *pr*."""
    if pr.get("landingDated") is not True:
        return None
    first = _first_release(pr, git)
    return first.fr_commit if first is not None and pr.get("number") in first.landed else None


def _capped(number: object, got: At, cap: str, whose: str, git: ReleaseGit) -> str:
    """*got* limited to *cap*: *cap* when *got* is after it, *got* when it is before, unless
    it is the log's newest move (a later push may then be missing from the log)."""
    if got.commit == cap or git.is_ancestor(cap, got.commit):
        return cap
    if not git.is_ancestor(got.commit, cap):
        raise PlaceError(
            number, f"fr stood at {got.commit[:12]} at its merge, and {whose} fr commit "
            f"{cap[:12]} is on no one line with it"
        )  # fmt: skip
    if got.newest:
        raise PlaceError(
            number, f"the push log's newest move is {got.commit[:12]}, before {whose} fr "
            f"commit {cap[:12]}: a later push may be missing from the log"
        )  # fmt: skip
    return got.commit


class Previous(NamedTuple):
    """Where `fr` stood at the previous merge from a head: its *commit*, None when `fr` did not
    exist yet; *cut*: the log does not reach that merge, and this is the oldest it knows."""

    commit: str | None
    cut: bool = False


def _previous(
    pr: Mapping[str, Any],
    prs: Sequence[Mapping[str, Any]],
    earlier: Mapping[str, Sequence[Mapping[str, Any]]],
    cap: str,
    log: PushLog,
    git: ReleaseGit,
    *,
    limited: bool,
) -> Previous | None:
    """Where `fr` stood at the previous merge from *pr*'s head; None when there was no such
    merge. A log whose newest move is before *cap* may miss a
    later push, and is refused as `_capped` refuses it. *limited*: only merges before *pr*'s
    count (a slot's PR has not merged, so every earlier one does). Which of two merges is the
    earlier is `_merged_before`'s."""
    key = head_key(pr)
    if key is None:
        return None
    head = str(pr["headRefName"])
    if head not in earlier:
        raise PlaceError(pr.get("number"), f"the PRs merged from {head!r} before were not read")
    limit = parse_aware(str(pr.get("mergedAt") or "")) if limited else None
    if limited and limit is None:
        raise PlaceError(pr.get("number"), f"its merge time {pr.get('mergedAt')!r} cannot be read")
    # a PR that both name is taken from *prs*, whose record holds its landing commit
    merges = {other.get("number"): (when, other)
              for when, other in _merges(key, [*earlier[head], *prs])}  # fmt: skip
    merges.pop(pr.get("number"), None)  # a commit whose subject names an open PR lists it too
    newest: tuple[datetime, Mapping[str, Any]] | None = None
    for merge in sorted(merges.values(), key=lambda m: (m[0], str(m[1].get("number")))):
        if limit is not None and not _merged_before(merge, (limit, pr), git):
            continue
        if newest is None or not _merged_before(merge, newest, git):
            newest = merge
    if newest is None:
        return None
    read = _read_by_its_release(newest[1], git)
    if read is not None:
        return Previous(read)
    got = log.before(str(newest[1]["mergedAt"]))
    if isinstance(got, At):
        if got.newest and got.commit != cap and not git.is_ancestor(cap, got.commit):
            raise PlaceError(
                pr.get("number"), f"the push log's newest move at the previous merge from {key} "
                f"is {got.commit[:12]}, before the release's fr commit {cap[:12]}: a later push "
                "may be missing from the log"
            )  # fmt: skip
        return Previous(got.commit)
    if got.absent:
        return Previous(None)
    if got.oldest:
        return Previous(got.oldest, cut=True)
    raise PlaceError(
        pr.get("number"), f"where fr stood at the previous merge from {key} cannot be told: "
        f"{got.why}", got.cause
    )  # fmt: skip


def _merged_before(
    one: tuple[datetime, Mapping[str, Any]],
    other: tuple[datetime, Mapping[str, Any]],
    git: ReleaseGit,
) -> bool:
    """Whether *one* (its merge time, its record) merged before *other*: by the order of their
    landing commits on the default branch when both are known, for the forge dates one PR and
    the driver's clock another; else by the times."""
    first, second = one[1].get("landing"), other[1].get("landing")
    if isinstance(first, str) and isinstance(second, str) and first and second != first and second:
        return git.is_ancestor(first, second)
    return one[0] < other[0]


def _merges(
    key: str, prs: Sequence[Mapping[str, Any]]
) -> Iterator[tuple[datetime, Mapping[str, Any]]]:
    for other in prs:
        stamp = other.get("mergedAt")
        when = parse_aware(stamp) if isinstance(stamp, str) else None
        if when is not None and head_key(other) == key:
            yield when, other
