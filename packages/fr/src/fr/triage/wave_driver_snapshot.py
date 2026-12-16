"""The wave driver's snapshot assembly and collect (spec 2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Any

from fr.hostclient import FORGE_ERRORS
from fr.labels import APPROVED_FR, gate_held
from fr.triage import batch_closeout as collected
from fr.triage.approval import (
    ApprovalVerdict,
    First,
    Unlabelled,
    judge_approval,
    untrusted_label,
    view_waits,
)
from fr.triage.batch import (
    allowed_authors,
    batch_pr,
    batch_repo,
    batch_workflow,
    derive_batch_stage,
    foreign_batch_prs,
    lifecycle_events,
    merged_labels,
    pr_open_queue,
    recorded_branch,
)
from fr.triage.batch_closeout import UNREAD_CLONE, UNREAD_PLACEMENT
from fr.triage.batch_drive import (
    STALE_CLOSEOUT,
    GateLedger,
    Snapshot,
    awaiting_unlabelled,
    checks_verdict,
    closeout_due,
    closeout_event,
    closeout_item_id,
    closeout_of,
    collected_candidate,
    collected_name,
    default_selection,
    fact_ledger_unknown,
    fact_ledgers,
    finished_waves,
    is_finished,
    queue_landed_by_repo,
)
from fr.triage.batch_drive_types import LivePr
from fr.triage.batch_preflight import _find as _find
from fr.triage.batch_preflight import _replace as _replace
from fr.triage.check import batch_awaits_live
from fr.triage.checkouts import unclone_reasons
from fr.triage.ci_rerun import batch_handed_back, closeout_handed_back
from fr.triage.claim_sync import ClaimEnv, ClaimOp, plan_sync
from fr.triage.claims import held_map, held_members
from fr.triage.dedupe import candidates
from fr.triage.errors import TriageError
from fr.triage.intake import rejected_by_batch
from fr.triage.ledger import LedgerRead, closeout_read, gated_rows_at
from fr.triage.model import Batch, CancelEvent, CollectedCloseout, Facts, Judgements
from fr.triage.operator_entries import lineage_reads, operator_reads
from fr.triage.queue_requests import reader_repos
from fr.triage.readiness import fact_cursor_details, fact_cursors
from fr.triage.runview import placement_tip
from fr.triage.scope_config import scope_id
from fr.triage.timestamps import parse_aware
from fr.triage.wave_driver_ports import DriverPorts, DriverState
from fr.triage.wave_driver_reach import ForgeReadError
from fr.triage.wave_queue import queue_landed


def _chosen(ports: DriverPorts, batches: list[Batch], named: list[str] | None) -> list[Batch]:
    """The batches to drive: those named; else every batch with a wave; else all."""
    if named:
        return [_find(ports, batches, b) for b in named]
    selected = default_selection(batches)
    return [b for b in batches if b.id in selected]


def _settled(batch: Batch) -> bool:
    """Whether *batch* is finished on its events alone, with no forge read: cancelled,
    or its archive PR merged by a driver."""
    event = closeout_event(batch)
    lifecycle = lifecycle_events(batch)
    cancelled = bool(lifecycle) and isinstance(lifecycle[-1], CancelEvent)
    return cancelled or (event is not None and event.archived is not None)


def _op_repo(env: ClaimEnv, op: ClaimOp, repos: Mapping[str, str]) -> str | None:
    """The repo *op* writes in: a settle's is its key's (it may hold no batch), any other
    op's is its batch's."""
    if op.kind == "settle":
        return env.owner_repo(op.key)
    return repos.get(op.batch or "")


class SnapshotMixin(DriverState):
    """The wave driver's snapshot assembly and collect."""

    _claims: ClaimEnv | None
    _queue_needs: dict[str, list[str]]

    # ------------------------------------------------------------------ snapshot

    def snapshot(
        self,
        facts: Facts,
        judgements: Judgements,
        now: datetime,
        carried: frozenset[str] = frozenset(),
    ) -> Snapshot:
        """Every batch of the file, with the selection marked: the in-flight cap and
        the dependencies read them all, the actions only the selection (rg-3).

        A *carried* repo (a paced pass did not read it, spec 2026-10-12-quota-pacing R10)
        is not unread: its batches count and dispatch as usual. But no live read is made
        for them (PR view, required checks, merge commit, hand close-out, archive PRs,
        claim and export reads), so none is merged, closed out or archived this pass."""
        repos = {b.id: r for b in judgements.batches if (r := batch_repo(b, facts)) is not None}
        # A repo collect skipped (org or group scope: its lists or config failed) still
        # resolves its batches, but with no PRs, so a pr-open or merged one would read
        # as dispatched and a proposed one dispatch on default config. Its batches sit
        # this pass out; the in-flight cap and dependencies still count them (gh#921).
        unread = {s.repo: s.reason for s in facts.skipped}
        unread = {**unclone_reasons(repos.values(), self.checkout_paths), **unread}
        chosen = _chosen(self.ports, judgements.batches, self.named)
        self._unread = {r: why for r, why in unread.items()
                        if any(repos.get(b.id) == r for b in chosen)}  # fmt: skip
        self._left_out = {
            b.id: repos[b.id] for b in chosen if repos.get(b.id) in unread and not _settled(b)
        }
        chosen = [b for b in chosen if repos.get(b.id) not in unread]
        ids = {b.id for b in chosen}
        stages = {b.id: derive_batch_stage(b, facts) for b in judgements.batches}
        landed = queue_landed(judgements.queues)  # the queue's: merged, read OPEN or not
        queued = queue_landed_by_repo(judgements.queues)  # R5: due at once, per repo
        queue = tuple(
            e
            for e in pr_open_queue(judgements.batches, facts, judgements.issues, landed=landed)
            if e.batch.id in ids and repos.get(e.batch.id) not in carried
        )
        live: dict[str, LivePr] = {}
        approvals: dict[str, ApprovalVerdict] = {}
        merged_at: dict[str, datetime] = {}
        released: set[str] = set()
        archived: set[str] = set()
        unverified: set[str] = set()
        adopted: dict[str, LivePr] = {}
        archives: dict[str, tuple[LivePr, ...]] = {}
        due: list[Batch] = []
        stale: list[Batch] = []  # recorded close-outs old enough to ask the runner about
        retry: set[str] = set()  # R9: quiet holds whose inputs on fr changed since (p8-r5)
        # p2-r3: a repo only a queue request names is read too (`queue add` takes any)
        qrepos = reader_repos(repos, judgements.queue_requests, scope_id(self.scope),
                              facts.repos)  # fmt: skip
        placements = self._placements(qrepos, unread)  # R30: a carried repo is read too
        try:
            for e in queue:
                repo = repos[e.batch.id]
                client = self.client(facts, repo)
                view = client.pr_view(repo, e.pr.number)
                verdict, failing = checks_verdict(
                    client.pr_required_checks(repo, e.pr.number),
                    e.pr.checks or {},
                    ci_none=self._ci_none(repo),
                )
                head = str(view.get("head_oid") or "")
                approvals[e.batch.id], _ = judge_approval(
                    e.batch.events, e.pr.number, head, view.get("labels"),
                    self._live_patch_ids(facts, repo, view), waits=view_waits(e.batch.events, view),
                )  # fmt: skip
                if isinstance(approvals[e.batch.id], First) and (why := untrusted_label(
                    self.trust(facts, repo), e.pr.number, APPROVED_FR.name
                )) is not None:  # fmt: skip  # hardening-2 R1; the board says why (l-errors-r2b)
                    approvals[e.batch.id] = Unlabelled(why)
                live[e.batch.id] = self._cancelled_only(
                    client,
                    repo,
                    LivePr(
                        number=e.pr.number,
                        state=str(view.get("state")),
                        draft=bool(view.get("draft")),
                        head=str(view.get("head_oid") or ""),
                        checks=verdict,
                        failing=failing,
                        head_ref=e.pr.head_ref,
                        trusted=True,  # the queue holds `batch_pr`s only (gh#936)
                        labels=tuple(str(n) for n in view.get("labels") or ()),
                        base=str(view.get("base_ref") or ""),
                        mergeable=str(view.get("mergeable") or ""),  # R17: the conflict probe
                        merge_state=str(view.get("merge_state") or ""),
                        url=e.pr.url,
                        files=tuple(e.pr.files),  # queue-overlap-authority §B: the order
                    ),
                    batch_handed_back(e.batch.events, e.pr.number, head),
                )
            # Every landed batch, selected or not: adopting a finished close-out is
            # bookkeeping (gh#990). Only the selection is read further.
            for b in judgements.batches:
                if stages[b.id] not in ("merged", "partial") or b.id not in repos:
                    continue
                if repos[b.id] in unread:
                    continue
                if repos[b.id] in carried:  # nothing read: unknown, so nothing planned
                    if closeout_event(b) is None:
                        unverified.add(b.id)
                    continue
                mine = b.id in ids
                event = closeout_of(b, judgements.closeouts)  # a closed collected PR: owed
                place = placements.get(repos[b.id], "repo")
                # R8: no PR, no session; unread settings are no `repo` (p8-r4); an unread
                # clone goes the gh#991 way: every read of it fails, so nothing is planned
                quiet = place != "repo" and not place.startswith(UNREAD_CLONE)
                if event is None:
                    repo = repos[b.id]
                    pr = batch_pr(b, facts)
                    if place.startswith(UNREAD_PLACEMENT):  # nothing else is read: a Need
                        if mine:
                            when = parse_aware(pr.merged_at if pr else None)
                            merged_at[b.id] = when or self._first_seen.setdefault(b.id, now)
                        continue
                    merge = (
                        str(self.client(facts, repo).pr_view(repo, pr.number).get("merge_commit")
                            or "")
                        if pr is not None
                        else ""
                    )  # fmt: skip
                    gone = self._archived(repo, merge, recorded_branch(b) if quiet else None)
                    if gone is None:  # plan mode, an unreadable clone (gh#991)
                        unverified.add(b.id)
                        continue
                    if gone:
                        archived.add(b.id)
                        continue
                    hand = None if quiet else self._hand_closeout(facts, repo, b)
                    if hand is not None and (mine or hand.state == "MERGED"):
                        adopted[b.id] = hand
                        continue
                    if not mine:
                        continue
                    when = parse_aware(pr.merged_at if pr else None)
                    merged_at[b.id] = when or self._first_seen.setdefault(b.id, now)
                    shipped = self._released(repo, merge)
                    if shipped is None:
                        unverified.add(b.id)
                        continue
                    if shipped:
                        released.add(b.id)
                    if closeout_due(released=b.id in released, merged_at=merged_at[b.id], now=now,
                                    queued=b.id in queued.get(repo, frozenset())):  # fmt: skip
                        if quiet:  # in process: no runner item, no collected wait
                            if self._quiet_inputs_moved(repo, b):
                                retry.add(b.id)
                        else:
                            due.append(b)
                    continue
                if event.archived is not None or not mine:
                    continue  # its archive PR was merged by the driver: finished
                if collected_name(event.archive or "") is not None:
                    continue  # a collected close-out: read once per marker (_collected_reads)
                archives[repos[b.id]] = (
                    *archives.get(repos[b.id], ()),
                    *self._archive_prs(facts, repos[b.id], b, event),
                )
                if now - event.at >= STALE_CLOSEOUT:  # is its tab still live? (gh#1025)
                    stale.append(b)
            self._queue_needs, self._queue_live = {}, live
            queue_reads = self._wave_queue_reads(facts, judgements, qrepos, {*unread, *carried})
            queue_reads["queue_housekeeping"] = self._housekeeping_reads(
                facts, judgements, qrepos, {*unread, *carried}
            )
            queue_reads.update(operator_reads(self, facts, judgements, qrepos, {*unread, *carried}))
            queue_reads["queue_released"] = self._ops_pre_reads(
                facts, judgements, qrepos, queue, live, {*unread, *carried}
            )
            queue_reads.update(lineage_reads(
                self, facts, judgements, qrepos, live, queue_reads["bases"], {*unread, *carried},
                reads=queue_reads,
            ))  # fmt: skip
        except FORGE_ERRORS as exc:
            raise ForgeReadError(f"a forge read failed: {exc}", code=1) from exc
        done_waves = finished_waves(judgements.batches, stages)
        # A carried repo's issues and claim comments are current (its probes answered
        # unchanged), so its owed claims are planned like any read repo's (p2-r6).
        claim_plan = self._claim_plan(facts, judgements, repos, unread, now)
        open_markers = {c.repo for c in judgements.closeouts if not (c.merged or c.closed)}
        default_branch = {
            r: self._default_branch(r)
            for r in {*archives, *(open_markers - unread.keys() - carried)}
        }
        closing_sessions = self.yes and not self.keep_sessions
        sessions = frozenset[str]()
        self._probes = {}
        if closing_sessions:
            finished = [
                b
                for b in chosen
                if b.id in repos and is_finished(b, stages[b.id], archives.get(repos[b.id], ()))
            ]
            sessions = self._sessions(facts, finished, repos)
        existing, probed = frozenset[str](), frozenset[str]()
        if self.yes:
            existing, _ = self._existing(facts, due, repos)
            stale_live, asked = self._existing(facts, stale, repos, soft=True)
            existing |= stale_live
            probed = frozenset(b.id for b in stale if closeout_item_id(repos[b.id], b.id) in asked)
        idle = self._idle(facts, chosen, repos, stages, archives, now) if self.yes else ()
        session_status = self._batch_sessions(facts, chosen, repos, live) if self.yes else {}
        ledgers = self._ledgers(facts, judgements, stages, repos, ids, {*unread, *carried})
        reads = self._collected_reads(facts, judgements, repos, due, {*unread, *carried}, now)
        live_items, asked_items = reads.pop("live"), reads.pop("asked")
        return Snapshot(
            closeouts=tuple(judgements.closeouts),
            closeout_waits=self._closeout_waits(due, repos),
            **reads,
            approvals=approvals,
            cursors=fact_cursors(queue),
            cursor_details=fact_cursor_details(queue),
            batches=tuple(judgements.batches),
            stages=stages,
            queue=queue,
            live=live,
            repos=repos,
            now=now,
            max_inflight=self.max_inflight,
            merged_at=merged_at,
            dep_labels=merged_labels(judgements.batches, stages, facts),
            released=frozenset(released),
            archives=archives,
            existing=existing | live_items,
            closeout_probed=probed | asked_items,
            idle=idle,
            session_status=session_status,
            scope_args=tuple(self.scope_args),
            warned=frozenset(self.warned),
            close_sessions=closing_sessions,
            sessions=sessions,
            selected=frozenset(ids),
            unfinished_waves=self._unfinished,
            duplicate_groups=len(candidates(facts, judgements)),
            dedupe_command=shlex.join(["fr", "triage", "check", *self.scope_args]),
            archived=frozenset(archived),
            adopted=adopted,
            foreign={b.id: found for b in chosen if (found := tuple(foreign_batch_prs(b, facts)))},
            scope_id=scope_id(self.scope),
            default_branch=default_branch,
            unverified=frozenset(unverified),
            finished=done_waves,
            awaiting=frozenset(b.id for b in judgements.batches if batch_awaits_live(b, facts)),
            rejected=rejected_by_batch(judgements.batches, facts),
            refused={b.id: why for b in chosen if (why := self.adapter.refusal(b)) is not None},
            ledgers=ledgers,
            loose_ledgers=self.ports.loose_ledgers(self, facts, judgements, {*unread, *carried}),
            awaiting_unlabelled=awaiting_unlabelled(facts),
            ledger_unknown=fact_ledger_unknown(judgements.batches, facts, stages),
            post_merge_repos=frozenset(
                r for r in set(qrepos.values()) if facts.config_for(r).post_merge
            )
            if self.adapter.kind == "host"
            else frozenset(),
            placements=placements,
            closeout_retry=frozenset(retry),
            **queue_reads,
            **claim_plan,
        )

    def _ledgers(
        self,
        facts: Facts,
        judgements: Judgements,
        stages: Mapping[str, str],
        repos: Mapping[str, str],
        selected: set[str],
        unread: set[str],
    ) -> dict[str, GateLedger]:
        """The gate ledger of every landed batch (exit-gates R13, R14): the merged PR's
        labels from facts and, for a selected batch a post-merge gate holds, the rows it
        gates on the default branch. Rows that cannot be read stay unknown (None)."""
        ledgers = fact_ledgers(judgements.batches, facts, stages)
        for batch in judgements.batches:
            ledger = ledgers.get(batch.id)
            repo = repos.get(batch.id)
            if (
                ledger is None
                or repo is None
                or repo in unread
                or batch.id not in selected
                or closeout_event(batch) is not None
                or not gate_held(ledger.labels)
            ):
                continue
            read = self._gated_rows(repo, recorded_branch(batch), batch.id)
            if read is not None:
                ledgers[batch.id] = replace(
                    ledger,
                    rows=read.rows,
                    run_gate=read.run_gate,
                    run_gate_inherited=read.run_gate_inherited,
                    ops_promoted=read.ops_promoted,
                    promoted=read.promoted,
                    promotion_unknown=read.promotion_unknown,
                    run=read.run,
                    envs=read.envs,
                    blockers=read.blockers,
                    blockers_unknown=read.blockers_unknown,
                )
        return ledgers

    def _gated_rows(self, repo: str, branch: str, label: str) -> LedgerRead | None:
        """*branch*'s gated rows at `origin/<default>` (R14); *label* names it in a report."""
        try:
            checkout = self._fetched_reader(repo)
            tip = f"origin/{checkout.default_branch()}"
            key = (repo, f"{checkout.rev_parse(tip)} {placement_tip(checkout)}", branch)
            if key not in self._ledger_rows:
                self._ledger_rows[key] = gated_rows_at(checkout, tip, branch, blockers=True)
            return self._ledger_rows[key]
        except TriageError as exc:
            self._report_once(
                f"ledger\0{label}\0{exc}",
                f"cannot read the rows {label}'s gates hold on {repo}'s default branch "
                f"({exc}); no fr:awaiting-live label and no gate pass is planned for it",
            )
            return None

    def _collected_reads(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: Mapping[str, str],
        due: Sequence[Batch],
        skip: set[str],
        now: datetime,
    ) -> dict[str, Any]:
        """R15, §D: the driver's OWN reads of each unfinished collected close-out, by item,
        for `review_reasons`: its trusted PR on its branch (checks only at the recorded
        head), the git diff and commits from the default branch to the recorded head, the
        issues its body closes, the issues its members' narrowing decisions name now, and
        whether its branch is pushed; a closed marker's PR open again; and, with --yes,
        which items a runner holds live (a hand marker is asked of no runner) and which
        were asked. Snapshot keyword arguments, plus `live` and `asked`."""
        prs: dict[str, LivePr] = {}
        diff: dict[str, frozenset[str] | None] = {}
        commits: dict[str, tuple[str, ...] | None] = {}
        migration: dict[str, frozenset[str] | None] = {}
        body_closes: dict[str, frozenset[str]] = {}
        narrowed: dict[str, frozenset[str] | None] = {}
        pushed: set[str] = set()
        reopened: dict[str, LivePr] = {}
        revived: dict[str, LivePr] = {}
        revived_extra: dict[str, tuple[int, ...]] = {}
        approvals: dict[str, ApprovalVerdict] = {}
        asked: set[str] = set()
        probes: dict[str, list[Any]] = {}
        by_id = {b.id: b for b in judgements.batches}

        def probe(name: str, item: str, repo: str, batch: Batch | None) -> None:
            group = self.group_of(batch) if batch is not None else None
            probes.setdefault(name, []).append(self.ports.work_item(
                id=item, unit="run", workflow=batch_workflow(batch) if batch else "fr-goal",
                repo=repo, parent=None, inputs=(),
                payload={"kind": "closeout", **({"group": group} if group else {})},
                tracking=None,
            ))  # fmt: skip

        def git_read(m: CollectedCloseout) -> None:
            try:
                checkout = self._fetched_reader(m.repo)
                if m.item and checkout.remote_branch_exists(m.branch):
                    pushed.add(m.item)
                if not m.head or not checkout.reach_commit(m.head, m.branch):
                    diff[m.item] = commits[m.item] = None
                    return
                ref = f"origin/{checkout.default_branch()}"
                diff[m.item] = checkout.changed_status(ref, m.head)
                since = checkout.commits_since(ref, m.head)
                commits[m.item] = since
                if len(since) == 2 and since[0] == m.head:
                    # R16: the verb's migration commit, the older of the two (newest first)
                    migration[m.item] = checkout.changed_status(ref, since[1])
                tip = ref
                names: set[str] = set()
                for bid in m.members:
                    if bid in by_id:
                        read = closeout_read(checkout, tip, recorded_branch(by_id[bid]), m.repo)
                        names |= {n.lower() for n in read.narrowed}
                narrowed[m.item] = frozenset(names)
            except TriageError:
                diff.setdefault(m.item, None)
                commits.setdefault(m.item, None)
                migration.setdefault(m.item, None)  # no migration commit is read as none
                narrowed[m.item] = None

        try:
            for m in judgements.closeouts:
                if m.repo in skip or m.merged:
                    continue
                client, allowed = self.client(facts, m.repo), allowed_authors(m.repo, facts)
                found = self.ports.live_head_prs(client, m.repo, m.branch, allowed)
                if m.closed:  # p6b-r10: a closed close-out's PR open again
                    again = next((p for p in found if p.state == "OPEN"
                                  and p.number == m.pr), None)  # fmt: skip
                    if again is not None:
                        reopened[m.item] = again
                    late = sorted((p for p in found if p.state == "OPEN" and p.trusted),
                                  key=lambda p: -p.number)  # fmt: skip
                    if m.pr is None and late:  # R7: ended with no PR, its session pushed later
                        revived[m.item] = late[0]
                        if len(late) > 1:
                            revived_extra[m.item] = tuple(p.number for p in late[1:])
                    continue
                mine = [p for p in found if p.trusted]
                pick = next(
                    (p for state in ("OPEN", "MERGED", "CLOSED") for p in
                     sorted(mine, key=lambda x: -x.number) if p.state == state), None,
                )  # fmt: skip
                git_read(m)
                if pick is None:
                    first = next((by_id[b] for b in m.planned if b in by_id), None)
                    if m.runner != "hand":
                        probe(m.runner, m.item, m.repo, first)
                    else:
                        asked.add(m.item)  # no runner holds a hand run: asked, never live
                    continue
                view = client.pr_view(m.repo, pick.number)
                body_closes[m.item] = frozenset(
                    collected.closes_from_body(str(view.get("body") or ""))
                )
                head = str(view.get("head_oid") or pick.head)
                pick = replace(pick, head=head)
                if pick.state == "OPEN":
                    if pick.number == m.pr:  # gh#1497: settled as a `closeout` queue entry
                        approvals[m.item] = self._closeout_approval(facts, judgements, m.repo,
                                                                    pick.number, view)  # fmt: skip
                    key = (m.repo, pick.number)
                    fact = facts.find_pr(*key)
                    # p6b-r2: only results for the head that will merge; none is pending
                    counts = (
                        (fact.checks or {}) if fact is not None and fact.head_oid == head else {}
                    )
                    # every open head: an approved one merges too (gh#1497)
                    required = client.pr_required_checks(m.repo, pick.number)
                    verdict, failing = checks_verdict(
                        required, counts, ci_none=self._ci_none(m.repo)
                    )
                    pick = replace(pick, checks=verdict, failing=failing,
                                   base=str(view.get("base_ref") or ""),
                                   mergeable=str(view.get("mergeable") or ""),
                                   merge_state=str(view.get("merge_state") or ""))  # fmt: skip
                    pick = self._cancelled_only(client, m.repo, pick, closeout_handed_back(
                        (ev for b in m.members if b in by_id for ev in by_id[b].events),
                        m.item, head, m.handed))  # fmt: skip
                prs[m.item] = pick
            if self.yes:
                for repo in sorted({repos[b.id] for b in due if b.id in repos} - skip):
                    _, item = collected_candidate(
                        repo, judgements.batches, repos, judgements.closeouts, now.date()
                    )
                    first = next(b for b in due if repos.get(b.id) == repo)
                    probe(str(self._launch(facts, first, repo).runner), item, repo, first)
        except FORGE_ERRORS as exc:
            raise ForgeReadError(f"a forge read failed: {exc}", code=1) from exc
        live: set[str] = set()
        for name, items in probes.items() if self.yes else ():
            runner = self._try_runner(name)
            if runner is None or runner.preflight(items):
                continue
            live |= runner.existing_dispatches(items)
            asked.update(i.id for i in items)
        return {
            "collected_prs": prs, "collected_diff": diff, "collected_commits": commits,
            "collected_migration": migration,
            "collected_body_closes": body_closes, "collected_narrowed": narrowed,
            "collected_pushed": frozenset(pushed), "collected_reopened": reopened,
            "collected_revived": revived, "collected_revived_extra": revived_extra,
            "collected_approvals": approvals,
            "live": frozenset(live), "asked": frozenset(asked),
        }  # fmt: skip

    def _claim_plan(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: dict[str, str],
        unread: dict[str, str],
        now: datetime,
    ) -> dict[str, Any]:
        """The Snapshot's claim fields (triage-claims §3.F), from facts alone: nothing here
        reaches the forge, so plan mode shows them too. `plan_sync` decides what is owed
        (the same reading `claim sync` has); a batch of a repo collect skipped is left
        out, its issues' comments were not read."""
        env = self.ports.claim_env(self.target, facts)
        self._claims = env
        plan = plan_sync(env, judgements.batches, now)

        def blind(op: ClaimOp) -> bool:
            """A refresh of a member facts cannot see (unviewed, or its repo skipped): a
            read that writes only when the marker is due, so it is made with --yes and
            never announced in a plan."""
            return op.kind == "refresh" and env.issue(op.key) is None

        def owed(kind: str) -> tuple[tuple[str, str], ...]:
            return tuple(
                (op.key, op.batch or "") for op in plan.ops
                if op.kind == kind and _op_repo(env, op, repos) not in unread
                and (self.yes or not blind(op))
            )  # fmt: skip

        keys = {k for b in judgements.batches for k in b.ids}
        return {
            "me": env.me,
            "held": dict(held_members(sorted(keys), held_map(facts, env.me))),
            "claims_owed": owed("claim"),
            "refresh_owed": owed("refresh"),
            "releases_owed": owed("release"),
            "settles_owed": owed("settle"),
        }
