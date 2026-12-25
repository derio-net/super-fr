"""The merge-ref witness: when the PR's own CI already tested a queue combination's tree
(spec 2026-11-30-queue-followups-2 R8, R8a-R8d, §D).

A lone queue entry's combination has the same parents and the same tree as GitHub's PR merge
ref (`refs/pull/<n>/merge`). GitHub attaches the `pull_request` run to the PR head, not to
the merge commit it tested, and the `base_sha` it reports is the PR's base as it is NOW, so
the witness pins time instead: `main` only moves forward, so if the queue recorded `main` at
the parent at T and `main` reads the parent now, it read the parent the whole time between,
and a `pull_request` run created at or after T was triggered while the base was the parent.
That `main` only moves forward is the caller's to establish: `queue_exec.merge_ref_trust_allowed`
turns the witness off unless a ruleset blocks force-pushes now (super-fr#1861). A bypass actor's
rewind, or one made before the rule was added, is not seen.
GitHub recomputes the merge ref asynchronously after a base push (and on a retarget), so the
run must also be created at or after the committer date of the merge-ref commit it is
matched against: GitHub writes that commit, so a run created after it checked out it, or a
later identical one (review p3-r1, p3-r2). T itself comes only from the queue's own events
(`trust_since`), never from a commit date.

Pure: no git, no forge, no clock. The caller reads every input; anything it could not read
is passed as None and proves nothing (fail closed).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fr.triage.model import QueueLandEvent, QueueOpenEvent, QueueRecord
from fr.triage.queue_exec import slot_check
from fr.triage.timestamps import parse_aware
from fr.triage.wave_queue import Combo

PULL_REQUEST = "pull_request"


@dataclass(frozen=True)
class Proof:
    """A combination proven by its PR's CI (R8): the merge-ref commit *source* holds the
    same *tree*, and the gate *checks* ran on `pull_request` runs created at or after
    *since* (T) and after *source* was written."""

    source: str
    tree: str
    since: datetime
    checks: tuple[str, ...]


def trust_since(record: QueueRecord, parent: str) -> datetime | None:
    """T (R8b): when the queue's own events show `main` read *parent*. The latest
    `queue_land` whose `main` is *parent*, else, when *record*'s base is *parent*, its latest
    `queue_open` (an older fr's) or, with none (gates-and-queue R28: a record starts with its
    first event at its base), its first event; None when no event says so."""
    lands = [e.at for e in record.events if isinstance(e, QueueLandEvent) and e.main == parent]
    if lands:
        return max(lands)
    if record.base != parent:
        return None
    opens = [e.at for e in record.events if isinstance(e, QueueOpenEvent)]
    if opens:
        return max(opens)
    return record.events[0].at if record.events else None


def _gate_checks(
    checks: Sequence[Mapping[str, Any]], required: Sequence[str]
) -> list[Mapping[str, Any]]:
    """The checks that gate: those named in *required*, else every check (`slot_check`'s
    rule)."""
    if not required:
        return list(checks)
    names = set(required)
    return [c for c in checks if str(c.get("name")) in names]


def _ran_on_the_parent(
    check: Mapping[str, Any], since: datetime, number: int, default_branch: str
) -> bool:
    """R8d: *check* is a check run of an Actions run whose event is `pull_request`, that
    GitHub associates with PR *number* alone (`run_prs`, review p3-sec1: a run on the same
    head sha for another PR, against another base, tested another merge), and whose
    `created_at` is at or after *since* (max(T, the merge ref's committer date)). A status
    context (no run), any other event, a run listing no PR, another PR or more than one, an
    unreadable or naive time, or an earlier run is not. The Actions run exposes neither the
    merge commit it checked out nor the base it merged with (its `pull_requests` base is the
    PR's base NOW), so the run is bound to the merge by this PR number and the time bound,
    never by a sha. The run's `pull_requests` entry for PR *number* must also name
    *default_branch* as its base (`run_pr_bases`; missing is not, l-security-r1)."""
    if not check.get("workflow") or not check.get("run_id"):
        return False
    if check.get("run_event") != PULL_REQUEST or check.get("run_prs") != [number]:
        return False
    bases = check.get("run_pr_bases")
    if not isinstance(bases, Mapping) or not default_branch or bases.get(number) != default_branch:
        return False
    created = parse_aware(str(check.get("run_created_at") or ""))
    return created is not None and created >= since


def merge_ref_proof(
    combo: Combo,
    number: int,
    entry_head: str,
    default_now: str,
    since: datetime | None,
    merge_ref: tuple[str, tuple[str, ...], str, datetime | None] | None,
    tree: str,
    head_checks: Sequence[Mapping[str, Any]],
    required: Sequence[str],
    default_branch: str,
    peers: Sequence[int] | None,
) -> Proof | None:
    """The proof that *combo* (its own *tree*) is the tree its PR's CI tested, else None
    (R8). *number* is the entry's PR, *entry_head* the PR's head now, *default_now*
    `origin/<default>` fetched now, *since* T from `trust_since`, *merge_ref*
    `(sha, parents, tree, committed)` of `refs/pull/<n>/merge` fetched now (*committed* its
    committer date, None when unreadable), *head_checks*
    `commit_checks` on the entry head and *required* the gate check names the slot uses,
    *default_branch* the repo's default branch's name and *peers* the numbers of every PR,
    open or closed, from this repository whose head branch is the entry PR's (None when
    that list could not be read). Every condition must hold:

    - R8a: *combo* is its queue's first entry (one entry, built on the queue's base) and
      `main` is that parent now;
    - R8b: the queue's events give a T;
    - R8c: the merge ref's parents are exactly (parent, entry head), its tree is *tree*,
      and the PR head is still the entry's head;
    - R8d: the gate checks read green under `slot_check`, and each is a check run of a
      `pull_request` Actions run of PR *number* alone, created at or after both T and the
      merge-ref commit's committer date (a run created earlier may have checked out a stale
      merge, before GitHub recomputed it for a base push or a retarget). `commit_checks`
      keeps the latest run per (workflow, name), so a newer run of another PR or event is
      the one read, and it breaks the witness. The run's `pull_requests` entry for PR
      *number* names *default_branch* as its base;
    - no other PR, open or closed, has the entry PR's head branch (*peers* is exactly
      *number*): GitHub fills a run's `pull_requests` by matching the head branch, so a run
      triggered by another PR on the same head (against another base, closed since) would
      list this PR alone (l-security-r1).
    """
    if len(combo.chain) != 1 or len(combo.heads) != 1:
        return None
    if peers is None or list(peers) != [number]:
        return None
    parent, head = combo.parent, combo.heads[0]
    if parent != combo.base or default_now != parent:
        return None
    if since is None or merge_ref is None or not tree:
        return None
    source, parents, ref_tree, committed = merge_ref
    if not source or tuple(parents) != (parent, head) or ref_tree != tree:
        return None
    if committed is None or committed.tzinfo is None:
        return None
    bound = max(since, committed)
    if entry_head != head:
        return None
    verdict, _ = slot_check(head_checks, required, built_at=since, now=since, wait_minutes=0)
    if verdict.verdict != "green":
        return None
    gates = _gate_checks(head_checks, required)
    if not gates or not all(_ran_on_the_parent(c, bound, number, default_branch) for c in gates):
        return None
    names = tuple(sorted({str(c.get("name")) for c in gates}))
    return Proof(source=source, tree=tree, since=since, checks=names)
