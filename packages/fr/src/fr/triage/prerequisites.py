"""A batch's prerequisites at dispatch (spec 2026-12-batch-prerequisite-ancestry R1-R6, R9-R14).

A **landing** is the commit a prerequisite's merged pull request put on the default branch: the
forge's merge commit, never the PR's head. The **start** of a batch is the commit its worker's
checkout is at when work begins.

One gate for every caller: `prove` first asks `dependency_gate`, the stage, waiver and
`ops-post` rule (typed obligations included; one that cannot be read is not met), then proves
each landing on its repository's fetched default branch and, on a local runner, in the batch's
start. The pass (`pass_gate`, `pass_proofs`), `batch dispatch` by hand, `batch adopt` and the
pages (`board_proofs`) all ask it, so they cannot differ. Whatever a read raises for one batch
(`READ_ERRORS`) is that batch's `Hold`, never a pass and never a crash of the pass: fr never puts
the PR's head, a label, an issue's state or the local HEAD in place of a missing proof (R4).
`prove` writes nothing; `ensure_start` writes the record of `fr.isolation.requires` and makes a
missing branch through `gitseam.Checkout`, and changes no branch or workspace that exists (R5).
A hold is worded once, by `hold_text` (R12); forge and git text is cleaned where a `Hold`
takes it.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from fr.isolation.requires import (
    Landing,
    RequiresError,
    Start,
    StartRefusedError,
    check,
    commit_at,
    drop,
    full_commit_id,
    head_of,
    known_default,
    missing,
    record,
    required,
    start_of,
)
from fr.isolation.types import IsolationError
from fr.triage.batch import (
    LANDED_STAGES,
    batch_branch,
    batch_pr,
    batch_repo,
    dependency_state_at,
    dependency_why,
    derive_batch_stage,
    last_moved,
    merged_labels,
    waiver_of,
)
from fr.triage.driver import CLOUD_RUNNER
from fr.triage.errors import TriageError
from fr.triage.model import Batch, Facts

if TYPE_CHECKING:
    from fr.triage.batch_drive import Snapshot
    from fr.triage.gitseam import Checkout

GateKind = Literal["blocked", "waiting", "held"]
HoldKind = Literal[
    "fetch-failed",
    "landing-unread",
    "other-base",
    "not-landed",
    "shallow",
    "stale-start",
    "start-unread",
    "branch-taken",
]

READ_ERRORS: tuple[type[BaseException], ...] = (
    TriageError,
    IsolationError,
    OSError,
)
"""What one batch's git and file reads may raise: git and the clone (`TriageError`,
`GitError`), the record (`RequiresError`) and the file system. Each is that batch's hold;
anything else is a programming error and is not hidden. The two forge reads (the merged PR's
view, its typed obligations) are unread on any failure, caught at those calls (p2-r11)."""

UNREAD_OBLIGATIONS = (
    "its PR's typed obligations cannot be read, so whether its ops passed is unknown; the next "
    "pass reads them again, for 10 passes; after that, the next pass that reads this "
    "repository does; a forge that cannot list a PR's comments (GitLab, Gitea) never "
    "answers, and a waiver does not lift it"
)
"""Why a merged prerequisite whose typed obligations are unread still waits (p2-r1): the same
answer the driver's own read gives, said plainly."""

REMOTE_RUNNERS = frozenset({CLOUD_RUNNER})
"""Runners whose sessions run on another host: the driver cannot read their start (R3)."""

NOT_CHECKED = "its prerequisites' landings were not checked here"
"""A batch with prerequisites no read proved or held (the board's offline view): never ready."""
NOT_PROVEN = "its prerequisites' landings were not proven this pass"
"""A batch with prerequisites the pass read proofs for but holds no answer about: a hold."""
AGAIN = (
    "the next pass checks again, for 10 passes; after that, the next pass that reads this "
    "repository does"
)
"""The driver's and the pages' way on (R6): a hold makes the next pass a planned one, for
`pacing.QUEUE_TRIES` passes counted per hold (p2-r19)."""
COMMAND_AGAIN = "run the same command again"
"""A command's way on: no pass asks again for it."""

View = Callable[[str, int], Mapping[str, Any]]
"""The forge's `pr_view` of a merged PR: `state`, `merge_commit`, `base_ref`."""
Clone = Callable[[str], "Checkout"]
"""A repository's clone, fetched from origin; raises one of `READ_ERRORS` when it cannot."""


def clean_text(text: str) -> str:
    """Forge and git text, safe to print and to publish, on one line (`board_reads.clean`)."""
    from fr.debt.render import redact
    from fr.triage.batch_dispatch import visible

    return visible(" ".join(redact(text).split()))


@dataclass(frozen=True)
class Hold:
    """Why a batch's landings or its start are not proven (R4, R12): the prerequisite it is
    about ("" for the batch's own start), what was expected, what was found, and the step that
    recovers it. *expected* and *found* may carry forge and git text, cleaned here."""

    kind: HoldKind
    prerequisite: str
    expected: str
    found: str
    recovery: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "expected", clean_text(self.expected))
        object.__setattr__(self, "found", clean_text(self.found))


@dataclass(frozen=True)
class StartProof:
    """One batch's answer (R1-R3). *gate* is the stage and gate rule's answer when it is not
    met (`dependency_gate`): then nothing else was read. *landings* are those of its own
    repository its branch's record takes and its brief names; *elsewhere* were proven on another
    repository's default branch and are recorded nowhere; *waived* were not proven (R9), and
    *dropped* are their landings the branch's record still names, which the dispatch takes out.
    *default* is the default-branch commit of its repository the proof used ("" when unread),
    *start* its start on a local runner (None: none yet, or a remote runner, never read)."""

    batch: str
    branch: str
    local: bool
    landings: tuple[Landing, ...] = ()
    elsewhere: tuple[tuple[str, Landing], ...] = ()
    waived: tuple[str, ...] = ()
    dropped: tuple[Landing, ...] = ()
    default: str = ""
    start: Start | None = None
    hold: Hold | None = None
    gate: tuple[GateKind, str] | None = None

    @property
    def reason(self) -> str | None:
        """Why the batch may not start now, in the one wording; None when it may."""
        if self.gate is not None:
            return self.gate[1]
        return hold_text(self.hold) if self.hold is not None else None


class NoCloneError(TriageError):
    """No clone of *repo* to read here: a hold whose recovery names `--checkout`."""

    def __init__(self, repo: str, why: str = "") -> None:
        self.repo = repo
        super().__init__(f"no clone of {repo} here" + (f": {why}" if why else ""))


class PrerequisiteHoldError(TriageError):
    """A dispatch whose prerequisites do not let it start, found between the pass and the
    launch: a hold for the driver (no claim, no launch, no slot), exit 2 for a command (R6,
    R11). *reason* is the one wording of it."""

    def __init__(self, batch_id: str, reason: str) -> None:
        self.batch_id, self.reason = batch_id, reason
        super().__init__(held_line(batch_id, reason))


def held_line(batch_id: str, reason: str) -> str:
    """`batch dispatch`'s refusal of a held batch, and the driver's exception's words."""
    return f"batch {batch_id!r} is held: {reason}"


def hold_text(hold: Hold) -> str:
    """The one wording of a hold (R12): the prerequisite, the expected landing, what was found
    or is missing, and how to recover."""
    what = (
        f"prerequisite {hold.prerequisite} is not proven"
        if hold.prerequisite
        else "its start is not proven"
    )
    return (
        f"{what} ({hold.kind}): expected {hold.expected}; found {hold.found}. "
        f"To recover: {hold.recovery}"
    )


def landing_hold(detail: str) -> bool:
    """Whether a `held` action's *detail* is a hold of this module's (R12): the pages show it
    whole, never as the in-flight cap."""
    return detail in (NOT_CHECKED, NOT_PROVEN) or detail.startswith(
        ("prerequisite ", "its start is not proven")
    )


def _waived(batch: Batch, d: str, stages: Mapping[str, str], by_id: Mapping[str, Batch]) -> bool:
    return waiver_of(batch, d, stages.get(d), last_moved(by_id.get(d))) is not None


def unwaived(batch: Batch, stages: Mapping[str, str], by_id: Mapping[str, Batch]) -> list[str]:
    """The prerequisites of *batch* no counting waiver covers, in `after` order."""
    return [d for d in batch.after if not _waived(batch, d, stages, by_id)]


# ------------------------------------------------------------------ commands it prints


def _args(scope: Sequence[str]) -> str:
    return f" {shlex.join(scope)}" if scope else ""


def _waive(batch: Batch, dep: str, scope: Sequence[str]) -> str:
    return (
        f"`fr triage batch waive {batch.id} --after {dep} --reason {shlex.quote('<why>')}"
        f"{_args(scope)}`"
    )


def _edit(batch: Batch, dep: str, scope: Sequence[str]) -> str:
    rest = [d for d in batch.after if d != dep]
    flags = " ".join(f"--after {d}" for d in rest) if rest else "--no-after"
    return f"`fr triage batch edit {batch.id} {flags}{_args(scope)}`"


def _recovery(batch: Batch, dep: str, scope: Sequence[str], *, known: bool) -> str:
    edit = _edit(batch, dep, scope)
    if not known:
        return f"remove it from `after` with {edit}"
    return f"waive it with {_waive(batch, dep, scope)}, or remove it from `after` with {edit}"


def scope_args(facts: Facts, target: Path) -> tuple[str, ...]:
    """The options a command run by hand prints in its recoveries: the scope and the state
    directory it read, so each runs as printed."""
    from fr.triage.views import facts_scope_args

    return (*facts_scope_args(facts), "--dir", str(target))


# ------------------------------------------------------------------ the one gate


def dependency_gate(
    batch: Batch,
    by_id: Mapping[str, Batch],
    stages: Mapping[str, str],
    labels: Mapping[str, tuple[str, ...] | None],
    lifecycle: Mapping[str, str | None],
    scope: Sequence[str] = (),
) -> tuple[GateKind, str] | None:
    """The stage, waiver and `ops-post` rule of every `after` of *batch*
    (`batch.dependency_state_at`, typed obligations in *lifecycle*: None is unread, which is not
    met): `blocked` with the waiver or edit that recovers it, `waiting` with why, or None."""
    dead: list[str] = []
    waits: list[str] = []
    for d in batch.after:
        stage = stages.get(d)
        state = dependency_state_at(
            batch,
            d,
            stage,
            labels=labels.get(d, ()),
            lifecycle=lifecycle.get(d, ""),
            moved=last_moved(by_id.get(d)),
        )
        if state in ("unsatisfiable", "unknown"):
            recovery = _recovery(batch, d, scope, known=d in by_id)
            dead.append(f"{d} is {stage or 'unknown'}; {recovery}")
        elif state == "waiting":
            why = dependency_why(stage, labels.get(d, ()), lifecycle.get(d, ""))
            if labels.get(d, ()) is not None and lifecycle.get(d, "") is None:
                why = f"{UNREAD_OBLIGATIONS}: to start without it, remove it from `after` with "
                why += _edit(batch, d, scope)
            waits.append(f"{d} ({clean_text(why) if why else f'it is {stage}'})")
    if dead:
        return "blocked", f"waits on {'; '.join(dead)}"
    if waits:
        return "waiting", f"waits for {', '.join(waits)}"
    return None


def pass_gate(batch: Batch, snap: Snapshot) -> tuple[GateKind, str] | None:
    """Why the pass does not dispatch proposed *batch* now, or None when its prerequisites let
    it: `blocked` (a prerequisite that can never be met, with how to recover), `waiting` (one
    not met yet: counted pending, said nowhere), or `held` (met, but the landings or the start
    are not proven, R1-R6). Asked before the in-flight cap, so a hold takes no slot."""
    by_id = {b.id: b for b in snap.batches}
    gate = dependency_gate(
        batch, by_id, snap.stages, snap.dep_labels, snap.dep_lifecycle, snap.scope_args
    )
    if gate is not None or not batch.after:
        return gate
    proof = snap.proofs.get(batch.id)
    if proof is None:
        return "held", NOT_PROVEN if snap.proofs_read else NOT_CHECKED
    if proof.gate is not None:
        return proof.gate
    if proof.hold is not None:
        return "held", hold_text(proof.hold)
    return None


# ------------------------------------------------------------------ the proof


@dataclass(frozen=True)
class Reads:
    """What one caller reads a proof through: the merged PR's *view*, a fetched *clone* per
    repository, whether the runner is *local* (its start is read), the merged prerequisites'
    *labels* and *obligations* (dep id -> why its typed obligations still owe, "" none, None
    unread), the *scope* its printed commands carry, and whether a person runs it as a
    *command* (its way on is to run it again) or the driver does (the next pass)."""

    view: View
    clone: Clone
    local: bool
    labels: Mapping[str, tuple[str, ...] | None]
    obligations: Callable[[str], str | None]
    scope: tuple[str, ...] = ()
    command: bool = False

    @property
    def again(self) -> str:
        return COMMAND_AGAIN if self.command else AGAIN


def _words(exc: BaseException) -> str:
    return " ".join(str(getattr(exc, "output", "") or exc).split()) or type(exc).__name__


def _named(landing: Landing) -> str:
    return f"{landing.sha} ({landing.label})" if landing.label else landing.sha


def _no_clone(batch: Batch, dep: str, repo: str, reads: Reads) -> str:
    waive, edit = _waive(batch, dep, reads.scope), _edit(batch, dep, reads.scope)
    if reads.command:
        return (
            f"let the driver start it, given a clone of {repo} with `--checkout {repo}=<path>`; "
            f"or waive it with {waive}; or remove it from `after` with {edit}"
        )
    return (
        f"start the driver with `--checkout {repo}=<path>` naming a clone of {repo}; or waive "
        f"it with {waive}; or remove it from `after` with {edit}"
    )


@dataclass(frozen=True)
class _Landed:
    repo: str
    landing: Landing
    checkout: Checkout
    tip: str
    name: str


def _landing(batch: Batch, dep: Batch, facts: Facts, reads: Reads) -> _Landed | Hold:
    """*dep*'s landing on its repository's default branch, or the hold that stops the proof."""
    again, waive = reads.again, _waive(batch, dep.id, reads.scope)
    pr = batch_pr(dep, facts)
    if pr is None:
        return Hold(
            "landing-unread",
            dep.id,
            "its merged PR",
            "no PR of it in the facts",
            f"{again}; waive it with {waive} if it never had one",
        )
    expected = f"the merge commit of {pr.repo}#{pr.number} on its default branch"
    try:
        answer = reads.view(pr.repo, pr.number)
    except Exception as exc:  # noqa: BLE001 — any failure of the forge read is unread (p2-r11)
        return Hold(
            "landing-unread",
            dep.id,
            expected,
            f"the forge read failed: {_words(exc)}",
            f"{again}; waive it with {waive} if it never can be read",
        )
    merge = str(answer.get("merge_commit") or "")
    state = str(answer.get("state") or "")
    if state != "MERGED" or not merge:
        found = f"the forge reads it {state or 'with no state'}" + (
            "" if merge else ", naming no merge commit"
        )
        return Hold(
            "landing-unread",
            dep.id,
            expected,
            found,
            f"{again}; waive it with {waive} if the forge never names one",
        )
    try:
        full_commit_id(merge)
    except RequiresError as exc:
        return Hold(
            "landing-unread",
            dep.id,
            expected,
            _words(exc),
            f"{again}; waive it with {waive} if the forge never names one",
        )
    try:
        checkout = reads.clone(pr.repo)
    except NoCloneError as exc:
        return Hold(
            "fetch-failed",
            dep.id,
            f"{merge} on {pr.repo}'s default branch",
            str(exc),
            _no_clone(batch, dep.id, pr.repo, reads),
        )
    except READ_ERRORS as exc:
        return Hold(
            "fetch-failed",
            dep.id,
            f"{merge} on {pr.repo}'s default branch",
            f"it could not be fetched: {_words(exc)}",
            again,
        )
    root = shlex.quote(str(checkout.path))
    set_head = f"`git -C {root} remote set-head origin --auto`"
    try:
        name = checkout.default_branch()
        tip = checkout.rev_parse(f"origin/{name}")
    except READ_ERRORS as exc:
        return Hold(
            "fetch-failed",
            dep.id,
            f"{merge} on {pr.repo}'s default branch",
            f"its default branch could not be named or read: {_words(exc)}",
            f"if origin's default branch changed, {set_head}; then {again}",
        )
    base = clean_text(str(answer.get("base_ref") or ""))
    if base != name:
        return Hold(
            "other-base",
            dep.id,
            f"a merge into {name}",
            f"merged into {base or '?'}",
            f"if origin's default branch is now {base or 'that branch'}, {set_head}, then "
            f"{again}; else bring {base or 'that branch'} into {name}, then waive it with {waive}",
        )
    landing = Landing(merge, dep.id)
    expected = f"{merge} on origin/{name}"
    try:
        gaps = missing(checkout.path, tip, [landing])
    except READ_ERRORS as exc:
        return Hold("fetch-failed", dep.id, expected, f"git could not tell: {_words(exc)}", again)
    if not gaps:
        return _Landed(pr.repo, landing, checkout, tip, name)
    gap = gaps[0]
    if gap.why not in ("absent", "not contained"):
        return Hold("fetch-failed", dep.id, expected, f"git could not tell: {gap.why}", again)
    if gap.shallow:
        unshallow = f"`git -C {root} fetch --unshallow origin`"
        return Hold(
            "shallow",
            dep.id,
            expected,
            f"the shallow clone {checkout.path} cannot tell",
            f"{unshallow}, then {again}",
        )
    found = "it is not in the clone" if gap.why == "absent" else f"origin/{name} at {tip} lacks it"
    return Hold("not-landed", dep.id, expected, found, again)


def taken_hold(batch: Batch, branch: str, scope: Sequence[str]) -> Hold:
    """A proposed batch whose branch is already on origin (p2a-r4): the driver holds it, since
    a dispatch would refuse it. Nothing here deletes or pushes."""
    args = _args(scope)
    return Hold(
        "branch-taken",
        "",
        f"no {branch} on origin for proposed batch {batch.id}",
        f"{branch} is already on origin",
        f"if the work on it is this batch's, adopt its session with `fr triage batch adopt "
        f"{batch.id} --tab <tab> --branch {branch}{args}`; else cancel this batch with `fr triage "
        f"batch cancel {batch.id}{args}` (add `--yes` once the plan is right), or give the work "
        "on origin another home",
    )


def _start_hold(
    root: Path,
    branch: str,
    start: Start | None,
    at: str,
    landings: tuple[Landing, ...],
    name: str | None,
    again: str,
    *,
    offline: bool = False,
) -> Hold | None:
    """Whether *start* (None: the branch is made at *at*) holds *landings* (R2). *name* is
    origin's default branch as read, so the printed steps contact origin not at all; *offline*
    with no *name* says the steps in words rather than ask origin for it (p2-r16)."""
    commit = start.sha if start is not None else at
    where = start.where if start is not None else f"a new {branch} at {at}"
    label = landings[0].label
    try:
        gaps = missing(root, commit, landings)
    except READ_ERRORS as exc:
        return Hold(
            "start-unread",
            label,
            ", ".join(map(_named, landings)),
            f"{where} could not be read: {_words(exc)}",
            f"{again} once git can read it",
        )
    if not gaps:
        return None
    wrong = [g for g in gaps if g.why not in ("absent", "not contained")]
    if wrong:
        return Hold(
            "start-unread",
            wrong[0].landing.label,
            _named(wrong[0].landing),
            f"{where}: git could not tell: {wrong[0].why}",
            f"{again} once git can",
        )
    expected = ", ".join(_named(g.landing) for g in gaps)
    found = f"{where} at {commit[:12]} lacks it"
    if start is None:  # the default branch it was proven on cannot lack it: a record's own
        return Hold("not-landed", gaps[0].landing.label, expected, found, again)
    try:
        checkout = Path(start.where) if start.kind == "workspace" else None
        check(root, branch, commit, where, landings, kind=start.kind, checkout=checkout,
              default=name, offline=offline)  # fmt: skip
    except StartRefusedError as exc:
        steps = " ".join(f"{i}. {s[:1].upper()}{s[1:]}." for i, s in enumerate(exc.steps, 1))
        return Hold("stale-start", gaps[0].landing.label, expected, found, f"{steps} Then {again}.")
    except READ_ERRORS as exc:
        return Hold(
            "start-unread",
            gaps[0].landing.label,
            expected,
            f"{where}: {_words(exc)}",
            f"{again} once git can read it",
        )
    return None


def prove(
    batch: Batch,
    batches: Sequence[Batch],
    facts: Facts,
    reads: Reads,
    *,
    at: Path | None = None,
    taken: bool = True,
) -> StartProof:
    """Whether *batch* may start (R1-R5, R9-R11): first `dependency_gate` (`StartProof.gate`),
    then each prerequisite no counting waiver covers must be merged into its repository's
    default branch, whose fetched tip holds the merge commit; on a local runner *batch*'s start
    (`fr.isolation.requires.start_of`, or the HEAD of the worktree *at* a session adopted works
    in, R14) must hold its own repository's landings and those its branch's record still names
    of prerequisites not waived. A proposed batch whose branch is on origin is held (*taken*).
    Writes nothing."""
    by_id = {b.id: b for b in batches}
    branch = batch_branch(batch)
    proof = StartProof(batch.id, branch, reads.local)
    stages = {d: derive_batch_stage(by_id[d], facts) for d in batch.after if d in by_id}
    lifecycle = {d: reads.obligations(d) for d, s in stages.items() if s in LANDED_STAGES}
    gate = dependency_gate(batch, by_id, stages, reads.labels, lifecycle, reads.scope)
    if gate is not None:
        return replace(proof, gate=gate)
    waived = tuple(d for d in batch.after if _waived(batch, d, stages, by_id))
    landings: list[Landing] = []
    elsewhere: list[tuple[str, Landing]] = []
    own_repo = batch_repo(batch, facts) or ""
    gone = {d for d in by_id if d not in batch.after} | set(waived)  # p2-r12, p2a-r9
    own: _Landed | None = None
    for dep_id in batch.after:
        if dep_id in waived:
            continue
        found = _landing(batch, by_id[dep_id], facts, reads)
        if isinstance(found, Hold):
            return replace(proof, waived=waived, hold=found)
        if found.repo.lower() == own_repo.lower():
            landings.append(found.landing)
            own = found
        else:
            elsewhere.append((found.repo, found.landing))
    proof = replace(proof, landings=tuple(landings), elsewhere=tuple(elsewhere), waived=waived)
    if not reads.local:
        return replace(proof, default=own.tip if own else "")
    label = landings[0].label if landings else ""
    try:
        checkout = own.checkout if own else reads.clone(own_repo)
        name = own.name if own else checkout.default_branch()
        default = own.tip if own else checkout.rev_parse(f"origin/{name}")
        root = checkout.main_worktree()
        have = {ln.sha for ln in landings}
        rec = required(root, branch)
        dropped = tuple(ln for ln in rec if ln.label in gone and ln.sha not in have)
        recorded = tuple(ln for ln in rec if ln.sha not in have and ln.label not in gone)
        if taken and derive_batch_stage(batch, facts) == "proposed":
            if commit_at(root, f"refs/remotes/origin/{branch}") is not None:
                return replace(proof, hold=taken_hold(batch, branch, reads.scope))
        start = start_of(root, branch) if at is None else Start(head_of(at), "workspace", str(at))
    except READ_ERRORS as exc:
        where = f"{own_repo}'s clone" if own is None else f"{branch}'s start"
        return replace(
            proof,
            hold=Hold(
                "start-unread",
                label,
                where,
                f"it could not be read: {_words(exc)}",
                f"{reads.again} once git can read it",
            ),
        )
    every = (*landings, *recorded)
    hold = _start_hold(root, branch, start, default, every, name, reads.again) if every else None
    return replace(proof, landings=every, dropped=dropped, default=default, start=start, hold=hold)


def ensure_start(proof: StartProof, checkout: Checkout, again: str = AGAIN) -> StartProof:
    """Just before the claims, on a local runner (R2, R7, R9, R13): take waived prerequisites'
    landings out of the branch's record, record the landings (with its `fr-start` when there is
    no start), make the branch at the default commit the proof used when there is none, and
    read the start back. The record comes first, so a stop between the two leaves no branch
    without it. A start that lost a landing meanwhile raises `PrerequisiteHoldError`; nothing
    that exists is changed."""
    if not proof.local:
        return proof
    label = proof.landings[0].label if proof.landings else ""
    try:
        root = checkout.main_worktree()
        if proof.dropped:
            drop(root, proof.branch, proof.dropped)
        if not proof.landings:
            return proof
        record(root, proof.branch, proof.landings, proof.default if proof.start is None else None)
        if proof.start is None and not checkout.has_branch(proof.branch):
            checkout.make_branch(proof.branch, proof.default)
        start = start_of(root, proof.branch)
    except READ_ERRORS as exc:
        hold = Hold(
            "start-unread",
            label,
            f"{proof.branch} recorded and made",
            _words(exc),
            f"{again} once git can write it",
        )
        raise PrerequisiteHoldError(proof.batch, hold_text(hold)) from exc
    if start is None:
        hold = Hold(
            "start-unread",
            label,
            f"{proof.branch} at {proof.default}",
            "no branch after it was made",
            again,
        )
        raise PrerequisiteHoldError(proof.batch, hold_text(hold))
    hold_ = _start_hold(root, proof.branch, start, proof.default, proof.landings, None, again)
    if hold_ is not None:
        raise PrerequisiteHoldError(proof.batch, hold_text(hold_))
    return replace(proof, start=start)


def forgotten(
    batch: Batch, batches: Sequence[Batch], checkout: Checkout, again: str = AGAIN
) -> StartProof | None:
    """For a batch that waits for nothing: the proof that takes out of its branch's record the
    landings of batches it no longer waits for (p2-r12), from a local read of the record alone;
    None when it names none. An entry with no label (`--requires`) stays."""
    branch = batch_branch(batch)
    known = {b.id for b in batches}
    try:
        gone = tuple(ln for ln in required(checkout.main_worktree(), branch) if ln.label in known)
    except READ_ERRORS as exc:
        hold = Hold("start-unread", "", f"{branch}'s record", _words(exc), f"{again} once git can")
        return StartProof(batch.id, branch, True, hold=hold)
    return StartProof(batch.id, branch, True, dropped=gone) if gone else None


def continuing(root: Path, branch: str, again: str = AGAIN) -> str | None:
    """Why a session of *branch* is not replaced, restarted or started afresh (R14): its start
    lacks a landing the branch's record names, or the record or the start cannot be read. None
    for a branch with no record (R15), or one whose start holds every landing. Origin is not
    contacted: the steps name the default branch the clone knows, or say it in words."""
    try:
        landings = required(root, branch)
        if not landings:
            return None
        start = start_of(root, branch)
        name = known_default(root)
    except READ_ERRORS as exc:
        why = clean_text(_words(exc))
        return f"{branch}'s record of landings or its start cannot be read: {why}"
    if start is None:
        return f"{branch} has a record of landings, and no branch or workspace in {root}"
    hold = _start_hold(root, branch, start, "", landings, name, again, offline=True)
    return None if hold is None else hold_text(hold)


# ------------------------------------------------------------------ the callers' reads


def obligations_of(dep: Batch, facts: Facts, client_for: Callable[[str], Any]) -> str | None:
    """Why *dep*'s merged PR's typed obligations still owe an `ops-post` pass, read through
    *client_for*'s client as the driver reads them (`SnapshotMixin._lifecycle_of`): "" none,
    None unread (no client, or a forge that cannot list comments), which is never met (spec
    2026-12-batch-workflow-solo §D)."""
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader
    from fr.verification.lifecycle import ops_dependency_why

    pr = batch_pr(dep, facts)
    if pr is None:
        return ""
    try:  # the forge read: any failure is unread (p2-r11), as the driver's own read has it
        client = client_for(pr.repo)
        trust = TrustReader(client, pr.repo, approvers=facts.config_for(pr.repo).approvers)
        comments = client.list_issue_comments(pr.repo, pr.number)
        life = read_lifecycle_markers(comments, marker_writer(trust))
        landing = pr.head_oid if life.typed else ""
        if life.typed and not landing:
            landing = str(client.pr_view(pr.repo, pr.number).get("head_oid") or "")
    except Exception:  # noqa: BLE001
        return None
    if life.typed and not landing:
        return None
    return ops_dependency_why(life, landing)


def command_reads(
    batch: Batch,
    batches: Sequence[Batch],
    facts: Facts,
    *,
    checkout: Checkout,
    repo: str,
    client_for: Callable[[str], Any],
    local: bool,
    scope: tuple[str, ...],
    view: View | None = None,
    clone: Clone | None = None,
) -> Reads:
    """The reads of `batch dispatch` and `batch adopt` run by hand: *checkout* is the clone of
    *repo*, fetched already, and no other repository has one; the forge is *client_for*'s. The
    driver passes its own *view* and *clone* and runs no command."""
    by_id = {b.id: b for b in batches}
    stages = {b.id: derive_batch_stage(b, facts) for b in batches}

    def own(asked: str) -> Checkout:
        if asked.lower() == repo.lower():
            return checkout
        raise NoCloneError(asked, "this command reads only the clone of its batch's repository")

    def obligations(d: str) -> str | None:
        return obligations_of(by_id[d], facts, client_for)

    return Reads(
        view=view or (lambda r, n: client_for(r).pr_view(r, n)),
        clone=clone or own,
        local=local,
        labels=merged_labels(batches, stages, facts),
        obligations=obligations,
        scope=scope,
        command=clone is None,
    )


def adopt_proof(
    batch: Batch,
    batches: Sequence[Batch],
    facts: Facts,
    checkout: Checkout,
    repo: str,
    client: Any,
    *,
    at: Path | None,
    scope: tuple[str, ...],
) -> StartProof | None:
    """`batch adopt`'s proof (R14), before its first write: None for a batch with no
    prerequisites. *at* is the worktree the adopted session works in, whose HEAD is the start;
    None for a session on the default branch, whose start is the batch branch's, as in a
    dispatch. Its clone is fetched once, here."""
    if not batch.after:
        return forgotten(batch, batches, checkout, COMMAND_AGAIN)
    fetched: list[bool] = []

    def clone(asked: str) -> Checkout:
        if asked.lower() != repo.lower():
            raise NoCloneError(asked, "this command reads only the clone of its batch's repository")
        if not fetched:
            checkout.fetch()
            fetched.append(True)
        return checkout

    reads = command_reads(
        batch,
        batches,
        facts,
        checkout=checkout,
        repo=repo,
        client_for=lambda r: client,
        local=True,
        scope=scope,
    )
    return prove(batch, batches, facts, replace(reads, clone=clone), at=at, taken=False)


def record_landings(proof: StartProof, checkout: Checkout) -> None:
    """Write *proof*'s landings to its branch's record, take waived ones out, and make nothing:
    `batch adopt` of a session on the default branch, whose `fr isolation up` then makes the
    branch and checks it against this record (R7, R14)."""
    try:
        root = checkout.main_worktree()
        if proof.dropped:
            drop(root, proof.branch, proof.dropped)
        record(root, proof.branch, proof.landings)
    except READ_ERRORS as exc:
        label = proof.landings[0].label if proof.landings else ""
        hold = Hold("start-unread", label, f"{proof.branch}'s record", _words(exc), COMMAND_AGAIN)
        raise PrerequisiteHoldError(proof.batch, hold_text(hold)) from exc


def runs_here(batch: Batch, facts: Facts, to: str | None = None) -> bool:
    """Whether *batch*'s runner (*to*, else its `launch.runner`, else its repo's default) runs
    its sessions on this host, so its start can be read (R2, R3)."""
    config = facts.config_for(batch_repo(batch, facts) or "")
    return (to or batch.launch.runner or config.defaults.launch.runner) not in REMOTE_RUNNERS


def board_proofs(
    batches: Sequence[Batch],
    facts: Facts,
    *,
    view: View,
    clone_path: Callable[[str], Path | None],
    client_for: Callable[[str], Any],
    scope: Sequence[str] = (),
    read: dict[str, str | None] | None = None,
) -> dict[str, StartProof]:
    """The pages' proofs (R12): the one gate and proof through the board's own clients and
    clones, with no fetch: `origin/<default>` as the clone last fetched it. Each merged PR is
    viewed once per render, a failure too, and its typed obligations read once, unless *read*
    holds the driver's answer of this pass (dep id -> why it owes, "" none); each one read is
    added to *read*, which the page's cards then judge by (p2-r22). A batch one of
    whose repositories, a waived prerequisite's apart, has no clone here, or one whose
    `origin/HEAD` names no default branch, gets none: it reads as not checked, never ready.
    Nothing contacts origin or writes the clone (p2-r16)."""
    from fr.triage.gitseam import Checkout

    stages = {b.id: derive_batch_stage(b, facts) for b in batches}
    by_id = {b.id: b for b in batches}
    seen: dict[tuple[str, int], Mapping[str, Any] | Exception] = {}

    def once(repo: str, number: int) -> Mapping[str, Any]:
        if (repo, number) not in seen:
            try:
                seen[repo, number] = view(repo, number)
            except Exception as exc:  # noqa: BLE001 — kept, and raised again for each (p2-r17)
                seen[repo, number] = exc
        got = seen[repo, number]
        if isinstance(got, Exception):
            raise got
        return got

    names: dict[str, str | None] = {}

    def name_of(repo: str) -> str | None:  # the default branch the clone knows, never asked
        if repo not in names:
            path = clone_path(repo)
            try:
                names[repo] = None if path is None else known_default(path)
            except READ_ERRORS:  # a clone that cannot be entered: not checked here (p2-r21)
                names[repo] = None
        return names[repo]

    def here(batch: Batch) -> bool:
        if not batch.after or stages.get(batch.id) != "proposed":
            return False  # no proof is asked of it: its clone is not read
        deps = [by_id[d] for d in unwaived(batch, stages, by_id) if d in by_id]
        repos = {batch_repo(dep, facts) for dep in deps} | {batch_repo(batch, facts)}
        return all(r and name_of(r) is not None for r in repos)

    def clone(repo: str) -> Checkout:
        path, name = clone_path(repo), name_of(repo)
        if path is None or name is None:
            raise NoCloneError(repo)
        known: str = name

        class Known(Checkout):  # its own `default_branch` may run `remote set-head`
            def default_branch(self) -> str:
                return known

        return Known(path)

    labels = merged_labels(batches, stages, facts)
    lives: dict[str, str | None] = read if read is not None else {}

    def obligations(d: str) -> str | None:
        if d not in lives:
            lives[d] = obligations_of(by_id[d], facts, client_for)
        return lives[d]

    out: dict[str, StartProof] = {}
    for b in batches:
        if here(b):
            reads = Reads(once, clone, runs_here(b, facts), labels, obligations, tuple(scope))
            out[b.id] = prove(b, batches, facts, reads)
    return out


def pass_proofs(
    chosen: Iterable[Batch],
    batches: Sequence[Batch],
    facts: Facts,
    *,
    stages: Mapping[str, str],
    labels: Mapping[str, tuple[str, ...] | None],
    lifecycle: Mapping[str, str | None],
    view: View,
    clone: Clone,
    local: Callable[[Batch], bool],
    scope: Sequence[str] = (),
) -> dict[str, StartProof]:
    """The proofs a pass asks (R6): only of a proposed batch with prerequisites that
    `dependency_gate` lets through (the snapshot's *stages*, *labels* and *lifecycle*), so a
    waiting batch costs no forge read."""
    by_id = {b.id: b for b in batches}
    out: dict[str, StartProof] = {}
    for b in chosen:
        if stages.get(b.id) != "proposed" or not b.after:
            continue
        if dependency_gate(b, by_id, stages, labels, lifecycle, scope) is None:
            reads = Reads(
                view, clone, local(b), labels, lambda d: lifecycle.get(d, ""), tuple(scope)
            )
            out[b.id] = prove(b, batches, facts, reads)
    return out


def brief_lines(proof: StartProof | None) -> list[str]:
    """The brief's delivery rule for a batch with a record (R7, R8): the commits, the batches
    they come from, the way in and what to do when it refuses. None or nothing to name: no
    line, so a batch with no prerequisites gets the same bytes as before."""
    if proof is None or not (proof.landings or proof.waived):
        return []
    lines: list[str] = []
    if proof.landings:
        lines += [
            "- This batch starts after its prerequisites landed. Its branch must hold these "
            "commits, each the landing of the batch named:",
            *(f"  - `{ln.sha}` (batch `{ln.label}`)" for ln in proof.landings),
            f"- Enter isolation with `{requires_command(proof)}`: it checks that the checkout "
            "holds every one. If it refuses, implement nothing and change nothing: end your "
            "turn reporting the refusal.",
        ]
    if proof.waived:
        named = ", ".join(f"`{d}`" for d in proof.waived)
        lines.append(f"- Waived prerequisites, whose landings it starts without: {named}.")
    return lines


def requires_command(proof: StartProof) -> str:
    """`fr isolation up --branch <branch> --requires <sha> …`, the worker's way in."""
    flags = "".join(f" --requires {ln.sha}" for ln in proof.landings)
    return f"fr isolation up --branch {proof.branch}{flags}"
