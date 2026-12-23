"""One live run's next ticket, and whether it can start here or elsewhere (R3, R6, R9)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fr.artifacts import paths
from fr.config.space import SPACE_DIR
from fr.git import git_answer
from fr.run import tickets
from fr.run.model import RunState
from fr.run.ready.model import Answer, Reader, Row, Run, Unreadable
from fr.run.steps import resolve_manifest_for_state, step_by_id
from fr.run.ticket_source import published
from fr.settings import SettingsError
from fr.workflow.model import WorkflowManifest

_WAKE_WORDS = {
    tickets.WAKE_RESTORE: "its contract or code moved since it was issued",
    tickets.WAKE_REPAIR: "a capability or selection must be repaired first",
    tickets.WAKE_CONTINUE: "it is paused until it is continued",
    tickets.WAKE_OPERATOR: "it waits for an operator's answer",
    tickets.WAKE_INSPECT: "a command's effect must be inspected first",
    tickets.WAKE_RETURN: "a session holds it until it returns",
    tickets.WAKE_PUBLICATION: "a publication of this host is unfinished",
}
"""What each `wake` of a waiting unit means, in the words the listing gives. An input to repair
is no wait: it names the run (`Projected.unmet`)."""

NO_WORKSPACE = "no workspace on this host"
BEHIND = "this checkout is behind the published state; bring it up to date"
AHEAD = "this host holds newer state of the run that is not published"
DIVERGED = "this host and the published state both changed"
UNPUBLISHED = "cursor not published"
NO_PRODUCT = "product branch not on the origin"
STEALTH = "a stealth run starts only on the host that has its workspace"


@dataclass(frozen=True)
class _Compare:
    """This host's copy of a run against the published one."""

    behind: bool = False
    ahead: bool = False

    @property
    def diverged(self) -> bool:
        return self.behind and self.ahead


def judge(reader: Reader, run: Run) -> Row | Unreadable:
    if run.problem is not None:
        return run.problem
    compare = _compare(reader, run)
    state = run.there if compare.behind and run.there is not None else run.state
    assert state is not None  # a run with neither cursor has a problem
    if run.source is not None and (not compare.behind or run.commit is None):
        found = tickets.projected(run.source, run.id)
    elif run.commit is None:
        no = Answer(False, f"not published, {NO_WORKSPACE}")
        return _undecided(reader, run, state, no, no)
    else:
        product = reader.tip(state.branch)
        root = reader.main
        if run.placement == paths.STEALTH and run.source is not None:
            # until delivery its code is on this host alone, and its workflow is read there
            product, root = product or run.source.head, run.source.root
        if product is None:
            here = Answer(False, NO_WORKSPACE if run.source is None else BEHIND)
            return _undecided(reader, run, state, here, Answer(False, NO_PRODUCT))
        with published(
            root, run.placement, commit=run.commit, branch=state.branch, product=product,
            feature=run.feature, origin=reader.got.branches,
            view=run.space.view if run.space is not None else None,
        ) as source:  # fmt: skip
            found = tickets.projected(source, run.id)
    if found.unmet is not None:
        return reader.refusal(run.id, found.unmet)
    return Row(
        run.id, run.placement, found.unit, _here(run, found.unit, compare),
        _elsewhere(run, found.unit, compare), _withheld(found.state, found.shape),
    )  # fmt: skip


def _undecided(reader: Reader, run: Run, state: RunState, here: Answer, elsewhere: Answer) -> Row:
    """A run no source here can decide (its cursor is in this host's `fr` checkout only, or
    its product branch is on no origin): its cursor's step, and why neither can start it."""
    shape = resolve_manifest_for_state(reader.main, state)
    unit = {
        "run": run.id,
        "workflow": state.workflow,
        "branch": state.branch,
        "step": state.cursor,
        "item": None,
        "station": step_by_id(shape, state.cursor).role,
        "action": "complete" if tickets.finished(state, shape) else None,
    }
    return Row(run.id, run.placement, unit, here, elsewhere, _withheld(state, shape))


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


def _here(run: Run, unit: Mapping[str, Any], compare: _Compare) -> Answer:
    if run.source is None:
        return Answer(False, NO_WORKSPACE)
    if compare.behind:
        return Answer(False, DIVERGED if compare.ahead else BEHIND)
    waits = _waits(unit)
    return Answer(waits is None, waits)


def _elsewhere(run: Run, unit: Mapping[str, Any], compare: _Compare) -> Answer:
    if run.placement == paths.STEALTH:
        return Answer(False, STEALTH)
    if run.commit is None:
        return Answer(False, UNPUBLISHED)
    if compare.ahead:
        return Answer(False, DIVERGED if compare.behind else AHEAD)
    if waits := _waits(unit):
        return Answer(False, waits)
    if not unit.get("remote_ready"):
        return Answer(False, str(unit.get("publication") or UNPUBLISHED))
    return Answer(True)


def _compare(reader: Reader, run: Run) -> _Compare:
    """Whether this host is behind the published run, ahead of it, or both: its feature's files
    in the placement branch's checkout (under `repo`, in the workspace), and its workspace's
    product branch against the origin's."""
    behind = ahead = False
    if run.space is not None and run.commit is not None and (run.here or run.source):
        behind, ahead = run.space.parted(run.feature or "")
    if run.source is None:
        return _Compare(behind, ahead)
    root, head, tip = run.source.root, run.source.head, reader.tip(run.branch)
    if tip is None:  # until delivery a stealth run's code is on this host alone
        ahead = ahead or run.placement != paths.STEALTH
    elif tip != head:
        there, here = _git(root, "rev-list", "--left-right", "--count", f"{tip}...{head}").split()
        behind, ahead = behind or there != "0", ahead or here != "0"
    if run.placement == paths.REPO and not ahead:
        dirs = (paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT, SPACE_DIR)
        ahead = bool(_git(root, "status", "--porcelain", "--untracked-files=all", "--", *dirs))
    return _Compare(behind, ahead)


def _git(root: Any, *args: str) -> str:
    done = git_answer(root, *args)
    if done.returncode:
        raise SettingsError(f"its workspace cannot be compared: {done.stderr.strip()}")
    return done.stdout
