"""The wave driver: one run's state, and the class that composes its section mixins (spec
2026-11-28-arch-triage-ports R3, R4, R5).

`WaveDriver` is the driver class that lived in the command module, moved: its `__init__`
and `_append` are here, and its sections live in `wave_driver_*.py`, each a mixin. Every
command-layer effect it takes is read through `self.ports`
(`fr.triage.wave_driver_ports.DriverPorts`). This module imports no command module, no
`fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fr.artifacts.view import ArtifactView
from fr.ghclient import BaseRules, GhClient
from fr.placement.pushlog import PushLog
from fr.settings.remote import RepoPolicy
from fr.triage.approval import DriverVerdicts, PatchIdOf
from fr.triage.architecture import Measurement
from fr.triage.batch_drive import DEFAULT_WORKSPACE_PREFIX, Pass
from fr.triage.batch_drive_types import Admitted
from fr.triage.batch_merge import MergeContext
from fr.triage.ci_rerun import RerunMemo
from fr.triage.claim_sync import SyncResult
from fr.triage.code_identity import CodeIdentity
from fr.triage.drive_limits import LimitName, Record
from fr.triage.driver import HOST, Driver
from fr.triage.gitseam import Checkout, GitError
from fr.triage.ledger import LedgerRead
from fr.triage.model import BaselineRecord, Batch, CursorAnswer, Facts, Judgements, Scope
from fr.triage.pacing import Pacer
from fr.triage.queue_comment import CommentBook
from fr.triage.quota import Pace
from fr.triage.session_watch import SessionWatch
from fr.triage.wave_driver_archive import ArchiveConflictMixin
from fr.triage.wave_driver_execute import ExecuteMixin
from fr.triage.wave_driver_landing import LandingMixin
from fr.triage.wave_driver_ports import DriverPorts, RestartCause, RunnerLike
from fr.triage.wave_driver_queue import QueueMixin
from fr.triage.wave_driver_reach import DefaultBranchUnknown, LeaseTerms, ReachMixin, SinglePass
from fr.triage.wave_driver_reads import ReadsMixin
from fr.triage.wave_driver_recovery import RecoveryMixin
from fr.triage.wave_driver_slots import SlotsMixin
from fr.triage.wave_driver_snapshot import SnapshotMixin, _replace
from fr.triage.wave_queue import QueuePlan


class WaveDriver(
    ReachMixin,
    SnapshotMixin,
    LandingMixin,
    ReadsMixin,
    ExecuteMixin,
    RecoveryMixin,
    QueueMixin,
    ArchiveConflictMixin,
    SlotsMixin,
):
    """One driver run: the scope's state, the clients and clones it reaches, and
    what it has reported (a failing head, a preflight refusal) across passes."""

    def __init__(
        self,
        scope: Scope,
        target: Path,
        *,
        named: list[str] | None,
        checkouts: dict[str, Path],
        max_inflight: int,
        max_workers: int | None = None,
        yes: bool,
        workspace_prefix: str = DEFAULT_WORKSPACE_PREFIX,
        keep_sessions: bool = False,
        scope_args: list[str] | None = None,
        driver: Driver = HOST,
        statuses: Any = None,
        lease: LeaseTerms | None = None,
        ports: DriverPorts,
    ) -> None:
        self.ports = ports  # every command-layer effect the driver reads (R1, R3)
        self.scope, self.target, self.named = scope, target, named
        self.single_pass: SinglePass | None = None  # `--once --yes` on the host only (gh#1127)
        self.planned_dispatch = False  # the last pass's plan held a dispatch
        self._single_pass_warned = False
        self.adapter = driver  # the runner and post_merge of where this runs (R10, R20)
        self.statuses = statuses  # the session statuses a mailbox runner reads (§E step 4)
        self.lease, self.leased = lease, False  # R9: renewed every pass, when given
        self.scope_args = scope_args or []
        self.board_failures: set[str] = set()  # board write failures, since the last good one
        # per page key: its write failures since the last good one (R6), and what the
        # drive's pages remember between passes
        self.page_failures: dict[str, set[str]] = {}
        self._measured: Measurement | None = None  # architecture's last measurement
        self._clone_probed = False  # the pages' clone was looked for (R6)
        self._pages_clone: Checkout | None = None
        # What the last page-writing pass left (`drive-pages.json`, read at the first pages
        # of this process: the cloud driver's state arrives with its lease): R7
        self._memory_read = False
        self._baselined = False  # a snapshot decision was made, here or by an earlier process
        self._owed = False  # a wave finish is still owed its snapshot
        self._paged_unfinished: frozenset[str] | None = None
        self.workspace_prefix = workspace_prefix
        self.keep_sessions = keep_sessions
        self.checkout_paths = checkouts
        self.max_inflight, self.yes = max_inflight, yes
        self.max_workers = max_workers  # None: the outstanding limit's number (R1)
        self._pass_workers: dict[str, str] | None = None  # per pass: the workers read
        self._rehomed: dict[str, datetime] = {}  # item id -> when this driver re-homed it
        self._planned: frozenset[str] = frozenset()  # per pass: the plan's starts
        self._started: set[str] = set()  # per pass: the starts that happened
        self._substituted: set[str] = set()  # per pass: started in a failed start's room
        self._rehomed_now: frozenset[str] = frozenset()  # per pass: what `_drift` re-homed
        self._limit_held: dict[str, tuple[LimitName, ...]] = {}  # per pass: a limit's holds
        self._down: dict[str, int] = {}  # per pass: runner -> its failed starts in a row
        self._down_said: set[str] = set()  # per pass: the runners said to be asked no more
        self._judged: tuple[tuple[int, int], Judgements] | None = None  # per pass: parsed
        self._kept_limits: Record | None = None  # the record this driver could not write
        self._failed_before: dict[str, datetime] = {}  # per pass: failed starts, as read
        self._failed_now: dict[str, datetime] = {}  # per pass: the starts that failed in it
        self._watched: frozenset[str] = frozenset()  # past 24 hours, to read again (r2)
        self.warned: set[str] = set()
        self.reported: set[str] = set()  # merge and dispatch refusals already printed in full
        self.read_failures: set[str] = set()  # forge read failures, since the last good pass
        self.failed_write = False  # a forge write or a dispatch failed this pass (--once exits 1)
        self._first_seen: dict[str, datetime] = {}  # merged with no merge time known
        self._placement_memo: dict[str, str] = {}  # per pass: repo -> its placement (p8-r4)
        self._release_tries: dict[str, int] = {}  # repo -> passes in a row its release waited
        self._gates_unread: set[str] = set()  # their merged gated PRs were not read
        self._queue_again: set[str] = set()  # repos whose queue this pass has work to try again
        self._policy_refused: set[str] = set()  # repos whose test policy this pass could not read
        self._hold_again: dict[str, str] = {}  # this pass's prerequisite holds -> their repos
        self._ci_unread: dict[str, str] = {}  # per pass: repo -> why `_ci` could not be read
        self._ci: dict[str, bool] = {}  # per pass: repo -> origin/<default> says ci none
        self._rules: dict[str, BaseRules] = {}  # per pass: repo -> its base branch's rules
        self._unknown_said: set[str] = set()  # per pass: repos whose hold was said (R13)
        self._unstarted: set[str] = set()  # per pass: batches whose planned dispatch did not start
        # per pass: repo -> the conflicts its queue handed back, (batch, refused paths) in order
        self._conflicts: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
        self._clients: dict[str, GhClient] = {}
        self._rerun_memo = RerunMemo()  # cancelled-only CI re-runs, for the process (R14)
        self._policies: dict[str, RepoPolicy] = {}  # per pass: repo -> its forge policy (R9)
        self._checkouts: dict[str, Checkout] = {}
        self._runners: dict[str, RunnerLike] = {}
        self._unloadable: set[str] = set()  # runners that failed to load, reported once
        self._probes: dict[str, tuple[RunnerLike, Any]] = {}  # per pass: live item id -> its runner
        # per pass: runner name -> the close-out probe, for every runner whose close-out
        # followed a successful `post_merge` in a repo that opted in (driver-sessions sr-7)
        self._restart: dict[str, Any] = {}
        self._pass_started: datetime = ports.now()  # reset where each pass begins (R1)
        self._merge: dict[str, MergeContext] = {}
        # The wave merge queue: an executor is built afresh for each use and keeps nothing
        # (gates-and-queue R34); per repo, the failed trials already said (a warning only).
        self._queue_warned: dict[str, set[tuple[str, str]]] = {}
        # Per worker, what was said about showing it in a tab (visible-workers R7).
        self._tabs_said: dict[str, set[str]] = {}
        # `batch merge` (R23): the foreground drive of one repo's queue acts on nothing but the
        # queue, merges by *method_override* when given, and reads the last pass back.
        self.queue_only = False
        self.method_override: str | None = None
        self._queue_admitted: dict[str, Admitted] = {}
        self.last_queues: list[QueuePlan] = []
        self.last_pass: Pass | None = None
        self._queue_live = {}
        self._comment_books: dict[str, CommentBook] = {}  # repo -> its marker comments (R28)
        self._queue_needs: dict[str, list[str]] = {}
        self._allowed: dict[str, dict[str, Any]] = {}  # repo -> its merge methods, read at build
        self._method_source: dict[str, str] = {}  # repo -> where its chosen method came from
        # per pass (triage-intake R9): repos whose origin this pass checked, and those held
        self._ctx_checked: set[str] = set()
        self._ctx_held: dict[str, DefaultBranchUnknown] = {}
        self._under_ask: dict[str, str | None] = {}  # per pass: git.push/pr ask (R8)
        # The waves this process's previous pass found unfinished; None before its first
        # pass, so a wave already finished at start is never reported (R10).
        self._unfinished: frozenset[str] | None = None
        self._observed_last = False  # the one extra pass `observation_owed` grants
        self._waiting_said: set[tuple[str, int, str]] = set()  # R2: a wait said once
        self._trust = {}  # per pass: who added a label (release-app-hardening-2 R1)
        self._cap_refused: Literal["", "warn", "held"] = ""  # a start the executor refused
        self._after_lines = []  # output lines owed after the current action's
        # per pass: repo -> why collect skipped it, and the unfinished batches of those
        # repos, left out of the pass because their PRs and config were not read (gh#921)
        self._unread: dict[str, str] = {}
        self._left_out: dict[str, str] = {}
        # per pass, plan mode only: repo -> why its clone could not be read, so the
        # checks that needed it were skipped, never guessed (gh#991)
        self._clone_unread: dict[str, str] = {}
        self.restart_to: RestartCause | None = None  # new code post_merge installed (gh#998)
        self.start_code: CodeIdentity | None = None  # set by the host loop only (R1)
        # per pass: the claim env (this scope's id and config), the batches a claim write
        # found held (the pass stops acting on them), and the claim writes done so far
        self._claims = None
        self._held_now: dict[str, str] = {}
        self.publish_failures: set[str] = set()  # R14: one warning per distinct cause
        self.held_by: tuple[tuple[str, tuple[str, ...]], ...] = ()  # last pass: waiting on others
        self._claim_done = SyncResult()
        # The latest fr release, read by the cloud driver's pass before it runs; None
        # (the host loop, or a release that could not be read) checks no drift (R17).
        self.fr_release: str | None = None
        # Quota pacing (spec 2026-10-12-quota-pacing): set by a looping drive or the cloud
        # pass, never `--once` or plan mode. With a pacer the pass probes first and may be
        # quiet, partial or essential-only; `pace` is this pass's verdict.
        self.pacer: Pacer | None = None
        self.pace: Pace | None = None
        # spec 2026-12-batch-operator-wait-alerts: what the sessions do, kept by the drive
        # command's watcher; the pass publishes to it and reads its breakdown
        self.watch: SessionWatch | None = None
        # (repo, head sha) -> the run cursor's position there: a commit never changes, so
        # each open batch PR head is read once per process (exit-gates R18)
        self._cursors: dict[tuple[str, str], CursorAnswer] = {}
        # (repo, the tips its artifacts and code are read at, batch branch) -> its gated rows
        # there (R13, R14), until one of those moves or a pass reads every repo
        self._ledger_rows: dict[tuple[str, str, str], LedgerRead] = {}
        # per pass: each repository's push log, and the landing baselines found
        self._push_logs: dict[tuple[str, str], PushLog] = {}
        self._found_baselines: dict[tuple[str, int], BaselineRecord] = {}
        # (repo, PR) -> its merged head, merge commit, head branch and head repository: none
        # changes after the merge
        self._merged_prs: dict[tuple[str, int], tuple[str, str, str, str]] = {}
        # (repo, PR) -> a prerequisite's merged answer, its landing (2026-12-batch-prerequisite-
        # ancestry R1): read once per process, never kept while it names no merge commit
        self._landings: dict[tuple[str, int], Mapping[str, Any]] = {}
        self._views: dict[str, ArtifactView] = {}  # per pass: a repo's artifact view
        self._fetched: set[str] = set()  # per pass: repos whose origin was fetched (p4-r7)
        self._patch_ids: dict[str, PatchIdOf] = {}  # per pass: each repo's patch-id reader
        # (repo, entry key) -> the last verdict on its approval, kept for a repo a pass does not
        # read (`_tell`), and the build each queue is refused: what the pages show
        self._told = DriverVerdicts()
        self._told.landings = self._landings  # its pages view no merged PR the pass viewed
        self._approved_now: set[tuple[str, str]] = set()  # per snapshot: `_preapprove`'s batches
        # per pass: a repo's failed fetch, re-raised by every later read (R19)
        self._fetch_failed: dict[str, GitError] = {}
        # (repo, PR, head, default-branch sha) -> the paths its trial merge refused: one trial
        # merge per key per process (R17); never reset, a commit and a sha never change
        self._probed: dict[tuple[str, int, str, str, tuple[str, ...], bool], list[str]] = {}

    def _append(self, judgements: Judgements, facts: Facts, batch: Batch, event: Any) -> Batch:
        new = batch.model_copy(update={"events": [*batch.events, event]})
        self.ports.write(
            self.target, _replace(judgements.batches, new), facts, read=judgements.batches,
            read_errors=True,
        )  # fmt: skip
        return new
