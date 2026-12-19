"""Prove the outcome of one legacy collected close-out, never by its age (#2120)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from fr.ghclient import GhClient
from fr.triage.batch import dispatch_start, distrust, last_dispatch
from fr.triage.batch_drive import collected_item_id, collected_name
from fr.triage.collect import ClientForge, read_config_lenient
from fr.triage.errors import TriageError
from fr.triage.model import (
    Batch,
    CollectedCloseout,
    Judgements,
    Scope,
    TriageConfig,
    trusted_logins,
)
from fr.triage.timestamps import parse_aware


@dataclass(frozen=True)
class Merge:
    number: int
    head: str
    at: datetime


def _merge(
    client: GhClient, repo: str, branch: str, base: str, since: datetime, allowed: frozenset[str]
) -> Merge | None:
    """One exact, same-repo PR, confirmed individually. Only an empty list means absent."""
    rows = client.list_prs_by_head(repo, branch)
    if rows == []:
        return None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise TriageError(f"{branch}: incomplete or ambiguous PR history")
    row = rows[0]
    number, head = row.get("number"), row.get("headRefOid")
    author = row.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    created = parse_aware(str(row.get("createdAt")))
    merged = parse_aware(str(row.get("mergedAt")))
    if (
        type(number) is not int
        or number <= 0
        or str(row.get("url")).lower() != f"https://github.com/{repo}/pull/{number}".lower()
        or row.get("isCrossRepository") is not False
        or not isinstance(login, str)
        or distrust(login, row["isCrossRepository"], allowed) is not None
        or row.get("headRefName") != branch
        or not isinstance(head, str)
        or not re.fullmatch("[0-9a-f]{40}", head)
        or row.get("state") != "MERGED"
        or created is None
        or merged is None
        or not since <= created <= merged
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


def settled_starts(state: Judgements, repo: str) -> set[str]:
    """End only linked starts for which the whole recorded proof still agrees."""
    settled: set[str] = set()
    for marker in state.closeouts:
        if not _identity(marker, repo) or marker.closed == marker.merged:
            continue
        try:
            proof = _evidence(state, marker)
        except TriageError:
            continue
        if marker.merged:
            if (
                marker.pr is None
                or marker.pr <= 0
                or not re.fullmatch("[0-9a-f]{40}", marker.head or "")
                or proof.archives != {marker.pr}
                or not set(proof.linked) <= set(marker.members)
            ):
                continue
        elif not proof.can_close(marker):
            continue
        settled.update(proof.linked)
    return settled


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
        or sum(m.branch == marker.branch for m in state.closeouts) != 1
    ):
        raise TriageError(f"{item}: ambiguous or wrong repository, scope or archive branch")
    return marker


@dataclass
class Evidence:
    batches: list[Batch]
    linked: list[str]
    archives: set[int]
    claimed: dict[int, str | None]  # dispatch owner, or None for another archive

    def can_close(self, marker: CollectedCloseout) -> bool:
        return bool(
            marker.planned
            and not self.archives
            and marker.head is None
            and not marker.members
            and not marker.files
            and not marker.closes
            and not marker.handed
        )


def _superseded(
    state: Judgements, marker: CollectedCloseout, batch: Batch, branch: str | None, at: datetime
) -> bool:
    """A closed, unmerged collection makes its batch eligible for a later retry."""
    matches = [m for m in state.closeouts if m.branch == branch]
    if len(matches) != 1:
        return False
    old = matches[0]
    return (
        _identity(old, marker.repo)
        and old.closed
        and not old.merged
        and old.at <= at < marker.at
        and batch.id in (old.members or old.planned)
        and (old.pr is None or old.pr > 0)
        and all(
            e.pr == old.pr
            for b in state.batches
            for e in b.events
            if e.kind == "closeout_handback" and e.item == old.item
        )
    )


def _evidence(state: Judgements, marker: CollectedCloseout) -> Evidence:
    """Check all claimants, not just the batches the brief remembered to name."""
    name = marker.repo.split("/")[1].lower()
    batches = {b.id: b for b in state.batches if b.repo_name == name}
    linked = [
        b.id
        for b in batches.values()
        if any(e.kind == "closeout" and e.archive == marker.branch for e in b.events)
    ]
    ids = marker.members or marker.planned or linked
    selected = set(ids)
    if (
        not ids
        or len(ids) != len(selected)
        or not selected <= batches.keys()
        or not set(linked) <= selected
        or sum(m.item == marker.item or m.branch == marker.branch for m in state.closeouts) != 1
    ):
        raise TriageError("missing, partial or inconsistent close-out membership")
    archives = {marker.pr} if marker.pr is not None else set()
    branches = {marker.branch}
    for key in ids:
        dispatch = last_dispatch(batches[key])
        if (
            not dispatch
            or dispatch.at > marker.at
            or not dispatch.branch
            or dispatch.branch in branches
        ):
            raise TriageError(f"{key}: missing or ambiguous dispatch")
        branches.add(dispatch.branch)
    claimed: dict[int, str | None] = {
        m.pr: None
        for m in state.closeouts
        if m.repo.lower() == marker.repo.lower() and m.item != marker.item and m.pr is not None
    }
    for batch in state.batches:
        member = batch.id in selected
        start = dispatch_start(batch) if member else None
        current = False
        for e in batch.events:
            if e is start:
                current = True
            if e.kind == "closeout_handback" and e.item == marker.item:
                if not member or e.at < marker.at:
                    raise TriageError(f"{batch.id}: unexplained archive handback")
                archives.add(e.pr)
            if batch.repo_name != name:
                # The legacy readers join by branch alone. Do not change their answer
                # for a different repository that reused this collection name.
                if e.kind == "closeout" and e.archive == marker.branch:
                    raise TriageError(f"{batch.id}: archive branch shared across repositories")
                continue
            if e.kind == "closeout" and e.archive != marker.branch and e.archived is not None:
                claimed[e.archived] = None
            if (e.kind == "closeout_handback" and e.item != marker.item) or (
                e.kind == "archive_conflict" and (not member or e.at < marker.at)
            ):
                claimed[e.pr] = None
            if e.kind == "dispatch" and not member and e.branch in branches:
                raise TriageError(f"{batch.id}: another batch claims the same branch")
            if e.kind in ("approval", "update", "enqueue", "red_handback", "handback_owed"):
                other = claimed.setdefault(e.pr, batch.id)
                if other != batch.id and (member or other in selected):
                    raise TriageError(f"{batch.id}: conflicting PR ownership")
            if not member:
                continue
            if e.kind == "closeout":
                if e.archived is None and _superseded(state, marker, batch, e.archive, e.at):
                    continue
                if e.archive != marker.branch or e.at < marker.at:
                    raise TriageError(f"{batch.id}: a different close-out start")
                if e.archived is not None:
                    archives.add(e.archived)
            elif e.kind == "archive_conflict" and e.at >= marker.at:
                archives.add(e.pr)
            elif e.kind == "cancel" and (current or not start or e.at > start.at):
                raise TriageError(f"{batch.id}: cancelled dispatch")
    if len(archives) > 1 or archives.intersection(claimed):
        raise TriageError("conflicting archive PR evidence")
    return Evidence([batches[key] for key in ids], linked, archives, claimed)


def prove(
    state: Judgements,
    marker: CollectedCloseout,
    client: GhClient,
    *,
    branch_absent: Callable[[str, str], bool],
    inactive: bool,
) -> tuple[CollectedCloseout, str]:
    evidence = _evidence(state, marker)
    repo = marker.repo
    config, _ = read_config_lenient(ClientForge(client), repo)
    config = config or TriageConfig()
    allowed = trusted_logins(config, None if config.pr_authors else client.viewer_login())
    base = client.repo_default_branch(repo)
    if not isinstance(base, str) or not base.strip():
        raise TriageError(f"cannot read the default branch of {repo}")
    numbers: set[int] = set()
    proofs: list[str] = []
    for batch in evidence.batches:
        start, dispatch = dispatch_start(batch), last_dispatch(batch)
        if not start or not dispatch:
            raise TriageError(f"{batch.id}: missing dispatch")
        pr = _merge(client, repo, dispatch.branch, base, start.at, allowed)
        if (
            pr is None
            or pr.at > marker.at
            or pr.number in numbers
            or evidence.claimed.get(pr.number, batch.id) != batch.id
        ):
            raise TriageError(f"{batch.id}: no distinct merge before the close-out")
        numbers.add(pr.number)
        proofs.append(f"{batch.id} #{pr.number}")
        for entry in batch.events:
            if entry.at < start.at:
                continue
            if entry.kind in ("approval", "update", "enqueue", "red_handback", "handback_owed"):
                if entry.pr != pr.number:
                    raise TriageError(f"{batch.id}: conflicting dispatch PR numbers")
    archive = _merge(client, repo, marker.branch, base, marker.at, allowed)
    proof = ", ".join(proofs)
    if archive:
        if (
            archive.number in numbers
            or archive.number in evidence.claimed
            or evidence.archives - {archive.number}
            or (marker.head is not None and marker.head != archive.head)
        ):
            raise TriageError("archive PR or head differs from the recorded proof")
        return marker.model_copy(
            update={
                "merged": True,
                "pr": archive.number,
                "head": archive.head,
                "members": marker.members or evidence.linked,
            }
        ), f"merged archive #{archive.number}; {proof}"
    if not evidence.can_close(marker):
        raise TriageError("no archive PR found but recorded work is outstanding or incomplete")
    if not inactive:
        raise TriageError("no archive PR: confirm the session has stopped with --inactive")
    if not branch_absent(repo, marker.branch):
        raise TriageError(f"{marker.branch} still exists; cannot rule out an outstanding archive")
    return marker.model_copy(update={"closed": True}), f"closed without an archive; {proof}"
