"""The board's live answers (spec 2026-12-batch-triage-board-fixes R1-R5).

The Batches page, Overview's "Needs you now" and `fr triage queue list` are drawn from
the collected facts, and three of the driver's decisions need a live read the facts do not
hold: whether an `approved-fr` label counts (who added it, and at which head), whether a red PR
failed only on cancelled jobs, and whether a repo's git settings ask. `read_board` reads
them for one render, and only where they can change it: the label's adder and the pushes only for a
labelled PR with no recorded approval (every labelled PR in a repo with an `approvers:` list, one
the operator added included), the PR's base and check runs only for a red PR not
yet handed back at its head, the settings only for a repo with a configured queue and an
open batch PR or one the operator added. It decides nothing itself: it calls the driver's rules
(`approval.judge_label`, `ci_rerun.read_verdict` with `ci_rerun.gates_for`,
`git_policy.writer.refuse_unattended_under_ask`). It writes nothing to the forge.

A read
that fails never raises and never makes the board more optimistic: an unread adder does not
count, unread checks stay red, and each cause is one note, on one line, per repo. Every text
that came from the forge or an error is cleaned (`redact`, then `visible`) here, before
anything prints it. Every render reads them on the facts it draws, the driver's
pages too, through the clones it was given.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from fr.debt.render import redact
from fr.git_policy.writer import refuse_unattended_under_ask
from fr.hostclient import forge_error_kind
from fr.isolation.requires import known_default
from fr.labels import APPROVED_FR
from fr.queue_enforcement import Enforcement
from fr.triage.approval import (
    NOT_READ,
    UNREAD_HERE,
    ApprovalVerdict,
    DriverVerdicts,
    First,
    Held,
    Unlabelled,
    Waiting,
    entry_approvals,
    judge_label,
    live_approval,
    undecided,
)
from fr.triage.batch import (
    Obligations,
    QueueEntry,
    batch_repo,
    derive_batch_stage,
    merged_labels,
    pr_open_queue,
)
from fr.triage.batch_dispatch import visible
from fr.triage.batch_drive import checks_verdict, default_selection
from fr.triage.batch_drive_types import RerunVerdict
from fr.triage.ci_rerun import RerunMemo, batch_handed_back, gates_for, read_verdict, rerun_verdict
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.label_trust import TrustReader, Unread
from fr.triage.labelled_head import MOVED_WHY, RELABEL
from fr.triage.model import Batch, BatchEvent, Facts, Judgements, PullRequest, QueueEntryRef
from fr.triage.prerequisites import (
    READ_ERRORS,
    NoCloneError,
    Reads,
    StartProof,
    View,
    obligations_of,
    prove,
    runs_here,
    unwaived,
)
from fr.triage.scope_config import scope_id
from fr.triage.views import fact_approvals, facts_scope_args
from fr.triage.wave_queue import QueueConfig, RefusedBuild


def clean(text: str) -> str:
    """*text* from a forge or an error, safe to print and to publish, on one line (R5)."""
    return visible(" ".join(redact(text).split()))


@dataclass(frozen=True)
class BoardReads:
    """The driver's three live answers for one render: each label as judged (*approvals*, by
    batch id; *operators*, by repo and entry key, for the driver's own page or a listed repo),
    each red PR's re-run verdict (*reruns*), each held repo's reason (*holds*), the build
    each repo's queue is refused (*refused_builds*, on the driver's own page), and what could
    not be read (*notes*, one line per repo and cause). Every text is clean."""

    approvals: Mapping[str, ApprovalVerdict] = field(default_factory=dict)
    reruns: Mapping[str, RerunVerdict] = field(default_factory=dict)
    holds: Mapping[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    operators: Mapping[str, Mapping[str, ApprovalVerdict]] = field(default_factory=dict)
    refused_builds: Mapping[str, RefusedBuild] = field(default_factory=dict)
    # 2026-12-batch-prerequisite-ancestry R12: batch id -> its landings' proof, no fetch made
    proofs: Mapping[str, StartProof] = field(default_factory=dict)
    # the options the page's printed commands carry, so each reads its state (p2-r15)
    scope_args: tuple[str, ...] = ()
    # prerequisite id -> what its typed obligations owe as the proofs read them, "" none, or
    # `Unread`: the page's own snapshot judges by it, as the driver's does (p2-r22)
    lifecycle: Mapping[str, Obligations] = field(default_factory=dict)
    # repo -> whether the forge enforces the merge queue, as the driver reads it
    # (queue-delivery-evidence R7); a repo absent here reads `unread`
    enforcement: Mapping[str, Enforcement] = field(default_factory=dict)
    # repo -> since when the driver could not read that, on the driver's own page
    enforcement_since: Mapping[str, datetime] = field(default_factory=dict)
    # repo -> why its unread test policy holds its hand-backs, on the driver's own page
    policy_unread: Mapping[str, str] = field(default_factory=dict)

    def counted(
        self, batch: str, verdict: ApprovalVerdict, *, listed: bool = False
    ) -> ApprovalVerdict:
        """*verdict*, the facts' own, as the driver would judge it (R1): a label is what
        `read_board` answered. When it answered nothing, a first label, and in a repo with an
        `approvers:` list (*listed*) any label, is not counted; any other verdict stands."""
        if isinstance(verdict, Unlabelled):
            return verdict
        unanswered = (UNREAD_HERE if listed else Unlabelled(NOT_READ) if isinstance(verdict, First)
                      else verdict)  # fmt: skip
        return self.approvals.get(batch, unanswered)

    def held(self, repo: str, config: QueueConfig) -> QueueConfig:
        """*config* with *repo*'s hold, when the driver would hold it (R3)."""
        why = self.holds.get(repo)
        return replace(config, hold=why) if why else config


class _Notes:
    """One note per repo and cause, naming every PR it is about (R5)."""

    def __init__(self) -> None:
        self._by: dict[tuple[str, str], list[int]] = {}

    def add(self, repo: str, cause: str, pr: int | None = None) -> None:
        prs = self._by.setdefault((repo, clean(cause)), [])
        if pr is not None and pr not in prs:
            prs.append(pr)

    def lines(self) -> tuple[str, ...]:
        return tuple(
            f"{repo} PR {', '.join(f'#{n}' for n in prs)}: {cause}" if prs else f"{repo}: {cause}"
            for (repo, cause), prs in self._by.items()
        )


_NO_ANSWER = ("timed out", "error connecting to", "bad credentials", "http 401", "rate limit")
"""What a forge says when no read of it can work, beyond `forge_error_kind`'s transient kinds:
the host is offline, or the credential is refused or spent."""


def _no_answer(exc: BaseException) -> bool:
    text = f"{getattr(exc, 'stderr', '')} {exc}".lower()
    return forge_error_kind(exc) in ("warn", "rate_limit") or any(t in text for t in _NO_ANSWER)


class _Forge:
    """A repo's forge client for one render. It keeps the last failure, so a refused read the
    driver's rule swallows can still be said; and once the forge gives no answer (a timeout,
    a server error, no network, a spent or refused credential) it is *down*: every later read
    fails at once, so a dead forge costs a render one timeout, not one per PR."""

    def __init__(self, repo: str, client_for: Callable[[str], Any]) -> None:
        self.error: BaseException | None = None
        self.down = False
        self.checks: list[dict[str, Any]] = []  # the last check runs read
        try:
            self._client = client_for(repo)
        except Exception as exc:  # noqa: BLE001 — no client: nothing of the repo is read
            self._client, self.error, self.down = None, exc, True

    def __getattr__(self, name: str) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            if self.down and self.error is not None:
                raise self.error
            try:
                got = getattr(self._client, name)(*args, **kwargs)
            except Exception as exc:
                self.error = exc
                self.down = _no_answer(exc)
                raise
            if name == "commit_checks":
                self.checks = got = list(got)
            return got

        return call


@dataclass(frozen=True)
class _Clone:
    """A repo's local clone (*path*), or why there is none to read (*why*)."""

    path: Path | None
    why: str = ""


def _clone(repo: str, clone_for: Callable[[str], Path | None]) -> _Clone:
    try:
        path = clone_for(repo)
    except Exception as exc:  # noqa: BLE001 — a clone git refuses: its own words are the remedy
        return _Clone(None, f"the clone here could not be read ({exc})")
    if path is None or not path.is_dir():  # none, or one deleted since
        return _Clone(None, "no local clone here")
    return _Clone(path)


def board_proofs(
    batches: Sequence[Batch],
    facts: Facts,
    *,
    view: View,
    clone_path: Callable[[str], Path | None],
    client_for: Callable[[str], Any],
    scope: Sequence[str] = (),
    read: dict[str, Obligations] | None = None,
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
    lives: dict[str, Obligations] = read if read is not None else {}

    def obligations(d: str) -> Obligations:
        if d not in lives:
            lives[d] = obligations_of(by_id[d], facts, client_for)
        return lives[d]

    out: dict[str, StartProof] = {}
    for b in batches:
        if here(b):
            reads = Reads(once, clone, runs_here(b, facts), labels, obligations, tuple(scope))
            out[b.id] = prove(b, batches, facts, reads)
    return out


def read_board(
    facts: Facts,
    judgements: Judgements,
    client_for: Callable[[str], Any],
    clone_for: Callable[[str], Path | None],
    *,
    ci_none: Collection[str] = (),
    rerun_memo: RerunMemo | None = None,
    told: DriverVerdicts | None = None,
    proofs: bool = True,
    scope_args: Sequence[str] | None = None,
) -> BoardReads:
    """The live answers the board needs on these facts (R4): *client_for* gives a repo's
    forge client, *clone_for* its local clone (None: none here; raising: one that cannot be
    read). *rerun_memo* is what a driver knows of the re-runs it asked for or was refused.
    *told*, given only by the driver on the pages it writes, is what it decided of each entry
    and the build each queue is refused. *scope_args* are the page's own options, which its
    printed commands carry (the facts' scope when None).
    Never raises."""
    notes = _Notes()
    queue = [e for e in pr_open_queue(judgements.batches, facts, judgements.issues)
             if e.pr.state == "OPEN"]  # fmt: skip
    forges: dict[str, _Forge] = {}

    def forge_of(repo: str) -> _Forge:
        if repo not in forges:
            forges[repo] = _Forge(repo, client_for)
        return forges[repo]

    clones: dict[str, _Clone] = {}

    def clone_of(repo: str) -> _Clone:
        if repo not in clones:
            clones[repo] = _clone(repo, clone_for)
        return clones[repo]

    told = told if told is not None else DriverVerdicts()
    approvals, operators = _approvals(facts, judgements, queue, forge_of, notes, told)
    selected = default_selection(judgements.batches)  # what the driver drives (review p1b-r3)
    reruns = _reruns([e for e in queue if e.batch.id in selected], forge_of, clone_of, notes,
                     ci_none, rerun_memo)  # fmt: skip
    queued = {e.pr.repo for e in queue} | set(_operator_pending(facts, judgements))
    holds = _holds(queued, facts, clone_of, notes)
    kept = told.landings

    def client_of(repo: str) -> _Forge:  # a repo with no client: every proof read is unread
        forge = forge_of(repo)
        if forge._client is None and forge.error is not None:
            raise forge.error
        return forge

    def view(repo: str, number: int) -> Mapping[str, Any]:  # the driver's answer, else ours
        return kept.get((repo, number)) or client_of(repo).pr_view(repo, number)

    scope = tuple(facts_scope_args(facts) if scope_args is None else scope_args)
    lives: dict[str, Obligations] = dict(told.obligations)
    found = board_proofs(
        judgements.batches, facts, view=view, clone_path=lambda r: clone_of(r).path,
        client_for=client_of, scope=scope, read=lives,
    ) if proofs else {}  # fmt: skip
    enforcement = _enforcement(queue, facts, forge_of, clone_of)
    return BoardReads(approvals, reruns, holds, notes.lines(), operators,
                      dict(told.refused_builds), found, scope, lives, enforcement,
                      dict(told.enforcement_since), dict(told.policy_unread))  # fmt: skip


def _enforcement(
    queue: Sequence[QueueEntry],
    facts: Facts,
    forge_of: Callable[[str], _Forge],
    clone_of: Callable[[str], _Clone],
) -> dict[str, Enforcement]:
    """Whether the forge enforces the merge queue, for each repo with a batch whose evidence
    relies on it, read as the driver reads it (`queue_exec.read_enforcement`, queue-delivery-
    evidence R7). With no clone here it is `unread`, so such a batch holds on the page."""
    from fr.queue_enforcement import config_lapse
    from fr.triage.queue_exec import read_enforcement, safe_answer

    relying = {e.pr.repo for e in queue if e.pr.cursor is not None and e.pr.cursor.queue_evidence}
    out: dict[str, Enforcement] = {}
    for repo in sorted(relying):
        if (lapsed := config_lapse(facts.config_for(repo))) is not None:  # no clone, no forge
            out[repo] = lapsed
            continue
        clone = clone_of(repo)
        if clone.path is None:
            out[repo] = Enforcement("unread", clone.why)
            continue
        try:
            out[repo] = read_enforcement(
                forge_of(repo), Checkout(clone.path), repo, facts.config_for(repo)
            )
        except Exception as exc:  # noqa: BLE001 — never raises: unread, as a failed read is
            out[repo] = Enforcement("unread", str(exc))
    return {repo: safe_answer(answer) for repo, answer in out.items()}


NO_DIFF_WHY = (
    "the head moved after the recorded approval. This page compares no diff: the driver tells "
    "whether the approval still holds"
)
DOWN = "the forge gave no answer, so an unrecorded label does not count and red CI shows red here"


def _no_patch_id(pr: int, head: str, *, fresh: bool = False) -> str | None:
    """No patch-id is read for a page: `labelled_first` then says it could not be."""
    return None


def _approvals(
    facts: Facts,
    judgements: Judgements,
    queue: list[QueueEntry],
    forge_of: Callable[[str], _Forge],
    notes: _Notes,
    told: DriverVerdicts,
) -> tuple[dict[str, ApprovalVerdict], dict[str, dict[str, ApprovalVerdict]]]:
    """R1: whether each label counts: what the driver decided of the entry (*told*, on its own
    pages), while the PR has the head and the labels it had then. Of any other entry the page
    judges the label itself by the driver's rule (`approval.judge_label`): every labelled PR of a
    repo with an `approvers:` list, operator entries included (by repo and entry key), and only
    first labels elsewhere. It reads no patch-id and no change fragment, so a label whose head
    moved since reads as not counted, though the driver, which can tell a clean merge, may."""
    trust: dict[str, TrustReader] = {}
    label = APPROVED_FR.name

    def decided(key: str, pr: PullRequest) -> ApprovalVerdict | None:
        got = told.get((pr.repo, key))
        if got is None or (got.head, got.labels) != (pr.head_oid, frozenset(pr.labels or ())):
            return None
        verdict, cause = got.verdict, undecided(got.verdict)
        if isinstance(verdict, Held):
            verdict = Unlabelled(verdict.why, kept=True, unread=cause)
        if not isinstance(verdict, Unlabelled):
            return verdict
        unread = verdict.unread
        if unread is not None:
            unread = replace(unread, why=clean(unread.why))
        return replace(verdict, why=clean(verdict.why), unread=unread)

    def judge(
        pr: PullRequest, events: Sequence[BatchEvent], waits: bool = False
    ) -> ApprovalVerdict:
        forge = forge_of(pr.repo)
        approvers = facts.config_for(pr.repo).approvers
        reader = trust.setdefault(pr.repo, TrustReader(forge, pr.repo, approvers=approvers))
        judged = judge_label(
            events, pr.number, pr.head_oid, pr.labels, _no_patch_id, reader, waits=waits
        )
        verdict = judged.verdict
        if isinstance(verdict, Held):  # a record nobody could compare with the head: the driver's
            return Unlabelled(NO_DIFF_WHY, kept=True, unread=Unread(NO_DIFF_WHY))
        if not judged.cause or not isinstance(verdict, Unlabelled):
            return verdict
        why, unread = verdict.why, verdict.unread
        if why.startswith(f"{MOVED_WHY}, and the patch-id"):
            why = clean(f"{MOVED_WHY}. This page compares no diff: the driver counts the label if "
                        f"the diff did not change; if it did, {RELABEL}")  # fmt: skip
            # a record is the driver's to keep or end; with none, only the approver can act
            kept = live_approval(events, pr.number) is not None
            return replace(verdict, why=why, unread=Unread(why) if kept else None)
        if unread is not None and forge.down:
            notes.add(pr.repo, f"{DOWN}: {forge.error}", pr.number)
        elif unread is not None:
            said = unread.why.replace(f" of PR #{pr.number}'s branch", "")
            said = said.replace(f" of PR #{pr.number}", "")  # the note names its PRs
            notes.add(pr.repo, f"whether the {label} label counts was not read, so it does not "
                      f"count here: {said}", pr.number)  # fmt: skip
        failed = Unread(clean(unread.why)) if unread is not None else None
        return replace(verdict, why=clean(why), unread=failed)

    out: dict[str, ApprovalVerdict] = {}
    entries = {e.batch.id: e for e in queue}
    for bid, verdict in fact_approvals(queue).items():
        batch, pr = entries[bid].batch, entries[bid].pr
        listed = facts.config_for(pr.repo).approvers is not None
        if isinstance(verdict, Unlabelled):
            continue
        if (known := decided(bid, pr)) is not None:
            out[bid] = known
        elif listed or isinstance(verdict, First):
            out[bid] = judge(pr, batch.events, isinstance(verdict, Waiting))
    return out, _operator_approvals(facts, judgements, judge, decided)


def _operator_approvals(
    facts: Facts,
    judgements: Judgements,
    judge: Callable[..., ApprovalVerdict],
    decided: Callable[[str, PullRequest], ApprovalVerdict | None],
) -> dict[str, dict[str, ApprovalVerdict]]:
    """What the driver *decided* of each labelled PR the operator added; else, in the repos with
    an `approvers:` list, *judge*'s answer, and one its trust rule refuses is not counted, with
    why."""
    from fr.triage.operator_entries import OPERATOR_KIND, entry_refusal, queue_approvals

    out: dict[str, dict[str, ApprovalVerdict]] = {}
    for repo, keys in _operator_pending(facts, judgements).items():
        listed = facts.config_for(repo).approvers is not None
        events = queue_approvals(judgements, repo, scope_id(facts.scope))
        for key in keys:
            number = int(key.partition("#")[2])
            pr = facts.find_pr(repo, number)
            if pr is None or APPROVED_FR.name not in (pr.labels or ()):
                continue
            if (known := decided(key, pr)) is not None:
                out.setdefault(repo, {})[key] = known
                continue
            if not listed:
                continue
            refused = entry_refusal(facts, judgements, repo, pr, pr.head_ref, number)
            entry = QueueEntryRef(pr=number, kind=OPERATOR_KIND)
            out.setdefault(repo, {})[key] = (
                Unlabelled(clean(refused), kept=True) if refused
                else judge(pr, entry_approvals(entry, events))
            )  # fmt: skip
    return out


def _reruns(
    queue: list[QueueEntry],
    forge_of: Callable[[str], _Forge],
    clone_of: Callable[[str], _Clone],
    notes: _Notes,
    ci_none: Collection[str],
    known: RerunMemo | None,
) -> dict[str, RerunVerdict]:
    """R2: each red PR's re-run verdict, by the driver's rule; none for a green PR, one
    handed back red at its head, or one whose base or checks could not be read."""
    out: dict[str, RerunVerdict] = {}
    # What the driver knows, on its own pages: a re-run it asked for, or the forge refused. A
    # copy: a read here never settles or silences anything for the driver.
    memo = RerunMemo(set(known.red), dict(known.done)) if known is not None else RerunMemo()
    for entry in queue:
        pr = entry.pr
        checks, _ = checks_verdict([], pr.checks or {}, ci_none=pr.repo in ci_none)
        if checks != "failing" or batch_handed_back(entry.batch.events, pr.number, pr.head_oid):
            continue
        forge = forge_of(pr.repo)
        clone = clone_of(pr.repo)
        verdict, error, no_gates = _rerun_verdict(pr, forge, clone, memo)
        if verdict is not None:
            out[entry.batch.id] = verdict
        if forge.down and verdict is None:
            notes.add(pr.repo, f"{DOWN}: {forge.error}", pr.number)
        elif no_gates and (verdict is None or verdict.kind == "red"):
            notes.add(pr.repo, f"its gate checks were not read ({no_gates}), so whether it failed "
                      "only on cancelled jobs is unknown and it shows red", pr.number)  # fmt: skip
        elif verdict is None:
            notes.add(pr.repo, "its CI was not read, so whether it failed only on cancelled jobs "
                      f"is unknown and it shows red: {error}", pr.number)  # fmt: skip
    return out


def _rerun_verdict(
    pr: PullRequest, forge: _Forge, clone: _Clone, memo: RerunMemo
) -> tuple[RerunVerdict | None, BaseException | None, str]:
    """*pr*'s re-run verdict, or None and the failure that stopped the read; and why the gate
    list was not read where it could change the verdict, else ""."""
    unread: list[str] = []

    def gates() -> list[str]:
        """The gate list. A PR that no list could make a re-run (every failing check taken for
        a gate, it is still red) is red whether the list was read or not."""
        every = [str(c.get("name")) for c in forge.checks if c.get("conclusion")]
        if rerun_verdict(forge.checks, every).kind == "red":
            return []
        try:
            names = gates_for(clone.path, forge, pr.repo, base)
            if clone.path is None:
                unread.append(f".fr/ci.yaml: {clone.why}")
            elif Checkout(clone.path).short_rev(f"origin/{base}") is None:
                unread.append(f".fr/ci.yaml: origin/{base} is not fetched")
            return names
        except Exception as exc:
            unread.append(str(exc))
            raise

    try:
        base = str(forge.pr_view(pr.repo, pr.number).get("base_ref") or "")
        verdict = read_verdict(forge, pr.repo, pr.head_oid, gates, memo, lambda _: None)
    except Exception as exc:  # noqa: BLE001 — unread: red, as the facts say
        return None, exc, "".join(unread)
    return verdict, forge.error, "".join(unread)


def _operator_pending(facts: Facts, judgements: Judgements) -> Mapping[str, Collection[str]]:
    """Each repo's queue entries the operator added (`fr triage queue add`), by key."""
    from fr.triage.operator_entries import offline_operator

    try:
        scope = scope_id(facts.scope)
    except TriageError:
        return {}
    return offline_operator(facts, judgements, facts.repos, scope)[0]


def _holds(
    repos: Collection[str],
    facts: Facts,
    clone_of: Callable[[str], _Clone],
    notes: _Notes,
) -> dict[str, str]:
    """R3: each of *repos* with a configured queue that the driver holds
    because its git settings ask, or cannot be read; a repo with no clone is a note."""
    out: dict[str, str] = {}
    for repo in sorted(repos):
        block = facts.config_for(repo).queue
        if block is None or block.ci is None:
            continue  # no queue plans for it: nothing a hold could change
        clone = clone_of(repo)
        if clone.path is None:
            notes.add(repo, f"{clone.why}, so whether its git.push or git.pr settings ask was "
                      "not read")  # fmt: skip
            continue
        try:
            why = refuse_unattended_under_ask(clone.path)
        except Exception as exc:  # noqa: BLE001 — fail closed, as the driver's rule does
            why = f"fr cannot read this repo's settings ({exc}): held, as the driver holds it"
        if why:
            out[repo] = clean(why)
    return out
