"""The wave driver's snapshot assembly and collect (spec 2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

import shlex
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from fr.hostclient import FORGE_ERRORS
from fr.labels import gate_held
from fr.triage.approval import (
    ApprovalVerdict,
    Unlabelled,
    is_approved,
    judge_label,
    pr_fragment,
    undecided_why,
    view_waits,
)
from fr.triage.baseline import LandingReadError, Unknown
from fr.triage.batch import (
    Obligations,
    Unread,
    batch_pr,
    batch_repo,
    derive_batch_stage,
    foreign_batch_prs,
    lifecycle_events,
    merged_labels,
    pr_open_queue,
    recorded_branch,
)
from fr.triage.batch_closeout import UNREAD_CLONE, UNREAD_PLACEMENT
from fr.triage.batch_drive import (
    LANDED,
    STALE_CLOSEOUT,
    GateLedger,
    Snapshot,
    awaiting_unlabelled,
    checks_verdict,
    closeout_due,
    closeout_event,
    closeout_item_id,
    closeout_of,
    collected_name,
    default_selection,
    fact_ledger_unknown,
    fact_ledgers,
    finished_waves,
    is_finished,
)
from fr.triage.batch_drive_types import LivePr
from fr.triage.batch_preflight import _find as _find
from fr.triage.batch_preflight import _replace as _replace
from fr.triage.check import batch_awaits_live
from fr.triage.checkouts import unclone_reasons
from fr.triage.ci_rerun import batch_handed_back
from fr.triage.claim_sync import ClaimEnv, ClaimOp, plan_sync
from fr.triage.claims import held_map, held_members
from fr.triage.cursor import plan_read_failed
from fr.triage.dedupe import candidates
from fr.triage.errors import TriageError
from fr.triage.gated_merged import gated_reads
from fr.triage.intake import rejected_by_batch
from fr.triage.ledger import LedgerRead, gated_rows_at, read_into, unread_landing
from fr.triage.model import Batch, CancelEvent, Facts, Judgements, PullRequest
from fr.triage.operator_entries import lineage_reads, operator_reads
from fr.triage.prerequisites import NO_LANDING, unread_of
from fr.triage.queue_requests import reader_repos
from fr.triage.readiness import fact_cursor_details, fact_cursors
from fr.triage.runview import placement_tip
from fr.triage.scope_config import scope_id
from fr.triage.timestamps import parse_aware
from fr.triage.wave_driver_ports import DriverPorts, DriverState
from fr.triage.wave_driver_reach import ForgeReadError
from fr.triage.wave_queue import queue_landed, queue_landed_by_repo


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
        *,
        in_pass: bool = False,
    ) -> Snapshot:
        """Every batch of the file, with the selection marked: the worker limit and the
        dependencies read them all, the actions only the selection (rg-3).

        A *carried* repo (a paced pass did not read it, spec 2026-10-12-quota-pacing R10)
        is not unread: its batches count and dispatch as usual. But no live read is made
        for them (PR view, required checks, merge commit, hand close-out, archive PRs,
        claim and export reads), so none is merged, closed out or archived this pass.

        *in_pass*: `run_pass` asks, which began this pass's push logs before it settled the
        approvals; any other snapshot reads logs of its own."""
        self._found_baselines = {}  # per pass (batch-landing-evidence R5)
        self._approved_now = set()
        if not in_pass:
            self._push_logs = {}
        repos = {b.id: r for b in judgements.batches if (r := batch_repo(b, facts)) is not None}
        # A repo collect skipped (org or group scope: its lists or config failed) still
        # resolves its batches, but with no PRs, so a pr-open or merged one would read
        # as dispatched and a proposed one dispatch on default config. Its batches sit
        # this pass out; both limits and dependencies still count them (gh#921).
        unread = {s.repo: s.reason for s in facts.skipped}
        unread = {**unclone_reasons(repos.values(), self.checkout_paths), **unread}
        chosen = _chosen(self.ports, judgements.batches, self.named)
        drive = frozenset(b.id for b in chosen)  # the outstanding limit counts these (R2)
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
        release_held = facts.release_refusals()
        try:
            for e in queue:
                repo = repos[e.batch.id]
                if repo in release_held:
                    continue
                client = self.client(facts, repo)
                view = client.pr_view(repo, e.pr.number)
                verdict, failing = checks_verdict(
                    client.pr_required_checks(repo, e.pr.number),
                    e.pr.checks or {},
                    ci_none=self._ci_none(repo),
                )
                head = str(view.get("head_oid") or "")
                patches = self._live_patch_ids(facts, repo, view)
                approvals[e.batch.id] = judge_label(
                    e.batch.events, e.pr.number, head, view.get("labels"), patches,
                    self.trust(facts, repo), waits=view_waits(e.batch.events, view),
                    fragment=pr_fragment(patches, e.pr.number, view, repo),
                ).verdict  # fmt: skip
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
                if repos[b.id] in unread or repos[b.id] in release_held:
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
                    continue  # an old collected close-out: no repo the engine serves has one
                archives[repos[b.id]] = (
                    *archives.get(repos[b.id], ()),
                    *self._archive_prs(facts, repos[b.id], b, event),
                )
                if now - event.at >= STALE_CLOSEOUT:  # is its tab still live? (gh#1025)
                    stale.append(b)
            self._queue_needs, self._queue_live = {}, live
            queue_reads = self._wave_queue_reads(facts, judgements, qrepos, {*unread, *carried})
            queue_reads["queue_enforcement"] = self._enforcement_reads(
                facts, queue, qrepos, {*unread, *carried}
            )
            skip = {*unread, *carried, *release_held}
            queue_reads.update(operator_reads(self, facts, judgements, qrepos, skip))
            operators = queue_reads["operator_approvals"]
            judged = {(repos[b], b): v for b, v in approvals.items()}
            prs = {(repos[e.batch.id], e.batch.id): e.pr for e in queue}
            for repo, by_key in operators.items():
                for key, (pr, verdict) in by_key.items():
                    judged[repo, key], prs[repo, key] = verdict, pr
            judged = self._tell(judged, prs, skip, now)
            approvals = {b: judged[repos[b], b] for b in approvals}
            queue_reads["operator_approvals"] = {
                r: {k: judged[r, k] for k in by_key if undecided_why(judged[r, k])}
                for r, by_key in operators.items()
            }
            queue_reads["queue_released"] = self._ops_pre_reads(
                facts, judgements, qrepos, queue, live, skip
            )
            queue_reads.update(lineage_reads(
                self, facts, judgements, qrepos, live, queue_reads["bases"], skip,
                reads=queue_reads,
            ))  # fmt: skip
        except FORGE_ERRORS as exc:
            raise ForgeReadError(f"a forge read failed: {exc}", code=1) from exc
        done_waves = finished_waves(judgements.batches, stages)
        # A carried repo's issues and claim comments are current (its probes answered
        # unchanged), so its owed claims are planned like any read repo's (p2-r6).
        refused = {**unread, **release_held}
        claim_plan = self._claim_plan(facts, judgements, repos, refused, now)
        default_branch = {r: self._default_branch(r) for r in archives}
        closing_sessions = self.yes and not self.keep_sessions
        sessions = frozenset[str]()
        self._probes = {}
        if closing_sessions:
            finished = [
                b
                for b in chosen
                if b.id in repos
                and repos[b.id] not in release_held
                and is_finished(b, stages[b.id], archives.get(repos[b.id], ()))
            ]
            sessions = self._sessions(facts, finished, repos)
        existing, probed = frozenset[str](), frozenset[str]()
        if self.yes:
            existing, _ = self._existing(facts, due, repos)
            stale_live, asked = self._existing(facts, stale, repos, soft=True)
            existing |= stale_live
            probed = frozenset(b.id for b in stale if closeout_item_id(repos[b.id], b.id) in asked)
        if release_held:
            chosen = [b for b in chosen if repos.get(b.id) not in release_held]
        idle = self._idle(facts, chosen, repos, stages, archives, now) if self.yes else ()
        session_status = self._batch_sessions(facts, chosen, repos, live) if self.yes else {}
        ledgers = self._ledgers(facts, judgements, stages, repos, ids, skip)
        read_repos = set(qrepos.values())
        since, since_unread = self._final_since(read_repos, refused)  # t8-b1
        gated_merged, gated_unread = gated_reads(
            facts,
            judgements.batches,
            since=since,
            since_unread=since_unread,
            typed=self._gate_typed(facts),  # §D: typed obligations, whatever the labels say
        )  # R36a
        cut = {w.target for w in facts.warnings if w.source == "gated-prs"}  # no failed read
        self._gates_unread = set(gated_unread) - cut
        final_envs, envs_unread = self._final_envs(read_repos, refused)  # R36b, p8-r4
        lifecycles = self._lifecycles(facts, judgements.batches, stages)  # §D typed joins
        dep_labels = merged_labels(judgements.batches, stages, facts)
        proofs = self._proofs(facts, judgements.batches, chosen, stages, dep_labels, lifecycles[0])
        cursors = fact_cursors(queue)
        for bid, (_, position, read) in cursors.items():  # R14a: an approved PR waits on it
            again = read == "unread" or plan_read_failed(position)
            if again and is_approved(approvals.get(bid, Unlabelled())):
                self._queue_again.add(repos[bid])
        return Snapshot(
            gated_merged=gated_merged,
            gated_unread=gated_unread,
            final_envs=final_envs,
            envs_unread=envs_unread,
            closeouts=tuple(judgements.closeouts),
            approvals=approvals,
            cursors=cursors,
            cursor_details=fact_cursor_details(queue),
            batches=tuple(judgements.batches),
            stages=stages,
            queue=queue,
            live=live,
            repos=repos,
            now=now,
            max_inflight=self.max_inflight,
            max_workers=self.max_workers,
            workers=self._pass_workers,
            failed_starts=self._failed_before,
            merged_at=merged_at,
            dep_labels=dep_labels,
            dep_lifecycle=lifecycles[0],
            proofs=proofs,
            proofs_read=True,
            closeout_lifecycle=lifecycles[1],
            released=frozenset(released),
            archives=archives,
            existing=existing,
            closeout_probed=probed,
            idle=idle,
            session_status=session_status,
            scope_args=tuple(self.scope_args),
            warned=frozenset(self.warned),
            refused_builds=dict(self._told.refused_builds),
            policy_unread=dict(self._told.policy_unread),
            enforcement_since=dict(self._told.enforcement_since),
            close_sessions=closing_sessions,
            sessions=sessions,
            selected=frozenset(ids),
            drive=drive,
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
            loose_ledgers=self.ports.loose_ledgers(self, facts, judgements, skip),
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

    def _lifecycles(
        self, facts: Facts, batches: Any, stages: Mapping[str, str]
    ) -> tuple[dict[str, Obligations], dict[str, str | None]]:
        """`(dependency, close-out)`: what a landed batch's typed obligations still owe (spec
        2026-12-batch-workflow-solo §D), read from its PR's trusted markers at its landing,
        for an `after` on it (every `ops-post` instance) and for its close-out (every
        post-merge instance); "" when none; when the read failed, `Unread` with its cause for
        the `after`, None for the close-out. Only a merged batch another one waits on, or one
        not closed out yet, is read."""
        from fr.verification.lifecycle import closeout_why, ops_dependency_why

        waited = {d for b in batches for d in b.after}
        dep: dict[str, Obligations] = {}
        close: dict[str, str | None] = {}
        for b in batches:
            open_ = stages.get(b.id) in LANDED and closeout_event(b) is None
            if not (b.id in waited and stages.get(b.id) in LANDED) and not open_:
                continue
            life = self._lifecycle_of(facts, b)
            if b.id in waited:
                dep[b.id] = life if isinstance(life, Unread) else ops_dependency_why(*life)
            if open_:
                close[b.id] = None if isinstance(life, Unread) else closeout_why(*life)
        return dep, close

    def _lifecycle_of(self, facts: Facts, b: Batch) -> tuple[Any, str] | Unread:
        """`(lifecycle, landing)` of *b*'s merged PR; `Unread` with its cause when a read failed
        or a PR with typed obligations has no readable landing (unknown, never "met")."""
        from fr.verification.lifecycle import Lifecycle

        pr = batch_pr(b, facts)
        if pr is None:
            return Lifecycle({}, (), ()), ""
        try:
            client = self.client(facts, pr.repo)
            life = self.pr_lifecycle(facts, pr.repo, pr.number)
            landing = pr.head_oid if life.typed else ""
            if life.typed and not landing:
                landing = str(client.pr_view(pr.repo, pr.number).get("head_oid") or "")
        except Exception as exc:  # noqa: BLE001 — unread is never "met"
            return unread_of(exc)
        return (life, landing) if landing or not life.typed else Unread(NO_LANDING)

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
            pr = batch_pr(batch, facts)
            assert pr is not None  # `fact_ledgers` gave it a ledger
            read = self._gated_rows(facts, judgements, pr, recorded_branch(batch), batch.id)
            if read is not None:
                ledgers[batch.id] = read_into(ledger, read)
        return ledgers

    def _gated_rows(
        self, facts: Facts, judgements: Judgements, pr: PullRequest, branch: str, label: str
    ) -> LedgerRead | Unknown | None:
        """*branch*'s gated rows at `origin/<default>` (R14), read as *pr* landed them
        (batch-landing-evidence R1); why that commit cannot be told, or None when they cannot
        be read. *label* names it in a report."""
        repo = pr.repo
        try:
            checkout = self._fetched_reader(repo)
            landing = self._landing(facts, judgements, checkout, pr)
            if isinstance(landing, Unknown):
                return landing
            tip = f"origin/{checkout.default_branch()}"
            at = f"{checkout.rev_parse(tip)} {placement_tip(checkout)} {landing.commit}"
            key = (repo, at, branch)
            if key not in self._ledger_rows:
                try:
                    self._ledger_rows[key] = gated_rows_at(
                        checkout, tip, branch, blockers=True, baseline=landing
                    )
                except LandingReadError as exc:  # never kept: the next pass reads it again
                    return unread_landing(landing, exc)
            return self._ledger_rows[key]
        except TriageError as exc:
            self._report_once(
                f"ledger\0{label}\0{exc}",
                f"cannot read the rows {label}'s gates hold on {repo}'s default branch "
                f"({exc}); no fr:awaiting-live label and no gate pass is planned for it",
            )
            return None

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
        env.policy_of = lambda repo: self.policy(facts, repo)  # the driver's own answer (R1)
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
