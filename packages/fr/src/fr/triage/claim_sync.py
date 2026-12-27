"""What this scope owes the forge in claims, and doing it (spec 2026-10-06-triage-claims §3.E).

`plan_sync` reads facts and the batches and lists the owed claims, refreshes and releases
(R3, R8, R10, R11); `execute` performs them through `fr.triage.claim_writes`, one member at a
time, and `record_releases` appends the `claims_released` events. The batch commands, the
`fr triage claim` group and (phase 2) the driver share it. The forge client is resolved by a
callable the command layer passes, so nothing here picks a forge.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import cached_property
from typing import TYPE_CHECKING, Literal

from fr.ghclient import GhClient, UnsupportedBatchOps
from fr.hostclient import FORGE_ERRORS
from fr.placement.forge_guard import StealthForgeWriteError
from fr.triage import claim_writes as cw
from fr.triage.batch import (
    BatchStage,
    claim_authors,
    closeout_state,
    derive_batch_stage,
    left_scope,
)
from fr.triage.claims import (
    Claim,
    closed_settlements,
    from_issue_claim,
    holder,
    needs_refresh,
    owed_claims,
    owed_releases,
)
from fr.triage.model import Batch, ClaimsReleasedEvent, Facts, Issue
from fr.triage.scope_config import ScopeConfig

if TYPE_CHECKING:
    from pathlib import Path

    from fr.settings.remote import RepoPolicy

OpKind = Literal["claim", "refresh", "release", "settle"]
# A refused claim write (a stealth workspace's guard among them) or a forge failure: reported
# per member, never fatal to the rest.
_WRITE_ERRORS: tuple[type[Exception], ...] = (
    cw.ClaimError,
    StealthForgeWriteError,
    *FORGE_ERRORS,
)


@dataclass
class ClaimEnv:
    """This scope's identity, its config, the facts, and a forge client per repo.

    *policy_of* is the forge policy each repo's claim writes obey: the command's own answer
    (a `RepoPolicy`, or the reason it could not be read), so a claim follows the rule of the
    command that writes it (2026-12-batch-forge-writes R1). None, for a command with no
    checkout, has each write read *repo*'s policy through the forge."""

    me: str
    config: ScopeConfig
    facts: Facts
    client_for: Callable[[str], GhClient]  # OWNER/REPO -> client
    policy_of: Callable[[str], RepoPolicy | str] | None = None  # OWNER/REPO -> its policy
    _clients: dict[str, GhClient] = field(default_factory=dict)

    @property
    def expiry(self) -> timedelta:
        return timedelta(hours=self.config.claim_expiry_hours)

    def client(self, owner_repo: str) -> GhClient:
        if owner_repo not in self._clients:
            self._clients[owner_repo] = self.client_for(owner_repo)
        return self._clients[owner_repo]

    def trusted(self, owner_repo: str) -> frozenset[str]:
        return claim_authors(owner_repo, self.facts)

    def policy(self, owner_repo: str) -> RepoPolicy | str | None:
        return self.policy_of(owner_repo) if self.policy_of is not None else None

    @cached_property
    def _repo_index(self) -> dict[str, str]:
        """Repo name (lower-cased) -> OWNER/REPO, the first of a name winning."""
        index: dict[str, str] = {}
        for r in self.facts.repos:
            index.setdefault(r.split("/", 1)[1].lower(), r)
        return index

    @cached_property
    def _issue_index(self) -> dict[str, Issue]:
        """Judgement key -> issue, the first of a key winning."""
        index: dict[str, Issue] = {}
        for i in self.facts.issues:
            index.setdefault(i.key, i)
        return index

    def owner_repo(self, key: str) -> str | None:
        """The OWNER/REPO of judgement key *key* in this scope, from the facts."""
        return self._repo_index.get(key.rpartition("#")[0])

    def issue(self, key: str) -> Issue | None:
        return self._issue_index.get(key)


@dataclass(frozen=True)
class ClaimOp:
    """One owed write. `batch` names the batch it serves; only a `settle` op may lack one
    (a closed issue no batch of this scope holds)."""

    kind: OpKind
    key: str
    batch: str | None
    # a release also takes off `fr:in-progress` (the batch's run is over); a batch that
    # never dispatched never put it there, so its release leaves it (batch-train-truth R21)
    unlabel: bool = True

    def __post_init__(self) -> None:
        if self.batch is None and self.kind != "settle":
            raise ValueError(f"a {self.kind} op needs its batch")

    @property
    def label(self) -> str:
        """The key, with its batch when it has one."""
        return f"{self.key} ({self.batch})" if self.batch else self.key


@dataclass(frozen=True)
class HeldMember:
    key: str
    batch: str
    holder: Claim


@dataclass
class SyncPlan:
    ops: list[ClaimOp] = field(default_factory=list)
    held: list[HeldMember] = field(default_factory=list)


def stages_of(batches: Sequence[Batch], facts: Facts) -> tuple[dict[str, BatchStage], set[str]]:
    """Each batch's stage, and the ids of the batches whose close-out is archived."""
    stages = {b.id: derive_batch_stage(b, facts) for b in batches}
    archived = {b.id for b in batches if closeout_state(b) == "archived"}
    return stages, archived


def plan_sync(env: ClaimEnv, batches: Sequence[Batch], now: datetime) -> SyncPlan:
    """Every owed claim, due refresh and owed release, from facts and the batches.

    A member another scope holds (R4, R6) is listed under `held`, never claimed. A member
    facts know nothing about (closed: collect reads no closed issue's comments) gets a
    refresh, which re-reads and writes only when this scope's marker is due.
    A batch whose repo left the scope plans nothing, whatever its stage (an orphan-cancelled
    one included): its repo is unreachable, so a release would fail every pass.
    """
    batches = [b for b in batches if not left_scope(b, env.facts)]
    stages, archived = stages_of(batches, env.facts)
    plan = SyncPlan()
    for key, bid in owed_claims(batches, stages, archived):
        issue = env.issue(key)
        if issue is None:
            plan.ops.append(ClaimOp("refresh", key, bid))
            continue
        if issue.state != "open":
            continue  # closed: needs no claim; settled below
        claims = [from_issue_claim(c) for c in issue.claims]
        if (h := holder(claims, env.me)) is not None:
            plan.held.append(HeldMember(key, bid, h))
            continue
        own = next((c for c in claims if c.signer == env.me), None)
        if own is None or own.batch != bid:
            plan.ops.append(ClaimOp("claim", key, bid))
        elif needs_refresh(own, now, env.expiry):
            plan.ops.append(ClaimOp("refresh", key, bid))
    own_claims = [
        (i.key, c.batch)
        for i in env.facts.issues
        if i.state == "open"
        for c in i.claims
        if c.signer == env.me
    ]
    settles = closed_settlements(env.facts)
    settled = {k for k, _ in settles}
    releases = owed_releases(batches, stages, archived, own=own_claims)
    for key, bid in releases:
        if key not in settled:  # a settle releases the marker too
            plan.ops.append(ClaimOp("release", key, bid))
    # The batch a settle serves is the one that owes the key (a claim, else a release), not
    # the first listing it, which may be archived or cancelled (p1-r3).
    serving: dict[str, str] = {}
    for key, bid in [*owed_claims(batches, stages, archived), *releases]:
        serving.setdefault(key, bid)
    for key, _ in settles:
        repo = env.owner_repo(key)
        if repo is not None and isinstance(env.client(repo), UnsupportedBatchOps):
            continue  # settle is GitHub-only, as clean-labels is (p1-r1)
        member_of = serving.get(key) or next((b.id for b in batches if key in b.ids), None)
        plan.ops.append(ClaimOp("settle", key, member_of))
    return plan


@dataclass
class SyncResult:
    done: list[tuple[ClaimOp, cw.Done]] = field(default_factory=list)
    held: list[HeldMember] = field(default_factory=list)
    failed: list[tuple[ClaimOp, str]] = field(default_factory=list)

    def released(self, batch: str) -> list[str]:
        """The members of *batch* released: a release op, or a settle that released an own
        marker (post-merge truth R1)."""
        return [
            op.key
            for op, out in self.done
            if op.batch == batch
            and (op.kind == "release" or (op.kind == "settle" and out.action == "released"))
        ]


def execute(env: ClaimEnv, ops: Sequence[ClaimOp], now: datetime) -> SyncResult:
    """Perform *ops* one member at a time. A forge failure or a refused write is reported
    for that member and the rest go on; an unsupported forge propagates (exit 2)."""
    result = SyncResult()
    for op in ops:
        owner_repo = env.owner_repo(op.key)
        if owner_repo is None:
            result.failed.append((op, f"its repo is not in this scope's facts ({op.key})"))
            continue
        number = int(op.key.rpartition("#")[2])
        client, trusted = env.client(owner_repo), env.trusted(owner_repo)
        policy = env.policy(owner_repo)
        try:
            if op.kind == "claim":
                out = cw.claim(
                    client,
                    owner_repo,
                    number,
                    me=env.me,
                    batch=str(op.batch),
                    expiry=env.expiry,
                    now=now,
                    trusted=trusted,
                    policy=policy,
                )
            elif op.kind == "refresh":
                out = cw.refresh(
                    client,
                    owner_repo,
                    number,
                    me=env.me,
                    expiry=env.expiry,
                    now=now,
                    trusted=trusted,
                    due_only=True,
                    policy=policy,
                )
            elif op.kind == "settle":
                out = cw.settle_closed(
                    client, owner_repo, number, me=env.me, now=now, trusted=trusted, policy=policy
                )
            else:
                out = cw.release(
                    client,
                    owner_repo,
                    number,
                    me=env.me,
                    now=now,
                    trusted=trusted,
                    batch=op.batch,
                    unlabel=op.unlabel,
                    policy=policy,
                )
        except _WRITE_ERRORS as exc:
            result.failed.append((op, str(exc)))
            continue
        if isinstance(out, cw.Held):
            result.held.append(HeldMember(op.key, str(op.batch), out.claim))
        else:
            result.done.append((op, out))
    return result


def checkout_policy(path: Path) -> Callable[[str], RepoPolicy | str]:
    """`ClaimEnv.policy_of` for a command that works in the checkout at *path* (`batch
    dispatch`, a dispatched batch's `cancel`): its `local_policy`, read once, or the reason
    it could not be read, which refuses every claim write."""
    from fr.settings import SettingsError, remote

    try:
        policy: RepoPolicy | str = remote.local_policy(path)
    except SettingsError as exc:
        policy = f"its forge policy is unknown, so nothing was written: {exc}"
    return lambda owner_repo: policy


def record_releases(batches: Sequence[Batch], result: SyncResult, now: datetime) -> list[Batch]:
    """*batches* with one `claims_released` event appended to each batch whose members
    `result` released, so a later pass owes them nothing (R10). Releases of keys that are
    no longer members (a removed issue, a stray own claim) record nothing."""
    out: list[Batch] = []
    for b in batches:
        keys = [k for k in result.released(b.id) if k in b.ids]
        if keys:
            at = max(now, b.events[-1].at) if b.events else now
            event = ClaimsReleasedEvent(kind="claims_released", at=at, keys=keys)
            b = b.model_copy(update={"events": [*b.events, event]})
        out.append(b)
    return out
