"""Prove the outcome of one legacy collected close-out, never by its age (#2120)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from fr.ghclient import GhClient
from fr.triage.batch import dispatch_start, last_dispatch
from fr.triage.batch_drive import closeout_event, collected_item_id, collected_name
from fr.triage.errors import TriageError
from fr.triage.model import Batch, CloseoutEvent, CollectedCloseout, Judgements, Scope
from fr.triage.timestamps import parse_aware


@dataclass(frozen=True)
class Merge:
    number: int
    head: str
    at: datetime


def _merge(client: GhClient, repo: str, branch: str, base: str, since: datetime) -> Merge | None:
    """One exact, same-repo PR, confirmed individually. Only an empty list means absent."""
    rows = client.list_prs_by_head(repo, branch)
    if rows == []:
        return None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise TriageError(f"{branch}: incomplete or ambiguous PR history")
    row = rows[0]
    number, head = row.get("number"), row.get("headRefOid")
    created = parse_aware(str(row.get("createdAt")))
    merged = parse_aware(str(row.get("mergedAt")))
    if (
        type(number) is not int
        or number <= 0
        or str(row.get("url")).lower() != f"https://github.com/{repo}/pull/{number}".lower()
        or row.get("isCrossRepository") is not False
        or row.get("headRefName") != branch
        or not isinstance(head, str)
        or not re.fullmatch("[0-9a-f]{40}", head)
        or row.get("state") != "MERGED"
        or created is None
        or merged is None
        or not since.replace(microsecond=0) <= created <= merged
    ):
        raise TriageError(f"{branch}: no matching merged PR in {repo} for this start")
    view = client.pr_view(repo, number)
    if (
        not isinstance(view, dict)
        or view.get("state") != "MERGED"
        or view.get("head_ref") != branch
        or view.get("base_ref") != base
        or str(view.get("head_repo")).lower() != repo.lower()
        or view.get("head_oid") != head
        or not re.fullmatch("[0-9a-f]{40}", str(view.get("merge_commit")))
    ):
        raise TriageError(f"{repo}#{number}: could not confirm the merge of {branch} into {base}")
    return Merge(number, head, merged)


def _identity(marker: CollectedCloseout, repo: str) -> bool:
    name = collected_name(marker.branch)
    return bool(
        name
        and marker.repo.lower() == repo.lower()
        and marker.item == collected_item_id(marker.repo, name)
    )


def settled_start(batch: Batch, repo: str, markers: list[CollectedCloseout]) -> bool:
    """Only a start linked to this ended collection, never a separate batch close-out."""
    event = closeout_event(batch)
    if not event or not event.archive:
        return False
    matches = [m for m in markers if m.branch == event.archive and m.repo.lower() == repo.lower()]
    if len(matches) != 1:
        return False
    marker = matches[0]
    if not _identity(marker, repo) or event.at < marker.at or marker.closed == marker.merged:
        return False
    dispatch = last_dispatch(batch)
    if not dispatch or dispatch.at > marker.at:
        return False
    if marker.merged:
        return bool(marker.pr and marker.pr > 0 and marker.head and batch.id in marker.members)
    return (
        marker.pr is None
        and marker.head is None
        and not marker.members
        and not marker.files
        and not marker.closes
        and not marker.handed
        and batch.id in marker.planned
    )


def select(state: Judgements, scope: Scope, item: str) -> CollectedCloseout:
    matches = [m for m in state.closeouts if m.item == item]
    if len(matches) != 1:
        raise TriageError(f"expected exactly one collected close-out for {item}")
    marker = matches[0]
    repo = marker.repo.lower()
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9-]*/[a-z0-9_.-]+", repo)
        or not _identity(marker, repo)
        or (scope.kind == "org" and repo.split("/")[0] != scope.target.lower())
        or (scope.kind != "org" and repo not in (scope.repos or (scope.target.lower(),)))
        or sum(m.repo.lower() == repo and m.branch == marker.branch for m in state.closeouts) != 1
    ):
        raise TriageError(f"{item}: ambiguous or wrong repository, scope or archive branch")
    return marker


def _batches(state: Judgements, marker: CollectedCloseout) -> tuple[list[Batch], list[str]]:
    # Only recorded members can narrow the brief. If the verb stopped halfway through
    # writing the member events, do not drop the rest, or call the brief an archive.
    name = marker.repo.split("/")[1].lower()
    batches = {b.id: b for b in state.batches if b.repo_name == name}
    linked = [
        b.id
        for b in batches.values()
        if any(isinstance(e, CloseoutEvent) and e.archive == marker.branch for e in b.events)
    ]
    ids = marker.members or marker.planned or linked
    if (
        not ids
        or len(ids) != len(set(ids))
        or not set(ids) <= batches.keys()
        or not set(linked) <= set(ids)
    ):
        raise TriageError("missing, partial or inconsistent close-out membership")
    return [batches[key] for key in ids], linked


def prove(
    state: Judgements,
    marker: CollectedCloseout,
    client: GhClient,
    *,
    branch_absent: Callable[[str, str], bool],
    inactive: bool,
) -> tuple[CollectedCloseout, str]:
    batches, linked = _batches(state, marker)
    repo = marker.repo
    base = client.repo_default_branch(repo)
    if not isinstance(base, str) or not base.strip():
        raise TriageError(f"cannot read the default branch of {repo}")
    numbers: set[int] = set()
    archives = {marker.pr} if marker.pr is not None else set()
    proofs: list[str] = []
    for batch in batches:
        start, dispatch = dispatch_start(batch), last_dispatch(batch)
        event = closeout_event(batch)
        if (
            not start
            or not dispatch
            or not dispatch.branch
            or dispatch.at > marker.at
            or dispatch.branch == marker.branch
            or (event and (event.archive != marker.branch or event.at < marker.at))
        ):
            raise TriageError(f"{batch.id}: missing dispatch or a different start")
        pr = _merge(client, repo, dispatch.branch, base, start.at)
        if pr is None or pr.at > marker.at or pr.number in numbers:
            raise TriageError(f"{batch.id}: no distinct merge before the close-out")
        numbers.add(pr.number)
        proofs.append(f"{batch.id} #{pr.number}")
        for entry in batch.events:
            if entry.at < start.at:
                continue
            if entry.kind in ("approval", "update", "enqueue", "red_handback", "handback_owed"):
                if entry.pr != pr.number:
                    raise TriageError(f"{batch.id}: conflicting dispatch PR numbers")
            elif entry.kind == "closeout_handback" and entry.item == marker.item:
                archives.add(entry.pr)
            elif (
                entry.kind == "closeout"
                and entry.archive == marker.branch
                and entry.archived is not None
            ):
                archives.add(entry.archived)
            elif entry.kind == "archive_conflict" and entry.at >= marker.at:
                archives.add(entry.pr)
            elif entry.kind == "cancel":
                raise TriageError(f"{batch.id}: cancelled dispatch")
    archive = _merge(client, repo, marker.branch, base, marker.at)
    proof = ", ".join(proofs)
    if archive:
        if (
            archive.number in numbers
            or archives - {archive.number}
            or (marker.head is not None and marker.head != archive.head)
        ):
            raise TriageError("archive PR or head differs from the recorded proof")
        return marker.model_copy(
            update={
                "merged": True,
                "pr": archive.number,
                "head": archive.head,
                "members": marker.members or linked,
            }
        ), f"merged archive #{archive.number}; {proof}"
    if (
        archives
        or marker.head is not None
        or marker.members
        or marker.files
        or marker.closes
        or marker.handed
        or not marker.planned
        or set(linked) - set(marker.planned)
    ):
        raise TriageError("no archive PR found but recorded work is outstanding or incomplete")
    if not inactive:
        raise TriageError("no archive PR: confirm the session has stopped with --inactive")
    if not branch_absent(repo, marker.branch):
        raise TriageError(f"{marker.branch} still exists; cannot rule out an outstanding archive")
    return marker.model_copy(update={"closed": True}), f"closed without an archive; {proof}"
