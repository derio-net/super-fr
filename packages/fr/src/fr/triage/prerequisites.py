"""A batch's prerequisites at dispatch (spec 2026-12-batch-prerequisite-ancestry R1-R6, R10-R14).

A **landing** is the commit a prerequisite's merged pull request put on the default branch: the
forge's merge commit, never the PR's head. The **start** of a batch is the commit its worker's
checkout is at when work begins. Before the driver or `batch dispatch` launches a batch with
prerequisites, `prove` answers whether each landing is on its repository's freshly fetched
default branch and, on a local runner, in the batch's start. Whatever it cannot read is a
`Hold`, never a pass: fr never puts the PR's head, a label, an issue's state or the local HEAD
in place of a missing proof (R4). It writes nothing; `ensure_start` writes the record of
`fr.isolation.requires` and makes a missing branch, through `gitseam.Checkout`, and changes
no branch or workspace that exists (R5).

`pass_gate` is the pass's question for one proposed batch, asked by `batch_drive.drive_pass`,
which stays pure; `pass_proofs` is the driver's read of the proofs it asks. `hold_text` is the
one wording of a hold, for the driver, the command and the pages (R12).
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
    full_commit_id,
    head_of,
    missing,
    record,
    required,
    start_of,
)
from fr.triage.batch import (
    batch_branch,
    batch_pr,
    batch_repo,
    dependency_state_at,
    derive_batch_stage,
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
]

REMOTE_RUNNERS = frozenset({CLOUD_RUNNER})
"""Runners whose sessions run on another host: the driver cannot read their start (R3)."""

NOT_CHECKED = "its prerequisites' landings were not checked here"
"""A batch with prerequisites no read proved or held (the board's offline view): never ready."""
NOT_PROVEN = "its prerequisites' landings were not proven this pass"
"""A batch with prerequisites the pass read proofs for but holds no answer about: a hold."""
AGAIN = "the next pass checks again"

View = Callable[[str, int], Mapping[str, Any]]
"""The forge's `pr_view` of a merged PR: `state`, `merge_commit`, `base_ref`."""
Clone = Callable[[str], "Checkout"]
"""A repository's clone, fetched from origin; raises when it cannot be had or fetched."""


@dataclass(frozen=True)
class Hold:
    """Why a batch's landings are not proven (R4, R12): the prerequisite it is about (its
    batch id), what was expected, what was found, and the step that recovers it."""

    kind: HoldKind
    prerequisite: str
    expected: str
    found: str
    recovery: str


@dataclass(frozen=True)
class StartProof:
    """One batch's answer (R1-R3). *landings* are those of its own repository, the record its
    branch takes and its brief names; *elsewhere* were proven on another repository's default
    branch and are recorded nowhere; *waived* were not proven at all (R9). *default* is the
    default-branch commit of its repository the proof used ("" when unread), *start* its start
    on a local runner (None: none yet, or a remote runner, whose start is never read)."""

    batch: str
    branch: str
    local: bool
    landings: tuple[Landing, ...] = ()
    elsewhere: tuple[tuple[str, Landing], ...] = ()
    waived: tuple[str, ...] = ()
    default: str = ""
    start: Start | None = None
    hold: Hold | None = None


class PrerequisiteHoldError(TriageError):
    """A dispatch that found its proof lost between the pass and the launch: a hold for the
    driver (no claim, no launch, no slot), exit 2 for `batch dispatch` (R6, R11)."""

    def __init__(self, batch_id: str, hold: Hold) -> None:
        self.batch_id, self.hold = batch_id, hold
        super().__init__(held_line(batch_id, hold))


def held_line(batch_id: str, hold: Hold) -> str:
    """`batch dispatch`'s refusal of a held batch, and the driver's exception's words."""
    return f"batch {batch_id!r} is held: {hold_text(hold)}"


def no_clone(repo: str) -> Checkout:
    """The clone of *repo* a command that reads only its own clone does not have: a hold."""
    raise TriageError(f"this command reads no clone of {repo}; the driver reads every repository")


def hold_text(hold: Hold) -> str:
    """The one wording of a hold (R12): the prerequisite, the expected landing, what was found
    or is missing, and how to recover."""
    return (
        f"prerequisite {hold.prerequisite} is not proven ({hold.kind}): expected "
        f"{hold.expected}; found {hold.found}. To recover: {hold.recovery}"
    )


def landing_hold(detail: str) -> bool:
    """Whether a `held` action's *detail* is a hold of this module's (R12): the pages show it
    whole, never as the in-flight cap."""
    return detail in (NOT_CHECKED, NOT_PROVEN) or detail.startswith("prerequisite ")


def unwaived(batch: Batch, stages: Mapping[str, str]) -> list[str]:
    """The prerequisites of *batch* no counting waiver covers, in `after` order."""
    return [d for d in batch.after if waiver_of(batch, d, stages.get(d)) is None]


def _waive(batch: Batch, dep: str) -> str:
    return f"`fr triage batch waive {batch.id} --after {dep} --reason <why>`"


def _recovery(batch: Batch, dep: str, *, known: bool) -> str:
    edit = f"`fr triage batch edit {batch.id} --after <the rest>` (or `--no-after`)"
    if not known:
        return f"remove it from `after` with {edit}"
    return f"waive it with {_waive(batch, dep)}, or remove it from `after` with {edit}"


def pass_gate(batch: Batch, snap: Snapshot) -> tuple[GateKind, str] | None:
    """Why the pass does not dispatch proposed *batch* now, or None when its prerequisites let
    it: `blocked` (a prerequisite that can never be met, with how to recover), `waiting` (one
    not met yet: counted pending, said nowhere), or `held` (met, but the landings are not
    proven, R1-R6). Asked before the in-flight cap, so a hold takes no slot."""
    dead: list[str] = []
    waiting = False
    for d in batch.after:
        state = dependency_state_at(
            batch,
            d,
            snap.stages.get(d),
            labels=snap.dep_labels.get(d, ()),
            lifecycle=snap.dep_lifecycle.get(d, ""),
        )
        if state in ("unsatisfiable", "unknown"):
            stage = snap.stages.get(d, "unknown")
            dead.append(f"{d} is {stage}; {_recovery(batch, d, known=d in snap.stages)}")
        waiting = waiting or state == "waiting"
    if dead:
        return "blocked", f"waits on {'; '.join(dead)}"
    if waiting:
        return "waiting", ""
    if not unwaived(batch, snap.stages):
        return None
    proof = snap.proofs.get(batch.id)
    if proof is None:
        return "held", NOT_PROVEN if snap.proofs_read else NOT_CHECKED
    if proof.hold is not None:
        return "held", hold_text(proof.hold)
    return None


# ------------------------------------------------------------------ the proof


def _words(exc: BaseException) -> str:
    return " ".join(str(getattr(exc, "output", "") or exc).split()) or type(exc).__name__


def _named(landing: Landing) -> str:
    return f"{landing.sha} ({landing.label})" if landing.label else landing.sha


def _landing(
    batch: Batch, dep: Batch, facts: Facts, view: View, clone: Clone
) -> tuple[str, Landing, Checkout, str] | Hold:
    """*dep*'s landing on its repository's default branch: (repo, landing, clone, default
    commit), or the hold that stops the proof."""
    pr = batch_pr(dep, facts)
    if pr is None:
        return Hold(
            "landing-unread",
            dep.id,
            "its merged PR",
            "no PR of it in the facts",
            f"the next pass reads again; {_waive(batch, dep.id)} if it never had one",
        )
    expected = f"the merge commit of {pr.repo}#{pr.number} on its default branch"
    try:
        answer = view(pr.repo, pr.number)
    except Exception as exc:  # noqa: BLE001 - an unread answer is never a proof (R4)
        return Hold(
            "landing-unread",
            dep.id,
            expected,
            f"the forge read failed: {_words(exc)}",
            f"the next pass reads it again; {_waive(batch, dep.id)} if it never can",
        )
    merge = str(answer.get("merge_commit") or "")
    if str(answer.get("state") or "") != "MERGED" or not merge:
        found = f"the forge reads it {answer.get('state') or 'with no state'}" + (
            "" if merge else ", naming no merge commit"
        )
        return Hold(
            "landing-unread",
            dep.id,
            expected,
            found,
            f"the next pass reads it again; {_waive(batch, dep.id)} if the forge never names one",
        )
    try:
        full_commit_id(merge)
        checkout = clone(pr.repo)
        name = checkout.default_branch()
        tip = checkout.rev_parse(f"origin/{name}")
    except (TriageError, RequiresError, OSError) as exc:
        return Hold(
            "fetch-failed",
            dep.id,
            f"{merge} on {pr.repo}'s default branch",
            f"it could not be fetched or named: {_words(exc)}",
            f"{AGAIN}",
        )
    base = str(answer.get("base_ref") or "")
    if base != name:
        return Hold(
            "other-base",
            dep.id,
            f"a merge into {name}",
            f"merged into {base or '?'}",
            f"bring {base or 'that branch'} into {name}, then {_waive(batch, dep.id)}",
        )
    landing = Landing(merge, dep.id)
    root = checkout.path
    gaps = missing(root, tip, [landing])
    if not gaps:
        return pr.repo, landing, checkout, tip
    gap = gaps[0]
    expected = f"{merge} on origin/{name}"
    if gap.why not in ("absent", "not contained"):
        return Hold("fetch-failed", dep.id, expected, f"git could not tell: {gap.why}", AGAIN)
    if gap.shallow:
        unshallow = f"`git -C {shlex.quote(str(root))} fetch --unshallow origin`"
        return Hold(
            "shallow",
            dep.id,
            expected,
            f"the shallow clone {root} cannot tell",
            f"{unshallow}, then {AGAIN}",
        )
    found = "it is not in the clone" if gap.why == "absent" else f"origin/{name} at {tip} lacks it"
    return Hold("not-landed", dep.id, expected, found, AGAIN)


def _start_hold(
    root: Path, branch: str, start: Start | None, at: str, landings: tuple[Landing, ...]
) -> Hold | None:
    """Whether *start* (None: the branch is made at *at*) holds *landings* (R2)."""
    commit = start.sha if start is not None else at
    where = start.where if start is not None else f"a new {branch} at {at}"
    try:
        gaps = missing(root, commit, landings)
    except RequiresError as exc:
        return Hold(
            "start-unread",
            landings[0].label,
            ", ".join(map(_named, landings)),
            f"{where} could not be read: {_words(exc)}",
            f"{AGAIN} once git can read it",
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
            f"{AGAIN} once git can",
        )
    expected = ", ".join(_named(g.landing) for g in gaps)
    found = f"{where} at {commit[:12]} lacks it"
    if start is None:  # the default branch it was proven on cannot lack it: a record's own
        return Hold("not-landed", gaps[0].landing.label, expected, found, AGAIN)
    try:
        checkout = Path(start.where) if start.kind == "workspace" else None
        check(root, branch, commit, where, landings, kind=start.kind, checkout=checkout)
    except StartRefusedError as exc:
        steps = " ".join(f"{i}. {s[:1].upper()}{s[1:]}." for i, s in enumerate(exc.steps, 1))
        return Hold("stale-start", gaps[0].landing.label, expected, found, f"{steps} Then {AGAIN}.")
    except RequiresError as exc:
        return Hold(
            "start-unread",
            gaps[0].landing.label,
            expected,
            f"{where}: {_words(exc)}",
            f"{AGAIN} once git can read it",
        )
    return None


def prove(
    batch: Batch,
    batches: Sequence[Batch],
    facts: Facts,
    *,
    view: View,
    clone: Clone,
    local: bool,
    at: Path | None = None,
) -> StartProof:
    """Prove *batch*'s landings (R1-R5): each prerequisite no counting waiver covers must be
    merged into its repository's default branch, whose fetched tip holds the merge commit; on
    a local runner, *batch*'s start (`fr.isolation.requires.start_of`, or the HEAD of the
    worktree *at* a session adopted works in, R14) must hold its own repository's landings and
    those its branch's record already names. Writes nothing."""
    by_id = {b.id: b for b in batches}
    branch = batch_branch(batch)
    own = (batch_repo(batch, facts) or "").lower()
    proof = StartProof(batch.id, branch, local)
    landings: list[Landing] = []
    elsewhere: list[tuple[str, Landing]] = []
    waived: list[str] = []
    default, checkout = "", None
    for dep_id in batch.after:
        dep = by_id.get(dep_id)
        if dep is None:
            return replace(
                proof,
                hold=Hold(
                    "landing-unread",
                    dep_id,
                    "a batch of this scope",
                    "no batch of that id",
                    _recovery(batch, dep_id, known=False),
                ),
            )
        if waiver_of(batch, dep_id, derive_batch_stage(dep, facts)) is not None:
            waived.append(dep_id)
            continue
        found = _landing(batch, dep, facts, view, clone)
        if isinstance(found, Hold):
            return replace(proof, waived=tuple(waived), hold=found)
        repo, landing, there, tip = found
        if repo.lower() == own:
            landings.append(landing)
            default, checkout = tip, there
        else:
            elsewhere.append((repo, landing))
    proof = replace(
        proof,
        landings=tuple(landings),
        elsewhere=tuple(elsewhere),
        waived=tuple(waived),
        default=default,
    )
    if not local or checkout is None:
        return proof
    try:
        root = checkout.main_worktree()
        have = {ln.sha for ln in landings}
        recorded = tuple(ln for ln in required(root, branch) if ln.sha not in have)
        start = start_of(root, branch) if at is None else Start(head_of(at), "workspace", str(at))
    except (TriageError, RequiresError) as exc:
        return replace(
            proof,
            hold=Hold(
                "start-unread",
                landings[0].label,
                f"{branch}'s start",
                f"it could not be read: {_words(exc)}",
                f"{AGAIN} once git can read it",
            ),
        )
    every = (*landings, *recorded)
    return replace(
        proof, landings=every, start=start, hold=_start_hold(root, branch, start, default, every)
    )


def ensure_start(proof: StartProof, checkout: Checkout) -> StartProof:
    """Just before the claims, on a local runner (R2, R7, R13): record the landings on the
    branch (with its `fr-start` when there is no start), make the branch at the default
    commit the proof used when there is none, and read the start back. The record comes
    first, so a stop between the two leaves no branch without it. A start that lost a landing
    meanwhile raises `PrerequisiteHoldError`; nothing that exists is changed."""
    if not proof.local or not proof.landings:
        return proof
    try:
        root = checkout.main_worktree()
        record(root, proof.branch, proof.landings, proof.default if proof.start is None else None)
        if proof.start is None and not checkout.has_branch(proof.branch):
            checkout.make_branch(proof.branch, proof.default)
        start = start_of(root, proof.branch)
    except (TriageError, RequiresError) as exc:
        raise PrerequisiteHoldError(
            proof.batch,
            Hold(
                "start-unread",
                proof.landings[0].label,
                f"{proof.branch} recorded and made",
                _words(exc),
                f"{AGAIN} once git can write it",
            ),
        ) from exc
    if start is None:
        raise PrerequisiteHoldError(
            proof.batch,
            Hold(
                "start-unread",
                proof.landings[0].label,
                f"{proof.branch} at {proof.default}",
                "no branch after it was made",
                AGAIN,
            ),
        )
    hold = _start_hold(root, proof.branch, start, proof.default, proof.landings)
    if hold is not None:
        raise PrerequisiteHoldError(proof.batch, hold)
    return replace(proof, start=start)


def continuing(root: Path, branch: str) -> str | None:
    """Why a session of *branch* is not replaced, restarted or started afresh (R14): its start
    lacks a landing the branch's record names, or the record or the start cannot be read. None
    for a branch with no record (R15), or one whose start holds every landing."""
    try:
        landings = required(root, branch)
        if not landings:
            return None
        start = start_of(root, branch)
    except RequiresError as exc:
        return f"{branch}'s record of landings or its start cannot be read: {_words(exc)}"
    if start is None:
        return f"{branch} has a record of landings, and no branch or workspace in {root}"
    hold = _start_hold(root, branch, start, "", landings)
    return None if hold is None else hold_text(hold)


def adopt_proof(
    batch: Batch,
    batches: Sequence[Batch],
    facts: Facts,
    checkout: Checkout,
    repo: str,
    view: View,
    *,
    at: Path | None,
) -> StartProof | None:
    """`batch adopt`'s proof (R14), before its first write: None for a batch with no
    prerequisites. *at* is the worktree the adopted session works in, whose HEAD is the start;
    None for a session on the default branch, whose start is the batch branch's, as in a
    dispatch."""
    if not batch.after:
        return None
    clone = fetched_once(checkout, repo)
    return prove(batch, batches, facts, view=view, clone=clone, local=True, at=at)


def record_landings(proof: StartProof, checkout: Checkout) -> None:
    """Write *proof*'s landings to its branch's record and make nothing: `batch adopt` of a
    session on the default branch, whose `fr isolation up` then makes the branch and checks
    it against this record (R7, R14)."""
    try:
        record(checkout.main_worktree(), proof.branch, proof.landings)
    except (TriageError, RequiresError) as exc:
        label = proof.landings[0].label if proof.landings else proof.batch
        raise PrerequisiteHoldError(
            proof.batch,
            Hold("start-unread", label, f"{proof.branch}'s record", _words(exc), AGAIN),
        ) from exc


def fetched_once(checkout: Checkout, repo: str) -> Clone:
    """*checkout* as the clone of *repo*, fetched on its first use, and no clone of another
    repository: `batch adopt` proves with the one clone it was given."""
    done: list[Checkout] = []

    def clone(asked: str) -> Checkout:
        if asked.lower() != repo.lower():
            return no_clone(asked)
        if not done:
            checkout.fetch()
            done.append(checkout)
        return checkout

    return clone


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
    clean: Callable[[str], str],
) -> dict[str, StartProof]:
    """The pages' proofs (R12): `pass_proofs` through the board's own clients and clones,
    with no fetch: `origin/<default>` as the clone last fetched it. A batch one of whose
    repositories has no clone here gets none, so it reads as not checked, never ready. Every
    text of a hold is *clean*."""
    from fr.triage.batch import merged_labels
    from fr.triage.gitseam import Checkout

    stages = {b.id: derive_batch_stage(b, facts) for b in batches}
    by_id = {b.id: b for b in batches}

    def here(batch: Batch) -> bool:
        if not batch.after or stages.get(batch.id) != "proposed":
            return False  # no proof is asked of it: its clone is not read
        repos = {batch_repo(by_id[d], facts) for d in batch.after if d in by_id}
        return all(r and clone_path(r) is not None for r in {*repos, batch_repo(batch, facts)})

    def clone(repo: str) -> Checkout:
        path = clone_path(repo)
        if path is None:
            raise TriageError(f"no clone of {repo} here")
        return Checkout(path)

    proofs = pass_proofs(
        [b for b in batches if here(b)],
        batches,
        facts,
        stages=stages,
        labels=merged_labels(batches, stages, facts),
        lifecycle={},
        view=view,
        clone=clone,
        local=lambda b: runs_here(b, facts),
    )
    out: dict[str, StartProof] = {}
    for bid, p in proofs.items():
        if (h := p.hold) is not None:
            h = replace(h, expected=clean(h.expected), found=clean(h.found))
            p = replace(p, hold=replace(h, recovery=clean(h.recovery)))
        out[bid] = p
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
) -> dict[str, StartProof]:
    """The proofs a pass asks (R6): only of a proposed batch whose prerequisites all satisfy
    `dependency_state_at` (the snapshot's *stages*, *labels* and *lifecycle*), with one not
    waived, so a waiting batch costs no forge read."""
    out: dict[str, StartProof] = {}
    for b in chosen:
        if stages.get(b.id) != "proposed" or not unwaived(b, stages):
            continue
        states = {
            dependency_state_at(
                b, d, stages.get(d), labels=labels.get(d, ()), lifecycle=lifecycle.get(d, "")
            )
            for d in b.after
        }
        if states == {"satisfied"}:
            out[b.id] = prove(b, batches, facts, view=view, clone=clone, local=local(b))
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
