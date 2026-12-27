"""The board's live answers (spec 2026-12-batch-triage-board-fixes R1-R5).

The Batches page, the Backlog's "Needs you now" and `fr triage queue list` are drawn from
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
from pathlib import Path
from typing import Any

from fr.debt.render import redact
from fr.git_policy.writer import refuse_unattended_under_ask
from fr.hostclient import forge_error_kind
from fr.labels import APPROVED_FR
from fr.triage.approval import (
    NO_PATCH_ID,
    NOT_READ,
    UNREAD_HERE,
    ApprovalVerdict,
    Approved,
    First,
    Held,
    PatchIdOf,
    PrFragment,
    Unlabelled,
    Waiting,
    dated,
    entry_approvals,
    fragment_judged,
    judge_label,
    live_approval,
    undecided,
)
from fr.triage.batch import QueueEntry, pr_open_queue
from fr.triage.batch_dispatch import visible
from fr.triage.batch_drive import checks_verdict, default_selection
from fr.triage.batch_drive_types import RerunVerdict
from fr.triage.ci_rerun import RerunMemo, batch_handed_back, gates_for, read_verdict, rerun_verdict
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.label_trust import TrustReader, Unread
from fr.triage.labelled_head import MOVED_WHY, RELABEL
from fr.triage.model import BatchEvent, Facts, Judgements, PullRequest, QueueEntryRef
from fr.triage.scope_config import scope_id
from fr.triage.views import fact_approvals
from fr.triage.wave_queue import QueueConfig


def clean(text: str) -> str:
    """*text* from a forge or an error, safe to print and to publish, on one line (R5)."""
    return visible(" ".join(redact(text).split()))


@dataclass(frozen=True)
class BoardReads:
    """The driver's three live answers for one render: each label as judged (*approvals*, by
    batch id; *operators*, by repo and entry key, only in a repo with an `approvers:` list),
    each red PR's re-run verdict (*reruns*), each held repo's reason (*holds*), and what could
    not be read (*notes*, one line per repo and cause). Every text is clean."""

    approvals: Mapping[str, ApprovalVerdict] = field(default_factory=dict)
    reruns: Mapping[str, RerunVerdict] = field(default_factory=dict)
    holds: Mapping[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    operators: Mapping[str, Mapping[str, ApprovalVerdict]] = field(default_factory=dict)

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


def read_board(
    facts: Facts,
    judgements: Judgements,
    client_for: Callable[[str], Any],
    clone_for: Callable[[str], Path | None],
    *,
    ci_none: Collection[str] = (),
    rerun_memo: RerunMemo | None = None,
    driver_ids: Mapping[str, PatchIdOf] | None = None,
) -> BoardReads:
    """The live answers the board needs on these facts (R4): *client_for* gives a repo's
    forge client, *clone_for* its local clone (None: none here; raising: one that cannot be
    read). *rerun_memo* is what a driver knows of the re-runs it asked for or was refused.
    *driver_ids*, given only by the driver on the pages it writes, are the diffs its pass
    compared and its last answers about change fragments, by repo. Never raises."""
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

    approvals, operators = _approvals(facts, judgements, queue, forge_of, notes, driver_ids)
    selected = default_selection(judgements.batches)  # what the driver drives (review p1b-r3)
    reruns = _reruns([e for e in queue if e.batch.id in selected], forge_of, clone_of, notes,
                     ci_none, rerun_memo)  # fmt: skip
    queued = {e.pr.repo for e in queue} | set(_operator_pending(facts, judgements))
    holds = _holds(queued, facts, clone_of, notes)
    return BoardReads(approvals, reruns, holds, notes.lines(), operators)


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
    driver_ids: Mapping[str, PatchIdOf] | None,
) -> tuple[dict[str, ApprovalVerdict], dict[str, dict[str, ApprovalVerdict]]]:
    """R1: whether each label counts, by the driver's rule (`approval.judge_label`): every
    labelled PR of a repo with an `approvers:` list, operator entries included (by repo and
    entry key), and elsewhere first labels only, with the recorded approvals below. No patch-id
    is read here, so a label whose head moved since reads as not counted, though the driver, which
    can tell a clean merge, may; its own page answers by the diffs its pass compared (*driver_ids*)
    in a repo with the list, and in every repo by its last answers about a batch PR's change
    fragment, a recorded approval's included. A PR it never asked about, and every PR on another
    page, is judged without its fragment."""
    trust: dict[str, TrustReader] = {}
    label = APPROVED_FR.name

    def fragment_of(pr: PullRequest) -> PrFragment | None:
        read = getattr((driver_ids or {}).get(pr.repo), "fragments", None)
        if read is None or not read.known(pr.number):
            return None
        return PrFragment(read, pr.number, (pr.head_ref, None))

    def unjudged(held: Held, own: bool) -> Unlabelled:
        why = NO_DIFF_WHY if own else clean(held.why)
        return Unlabelled(why, kept=True, unread=Unread(why, lasting=held.lasting, page_only=own))

    def judge(
        pr: PullRequest, events: Sequence[BatchEvent], waits: bool = False
    ) -> ApprovalVerdict:
        forge = forge_of(pr.repo)
        approvers = facts.config_for(pr.repo).approvers
        reader = trust.setdefault(pr.repo, TrustReader(forge, pr.repo, approvers=approvers))
        answers = (driver_ids or {}).get(pr.repo)
        compared = approvers is not None and getattr(answers, "compared", True)
        ids = answers if compared else None
        judged = judge_label(
            events, pr.number, pr.head_oid, pr.labels, ids or _no_patch_id, reader, waits=waits,
            fragment=fragment_of(pr),
        )  # fmt: skip
        verdict = judged.verdict
        if isinstance(verdict, Held):  # a record nobody could compare with the head: the driver's
            return unjudged(verdict, ids is None and verdict.why.startswith(NO_PATCH_ID))
        if not judged.cause or not isinstance(verdict, Unlabelled):
            return verdict
        why, unread = verdict.why, verdict.unread
        if ids is None and why.startswith(f"{MOVED_WHY}, and the patch-id"):
            why = clean(f"{MOVED_WHY}. This page compares no diff: the driver counts the label if "
                        f"the diff did not change; if it did, {RELABEL}")  # fmt: skip
            # a record is the driver's to keep or end; with none, only the approver can act
            kept = live_approval(events, pr.number) is not None
            unread = Unread(why, page_only=True) if kept else None
            return replace(verdict, why=why, unread=unread)
        if unread is not None and forge.down:
            notes.add(pr.repo, f"{DOWN}: {forge.error}", pr.number)
        elif unread is not None:
            said = unread.why.replace(f" of PR #{pr.number}'s branch", "")
            said = said.replace(f" of PR #{pr.number}", "")  # the note names its PRs
            notes.add(pr.repo, f"whether the {label} label counts was not read, so it does not "
                      f"count here: {said}", pr.number)  # fmt: skip
        if unread is not None:  # the page's own read of the forge failed, or the driver's did
            own = answers is None or forge.error is not None
            unread = replace(unread, why=clean(unread.why), page_only=own)
        return replace(verdict, why=clean(why), unread=unread)

    def as_seen(repo: str, key: str, verdict: ApprovalVerdict) -> ApprovalVerdict:
        """*verdict* with when the driver first saw its cause, so the page's Need is the queue's."""
        since = getattr((driver_ids or {}).get(repo), "since", {}).get(key)
        cause = undecided(verdict)
        if since is None or cause is None or cause.page_only:
            return verdict
        return dated(verdict, since)

    out: dict[str, ApprovalVerdict] = {}
    entries = {e.batch.id: e for e in queue}
    for bid, verdict in fact_approvals(queue).items():
        batch, pr = entries[bid].batch, entries[bid].pr
        listed = facts.config_for(pr.repo).approvers is not None
        if isinstance(verdict, First) or (listed and not isinstance(verdict, Unlabelled)):
            out[bid] = judge(pr, batch.events, isinstance(verdict, Waiting))
        elif (not isinstance(verdict, Unlabelled) and (fragment := fragment_of(pr))
              and (live := live_approval(batch.events, pr.number))):  # fmt: skip
            # the driver asks for the fragment of a recorded approval once the diff keeps it, and
            # its answers go when the head moves: only the fragment is left to judge
            told = fragment_judged(batch.events, pr.number, Approved(live.head), fragment)
            out[bid] = unjudged(told, False) if isinstance(told, Held) else told
    out = {bid: as_seen(entries[bid].pr.repo, bid, v) for bid, v in out.items()}
    operators = _operator_approvals(facts, judgements, judge)
    return out, {r: {k: as_seen(r, k, v) for k, v in by_key.items()}
                 for r, by_key in operators.items()}  # fmt: skip


def _operator_approvals(
    facts: Facts, judgements: Judgements, judge: Callable[..., ApprovalVerdict]
) -> dict[str, dict[str, ApprovalVerdict]]:
    """*judge*'s answer for each labelled PR the operator added, in the repos with an
    `approvers:` list; one its trust rule refuses is not counted, with why."""
    from fr.triage.operator_entries import OPERATOR_KIND, entry_refusal, queue_approvals

    out: dict[str, dict[str, ApprovalVerdict]] = {}
    for repo, keys in _operator_pending(facts, judgements).items():
        if facts.config_for(repo).approvers is None:
            continue
        events = queue_approvals(judgements, repo, scope_id(facts.scope))
        for key in keys:
            number = int(key.partition("#")[2])
            pr = facts.find_pr(repo, number)
            if pr is None or APPROVED_FR.name not in (pr.labels or ()):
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
