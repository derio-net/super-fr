"""Public runner contract — the fr-dispatch / adapter seam.

A *runner* is whatever consumes queued work items and executes them:
the cncd control plane (`fr_cncd.CncdRunner`), a herdr pane
(`fr_herdr.HerdrRunner`), a Claude Code cloud session
(`fr_claude_cloud.ClaudeCloudRunner`), a future GitHub-Actions runner.
`fr_dispatch.tick` orchestrates the queue against this Protocol and nothing
else — no adapter types, no board vocabulary, no adapter strings
(2026-06-05 super-fr split design, §Runner registry; promoted from the
duck-typed seam the bridge tests already used).

**v2 (2026-08-14 workflow-shapes-and-workitem-dispatch spec §4.D).** The
unit of dispatch is a `WorkItem`, not a `(plan, phase, repo, issue_number)`
tuple: the decomposition granularity (`run` | `phase` | `spec`, §4.E) is
now a workflow shape's declared `unit`, not a hardcoded assumption. Six
methods, down from seven — `dedup_key` is gone because identity lives on
the item (`WorkItem.id`), so `existing_dispatches(items)` returns item ids
and `can_dispatch_repo(repo)` widens to `can_dispatch(item)`. Hard cutover,
no compatibility shim.

Implementations are duck-typed (`Protocol`): no inheritance required.
Every method may raise — `tick` accumulates failures per item and never
lets one bad call kill the loop (apply's doctrine).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence
    from contextlib import AbstractContextManager
    from datetime import datetime

    from fr_dispatch.work_item import WorkItem


class Runner(Protocol):
    """One dispatch backend, as seen by `fr_dispatch.tick`."""

    name: str
    """Registry name (`runner:<name>` label value; e.g. ``cncd``)."""

    capabilities: frozenset[str]
    """What this backend can provide (§4.F).

    Drawn from the closed capability set (`git`, `tests`, `scm`, `browser`,
    `network`, `devcontainer`). A workflow shape declares `requires`; the
    mismatch is refused in `preflight`, which is why that method receives
    the items. The *negotiation* itself is not implemented here — declaring
    the attribute is. Declare it on the CLASS: `fr hosts check` reads it there
    (`registry.runner_facts`) without building the runner.
    """

    # Optional, so not a member here: `harnesses: frozenset[str]`, a CLASS attribute naming
    # the fr harness ids (`fr.harness.HARNESSES`, so `claude-code`, never a payload's
    # `claude`) the runner can start. `fr hosts check` reads it off the registered class
    # (`registry.runner_facts`); a runner without it is never refused for its harness.

    units: frozenset[str]
    """The decomposition units this backend takes (`run` | `phase` | `spec`).

    A CLASS attribute, readable without building the runner: `fr apply --to`
    reads it off the registered class (`registry.runner_units`) and refuses a
    runner that takes no phases before it touches the forge (super-fr#644),
    because cncd cannot be built outside its bridge. `can_dispatch`
    still makes the per-item decision and must refuse any unit not named
    here; `tick` reports that refusal as the unit, not as a repo problem.
    """

    def preflight(self, items: Sequence[WorkItem]) -> str | None:
        """Config/capability check before any dispatch this tick.

        Return an error string (every eligible item fails cleanly with it,
        and none is dispatched) or None when ready. Examples: the cncd runner
        requires `CNCD_URL`; a shape requiring
        `browser` on a headless runner is refused here rather than dying
        mid-flight (§4.F).
        """
        ...

    def refresh(self) -> None:
        """Per-tick cache reset so config drift propagates."""
        ...

    def slot_budget(self) -> int:
        """Remaining dispatch capacity for this tick (0 = defer all)."""
        ...

    def existing_dispatches(self, items: Sequence[WorkItem]) -> set[str]:
        """Dedup snapshot: which of `items` this runner is already holding.

        Item ids, not backend-native keys — identity is the item's position
        in the graph (`work_item.item_id`), computable before any tracker
        artifact exists. An adapter whose board stores something else (a card
        title, say) maps back to ids here; the title stays that
        backend's *presentation* of an item and stops being its identity.

        `items` is the same sequence `preflight` receives. An adapter that
        has to invert board state into ids needs the candidate items to
        invert *against*, and passing them is what keeps that from becoming
        an undocumented "call `preflight` first" ordering contract — one
        whose failure mode (an empty snapshot) is silent duplicate
        dispatch. Returning ids outside `items` is harmless: `tick` only
        tests membership for the items it is about to dispatch.
        """
        ...

    def can_dispatch(self, item: WorkItem) -> bool:
        """Routing gate — refuse early when this backend can't take `item`.

        Replaces `can_dispatch_repo(repo)`: the repo is still the usual
        reason to refuse (`item.repo`), but the item carries its unit,
        workflow and payload too, so a runner that only handles some units
        can say so without a second protocol method.
        """
        ...

    def dispatch(self, item: WorkItem) -> str | None:
        """Hand one item to the backend (create card/job/workspace…).

        Raising marks the item failed for this tick; the dispatch stamp is
        NOT written, so the next tick retries. May return an opaque handle
        for the dispatched work (herdr returns the pane id; spec
        2026-09-25-triage-batches §3.C records it in the batch's dispatch
        event); `tick` ignores it, and a runner with none returns None.
        """
        ...


CloseOutcome = Literal["closed", "busy", "absent"]
"""What `SessionCloser.close` did: sessions gone, still working, or none held."""


@runtime_checkable
class SessionCloser(Protocol):
    """An optional second protocol: a runner that can close what it dispatched.

    Beside `Runner`, never part of it, so a runner without live sessions (cncd)
    needs no edit. `closed`: the item's sessions are gone now. `busy`:
    at least one is still working; nothing was closed. `absent`: the runner
    holds nothing for the item. Raising is a failed close.
    """

    def close(self, item: WorkItem) -> CloseOutcome:
        """Close the item's sessions, unless one is still working."""
        ...


SessionStatus = Literal["working", "blocked", "idle", "done", "unknown", "absent"]
"""One item's live session state: `absent` when the runner holds none."""


@runtime_checkable
class SessionInspector(Protocol):
    """An optional protocol beside `Runner`, never part of it: report session state.

    One read for all *items* (a runner lists its sessions once); every item
    is a key of the result. A session in several parts reports the most urgent
    one. Raising is a failed read.
    """

    def session_statuses(self, items: Sequence[WorkItem]) -> dict[str, SessionStatus]:
        """Each item's id mapped to its session's status (`absent` when none)."""
        ...


WaitReason = Literal["question", "permission"]
"""Why a blocked session waits for an answer, as its runner names it (spec
2026-12-batch-operator-wait-alerts R2): any other block has no reason."""


@dataclass(frozen=True)
class SessionObservation:
    """One read of an item's session (spec 2026-12-batch-operator-wait-alerts R2, R5, R17).

    `reason` is set only when the runner reports the block as a question or a permission
    prompt; `changed_at` is the runner's own time of the last change of status, None when it
    gives none. `where` is the place a person reads the session, `reach` the command that puts
    a terminal on it. No field holds anything the session says."""

    status: SessionStatus
    reason: WaitReason | None = None
    changed_at: datetime | None = None
    handle: str | None = None
    where: str | None = None
    reach: str | None = None
    background: bool = False


@runtime_checkable
class SessionObserver(Protocol):
    """An optional protocol beside `Runner`, never part of it: what each session does now,
    with its evidence (spec 2026-12-batch-operator-wait-alerts, What a runner can say). A
    runner without it is read through `SessionInspector`: a status with no reason and no
    time."""

    def observe_sessions(self, items: Sequence[WorkItem]) -> dict[str, SessionObservation | str]:
        """Per item id its observation, or, for one it could not read, why: in the runner's
        own words, never in what a session shows (R17). So one bad session hides no other;
        raising is a failed read of all of them."""
        ...


AlertOutcome = Literal["delivered", "undelivered", "uncertain"]
"""How a notice to the orchestrator went (spec 2026-12-batch-operator-wait-alerts R14):
`undelivered` when nothing was typed, `uncertain` when the runner cannot tell."""


@dataclass(frozen=True)
class AlertDelivery:
    """The outcome of one notice to the orchestrator: `reason` says why it was not
    delivered or why the runner is unsure, `terminal` names the terminal it went to (or was
    meant for), and `note` what the runner says with each notice (two terminals carry the
    orchestrator's label). No field holds anything a session says."""

    outcome: AlertOutcome
    reason: str | None = None
    terminal: str | None = None
    note: str | None = None


@runtime_checkable
class OrchestratorAlerter(Protocol):
    """An optional protocol beside `Runner`, never part of it: tell the orchestrator of a
    scope that workers wait for the operator (spec 2026-12-batch-operator-wait-alerts R11-R14).
    It types only where it can see that nothing a person wrote is lost."""

    def alert_orchestrator(self, scope_id: str, text: str) -> AlertDelivery:
        """Give *text* to scope *scope_id*'s orchestrator. Never raises for a refusal: an
        outcome says it."""
        ...


@runtime_checkable
class SessionNotes(Protocol):
    """An optional protocol beside `Runner`, never part of it: why a session is blocked
    (spec 2026-10-07-cloud-triage R15). `SessionStatus` stays the closed six-value
    Literal; a runner whose sessions say what they need (a cloud session's
    `needs_action`) reports it here, and the board and Needs-you-now show it."""

    def session_notes(self, items: Sequence[WorkItem]) -> dict[str, str]:
        """Each blocked item's note, by item id; an item with none is left out."""
        ...


@runtime_checkable
class SessionActivity(Protocol):
    """An optional protocol beside `Runner`, never part of it: which sessions sit at an
    idle prompt while background shells, monitors or subagents run (spec
    2026-11-27-board-session-state R3). `SessionStatus` stays the closed six-value
    Literal; a runner that can read a session's screen reports the rest here, and the
    Batches page shows `waits for background` instead of `waits for agent`."""

    def session_background(self, items: Sequence[WorkItem]) -> frozenset[str]:
        """The ids of the items whose session is idle with background work. Raising is a
        failed read; a session the runner cannot read is simply left out."""
        ...


@runtime_checkable
class SessionFocuser(Protocol):
    """An optional protocol beside `Runner`, never part of it: bring a session forward."""

    def focus(self, item: WorkItem) -> bool:
        """Focus the item's session; False when there is none. Raising is a failed focus."""
        ...


@runtime_checkable
class RehomeTracker(Protocol):
    """An optional protocol beside `Runner`, never part of it: whether a re-home this runner
    was asked for is still pending (its new session not yet recorded). The wave driver sends
    that batch nothing and keeps its worker slot meanwhile (spec
    2026-12-batch-worker-capacity, p1-r13)."""

    def rehome_pending(self, item_id: str) -> bool:
        """True while a re-home of *item_id* is asked and not yet recorded."""
        ...


@runtime_checkable
class SessionMessenger(Protocol):
    """An optional protocol beside `Runner`, never part of it and never a capability:
    send text to a session the runner dispatched (spec 2026-10-06-verification-
    strategies §G, R23). The wave driver hands a merge conflict or a red PR back through it,
    and only to a session that is `idle` or `done`; a working one is asked again on a later
    pass. With no session to take it, a runner without this protocol included, the hand-back is
    the operator's, and only a conflict the merge queue ejects starts a fresh session."""

    def message(self, item: WorkItem, text: str) -> None:
        """Submit *text* to the item's session as a prompt. Raising is a failed send."""
        ...


@dataclass(frozen=True)
class SessionView:
    """Whether the operator can see one item's session (spec 2026-12-batch-herdr-visible-
    workers): *handle* is the session's address (None when the runner could not pick one),
    *visible* is True only once the host's window lists it in a pane, *tab* and *space* are
    the names a person reads there, *reason* says why it is not visible, and *warnings* what
    fr could not do for a visible one (name its tab, turn its keep off)."""

    item: str
    handle: str | None
    visible: bool
    tab: str | None = None
    space: str | None = None
    reason: str = ""
    warnings: tuple[str, ...] = ()


@runtime_checkable
class SessionPresenter(Protocol):
    """An optional protocol beside `Runner`, never part of it: put each item's live session
    where the operator can see it, and say whether that worked. Showing never sends a session
    input, never starts, stops or restarts one, and never changes the dispatch or replacement
    it follows; an item with no live session is left out of the result. Raising is a failed
    show, and never a failed dispatch."""

    def show_sessions(self, items: Sequence[WorkItem]) -> dict[str, SessionView]:
        """Each shown item's view, by item id."""
        ...


@dataclass(frozen=True)
class RestartSummary:
    """What `SessionRestarter.restart_idle` did: sessions restarted, left alone, and the
    (pane, reason) of each that failed. `unnamed` is the (pane, reason) of each restarted
    session whose agent name was not restored, and `age_unreadable` the sessions left alone
    because their age could not be read (spec 2026-12-01-restart-fresh-sessions R4);
    `drafts_unknown` the sessions left alone because the runner's host cannot show whether
    their input box holds a draft that a restart would discard (herdr-core R7); a runner
    that never sets them reports none."""

    ok: int
    skipped: int
    failed: tuple[tuple[str, str], ...] = ()
    unnamed: tuple[tuple[str, str], ...] = ()
    age_unreadable: int = 0
    drafts_unknown: int = 0


@runtime_checkable
class SessionRestarter(Protocol):
    """An optional protocol beside `Runner`, never part of it: restart the runner's idle
    sessions so they load what a merge installed (spec 2026-10-06-driver-sessions §B).
    The wave driver calls it once per pass; *exclude* names panes never to touch."""

    def restart_idle(self, *, exclude: Sequence[str] = ()) -> RestartSummary:
        """Restart every idle session. Raising is a failed restart."""


@dataclass(frozen=True)
class AdoptTarget:
    """One live session a runner could adopt (spec 2026-10-06-triage-batch-adopt §E).

    *label* is the runner's raw label: parsing issue refs out of it is triage
    vocabulary and lives in `fr.triage`. *agent* is the session's single agent,
    None when it has none or several; *group* the label of what holds it.
    *cwd* is the agent's foreground directory (else its own), *session* its harness
    session id and *harness* `claude | opencode | hermes`; all three are None when
    the tab holds no single agent (2026-10-11 R10), and *session* when it reports none.
    """

    tab: str
    label: str
    group: str | None
    agent: str | None
    status: str
    cwd: str | None = None
    session: str | None = None
    harness: str | None = None


@runtime_checkable
class SessionAdopter(Protocol):
    """An optional protocol beside `Runner`, never part of it: put a session the
    runner did not launch under an item's identity (`fr triage batch adopt`).

    `adopt` relabels the session and its agent as the runner's own dispatch of
    *item* would have, and returns the handle; already adopted, it changes
    nothing and returns the same handle. Raising is a failed adoption.
    """

    def describe(self, tab: str) -> AdoptTarget | None:
        """The session *tab*, or None when the runner has no such session."""
        ...

    def list_sessions(self) -> list[AdoptTarget]:
        """Every session the runner can see, one read."""
        ...

    def adopt(self, item: WorkItem, tab: str) -> str:
        """Label *tab* and its agent as *item*'s session; return the handle."""
        ...


@dataclass(frozen=True)
class ReplacementRequest:
    """Identity and explicit launch intent; triage and runner exchange no batch models."""

    item: str
    pane: str
    name: str
    branch: str
    checkout: str
    old_harness: str
    old_model: str
    harness: str
    model: str
    attempt: str
    recover: bool = False
    target_pane: str | None = None
    # The operator acknowledged that a draft in the source's input box is discarded: an
    # omp source (omp-harness R18) and every hc source (herdr-core-runner R7) need it,
    # since neither box can be observed and the source's exit clears it.
    discard_draft: bool = False
    # A recovery that moves the batch from another runner (`--recover --to`): the runner whose
    # session is gone (herdr-core-runner R11), and the operator's acknowledgement that fr cannot
    # name that runner's server (`--source-gone`).
    from_runner: str | None = None
    source_gone: bool = False
    # The batch's current dispatch (its event's ISO time) and the sessions that successful
    # replacements since then recorded: a cross-host recovery takes only a classic descriptor
    # tied to them, never one an earlier dispatch left (R11).
    dispatched_at: str | None = None
    replaced_sessions: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReplacementResult:
    ok: bool
    phase: str
    survivor: str
    detail: str = ""
    pane: str | None = None
    session: str | None = None


@dataclass(frozen=True)
class ReplacementInspection:
    pane: str
    name: str
    harness: str
    model: str
    status: str


class ReplacementOperation(Protocol):
    """Read-only inspection; ownership must span preparation through both store writes."""

    @property
    def name(self) -> str: ...
    def ownership(self) -> AbstractContextManager[None]: ...
    def inspect(self) -> ReplacementInspection: ...
    def prepare(self) -> None: ...
    def execute(self) -> ReplacementResult: ...
    def reconcile(self) -> ReplacementResult: ...
    def activate(self, *, success: bool) -> None: ...


@runtime_checkable
class SessionReplacer(Protocol):
    """Optional in-place replacement, not dispatch and not a mandatory Runner method."""

    def replacement_session(self, request: ReplacementRequest) -> ReplacementOperation: ...
    def replacement_pending(self, item: str, pane: str) -> ReplacementRequest | None: ...


class Source(Protocol):
    """Where `WorkItem`s come from — the seam the future poller consumes
    (spec §4.H, guides part (b) of the brainstorm). **Nothing is extracted
    in this phase**; this Protocol exists solely so that extraction, when
    it happens, is mechanical rather than a redesign.

    `discover_plans` (this module) is `Source`'s first intended
    implementation, once (b) extracts it into a `PlansSource`. A Jira
    query becomes another. The run-state watcher is `fr_dispatch.run_source.
    RunSource`: the offered tickets of every live run, read from the refs and
    the workspaces, which is where the "in-flight runs not on main" cost
    noted in §4.B is paid (spec 2026-12-batch-ready-tickets R7).

    The one standing obligation this Protocol's existence creates: `tick`
    must never acquire a new coupling to `discover_plans` specifically —
    pinned by `tests/unit/test_tripwire_tick_source_neutral.py`, not left
    as a promise. `tick` already takes a `Plan | SpecMeta | None` directly;
    a `Source` is what will one day hand it that value, not something
    `tick` reaches for itself.
    """

    name: str
    """Registry name for this source (mirrors `Runner.name`)."""

    def discover(self) -> Iterable[WorkItem]:
        """Yield the work items this source currently knows about."""
        ...
