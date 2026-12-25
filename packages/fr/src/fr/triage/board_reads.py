"""The board's live answers (spec 2026-12-batch-triage-board-fixes R1-R5).

The Batches page, the Backlog's "Needs you now" and `fr triage queue list` are drawn from
the collected facts, and three of the driver's decisions need a live read the facts do not
hold: whether the account that added an `approved-fr` label may approve, whether a red PR
failed only on cancelled jobs, and whether a repo's git settings ask. `read_board` reads
them for one render, and only where they can change it: the label's adder only for a
labelled PR with no recorded approval, the PR's base and check runs only for a red PR not
yet handed back at its head, the settings only for a repo with a configured queue and an
open batch PR. It decides nothing itself: it calls the driver's rules
(`approval.untrusted_label`, `ci_rerun.read_verdict` with `ci_rerun.gates_for`,
`git_policy.writer.refuse_unattended_under_ask`). It writes nothing to the forge.

A read that fails never raises and never makes the board more optimistic: an unread adder
does not count, unread checks stay red, and each cause is one note. Every text that came
from the forge or an error is cleaned (`redact`, then `visible`) here, before anything
prints it. The driver's own pages take its pass's answers instead (`BoardReads` built by
the driver), so they cost no second read.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from fr.debt.render import redact
from fr.git_policy.writer import refuse_unattended_under_ask
from fr.labels import APPROVED_FR
from fr.triage.approval import ApprovalVerdict, First, Unlabelled, untrusted_label
from fr.triage.batch import QueueEntry, pr_open_queue
from fr.triage.batch_dispatch import visible
from fr.triage.batch_drive import checks_verdict
from fr.triage.batch_drive_types import RerunVerdict
from fr.triage.ci_rerun import RerunMemo, batch_handed_back, gates_for, read_verdict
from fr.triage.label_trust import TrustReader, Unread, label_trusted
from fr.triage.model import Facts, Judgements
from fr.triage.views import fact_approvals
from fr.triage.wave_queue import QueueConfig

NOT_READ = f"the {APPROVED_FR.name} label: not counted: who added it was not read here"
"""Why a first label counts for nothing where the board's answers hold none for it: a gap
never reads as an approval (R4, R5)."""


def clean(text: str) -> str:
    """*text* from a forge or an error, safe to print and to publish (R5)."""
    return visible(redact(text))


@dataclass(frozen=True)
class BoardReads:
    """The driver's three live answers for one render: each queued batch's judged approval
    where its first label was read (*approvals*), each red batch PR's re-run verdict
    (*reruns*), each held repo's reason (*holds*), and what could not be read (*notes*,
    one line per cause). Every text in it is clean."""

    approvals: Mapping[str, ApprovalVerdict] = field(default_factory=dict)
    reruns: Mapping[str, RerunVerdict] = field(default_factory=dict)
    holds: Mapping[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()

    def counted(self, batch: str, verdict: ApprovalVerdict) -> ApprovalVerdict:
        """*verdict*, the facts' own, as the driver would count it (R1): a first label counts
        only when its adder was read and may approve; any other verdict is the facts'."""
        if not isinstance(verdict, First):
            return verdict
        answer = self.approvals.get(batch)
        if answer is None:
            return Unlabelled(NOT_READ)
        return answer if isinstance(answer, Unlabelled) else verdict

    def held(self, repo: str, config: QueueConfig) -> QueueConfig:
        """*config* with *repo*'s hold, when the driver would hold it (R3)."""
        why = self.holds.get(repo)
        return replace(config, hold=why) if why else config


class _Remembered:
    """*client*, keeping the exception its last failed call raised, so a refused read the
    driver's rule swallows can still be said in the board's own words."""

    def __init__(self, client: Any) -> None:
        self._client = client
        self.error: BaseException | None = None

    def __getattr__(self, name: str) -> Any:
        method = getattr(self._client, name)

        def call(*args: Any, **kwargs: Any) -> Any:
            try:
                return method(*args, **kwargs)
            except Exception as exc:
                self.error = exc
                raise

        return call


def read_board(
    facts: Facts,
    judgements: Judgements,
    client_for: Callable[[str], Any],
    clone_for: Callable[[str], Path | None],
    *,
    ci_none: Collection[str] = (),
) -> BoardReads:
    """The live answers the board needs on these facts (R4): *client_for* gives a repo's
    forge client, *clone_for* its local clone (None: none here). Never raises."""
    notes: dict[str, None] = {}
    clients: dict[str, Any] = {}

    def note(text: str) -> None:
        notes.setdefault(clean(text), None)

    def client(repo: str) -> Any:
        if repo not in clients:
            try:
                clients[repo] = client_for(repo)
            except Exception as exc:  # noqa: BLE001 — unread, said once per repo
                clients[repo] = exc
                note(f"{repo}: no forge client, so its live answers were not read: {exc}")
        return clients[repo]

    queue = [e for e in pr_open_queue(judgements.batches, facts, judgements.issues)
             if e.pr.state == "OPEN"]  # fmt: skip
    approvals = _approvals(queue, client, note)
    reruns = _reruns(queue, client, clone_for, note, ci_none)
    holds = _holds(queue, facts, clone_for, note)
    return BoardReads(approvals, reruns, holds, tuple(notes))


def _approvals(
    queue: list[QueueEntry], client: Callable[[str], Any], note: Callable[[str], None]
) -> dict[str, ApprovalVerdict]:
    """R1: each first label's adder, by the driver's rule; nothing for any other verdict."""
    out: dict[str, ApprovalVerdict] = {}
    trust: dict[str, TrustReader] = {}
    label = APPROVED_FR.name
    for bid, verdict in fact_approvals(queue).items():
        if not isinstance(verdict, First):
            continue
        pr = next(e.pr for e in queue if e.batch.id == bid)
        forge = client(pr.repo)
        if isinstance(forge, Exception):
            out[bid] = Unlabelled(clean(f"{NOT_READ}: {forge}"))
            continue
        reader = trust.setdefault(pr.repo, TrustReader(forge, pr.repo))
        why = untrusted_label(reader, pr.number, label)
        out[bid] = verdict if why is None else Unlabelled(clean(why))
        if isinstance(unread := label_trusted(reader, pr.number, label), Unread):  # cached
            note(f"{pr.repo} PR #{pr.number}: who added its {label} label was not read, so "
                 f"the label does not count here: {unread.why}")  # fmt: skip
    return out


def _reruns(
    queue: list[QueueEntry],
    client: Callable[[str], Any],
    clone_for: Callable[[str], Path | None],
    note: Callable[[str], None],
    ci_none: Collection[str],
) -> dict[str, RerunVerdict]:
    """R2: each red PR's re-run verdict, by the driver's rule; none for a green PR, one
    handed back red at its head, or one whose base or checks could not be read."""
    out: dict[str, RerunVerdict] = {}
    memo = RerunMemo()  # a render remembers no re-run the driver asked for (spec §Design)
    for entry in queue:
        pr = entry.pr
        checks, _ = checks_verdict([], pr.checks or {}, ci_none=pr.repo in ci_none)
        if checks != "failing" or batch_handed_back(entry.batch.events, pr.number, pr.head_oid):
            continue
        forge = client(pr.repo)
        if isinstance(forge, Exception):
            continue
        what = f"{pr.repo} PR #{pr.number}"
        unknown = "so whether its CI failed only on cancelled jobs is unknown and it shows red"
        try:
            base = str(forge.pr_view(pr.repo, pr.number).get("base_ref") or "")
        except Exception as exc:  # noqa: BLE001 — unread: red, as the facts say
            note(f"{what}: its base branch was not read, {unknown}: {exc}")
            continue
        watched = _Remembered(forge)
        root = clone_for(pr.repo)
        try:
            verdict = read_verdict(
                watched, pr.repo, pr.head_oid,
                lambda: gates_for(root, watched, pr.repo, base), memo, lambda _line: None,
            )  # fmt: skip
        except Exception as exc:  # noqa: BLE001 — anything read_verdict does not catch
            watched.error, verdict = exc, None
        if verdict is None:
            note(f"{what}: its CI was not read, {unknown}: {watched.error}")
        else:
            out[entry.batch.id] = verdict
    return out


def _holds(
    queue: list[QueueEntry],
    facts: Facts,
    clone_for: Callable[[str], Path | None],
    note: Callable[[str], None],
) -> dict[str, str]:
    """R3: each repo with a configured queue and an open batch PR that the driver holds
    because its git settings ask, or cannot be read; a repo with no clone is a note."""
    out: dict[str, str] = {}
    for repo in sorted({e.pr.repo for e in queue}):
        block = facts.config_for(repo).queue
        if block is None or block.ci is None:
            continue  # no queue plans for it: nothing a hold could change
        root = clone_for(repo)
        if root is None:
            note(f"{repo}: no local clone here, so whether its git.push or git.pr settings "
                 "ask was not read")  # fmt: skip
            continue
        try:
            why = refuse_unattended_under_ask(root)
        except Exception as exc:  # noqa: BLE001 — fail closed, as the driver's rule does
            why = f"fr cannot read this repo's settings ({exc}): held, as the driver holds it"
        if why:
            out[repo] = clean(why)
    return out
