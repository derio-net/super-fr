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

A read
that fails never raises and never makes the board more optimistic: an unread adder does not
count, unread checks stay red, and each cause is one note, on one line, per repo. Every text
that came from the forge or an error is cleaned (`redact`, then `visible`) here, before
anything prints it. Every render reads them on the facts it draws, the driver's
pages too, through the clones it was given.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from fr.debt.render import redact
from fr.git_policy.writer import refuse_unattended_under_ask
from fr.labels import APPROVED_FR
from fr.triage.approval import (
    ApprovalVerdict,
    First,
    Held,
    Unlabelled,
    Waiting,
    untrusted_label,
)
from fr.triage.batch import QueueEntry, pr_open_queue
from fr.triage.batch_dispatch import visible
from fr.triage.batch_drive import checks_verdict, default_selection
from fr.triage.batch_drive_types import RerunVerdict
from fr.triage.ci_rerun import RerunMemo, batch_handed_back, gates_for, read_verdict
from fr.triage.label_trust import TrustReader, Unread, label_trusted
from fr.triage.model import Facts, Judgements
from fr.triage.views import fact_approvals
from fr.triage.wave_queue import QueueConfig

NOT_READ = f"the {APPROVED_FR.name} label: not counted: who added it was not read here"
"""Why a first label counts for nothing where the board's answers hold none for it at the
facts' head: a gap never reads as an approval (R4, R5)."""


def clean(text: str) -> str:
    """*text* from a forge or an error, safe to print and to publish, on one line (R5)."""
    return visible(" ".join(redact(text).split()))


def _cleaned(verdict: ApprovalVerdict) -> ApprovalVerdict:
    if isinstance(verdict, Unlabelled | Held | Waiting) and verdict.why:
        return replace(verdict, why=clean(verdict.why))
    return verdict


@dataclass(frozen=True)
class BoardReads:
    """The driver's three live answers for one render: each queued batch's judged approval
    (*approvals*) and red PR's re-run verdict (*reruns*); each
    held repo's reason (*holds*); and what could not be read (*notes*, one line per repo and
    cause). Every text it gives out is clean: an approval's reason is cleaned by `counted`."""

    approvals: Mapping[str, ApprovalVerdict] = field(default_factory=dict)
    reruns: Mapping[str, RerunVerdict] = field(default_factory=dict)
    holds: Mapping[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()

    def counted(self, batch: str, verdict: ApprovalVerdict) -> ApprovalVerdict:
        """*verdict*, the facts' own, as the driver would judge it (R1): a first label counts
        only where `read_board` answered `First`; its other answers stand, cleaned."""
        answer = self.approvals.get(batch)
        if answer is not None:
            return _cleaned(answer)
        return Unlabelled(NOT_READ) if isinstance(verdict, First) else verdict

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
    notes = _Notes()
    clients: dict[str, Any] = {}

    def client(repo: str) -> Any:
        if repo not in clients:
            try:
                clients[repo] = client_for(repo)
            except Exception as exc:  # noqa: BLE001 — unread, said once per repo
                clients[repo] = exc
                notes.add(repo, f"no forge client, so its live answers were not read: {exc}")
        return clients[repo]

    queue = [e for e in pr_open_queue(judgements.batches, facts, judgements.issues)
             if e.pr.state == "OPEN"]  # fmt: skip
    approvals = _approvals(queue, client, notes)
    selected = default_selection(judgements.batches)  # what the driver drives (review p1b-r3)
    reruns = _reruns([e for e in queue if e.batch.id in selected], client, clone_for, notes,
                     ci_none)  # fmt: skip
    holds = _holds(queue, facts, clone_for, notes)
    return BoardReads(approvals, reruns, holds, notes.lines())


def _approvals(
    queue: list[QueueEntry], client: Callable[[str], Any], notes: _Notes
) -> dict[str, ApprovalVerdict]:
    """R1: each first label's adder, by the driver's rule; nothing for any other verdict."""
    out: dict[str, ApprovalVerdict] = {}
    trust: dict[str, TrustReader] = {}
    label = APPROVED_FR.name
    prs = {e.batch.id: e.pr for e in queue}
    for bid, verdict in fact_approvals(queue).items():
        if not isinstance(verdict, First):
            continue
        pr = prs[bid]
        forge = client(pr.repo)
        if isinstance(forge, Exception):
            out[bid] = Unlabelled(clean(f"{NOT_READ}: {forge}"))
            continue
        reader = trust.setdefault(pr.repo, TrustReader(forge, pr.repo))
        why = untrusted_label(reader, pr.number, label)
        out[bid] = verdict if why is None else Unlabelled(clean(why))
        if isinstance(unread := label_trusted(reader, pr.number, label), Unread):  # cached
            notes.add(pr.repo, f"who added the {label} label was not read, so it does not "
                      f"count here: {unread.why}", pr.number)  # fmt: skip
    return out


def _reruns(
    queue: list[QueueEntry],
    client: Callable[[str], Any],
    clone_for: Callable[[str], Path | None],
    notes: _Notes,
    ci_none: Collection[str],
) -> dict[str, RerunVerdict]:
    """R2: each red PR's re-run verdict, by the driver's rule; none for a green PR, one
    handed back red at its head, or one whose base or checks could not be read."""
    out: dict[str, RerunVerdict] = {}
    memo = RerunMemo()  # a render remembers no re-run the driver asked for (spec §Design)
    unknown = "so whether its CI failed only on cancelled jobs is unknown and it shows red"
    for entry in queue:
        pr = entry.pr
        checks, _ = checks_verdict([], pr.checks or {}, ci_none=pr.repo in ci_none)
        if checks != "failing" or batch_handed_back(entry.batch.events, pr.number, pr.head_oid):
            continue
        forge = client(pr.repo)
        if isinstance(forge, Exception):
            continue
        try:
            base = str(forge.pr_view(pr.repo, pr.number).get("base_ref") or "")
        except Exception as exc:  # noqa: BLE001 — unread: red, as the facts say
            notes.add(pr.repo, f"its base branch was not read, {unknown}: {exc}", pr.number)
            continue
        watched = _Remembered(forge)
        root = clone_for(pr.repo)

        def gates(root: Path | None = root, base: str = base, repo: str = pr.repo) -> Any:
            try:
                return gates_for(root, watched, repo, base)
            except Exception as exc:  # the gate list's own failure (git, `.fr/ci.yaml`)
                watched.error = exc
                raise

        try:
            verdict = read_verdict(watched, pr.repo, pr.head_oid, gates, memo, lambda _: None)
        except Exception as exc:  # noqa: BLE001 — anything read_verdict does not catch
            watched.error, verdict = exc, None
        if verdict is None:
            notes.add(pr.repo, f"its CI was not read, {unknown}: {watched.error}", pr.number)
        else:
            out[entry.batch.id] = verdict
    return out


def _holds(
    queue: list[QueueEntry],
    facts: Facts,
    clone_for: Callable[[str], Path | None],
    notes: _Notes,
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
            notes.add(repo, "no local clone here, so whether its git.push or git.pr settings "
                      "ask was not read")  # fmt: skip
            continue
        try:
            why = refuse_unattended_under_ask(root)
        except Exception as exc:  # noqa: BLE001 — fail closed, as the driver's rule does
            why = f"fr cannot read this repo's settings ({exc}): held, as the driver holds it"
        if why:
            out[repo] = clean(why)
    return out
