"""The wave driver's per-repo and per-PR reads (spec 2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Any

from rich.markup import escape

from fr.ghclient import GhClient
from fr.hostclient import FORGE_ERRORS
from fr.triage import batch_closeout as collected
from fr.triage.approval import ApprovalVerdict, PatchIdOf, settle_entry_approval
from fr.triage.batch import (
    BatchStage,
    allowed_authors,
    batch_branch,
    batch_workflow,
    distrust,
    last_dispatch,
    recorded_branch,
    resolve_launch,
)
from fr.triage.batch_drive import (
    ARCHIVE_PREFIXES,
    IdleSession,
    attributed,
    checks_verdict,
    closeout_event,
    closeout_item_id,
    housekeeping_branch,
    idle_session,
    is_archived,
)
from fr.triage.batch_drive_export import export_branch, export_target, export_wave_of
from fr.triage.batch_drive_types import Action, ChecksVerdict, LivePr
from fr.triage.batch_merge import pr_checks_verdict
from fr.triage.batch_preflight import _orchestrator as _orchestrator
from fr.triage.batch_preflight import _with_runner as _with_runner
from fr.triage.ci_rerun import gates_for, read_verdict
from fr.triage.drive_errors import DriverRefusal, classify
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout, GitError
from fr.triage.model import (
    Batch,
    CloseoutEvent,
    Facts,
    Judgements,
    Launch,
    PullRequest,
    QueueApprovalEvent,
    QueueEntryRef,
)
from fr.triage.scope_config import scope_id
from fr.triage.wave_driver_ports import DriverState
from fr.triage.wave_driver_reach import ForgeReadError


def _closeout_head(batch: Batch) -> str:
    """`chore/closeout-<batch branch with / as ->`: the close-out head only *batch*
    can produce, from the branch it was last dispatched on."""
    last = last_dispatch(batch)
    return housekeeping_branch(last.branch if last else batch_branch(batch), None, None)


def _judge(
    client: GhClient,
    repo: str,
    pr: LivePr,
    counts: Mapping[str, int] | None,
    ci_none: bool,
    head: str | None = None,
) -> tuple[ChecksVerdict, tuple[str, ...]]:
    """*pr*'s checks verdict, read now: the collected counts stand in for every check
    only while the PR is still at the head they were collected for (*head*, read
    fresh); otherwise every check is read live."""
    if counts is not None and (head is None or head == pr.head):
        return checks_verdict(client.pr_required_checks(repo, pr.number), counts, ci_none=ci_none)
    return pr_checks_verdict(client, repo, pr.number, ci_none=ci_none)


def _pinned(
    client: GhClient,
    repo: str,
    pr: LivePr,
    counts: Mapping[str, int] | None,
    *,
    ci_none: bool,
) -> LivePr:
    """*pr* as the archive step may merge it (p2-r6, security): the head is read, then
    the checks, then the head again, so the verdict is for the head the merge is pinned
    to. A head that moved between the two reads is `pending` this pass, never green; the
    base and `mergeable` are the second read's, for the head it reports."""
    before = client.pr_view(repo, pr.number)
    head = str(before.get("head_oid") or pr.head)
    verdict, failing = _judge(client, repo, pr, counts, ci_none, head)
    after = client.pr_view(repo, pr.number)
    if str(after.get("head_oid") or head) != head:
        verdict, failing = "pending", ()
    return replace(_viewed(pr, after), head=head, checks=verdict, failing=failing)


def _viewed(pr: LivePr, view: Mapping[str, Any]) -> LivePr:
    """*pr* with the base, head and `mergeable` a fresh `pr_view` read reports: the
    verdict and the head it describes come from the same read (p2-r6)."""
    return replace(
        pr,
        base=str(view.get("base_ref") or ""),
        head=str(view.get("head_oid") or pr.head),
        mergeable=str(view.get("mergeable") or ""),
        merge_state=str(view.get("merge_state") or ""),
    )


def _no_patch_id(pr: int, head: str, *, fresh: bool = False) -> str | None:
    """The reader for a repo whose clone cannot be read: every approval by `reaches`."""
    return None


class ReadsMixin(DriverState):
    """The wave driver's per-repo and per-PR reads."""

    def _default_branch(self, repo: str) -> str:
        """*repo*'s default branch, the only base an export PR may have (p4-r15); ""
        when the clone cannot say, which matches no base."""
        try:
            return self._reader(repo).default_branch()
        except TriageError as exc:
            self._unreadable(repo, exc)
            return ""

    def _export_files(self, repo: str, head: str) -> tuple[str, ...]:
        """The paths *head* changed since it forked from `origin/<default>`, renames
        split into a delete and an add, never truncated; () when git cannot read it."""
        if not head:
            return ()
        try:
            checkout = self._fetched_reader(repo)
            ref = f"origin/{checkout.default_branch()}"
            return tuple(sorted(checkout.changed_paths(ref, head)))
        except TriageError:
            return ()

    def _export_config(self, facts: Facts) -> tuple[dict[str, str], frozenset[str]]:
        """(repo -> export directory `<path>/<scope>`) for a single-repo scope that opts
        in (R13), and the repos of a group or org scope that opt in, which never export."""
        opted = {
            r: f"{c.path}/{self.scope.name}"  # normalised at load (p4-r2)
            for r in facts.repos
            if (c := facts.config_for(r).export) is not None
        }
        if self.scope.kind == "repo":
            return opted, frozenset()
        return {}, frozenset(opted)

    def _export_reads(
        self,
        facts: Facts,
        judgements: Judgements,
        repos: dict[str, str],
        finished: frozenset[str],
        export_path: dict[str, str],
    ) -> tuple[dict[tuple[str, str], LivePr], dict[str, tuple[LivePr, ...]]]:
        """§I's live reads: the export PR of each repo's newest unmerged export (keyed
        by its wave), and the repo's orphans: open PRs from the repo itself on any
        `chore/triage-state-wave-<N>` head that no entry records (p4-r3). A cross-repo
        PR is never an orphan (p4-r7). Trust is the author check; state and head are
        fresh from `pr_view` for a recorded PR, from this pass's collect for an orphan.

        `files` are NEVER the forge's: gh names only a rename's new path and stops at
        100 entries (p4-sec-file-list). They are git's diff of the head the decision is
        about (the recorded head, or the orphan's) against `origin/<default>`; an
        unreadable head reads as no files, which the decision refuses. An orphan's
        content is never read: the export reuses the PR, never its head (p4-r12)."""
        collected = {pr.number: pr for pr in facts.prs}
        prs: dict[tuple[str, str], LivePr] = {}
        orphans: dict[str, tuple[LivePr, ...]] = {}
        try:
            for repo in sorted(export_path):
                allowed = allowed_authors(repo, facts)
                # a PR whose entry is recorded closed is reusable once reopened (p4-r13)
                recorded = {e.pr for e in judgements.exports if e.repo == repo and not e.closed}
                found = tuple(
                    self._orphan(self.client(facts, repo), repo, pr, allowed)
                    for pr in facts.prs
                    if pr.repo == repo
                    and pr.state == "OPEN"
                    and export_wave_of(pr.head_ref, scope_id(self.scope)) is not None
                    and pr.cross_repo is not True  # a fork never stalls the export
                    and pr.number not in recorded
                )
                if found:
                    orphans[repo] = found
                target = export_target(
                    repo, judgements.batches, repos, finished, judgements.exports, found,
                    scope=scope_id(self.scope),
                )  # fmt: skip
                if target is None or target.recorded is None or target.recorded.pr is None:
                    continue
                done, number = target.recorded, target.recorded.pr
                client = self.client(facts, repo)
                listed = next(
                    (p for p in self.ports.live_head_prs(
                        client, repo, export_branch(target.wave, scope_id(self.scope)), allowed
                    )
                     if p.number == number),
                    None,
                )  # fmt: skip
                view = client.pr_view(repo, number)
                pick = replace(
                    listed or LivePr(number=number, state="", draft=False, head=""),
                    state=str(view.get("state", "")).upper(),
                    draft=bool(view.get("draft")),
                    head=str(view.get("head_oid") or ""),
                    base=str(view.get("base_ref") or ""),  # p4-r15
                    mergeable=str(view.get("mergeable") or ""),  # merge-truth R12
                    files=self._export_files(repo, done.head or ""),
                )
                if pick.state == "OPEN":
                    pr = collected.get(pick.number)
                    verdict, failing = checks_verdict(
                        client.pr_required_checks(repo, pick.number),
                        (pr.checks if pr is not None else None) or {},
                        ci_none=self._ci_none(repo),
                    )
                    pick = replace(pick, checks=verdict, failing=failing)
                prs[(repo, target.wave)] = pick
        except FORGE_ERRORS as exc:
            raise ForgeReadError(f"a forge read failed: {exc}", code=1) from exc
        return prs, orphans

    @staticmethod
    def _orphan(client: GhClient, repo: str, pr: PullRequest, allowed: frozenset[str]) -> LivePr:
        """An unrecorded open export PR, as reuse judges it: open, trusted, and its base
        read fresh (p4-r15). Nothing else of it is read: nothing of it is kept (p4-r12)."""
        view = client.pr_view(repo, pr.number)
        return LivePr(
            number=pr.number,
            state=str(view.get("state", "")).upper() or "OPEN",
            draft=pr.is_draft,
            head=pr.head_oid,
            head_ref=pr.head_ref,
            trusted=distrust(pr.author, pr.cross_repo, allowed) is None,
            base=str(view.get("base_ref") or ""),
        )

    def _hand_closeout(self, facts: Facts, repo: str, batch: Batch) -> LivePr | None:
        """The close-out PR started by hand for *batch*, merged first, else open: the
        one on `chore/closeout-<batch branch>`, a head only this batch produces, the
        attribution the archive step already trusts (gh#912). A closed one is
        abandoned and attributes nothing. Only a `trusted` PR is adopted (gh#936):
        batch branch names are predictable, and an adopted open PR is merged by the
        archive step once green, so a fork's or a foreign author's never is."""
        client, allowed = self.client(facts, repo), allowed_authors(repo, facts)
        found = [
            p
            for p in self.ports.live_head_prs(client, repo, _closeout_head(batch), allowed)
            if p.trusted
        ]
        for state in ("MERGED", "OPEN"):
            pick = next((p for p in found if p.state == state), None)
            if pick is not None:
                return pick
        return None

    def _cancelled_only(self, client: GhClient, repo: str, pr: LivePr, handed: bool) -> LivePr:
        """*pr* with the re-run verdict its failing CI asks for (batch-driver-resilience
        R12-R14); unchanged when it is not failing or was handed back at this head. A read
        the forge refuses leaves it None: red, as today."""
        if pr.checks != "failing":
            return pr
        root = self.path_of(repo)
        verdict = read_verdict(
            client, repo, pr.head, lambda: gates_for(root, client, repo, pr.base),
            self._rerun_memo, self.ports.say, handed=handed,
        )  # fmt: skip
        return pr if verdict is None else replace(pr, rerun=verdict)

    def _fetched_reader(self, repo: str) -> Checkout:
        """`_reader`, fetched once per pass (p4-r7): every read of `origin/<default>` a
        pass makes shares one fetch, however many batches ask."""
        checkout = self._reader(repo)
        self._fetch_once(repo, checkout)
        return checkout

    def _fetch_once(self, repo: str, checkout: Checkout) -> None:
        """Fetch *checkout* unless this pass already did, recording a failure so every
        later fetch of the repo in the pass raises the same `GitError` (R19): the one
        place a pass's fetch is made, whoever asks."""
        if repo in self._fetch_failed:
            raise self._fetch_failed[repo]  # R19: one fetch per repo per pass, failed or not
        if repo not in self._fetched:
            try:
                checkout.fetch()
            except GitError as exc:
                self._fetch_failed[repo] = exc
                raise
            self._fetched.add(repo)

    def _forget_fetches(self) -> None:
        """A new pass fetches each repo again."""
        self._fetched = set()
        self._fetch_failed = {}

    def _patch_id_of(self, facts: Facts, repo: str) -> PatchIdOf:
        """This pass's `patch_id_reader` for *repo* (wave-merge-queue R12), over the clone
        fetched once per pass; one per repo per pass, so each head is read once."""
        if repo not in self._patch_ids:
            try:
                checkout = self._fetched_reader(repo)
            except GitError:
                self._patch_ids[repo] = _no_patch_id
            else:
                self._patch_ids[repo] = self.ports.patch_id_reader(
                    checkout, self.ports.pr_branches(facts, repo)
                )
        return self._patch_ids[repo]

    def _live_patch_ids(self, facts: Facts, repo: str, view: dict[str, Any]) -> PatchIdOf | None:
        """The snapshot's patch-id reader for the PR in *view*: none unless it is open (R12:
        read while the PR is open and before it lands); `judge_approval` reads it only
        when the PR carries `approved-fr`."""
        return self._patch_id_of(facts, repo) if view.get("state") == "OPEN" else None

    def _reader(self, repo: str) -> Checkout:
        """The clone for a read: the checked one with --yes, else leniently opened
        (plan mode never refuses on a clone it does not write)."""
        return self.checkout(repo) if self.yes else self.ports.make_checkout(self.path_of(repo))

    def _ci_none(self, repo: str) -> bool:
        """Whether `origin/<default>` declares `ci none` (R4), read from the default
        branch the way `_fresh_config` reads `.fr/triage.yaml` — never from the
        clone's working tree, which may be on any branch (review rg-5). Cached for
        the pass; an unreadable declaration is not `none`."""
        if repo not in self._ci:
            try:
                checkout = self._fetched_reader(repo)
                self._ci[repo] = self.ports.ci_none_at(checkout)
            except TriageError as exc:
                self._ci[repo] = False  # an unreadable declaration is not `none`
                self._unreadable(repo, exc)
        return self._ci[repo]

    def _unreadable(self, repo: str, exc: TriageError) -> None:
        """Record, in plan mode, that *repo*'s clone could not be read: the pass reports
        it once instead of presenting a guess as the plan (gh#991). With --yes a read
        that fails is fatal to the pass already."""
        if not self.yes:
            self._clone_unread.setdefault(repo, str(exc))

    def _archived(self, repo: str, merge_commit: str) -> bool | None:
        """Whether the batch merged by *merge_commit* was closed out already: the run
        artifacts it added are all gone from `origin/<default>` (`is_archived`), as
        `fr archive` leaves them, whether a driver or a hand ran the close-out. None in
        plan mode when the clone cannot be read: unknown, never "not archived" (gh#991)."""
        try:
            checkout = self._fetched_reader(repo)
            tip = f"origin/{checkout.default_branch()}"
            return is_archived(
                checkout.added_paths(merge_commit), lambda p: checkout.exists_at(tip, p)
            )
        except TriageError as exc:
            if self.yes:  # a fetch on a degraded forge: read again next pass (gh#921)
                raise ForgeReadError(str(exc), code=2) from exc
            self._unreadable(repo, exc)
            return None

    def _released(self, repo: str, merge_commit: str) -> bool | None:
        try:
            checkout = self._fetched_reader(repo)
            return checkout.released_after(merge_commit)
        except TriageError as exc:
            if self.yes:  # as `_archived` (gh#921)
                raise ForgeReadError(str(exc), code=2) from exc
            self._unreadable(repo, exc)
            return None

    def _archive_prs(
        self, facts: Facts, repo: str, batch: Batch, event: CloseoutEvent
    ) -> list[LivePr]:
        """Archive PR candidates: the open `chore/*` PRs collect read (with files and
        checks), unlinked or linked to an issue (merge-truth R7), plus any PR on the
        close-out's own heads, merged ones included. A head-found open PR the facts do
        not hold has its checks read live, never assumed pending (R7). An open one this
        batch owns, the only kind the archive step merges, is judged between two fresh
        reads of its head (`_pinned`)."""
        client = self.client(facts, repo)
        allowed = allowed_authors(repo, facts)
        ci_none = self._ci_none(repo)
        out: dict[int, LivePr] = {}
        counts: dict[int, Mapping[str, int]] = {}  # the collected checks, at the facts' head
        linked = [p for issue in facts.issues for p in issue.prs]
        for pr in (*facts.prs, *linked):
            if (
                pr.repo != repo
                or pr.state != "OPEN"
                or not pr.head_ref.startswith(ARCHIVE_PREFIXES)
                or pr.number in out
            ):
                continue
            counts[pr.number] = pr.checks or {}
            out[pr.number] = LivePr(
                number=pr.number, state="OPEN", draft=pr.is_draft, head=pr.head_oid,
                checks="pending", head_ref=pr.head_ref, files=tuple(pr.files),
                trusted=distrust(pr.author, pr.cross_repo, allowed) is None,
            )  # fmt: skip
        heads = {_closeout_head(batch)}
        heads |= {event.archive} if event.archive else set()
        for head in sorted(heads):
            for found in self.ports.live_head_prs(client, repo, head, allowed):
                if found.state != "OPEN" or found.number not in out:
                    out[found.number] = found
        judged: list[LivePr] = []
        for p in out.values():
            if p.state != "OPEN":
                judged.append(p)
            elif attributed(p, batch, event):
                judged.append(_pinned(client, repo, p, counts.get(p.number), ci_none=ci_none))
            else:  # never merged by this step: its verdict is only reported
                verdict, failing = _judge(client, repo, p, counts.get(p.number), ci_none)
                judged.append(replace(p, checks=verdict, failing=failing))
        return judged

    def _existing(
        self, facts: Facts, closing: list[Batch], repos: dict[str, str], *, soft: bool = False
    ) -> tuple[frozenset[str], frozenset[str]]:
        """The close-out items the runners already hold live, so a kill between the
        dispatch and its event never starts a second session (§B step 2), and the
        items actually asked about. Only the close-outs that are due are probed
        (review rg-10): a runner that cannot start one now must not stop a merge or a
        dispatch. A runner's preflight refusal is reported once and exits 2.

        *soft*: the stale-close-out probe (gh#1025), a report only. A runner that cannot
        load or refuses is skipped, and its items are left unasked, so none is called
        stale on a read that never happened."""
        found: set[str] = set()
        by_runner: dict[str, list[Any]] = {}
        for b in closing:
            launch = self._launch(facts, b, repos[b.id])
            if not self.adapter.carries(str(launch.runner)):
                continue  # left to the driver that carries it, never loaded here (p4-o2)
            probe = self.ports.work_item(
                id=closeout_item_id(repos[b.id], b.id),
                unit="run",
                workflow=batch_workflow(b),
                repo=repos[b.id],
                parent=None,
                inputs=(),
                # The group the close-out itself carries: a runner's preflight reads it
                # (herdr needs no workspace of its own for a grouped item, review p1-r1).
                payload={
                    "kind": "closeout",
                    "harness": launch.harness,
                    "model": launch.model,
                    "group": self.group_of(b),
                },
                tracking=None,
            )
            by_runner.setdefault(str(launch.runner), []).append(probe)
        asked: set[str] = set()
        for name, probes in by_runner.items():
            if soft:
                loaded = self._try_runner(name)
                if loaded is None or loaded.preflight(probes):
                    continue
                runner = loaded
            else:
                runner = self.runner(name)
                refusal = runner.preflight(probes)
                if refusal:
                    raise DriverRefusal(
                        f"runner-refused:{name}", f"runner `{name}` refused: {refusal}"
                    )
            found |= runner.existing_dispatches(probes)
            asked.update(p.id for p in probes)
        return frozenset(found), frozenset(asked)

    def _closeout_approval(
        self, facts: Facts, judgements: Judgements, repo: str, number: int, view: dict[str, Any]
    ) -> ApprovalVerdict:
        """gh#1497: a collected close-out PR's `approved-fr`, settled on the queue's own events
        as a `closeout` entry's, as `_housekeeping_reads` settles a housekeeping PR's (R32,
        R12): recorded at its head and patch-id, voided (label off) by a push that changes its
        diff. Nothing is written without --yes, so a first label is then only `First`."""
        scope = scope_id(self.scope)
        events = [e for q in judgements.queues if q.repo == repo and q.scope == scope
                  for e in q.events if isinstance(e, QueueApprovalEvent)]  # fmt: skip

        def record(event: QueueApprovalEvent) -> None:
            checkout = self._fetched_reader(repo)
            base = checkout.rev_parse(f"origin/{checkout.default_branch()}")
            self.ports.queue_writer(self.target, repo, scope)(event, base=base)
            events.append(event)

        verdict, _ = settle_entry_approval(
            self.client(facts, repo), record, repo, QueueEntryRef(pr=number, kind="closeout"),
            events, view, self.ports.say, now=self.ports.now(), dry_run=not self.yes,
            patch_id_of=self._patch_id_of(facts, repo), trust=self.trust(facts, repo),
        )  # fmt: skip
        return verdict

    def _closeout_waits(self, due: Sequence[Batch], repos: Mapping[str, str]) -> dict[str, str]:
        """gh#1569: per repo with a close-out due, the first stale artifact on its fetched
        `origin/<default>` (the tree the verb archives in, read in a scratch worktree) that
        the close-out's own migration (R16, `collected.owned_stale` over what the batches'
        archives move) does not move: only it makes `fr archive` refuse, so only such a repo
        waits. Anything unreadable never waits: the verb's own refusal is then the evidence."""
        out: dict[str, str] = {}
        by_repo: dict[str, list[Batch]] = {}
        for b in due:
            if b.id in repos:
                by_repo.setdefault(repos[b.id], []).append(b)
        for repo, batches in sorted(by_repo.items()):
            where = self.target / "closeout-wait" / repo.replace("/", "--")
            try:
                checkout = self._fetched_reader(repo)
                ref = f"origin/{checkout.default_branch()}"
                if where.exists():  # a crashed pass's leftover would turn the wait off
                    checkout.remove_worktree(where)
                tree = checkout.add_worktree(where, ref)
                try:
                    stale = tree.stale_artifacts()
                    moves = [tree.archive_moves(recorded_branch(b), ref) for b in batches]
                finally:
                    checkout.remove_worktree(where)
            except Exception:  # noqa: BLE001 - unknown is no wait
                continue
            if rest := collected.unowned_stale(stale, moves):  # None: unknown, the verb decides
                out[repo] = rest[0]
        return out

    def _sessions(
        self, facts: Facts, finished: list[Batch], repos: dict[str, str]
    ) -> frozenset[str]:
        """The sessions of finished batches that a closing runner holds live: each
        item against the runner its own event recorded (the batch's last dispatch,
        the close-out's own; a `hand` close-out has no session). One preflight and
        one `existing_dispatches` per runner; a runner that cannot load, cannot close,
        or refuses is skipped, never an exit (R10)."""
        if not finished:
            return frozenset()

        by_runner: dict[str, list[Any]] = {}
        for b in finished:
            repo = repos[b.id]
            dispatch, closeout = last_dispatch(b), closeout_event(b)
            wanted = [(False, dispatch.runner if dispatch else None)]
            if closeout is not None and closeout.runner != "hand":
                wanted.append((True, closeout.runner))
            for is_closeout, name in wanted:
                if not name:
                    continue
                probe = self.ports.probe_item(
                    repo, b, closeout=is_closeout, prefix=self.workspace_prefix
                )
                by_runner.setdefault(str(name), []).append(probe)
        for name, probes in by_runner.items():
            runner = self._try_runner(name)
            if runner is None or not self.ports.session_supports(runner, "closer"):
                continue
            try:
                refusal = runner.preflight(probes)
                held = set() if refusal else runner.existing_dispatches(probes)
            except Exception as exc:  # noqa: BLE001 - closing is best effort
                refusal = str(exc) or type(exc).__name__
                held = set()
            if refusal:
                self._report_once(f"closing\0{name}\0{refusal}",
                                  f"runner `{name}` cannot close sessions: {refusal}")  # fmt: skip
                continue
            for probe in probes:
                if probe.id in held:
                    self._probes[probe.id] = (runner, probe)
        return frozenset(self._probes)

    def _idle(
        self,
        facts: Facts,
        chosen: list[Batch],
        repos: dict[str, str],
        stages: dict[str, BatchStage],
        archives: dict[str, tuple[LivePr, ...]],
        now: datetime,
    ) -> tuple[IdleSession, ...]:
        """The sessions the runner reports idle with nothing to show for it (R7).

        Only candidates are probed: a batch whose last dispatch is older than the repo's
        `idle_session_minutes` and that has no PR, and a recorded, unfinished close-out
        older than that. One `session_statuses` per runner, and soft: a runner that cannot
        load, refuses or raises is skipped, so no session reads idle from a read that never
        happened. The verdict itself is `idle_session`, the one definition the board reads."""
        candidates: list[tuple[Batch, bool, str]] = []  # (batch, is_closeout, runner name)
        for b in chosen:
            repo, stage = repos.get(b.id), stages.get(b.id)
            if repo is None or stage is None:
                continue
            threshold = facts.config_for(repo).idle_session_minutes
            dispatch, event = last_dispatch(b), closeout_event(b)
            for is_closeout, owner in ((False, dispatch), (True, event)):
                if owner is None or (is_closeout and owner.runner == "hand"):
                    continue
                # A candidate is a session `idle_session` would report were it idle: the
                # rule alone decides what is owed work, so no second test lives here.
                if idle_session(
                    b, repo=repo, closeout=is_closeout, status="idle", stage=stage,
                    archives=archives.get(repo, ()), now=now, threshold=threshold,
                ) is not None:  # fmt: skip
                    candidates.append((b, is_closeout, str(owner.runner)))
        by_runner: dict[str, list[tuple[Batch, bool, Any]]] = {}
        for b, is_closeout, name in candidates:
            probe = self.ports.probe_item(
                repos[b.id], b, closeout=is_closeout, prefix=self.workspace_prefix
            )
            by_runner.setdefault(name, []).append((b, is_closeout, probe))
        found: list[IdleSession] = []
        for name, entries in by_runner.items():
            runner = self._try_runner(name, "idle sessions are not reported")
            if runner is None or not self.ports.session_supports(runner, "inspector"):
                continue
            probes = [probe for _, _, probe in entries]
            try:
                refusal = runner.preflight(probes)
                statuses = {} if refusal else runner.session_statuses(probes)
            except Exception as exc:  # noqa: BLE001 - reporting is best effort
                refusal, statuses = str(exc) or type(exc).__name__, {}
            if refusal:
                self._report_once(
                    f"idle-probe\0{name}\0{refusal}",
                    f"runner `{name}` cannot report session status: {refusal}",
                )
                continue
            for b, is_closeout, probe in entries:
                repo = repos[b.id]
                idle = idle_session(
                    b, repo=repo, closeout=is_closeout, status=statuses.get(probe.id),
                    stage=stages[b.id], archives=archives.get(repo, ()), now=now,
                    threshold=facts.config_for(repo).idle_session_minutes,
                )  # fmt: skip
                if idle is not None:
                    found.append(idle)
        return tuple(found)

    def _batch_sessions(
        self, facts: Facts, chosen: list[Batch], repos: dict[str, str], live: Mapping[str, LivePr]
    ) -> dict[str, str]:
        """The live status of each batch session a pass decides from, by batch id (the
        Snapshot's `session_status`): an open PR whose CI fails (a run at a step whose
        session is gone is handed back, lens review l-errors-r1) and one an eject hand-back is
        owed at (its Need says what is in the way, l-errors-r2). Soft, like `_idle`: a runner
        that cannot load, cannot say or raises leaves its batches out, said once. A batch
        whose events name no runner has no session: `absent`, as the red recovery reads it."""
        from fr.triage.handback_rules import owed_handback

        out: dict[str, str] = {}
        by_runner: dict[str, list[tuple[Batch, Any]]] = {}
        for b in chosen:
            pr, repo = live.get(b.id), repos.get(b.id)
            if pr is None or repo is None or pr.state != "OPEN":
                continue
            if pr.checks != "failing" and owed_handback(b, pr.head) is None:
                continue
            name, target = self._session_target(facts, b, repo)
            if name is None:
                out[b.id] = "absent"
            elif self.adapter.carries(name):
                by_runner.setdefault(name, []).append((b, target))
        for name, entries in sorted(by_runner.items()):
            runner = self._try_runner(name, "its sessions' status is not read")
            if runner is None or not self.ports.session_supports(runner, "inspector"):
                continue
            try:
                statuses = runner.session_statuses([target for _, target in entries])
            except Exception as exc:  # noqa: BLE001 - a status nobody read is not known
                self._report_once(
                    f"session-status\0{name}\0{exc}",
                    f"runner `{name}` cannot report session status: {exc}",
                )
                continue
            for b, target in entries:
                if (status := statuses.get(target.id)) is not None:
                    out[b.id] = str(status)
        return out

    def _marker_ignored(self, repo: str, number: int) -> Callable[[str], None]:
        """Say once why a marker comment on *repo*#*number* is not counted (l-errors-r1)."""

        def say(line: str) -> None:
            self._report_once(f"marker\0{repo}\0{number}\0{line}", f"{repo}#{number}: {line}")

        return say

    def _report_once(self, key: str, message: str) -> bool:
        """Print *message* the first time *key* is seen; whether it was printed."""
        if key in self.warned:
            return False
        self.warned.add(key)
        self.ports.err_console(f"[yellow]warning:[/yellow] {escape(message)}", soft_wrap=True)
        return True

    def _close_sessions(self, action: Action) -> str:
        """Close *action*'s sessions. Never a failure: a busy or raised close is
        reported once per batch and cause, and the pass goes on (R10). Returns the
        outcome line, or "" for a cause already reported."""
        closed: list[str] = []
        busy: list[str] = []
        failed: list[tuple[str, Exception]] = []
        for item_id in action.items:
            runner, probe = self._probes[item_id]
            try:
                outcome = str(runner.close(probe))  # type: ignore[attr-defined]
            except Exception as exc:  # noqa: BLE001 - closing is best effort
                failed.append((item_id, exc))
                continue
            (busy if outcome == "busy" else closed).append(item_id)
        # A cause is the item and what kept it open (an exception by its type, never
        # its message), so a sibling closing, or a timeout's figure, is not a new
        # cause (review p2-r2). The bitwise `|` keeps every cause recorded.
        fresh = False
        for item_id in busy:
            fresh |= self._report_cause(action.batch, f"{item_id}\0busy")
        for item_id, error in failed:
            fresh |= self._report_cause(action.batch, f"{item_id}\0{type(error).__name__}")
        done = f"closed {', '.join(closed)}" if closed else ""
        if (busy or failed) and not fresh:
            return done  # every cause reported already: only what closed is news
        parts = [done] if done else []
        if busy:
            parts.append(f"busy, retried next pass: {', '.join(busy)}")
        if failed:
            parts.append(f"failed to close {'; '.join(f'{i}: {e}' for i, e in failed)}")
        return "; ".join(parts)

    def _report_cause(self, batch: str, cause: str) -> bool:
        key = f"close\0{batch}\0{cause}"
        if key in self.warned:
            return False
        self.warned.add(key)
        return True

    def _launch(self, facts: Facts, batch: Batch, repo: str) -> Launch:
        try:
            if self.adapter.refusal(batch) is None:  # the driver's runner (R10)
                batch = _with_runner(batch, self.adapter.runner_for(batch))
            return resolve_launch(  # the clone's models.yaml, as dispatch_batch reads it (rg-8)
                batch, facts.config_for(repo), orchestrator=_orchestrator(self.checkout(repo).path)
            ).launch
        except TriageError as exc:
            raise classify(exc) from exc  # the loop's boundary decides (R2, R3)
