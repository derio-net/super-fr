"""One live run's next ticket, and whether it can start here or elsewhere (R3, R6, R9)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fr.artifacts import paths
from fr.config.space import SPACE_DIR
from fr.git import git_answer
from fr.run import tickets
from fr.run.model import RunState
from fr.run.ready.host import moved_away
from fr.run.ready.model import (
    LOCAL,
    READ_ERRORS,
    Answer,
    Reader,
    Row,
    Run,
    Unreadable,
    may_answer_later,
)
from fr.run.steps import resolve_manifest_for_state, step_by_id
from fr.run.ticket_source import TicketSource, published
from fr.settings import SettingsError
from fr.workflow.model import WorkflowManifest

_WAKE_WORDS = {
    tickets.WAKE_RESTORE: "its contract or code moved since it was issued",
    tickets.WAKE_REPAIR: "a capability or selection must be repaired first",
    tickets.WAKE_CONTINUE: "it is paused until it is continued",
    tickets.WAKE_OPERATOR: "it waits for an operator's answer",
    tickets.WAKE_INSPECT: "a command's effect must be inspected first",
    tickets.WAKE_RETURN: "a session holds it until it returns",
    tickets.WAKE_CHECK: "a session holds it until its fix is checked",
    tickets.WAKE_PUBLICATION: "a publication of this host is unfinished",
}
"""What each `wake` of a waiting unit means, in the words the listing gives. An input to repair
is no wait: it names the run (`Projected.unmet`)."""

NO_WORKSPACE = "no workspace on this host"
BEHIND = "this checkout is behind the published state; bring it up to date"
AHEAD = "this host holds newer state of the run that is not published"
DIVERGED = "this host and the published state both changed"
UNUSABLE = f"{NO_WORKSPACE} that can be used"
UNPUBLISHED = "cursor not published"
NO_PRODUCT = "product branch not on the origin"
STEALTH = "a stealth run starts only on the host that has its workspace"


@dataclass(frozen=True)
class _Compare:
    """This host's copy of a run against the published one."""

    behind: bool = False
    ahead: bool = False
    unknown: str | None = None
    """Why the two cannot be compared."""


def judge(reader: Reader, run: Run) -> Row | Unreadable:
    """The run's one decision: this host's while its workspace can make it and is not behind,
    else that of the published state, with this host's reason as the `here` answer."""
    if run.problem is not None:
        return run.problem
    if run.state is None:
        return reader.refusal(run.id, run.unread)
    why: object = _unusable(reader, run)
    try:
        compare = _compare(reader, run)
    except READ_ERRORS as exc:
        compare = _Compare(unknown=reader.reason(exc))
        if why is None:
            why = exc
        elif may_answer_later(exc):  # what is wrong here already does not keep the read
            _name(reader, run, exc)
    found = None
    if why is None and run.source is not None and (not compare.behind or run.commit is None):
        try:
            found = _projected(run.source, run.id)
        except READ_ERRORS as exc:
            if run.commit is None:
                raise
            why = exc
    state = run.there if (why or compare.behind) and run.there is not None else run.state
    if found is None:
        try:
            found = _published(reader, run, state)
        except READ_ERRORS as exc:
            if isinstance(why, Exception):  # neither side can: this host's reason is the nearer
                return reader.refusal(run.id, why, transient=may_answer_later(exc))
            raise
    if found is not None and found.unmet is not None:
        return reader.refusal(run.id, found.unmet)
    if isinstance(why, Exception):
        _name(reader, run, why)
    if found is not None:
        unit, shape, state = found.unit, found.shape, found.state
    else:
        shape = resolve_manifest_for_state(reader.main, state)
        unit = _cursor_unit(run, state, shape)
    said = reader.reason(why) if why is not None else None
    return Row(
        run.id, run.placement, unit, _here(run, unit, compare, said),
        _elsewhere(reader, run, unit, compare), _withheld(state, shape),
    )  # fmt: skip


def _name(reader: Reader, run: Run, why: Exception) -> None:
    """Name what this host could not read of *run*, beside its row."""
    what = run.id if run.source is None else f"workspace {run.branch}"
    reader.refuse(what, f"{run.id}: {why}", transient=may_answer_later(why))


def _projected(source: TicketSource, run_id: str) -> tickets.Projected:
    """The decision over *source*; one that a git which did not answer had a part in raises."""
    source.failed.clear()
    found = tickets.projected(source, run_id)
    for exc in filter(may_answer_later, source.failed):
        raise exc
    return found


def _unusable(reader: Reader, run: Run) -> str | Exception | None:
    """Why the workspace of *run* here, or this host's cursor of it, decides nothing."""
    branch = run.branch or ""
    if run.source is not None and (elsewhere := _misplaced(run, run.source)) is not None:
        reader.lose(branch, elsewhere)
    if (why := reader.lost.get(branch)) is not None:
        return f"{UNUSABLE}: {why}"
    return run.unread


def _misplaced(run: Run, source: TicketSource) -> str | None:
    """How the checkout of the run's workspace is not at the run, if it is not."""
    if (why := moved_away(source.branch, run.branch)) is not None:
        return why
    if source.layout.archives or source.layout.own == run.feature:
        return None
    if source.layout.own is None:
        return "this host has no checkout of its placement branch"
    return f"it writes the feature {source.layout.own}"


def _published(reader: Reader, run: Run, state: RunState) -> tickets.Projected | None:
    """What the published state decides; None when no source holds it: its cursor is in this
    host's `fr` checkout only, or its product branch is on no origin."""
    product, root = reader.tip(state.branch), reader.main
    if run.placement == paths.STEALTH and run.source is not None:
        # until delivery its code is on this host alone, and its workflow is read there
        product, root = product or _head(reader, run), run.source.root
    if run.commit is None or product is None:
        return None
    copy = published(
        root, run.placement, commit=run.commit, branch=state.branch, product=product,
        feature=run.feature, origin=reader.got.branches,
        view=run.space.view if run.space is not None else None,
    )  # fmt: skip
    key = (root, run.placement, run.commit, state.branch, product, run.feature)
    return _projected(reader.copied(key, copy), run.id)


def _cursor_unit(run: Run, state: RunState, shape: WorkflowManifest) -> dict[str, Any]:
    """The step the cursor of a run no source can decide is at."""
    return {
        "run": run.id,
        "workflow": state.workflow,
        "branch": state.branch,
        "step": state.cursor,
        "item": None,
        "station": step_by_id(shape, state.cursor).role,
        "action": "complete" if tickets.finished(state, shape) else None,
    }


def _withheld(state: RunState, shape: WorkflowManifest) -> tuple[str, ...]:
    reasons = {
        "schema-1 workflow": shape.schema_version == 1,
        "paused": bool(state.paused),
        "solo staffing": shape.staffing == "solo",
    }
    return tuple(why for why, holds in reasons.items() if holds)


def _waits(unit: Mapping[str, Any]) -> str | None:
    """Why the projected *unit* waits, in words, or None when it does not."""
    if unit.get("action") == "complete":
        return "the run is delivered"
    if unit.get("action") != "wait":
        return None
    words = _WAKE_WORDS.get(str(unit.get("wake")), "it waits")
    blockers = ", ".join(str(b) for b in unit.get("blockers") or ())
    return f"{words}: {blockers}" if blockers else words


def _here(run: Run, unit: Mapping[str, Any], compare: _Compare, why: str | None) -> Answer:
    if why is not None:
        return Answer(False, why)
    if run.source is None:
        return Answer(False, NO_WORKSPACE if run.commit else f"not published, {NO_WORKSPACE}")
    if compare.behind:
        return Answer(False, DIVERGED if compare.ahead else BEHIND)
    waits = _waits(unit)
    return Answer(waits is None, waits)


def _elsewhere(reader: Reader, run: Run, unit: Mapping[str, Any], compare: _Compare) -> Answer:
    if run.placement == paths.STEALTH:
        return Answer(False, STEALTH)
    if run.commit is None:
        return Answer(False, UNPUBLISHED)
    if compare.unknown is not None:
        return Answer(False, compare.unknown)
    if compare.ahead:
        return Answer(False, DIVERGED if compare.behind else AHEAD)
    if reader.tip(run.branch) is None:
        return Answer(False, NO_PRODUCT)
    if waits := _waits(unit):
        return Answer(False, waits)
    if not unit.get("remote_ready"):
        return Answer(False, str(unit.get("publication") or UNPUBLISHED))
    return Answer(True)


def _head(reader: Reader, run: Run) -> str | None:
    """The product commit this host has of the run's branch, with or without a workspace."""
    if run.source is not None and run.source.branch == run.branch:
        return run.source.head
    return reader.refs.get(f"{LOCAL}{run.branch}")


def _compare(reader: Reader, run: Run) -> _Compare:
    """Whether this host is behind the published run, ahead of it, or both: its feature's files
    in the placement branch's checkout (under `repo`, in the workspace), and its product
    branch here against the origin's, when both have one."""
    behind = ahead = False
    has_it = run.here is not None or run.unread is not None or run.source is not None
    if run.space is not None and has_it and run.feature in run.space.view.layout().index.entries:
        behind, ahead = run.space.parted(run.feature)
    head, tip = _head(reader, run), reader.tip(run.branch)
    if head is not None and tip is not None and head != tip:
        there, here = _git(
            reader.main, "rev-list", "--left-right", "--count", f"{tip}...{head}"
        ).split()
        behind, ahead = behind or there != "0", ahead or here != "0"
    source = run.source
    if run.placement == paths.REPO and source is not None and not ahead:
        if source.branch in ("", run.branch):  # else its files are another branch's
            dirs = (paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT, SPACE_DIR)
            status = ("status", "--porcelain", "--untracked-files=all", "--", *dirs)
            ahead = bool(_git(source.root, *status))
    return _Compare(behind, ahead)


def _git(root: Path, *args: str) -> str:
    done = git_answer(root, *args)
    if done.returncode:
        raise SettingsError(f"it cannot be compared with what is published: {done.stderr.strip()}")
    return done.stdout
