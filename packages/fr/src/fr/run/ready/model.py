"""What the listing answers, and what it knows of a run before it is judged."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Container
from contextlib import AbstractContextManager, ExitStack
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from fr.artifacts import paths
from fr.artifacts.view import ViewUnreachable
from fr.git import GitUnavailableError, git_answer
from fr.placement.live import ForgeHistoryError, LiveFeatures, MergedPrs
from fr.placement.view import PlacementView
from fr.run import tickets
from fr.run.model import RunState, RunStateError
from fr.run.ready.refresh import Refreshed
from fr.run.ticket_source import TicketSource
from fr.settings import SettingsError
from fr.workflow.model import WorkflowError

LOCAL = "refs/heads/"
ORIGIN = "refs/remotes/origin/"
READ_ERRORS = (
    OSError, ValueError, SettingsError, GitUnavailableError, RunStateError, WorkflowError,
    paths.AmbiguousArtifactError,
)  # fmt: skip
"""What a run, a workspace or a tracking branch that cannot be read raises."""


def may_answer_later(why: object) -> bool:
    """Whether *why* comes from a forge, a remote or a git that did not answer: nothing here
    need move for the next read to differ."""
    from fr.config.protection import ProtectionReadError, UncheckedTipError

    unanswered = (
        ForgeHistoryError, ProtectionReadError, UncheckedTipError, GitUnavailableError,
        subprocess.TimeoutExpired,
    )  # fmt: skip
    while isinstance(why, BaseException):
        if isinstance(why, unanswered):
            return True
        why = why.__cause__
    return False


@dataclass(frozen=True)
class Answer:
    ready: bool
    reason: str | None = None


@dataclass(frozen=True)
class Row:
    """One live run: its next ticket (`unit`, the projected decision), whether that can
    start on this host and elsewhere, and why the run is never offered (`withheld`)."""

    run: str
    placement: str
    unit: dict[str, Any]
    here: Answer
    elsewhere: Answer
    withheld: tuple[str, ...] = ()

    @property
    def offered(self) -> bool:
        return not self.withheld and (self.here.ready or self.elsewhere.ready)


@dataclass(frozen=True)
class Unreadable:
    """A run (or a workspace, a record, a branch) that could not be read or judged.
    *transient*: the forge or a remote did not answer, so reading again may answer."""

    run: str
    reason: str
    transient: bool = False


@dataclass(frozen=True)
class Listing:
    rows: tuple[Row, ...]
    delivered: tuple[Row, ...]
    unreadable: tuple[Unreadable, ...]

    @property
    def transient(self) -> bool:
        """Whether this read waited on something that may answer otherwise next time: a forge
        or a remote that did not answer, or a publication of this host left unfinished."""
        return any(u.transient for u in self.unreadable) or any(
            r.unit.get("wake") == tickets.WAKE_PUBLICATION for r in self.rows
        )


@dataclass
class Space:
    """One placement branch outside the product's: quiet's `fr`, or a stealth tracking branch
    of one target. *checkout*: the worktree or clone this host has of it, there or not."""

    view: PlacementView
    checkout: Path

    @cached_property
    def live(self) -> LiveFeatures:
        return LiveFeatures(self.view)

    @cached_property
    def moved(self) -> tuple[frozenset[str], frozenset[str]]:
        """The paths of the branch that changed since this host's checkout and the published
        commit parted: there, and here (committed or not)."""
        if not (self.checkout / ".git").exists():
            return frozenset(), frozenset()
        tip = self.view.tip()
        base = _paths(self.checkout, "merge-base", "HEAD", tip, sep="\n")[0]
        named = ("--name-only", "-z", "--no-renames")
        there = _paths(self.checkout, "log", "--format=", *named, f"HEAD..{tip}")
        here = _paths(self.checkout, "diff", *named, base)
        here += _paths(self.checkout, "ls-files", "-z", "--others", "--exclude-standard")
        return frozenset(there), frozenset(here)

    def parted(self, feature: str) -> tuple[bool, bool]:
        """Whether *feature*'s files changed there, and here."""
        layout, prefix = self.view.layout(), f"{self.view.prefix}/" if self.view.prefix else ""
        dirs = tuple(
            f"{prefix}{layout.name_of(layout.place(part))}/" for part in layout.parts_of(feature)
        )
        there, here = self.moved
        return any(p.startswith(dirs) for p in there), any(p.startswith(dirs) for p in here)


def _paths(root: Path, *args: str, sep: str = "\0") -> list[str]:
    done = git_answer(root, *args, errors="surrogateescape")
    if done.returncode:
        raise SettingsError(
            f"the placement checkout {root} cannot be compared with what is published: "
            f"{done.stderr.strip() or 'they share no history'}"
        )
    return [p for p in done.stdout.split(sep) if p]


@dataclass
class Run:
    """What this host, and what is published, says of one run."""

    id: str
    placement: str
    space: Space | None = None
    feature: str | None = None
    here: RunState | None = None
    """Its cursor in a checkout of this host: its workspace, or the placement's."""
    there: RunState | None = None
    """Its published cursor."""
    commit: str | None = None
    """The commit its published cursor is at: of the placement branch, or its own."""
    source: TicketSource | None = None
    """The checkout of its workspace on this host."""
    unread: Exception | None = None
    """Why this host cannot read its own cursor of it."""
    problem: Unreadable | None = None
    """Why it cannot be judged at all, whatever this host has."""

    @property
    def state(self) -> RunState | None:
        return self.here or self.there

    @property
    def branch(self) -> str | None:
        return self.state.branch if self.state is not None else None


Key = tuple[str, str, str]
"""Where a run is published (a placement branch, or `repo`), its id, and what tells two runs of
one id there apart: their feature, or under `repo` their branch."""


@dataclass(frozen=True)
class Workspace:
    source: TicketSource
    branches: tuple[str, ...]
    """The branch its record names, then the one checked out."""

    @property
    def name(self) -> str:
        return next(iter(self.branches), self.source.root.name)


@dataclass
class Reader:
    """One listing: what was read once, and what was found."""

    root: Path
    main: Path
    placement: str
    got: Refreshed
    forge: MergedPrs
    runs: dict[Key, Run] = field(default_factory=dict)
    unreadable: list[Unreadable] = field(default_factory=list)
    workspaces: list[Workspace] = field(default_factory=list)
    lost: dict[str, str] = field(default_factory=dict)
    """The branch of each workspace here that decides nothing (`lose`) -> why."""

    _copy: tuple[object, TicketSource | Exception, ExitStack[bool | None]] | None = None

    def copied(self, key: object, copy: AbstractContextManager[TicketSource]) -> TicketSource:
        """What *copy* gives, kept until another *key* is asked for: every run of one branch is
        decided over one copy of it, or refused with the one reason it could not be made."""
        if self._copy is None or self._copy[0] != key:
            self.close()
            with ExitStack() as stack:
                made: TicketSource | Exception
                try:
                    made = stack.enter_context(copy)
                except ViewUnreachable as exc:
                    made = exc
                self._copy = (key, made, stack.pop_all())
        assert self._copy is not None
        if isinstance(self._copy[1], Exception):
            raise self._copy[1]
        return self._copy[1]

    def close(self) -> None:
        kept, self._copy = self._copy, None
        if kept is not None:
            kept[2].close()

    @cached_property
    def refs(self) -> dict[str, str]:
        """Every local and remote-tracking branch -> its commit, but the origin's pointer to its
        default branch, any other symbolic one, and those the refresh found not to hold what the
        origin reported. One it found held is here though git lists it in another spelling."""
        done = git_answer(
            self.main, "for-each-ref", "--format=%(objectname) %(refname) %(symref)", LOCAL, ORIGIN,
            errors="surrogateescape",
        )  # fmt: skip
        if done.returncode:
            raise SettingsError(f"cannot read the branches of {self.main}: {done.stderr.strip()}")
        out = {f"{ORIGIN}{branch}" for branch in ("HEAD", *self.got.blocked)}
        rows = (row.split(" ", 2) for row in done.stdout.split("\n") if row)
        reported = {f"{ORIGIN}{b}": sha for b, sha in (self.got.reported or {}).items()}
        return {ref: sha for ref, sha in reported.items() if ref not in out} | {
            ref: sha for sha, ref, target in rows
            if ref not in out and not (target and ref.startswith(ORIGIN))
        }  # fmt: skip

    def tip(self, branch: str | None) -> str | None:
        """The commit *branch* was last fetched at from the origin."""
        return self.refs.get(f"{ORIGIN}{branch}")

    @cached_property
    def quiet(self) -> Space:
        from fr.placement.quiet import worktree_path

        view = PlacementView(paths.QUIET, self.main, paths.MEMORY_REF, "", self.main)
        return Space(view, worktree_path(self.main))

    def reason(self, why: object) -> str:
        """*why*, made safe (`fr.reason_text`) and with no path of this host in it."""
        from fr.placement.quiet import worktree_path
        from fr.reason_text import safe_reason

        text = str(why).encode("utf-8", "backslashreplace").decode()
        for root in (self.root, self.main, worktree_path(self.main).parent):
            for spelling in (str(root), str(root.resolve())):
                text = text.replace(spelling, "<checkout>")
        text = _HOST_PATH.sub(lambda m: f"<path>/{m[0].rstrip('/').rpartition('/')[2]}", text)
        return safe_reason(text, limit=_REASON)

    def refusal(self, what: str, why: object, *, transient: bool = False) -> Unreadable:
        """*what*, a name anyone who can push may have chosen, is made safe as *why* is."""
        return Unreadable(self.reason(what), self.reason(why), transient or may_answer_later(why))

    def refuse(self, what: str, why: object, *, transient: bool = False) -> None:
        self.unreadable.append(self.refusal(what, why, transient=transient))

    def lose(self, name: str, why: object, *, transient: bool = False) -> None:
        """Name the workspace *name* (its branch), once, as one that decides nothing here: its
        runs are judged from what is published, and *why* is what this host answers."""
        if name not in self.lost:
            named = self.refusal(f"workspace {name}", why, transient=transient)
            self.lost[name] = named.reason
            self.unreadable.append(named)

    def drop(self, space: Space, features: Container[str] | None = None) -> None:
        """Forget the runs of *space*, or those of *features* there."""
        self.runs = {
            key: run for key, run in self.runs.items()
            if run.space is not space or (features is not None and run.feature not in features)
        }  # fmt: skip


_REASON = 400
_HOST_PATH = re.compile(r"(?:file://|(?<![\w.<>/~-]))/[^\s/'\"`,;:()]+(?:/[^\s'\"`,;:()]*)+")
"""An absolute path of two components or more: not `origin/fr`, a ref or a URL's own."""
