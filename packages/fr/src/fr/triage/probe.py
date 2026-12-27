"""Probes and the pass kind (spec 2026-10-12-quota-pacing §B, R8-R11, R15).

A probe is a conditional REST read sent with a stored ETag; a 304 costs no budget. Per
pass: probe every scope repo BEFORE any collect, keeping each answer's ETag *pending*;
decide the pass kind (`plan_pass`); collect the chosen repos; write `facts.json`; only
then `promote` the pending ETags of the repos read successfully, dropping a failed
repo's. A change landing between the probe and the collect therefore answers 200 next
time, never a stale 304.

Pure but for `run_probes`, which sends the probes through the `Forge` seam.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, Protocol

from fr.triage.batch import batch_pr, batch_repo, derive_batch_stage
from fr.triage.batch_dispatch import LIVE_STAGES
from fr.triage.batch_drive import (
    ARCHIVE_PREFIXES,
    CLOSEOUT_FALLBACK,
    LANDED,
    closeout_event,
)
from fr.triage.errors import ForgeError
from fr.triage.model import Facts, Judgements
from fr.triage.pacing_state import PacingState
from fr.triage.timestamps import parse_aware

# R11: a full pass at least this often, whatever the probes say.
FULL_EVERY = timedelta(minutes=15)
# R7: why an essential-only pass dispatches nothing.
QUOTA_HOLD = "quota below floor"

PassKind = Literal["full", "quiet", "partial", "essential"]
Pending = dict[str, dict[str, str]]  # repo -> probe path -> ETag


class Prober(Protocol):
    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]: ...


def issues_probe(repo: str) -> str:
    """The repo's one probe: its most recently updated issue or PR (R8)."""
    return f"repos/{repo}/issues?state=all&sort=updated&direction=desc&per_page=1"


def checks_probes(repo: str, head: str) -> tuple[str, str]:
    """A live PR's CI, which moves without touching the issue list (R8)."""
    return (
        f"repos/{repo}/commits/{head}/check-runs?per_page=100",
        f"repos/{repo}/commits/{head}/status",
    )


def _live_heads(facts: Facts, judgements: Judgements) -> dict[str, list[str]]:
    """repo -> the heads of its live batches' open PRs and of its open close-out or
    archive PRs (R7, R8)."""
    heads: dict[str, list[str]] = {}
    for batch in judgements.batches:
        repo = batch_repo(batch, facts)
        if repo is None or derive_batch_stage(batch, facts) not in LIVE_STAGES:
            continue
        heads.setdefault(repo, [])
        pr = batch_pr(batch, facts)
        if pr is not None and pr.state == "OPEN" and pr.head_oid:
            heads[repo].append(pr.head_oid)
    for pr in facts.collected_prs():
        if pr.state == "OPEN" and pr.head_ref.startswith(ARCHIVE_PREFIXES):
            heads.setdefault(pr.repo, [])
            if pr.head_oid:
                heads[pr.repo].append(pr.head_oid)
    return heads


def closing_repos(facts: Facts | None, judgements: Judgements | None) -> set[str]:
    """The repos of batches whose close-out has started and is not archived (merge-truth
    R8): read every pass, so an archive PR opened since the last full collect is seen."""
    if facts is None or judgements is None:
        return set()
    out: set[str] = set()
    for batch in judgements.batches:
        event = closeout_event(batch)
        repo = batch_repo(batch, facts)
        if event is not None and event.archived is None and repo is not None:
            out.add(repo)
    return out


def releasing_repos(judgements: Judgements | None, scope: str) -> set[str]:
    """The repos whose current queue record (*scope*'s, `latest_record`) holds an open
    release-only train, or a release the operator asked for that is not blocked (#2181): read
    every pass, since neither the slot's CI nor the ask touches the repo's issue list."""
    from fr.triage.wave_queue import latest_record, replay

    out: set[str] = set()
    queues = judgements.queues if judgements is not None else []
    for repo in {q.repo for q in queues}:
        record = latest_record(queues, scope, repo)
        rep = replay(record) if record is not None else None
        if rep is not None and (rep.release_train or (rep.asked and rep.blocked is None)):
            out.add(repo)
    return out


def queue_marks(judgements: Judgements | None, scope: str) -> dict[str, str]:
    """repo -> a digest of *scope*'s queue records and queue requests for it: any change to
    them, whoever wrote it, is another mark (batch-driver-fixes R12). No time is compared: an
    event from another host may be older than the last pass."""
    if judgements is None:
        return {}
    digests: dict[str, Any] = {}
    for item in (*judgements.queues, *judgements.queue_requests):
        if item.scope == scope:
            digest = digests.setdefault(item.repo, hashlib.sha256())
            digest.update(item.model_dump_json().encode())
    return {repo: digest.hexdigest() for repo, digest in digests.items()}


def retries_owed(judgements: Judgements | None, scope: str, spent: Mapping[str, str]) -> set[str]:
    """The repos whose last word on a release is the operator's `--retry` (`Replay.retried`)
    and whose queue mark is not the one in *spent*: no pass that read the repo has seen it."""
    from fr.triage.wave_queue import latest_record, replay

    queues = judgements.queues if judgements is not None else []
    return {
        repo
        for repo, mark in queue_marks(judgements, scope).items()
        if mark != spent.get(repo)
        and (record := latest_record(queues, scope, repo)) is not None
        and replay(record).retried
    }


def train_tips(judgements: Judgements | None, scope: str) -> dict[str, tuple[str, ...]]:
    """repo -> the commits whose CI decides its open train of pull requests: the tip of each
    standing slot, and the heads of its members, where the CI `queue.trust_merge_ref` accepts
    reports (batch-driver-fixes R14). A repo with no such train is absent; a release-only
    train's is read on every pass already (`releasing_repos`)."""
    from fr.triage.wave_queue import latest_record, replay

    out: dict[str, tuple[str, ...]] = {}
    queues = judgements.queues if judgements is not None else []
    for repo in {q.repo for q in queues}:
        record = latest_record(queues, scope, repo)
        rep = replay(record) if record is not None else None
        if rep is not None and rep.train is not None and rep.train.members:
            slots = [rep.combos[k] for k in sorted(rep.combos)]
            out[repo] = tuple(dict.fromkeys(sha for c in slots for sha in (c.tip, *c.heads)))
    return out


def deadline_repos(
    facts: Facts | None, judgements: Judgements | None, since: datetime | None, now: datetime
) -> set[str]:
    """The repos with a close-out deadline (`merged_at + CLOSEOUT_FALLBACK`) in
    (*since*, *now*]: of a landed batch with no close-out event that no `queue_land` of
    its repo names (a queue landing is due at once). Fails open: an unknown *since*, or a
    landed batch with no readable `merged_at`, reads its repo (R7 of spec
    2026-11-27-queue-followups)."""
    if facts is None or judgements is None:
        return set()
    from fr.triage.wave_queue import queue_landed_by_repo

    landed = queue_landed_by_repo(judgements.queues)
    out: set[str] = set()
    for batch in judgements.batches:
        repo = batch_repo(batch, facts)
        if repo is None or repo in out or closeout_event(batch) is not None:
            continue
        if derive_batch_stage(batch, facts) not in LANDED:
            continue
        if batch.id in landed.get(repo, frozenset()):
            continue
        pr = batch_pr(batch, facts)
        merged = parse_aware(pr.merged_at if pr is not None else None)
        due = None if merged is None else merged + CLOSEOUT_FALLBACK
        if since is None or due is None or since < due <= now:
            out.add(repo)
    return out


def live_repos(facts: Facts | None, judgements: Judgements | None) -> set[str]:
    """The repos an essential-only pass reads (R7): those of batches in `LIVE_STAGES`,
    those with an open close-out or archive PR, and the closing ones (merge-truth R8)."""
    if facts is None or judgements is None:
        return set()
    return set(_live_heads(facts, judgements)) | closing_repos(facts, judgements)


def probe_set(
    repos: Iterable[str],
    facts: Facts | None,
    judgements: Judgements | None,
    tips: Mapping[str, Iterable[str]] = MappingProxyType({}),
) -> dict[str, tuple[str, ...]]:
    """repo -> its probe paths, in the order they are sent (R8); *tips* (`train_tips`) are
    probed after the live heads."""
    heads = _live_heads(facts, judgements) if facts and judgements else {}
    out: dict[str, tuple[str, ...]] = {}
    for repo in repos:
        paths = [issues_probe(repo)]
        for head in dict.fromkeys((*heads.get(repo, ()), *tips.get(repo, ()))):
            paths.extend(checks_probes(repo, head))
        out[repo] = tuple(paths)
    return out


def run_probes(
    forge: Prober, probes: Mapping[str, Iterable[str]], state: PacingState, *, full: bool
) -> tuple[set[str], Pending]:
    """Send every probe, conditionally unless *full* (R11). The changed repos (any probe
    the forge does not answer as unchanged: a 304, or a commit it does not hold) and the
    PENDING ETags, which only `promote` may store."""
    changed: set[str] = set()
    pending: Pending = {}
    for repo, paths in probes.items():
        stored = {} if full else state.etags.get(repo, {})
        for path in paths:
            try:
                moved, etag = forge.probe(path, stored.get(path))
            except ForgeError:
                moved, etag = True, None
            if moved:
                changed.add(repo)
            if etag:
                pending.setdefault(repo, {})[path] = etag
    return changed, pending


def promote(
    state: PacingState, pending: Mapping[str, Mapping[str, str]], *, read_ok: Iterable[str],
    failed: Iterable[str],
) -> PacingState:  # fmt: skip
    """The state once `facts.json` is written (R11): the pending ETags of exactly the
    repos read successfully; a failed repo's dropped; a carried repo's left as they were,
    so a change it was not read for still shows next pass."""
    etags = {repo: dict(paths) for repo, paths in state.etags.items()}
    for repo in read_ok:
        etags[repo] = dict(pending.get(repo, {}))
    for repo in failed:
        etags.pop(repo, None)
    return replace(state, etags=etags)


def judgements_digest(path: Path) -> str:
    """The digest R9 compares: of the bytes, so any edit is a change."""
    try:
        data = path.read_bytes()
    except OSError:
        data = b""
    return hashlib.sha256(data).hexdigest()


def full_due(state: PacingState, now: datetime, *, below_floor: bool = False) -> bool:
    """R11: no `pacing.json` yet, or its last full pass 15 minutes old. *below_floor*, the
    pass that read every live repo in its place counts too: it cannot be a full one there."""
    stands = state.essential_at if below_floor else None
    times = [t for t in (state.full_at, stands) if t is not None]
    return not times or now - max(times) >= FULL_EVERY


def pass_kind(
    state: PacingState, now: datetime, changed: set[str], digest: str, *, below_floor: bool
) -> PassKind:
    """R9: quiet when nothing changed and the judgements are the last planned pass's (and
    that pass's summary is on record, to stand for this one); below the floor every other
    pass is essential-only (R7); else full when due (R11), partial otherwise (R10). Above
    the floor after a pass that held its dispatches for the quota, never quiet: those
    dispatches are owed a planned pass (p2-r3)."""
    due = full_due(state, now, below_floor=below_floor)
    owed = state.held_for_quota and not below_floor
    if (
        not due
        and not changed
        and not owed
        and state.summary is not None
        and digest == state.judgements_digest
    ):
        return "quiet"
    if below_floor:
        return "essential"
    return "full" if due else "partial"


@dataclass(frozen=True)
class PassPlan:
    """What one paced pass reads, carries and holds: built here, read by the drive."""

    kind: PassKind
    only: frozenset[str] | None  # the repos to collect; None: every repo
    carried: frozenset[str]  # repos taken from the last facts.json, never read this pass
    dispatch_held: str | None = None
    full: bool = False  # the probes went unconditionally
    digest: str = ""
    pending: Pending = field(default_factory=dict)
    probes: int = 0
    marks: Mapping[str, str] = field(default_factory=dict)  # `queue_marks` as this pass saw them

    @property
    def collects(self) -> bool:
        return self.kind != "quiet"


def plan_pass(
    state: PacingState,
    now: datetime,
    *,
    repos: Iterable[str],
    changed: set[str],
    digest: str,
    below_floor: bool,
    live: set[str],
    pending: Pending,
    probes: int,
    full: bool | None = None,
    always: Iterable[str] = (),
    marks: Mapping[str, str] | None = None,
) -> PassPlan:
    """The pass's kind and the repos it reads (R7, R9-R11). The *always* repos are read
    whatever its kind, and so is a repo whose queue mark (*marks*, `queue_marks`) is not the
    one the last pass that read it left: a would-be quiet pass with any becomes a partial one
    that reads only them, or, below the floor, an essential one, which holds its dispatches.
    *marks* None (the board's watch, which runs no queue) reads none."""
    every = frozenset(repos)
    if state.summary is None:
        # The last pass never planned (it failed after its collect, p2-r1): its ETags may be
        # promoted, but the actions it owed were never planned, so nothing is carried.
        changed = set(every)
    due = full_due(state, now, below_floor=below_floor) if full is None else full
    kind = pass_kind(state, now, changed, digest, below_floor=below_floor)
    reading = every & frozenset(always)
    if marks is not None:
        reading |= {r for r in every if marks.get(r) != state.queue_marks.get(r)}
    if kind == "quiet" and reading:
        kind = "essential" if below_floor else "partial"
    held: str | None = None
    if kind == "quiet":
        only: frozenset[str] | None = frozenset()
    elif kind == "essential":
        only = (frozenset(live if due else changed & live) | reading) & every
        held = QUOTA_HOLD
    elif kind == "full":
        only = None
    else:
        only = (frozenset(changed) | reading) & every
    if only is not None and kind != "quiet" and only >= every:
        only = None
    carried = every - only if only is not None else frozenset()
    return PassPlan(kind, only, carried, held, due, digest, pending, probes, marks or {})
