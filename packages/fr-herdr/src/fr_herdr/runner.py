"""`HerdrRunner` — run-unit work in a herdr tab (spec 2026-09-25-triage-batches §3.C).

A batch is launched as one interactive `/fr-goal` or `/fr-debugging` session,
by the batch's skill (spec 2026-09-27-triage-batch-launch §B): a new tab
labelled with the item id, the harness started in its root pane with the
batch's model, and the engine-rendered brief submitted as the first prompt. fr
makes no model call and does not wait on the run; `dispatch` returns once the
agent has taken the prompt up (it left `idle`), not merely once it was typed.

- **Confirmed handoffs** (gh#931, gh#956). A new tab's shell may still be
  starting, so `agent start` retries herdr's `agent_pane_busy` a bounded number
  of times. The brief is submitted with `agent prompt --wait --until working
  --until blocked`; on herdr's `agent_prompt_stalled` the runner presses Enter
  once (never re-sends the brief, which may already sit in the input box) and
  waits again, then fails the dispatch loudly rather than report a session that
  never started.

- **One subprocess seam.** Every herdr call goes through `_run_herdr`, which
  parses herdr's JSON envelope and raises `HerdrError` on failure; tests
  replace it.
- **One harness table.** `HARNESSES` maps a harness to herdr's agent kind and
  the argv that selects a model. Claude resumes; managed OpenCode recovers fresh
  from durable state (input grounding: tests/fixtures/herdr/opencode); managed omp
  starts on a session id fr chose and reopens it with `--restore` (`fr_herdr.omp`,
  grounding: tests/fixtures/herdr/omp), only under herdr's own omp integration.
- **Identity.** The tab label is the full item id (`<repo>/run/batch-<id>`,
  unique across repos), so `existing_dispatches` matches live tabs by label.
  The agent name only has to satisfy herdr's `[a-z][a-z0-9_-]{0,31}`:
  `b-<first 20 chars of the batch id>-<4 hex of sha1(item id)>`.
- **Groups.** An item whose payload carries `group` is opened in the herdr
  workspace of that label (created, with the tab renamed to the item id, when
  none exists); an item without one goes to the runner's own workspace.
  Because a group's workspace is not the runner's, `existing_dispatches` lists
  the tabs of EVERY workspace and matches the item id wherever it is.
- **Session state and focus.** `session_statuses` reads one `tab list` for
  all items and reports a session's most urgent tab (`blocked` > `working` >
  `idle` > `done`; a value herdr adds later is `unknown`; no tab is `absent`);
  `focus` selects the item's workspace, then its tab (`workspace focus`, `tab
  focus`), and is False when there is no tab. `message` prompts the item's agent
  (`agent prompt`), the wave driver's conflict hand-back (spec 2026-10-06 §G).
- **Adoption** (spec 2026-10-06-triage-batch-adopt §E). `describe`/`list_sessions`
  join `tab list`, `agent list` and `workspace list`; `adopt` gives a session the
  identity a dispatch would have (`tab rename <tab> <item id>`, `agent rename
  <agent> <agent_name(item id)>`), which herdr allows on an agent it did not
  launch (captured live, tests/fixtures/herdr/README.md). An agent is addressed by
  its name when it has one, else by its pane id. The tab is the handle.
- **Inside herdr only.** `preflight` refuses unless `HERDR_ENV=1` and `herdr`
  is on PATH: herdr's own rule is never to drive a session from outside it.

`fr_herdr` never imports `fr.triage`, and `fr` never imports `fr_herdr`.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess  # noqa: F401  (tests patch `fr_herdr.runner.subprocess.run`)
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr_dispatch.launch import validate_model
from fr_dispatch.protocols import AdoptTarget, SessionObservation

from fr_herdr import managed, omp, opencode, restart
from fr_herdr._herdr import (
    PANE_BUSY_TRIES,
    PANE_BUSY_WAIT,
    HerdrError,
    _run_herdr,
    agent_cwd,
    agent_session,
    start_agent,
)
from fr_herdr.host import host_from_env

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from fr_dispatch.protocols import (
        CloseOutcome,
        ReplacementOperation,
        ReplacementRequest,
        RestartSummary,
        SessionStatus,
    )
    from fr_dispatch.work_item import WorkItem


PROMPT_TIMEOUT_MS = 30000
"""How long `agent prompt --wait` may take to see the agent leave `idle`."""
ENTER_TIMEOUT_MS = 10000
"""How long the agent may take to start once Enter re-submits a stalled brief."""
_STARTED = ("--until", "working", "--until", "blocked")
"""The states that prove a turn began: never the default `--wait`, which waits for
the turn to settle, i.e. for the whole run."""

_sleep = time.sleep


@dataclass(frozen=True)
class Harness:
    kind: str  # herdr `agent start --kind`
    model_flag: str  # the harness CLI flag that selects a model

    def model_args(self, model: str) -> list[str]:
        return [self.model_flag, model]


HARNESSES: dict[str, Harness] = {
    "claude": Harness(kind="claude", model_flag="--model"),
    "opencode": Harness(kind="opencode", model_flag="--model"),
    "omp": Harness(kind="omp", model_flag="--model"),
}

FR_HARNESSES: frozenset[str] = frozenset({"claude": "claude-code"}.get(k, k) for k in HARNESSES)
"""`HARNESSES` in fr's harness ids (`fr.harness.HARNESSES`): the payload says `claude` where
fr says `claude-code`. The one translation, for both herdr runners' `harnesses`."""


def stable_checkout(path: str) -> str:
    """Normalize through fr's isolation seam; never launch in a disposable checkout."""
    from fr.isolation.branchrefs import _main_worktree_root

    root = Path(path).resolve()
    if not root.is_dir() or not (root / ".git").exists():
        raise HerdrError(f"checkout is not an available git toplevel: {root}")
    primary = _main_worktree_root(root)
    if not primary.is_dir() or not (primary / ".git").is_dir():
        raise HerdrError(f"stable primary checkout is unavailable: {primary}")
    return str(primary)


_NAME_UNSAFE = re.compile(r"[^a-z0-9_-]")


def agent_name(item_id: str) -> str:
    """herdr agent name for *item_id*: `b-<20 chars of batch id>-<4 hex>`."""
    run_id = item_id.rsplit("/", 1)[-1]
    batch_id = run_id.removeprefix("batch-")
    stem = _NAME_UNSAFE.sub("-", batch_id.lower())[:20]
    digest = hashlib.sha1(item_id.encode("utf-8")).hexdigest()[:4]
    return f"b-{stem}-{digest}"


class HerdrRunner:
    """The herdr runner: takes `unit="run"` items for a harness in `HARNESSES`."""

    name = "herdr"
    capabilities: frozenset[str] = frozenset({"git", "tests", "scm", "devcontainer"})
    units: frozenset[str] = frozenset({"run"})
    harnesses: frozenset[str] = FR_HARNESSES

    def __init__(self, workspace_id: str | None = None) -> None:
        self.workspace_id = workspace_id

    @classmethod
    def from_env(cls) -> HerdrRunner:
        """Built from the environment alone (`fr_dispatch.registry.load_runner`)."""
        return cls(workspace_id=os.environ.get("HERDR_WORKSPACE_ID") or None)

    def preflight(self, items: Sequence[WorkItem]) -> str | None:
        if shutil.which("herdr") is None:
            return "herdr is not on PATH"
        if os.environ.get("HERDR_ENV") != "1":
            if host_from_env() == "hc":
                return (
                    "this terminal belongs to herdr-core (HC_TERMINAL_ID is set, HERDR_ENV is "
                    "not): use the `herdr-core` runner (`--to herdr-core`, or `defaults.launch."
                    "runner: herdr-core` in .fr/triage.yaml)"
                )
            return (
                "not inside a herdr session (HERDR_ENV=1 is unset): run `fr triage batch "
                "drive` / `dispatch` from a herdr pane — herdr is never driven from outside it"
            )
        if not self.workspace_id and any(not i.payload.get("group") for i in items):
            return "HERDR_WORKSPACE_ID is unset, so there is no workspace to open a tab in"
        return None

    def refresh(self) -> None:
        return None  # no cache

    def slot_budget(self) -> int:
        # Batch dispatch sends one item per invocation and never consults this;
        # it exists for `tick` compatibility.
        return 1

    def existing_dispatches(self, items: Sequence[WorkItem]) -> set[str]:
        labels = {t.get("label") for t in _list_tabs()}
        return {item.id for item in items if item.id in labels}

    def close(self, item: WorkItem) -> CloseOutcome:
        """Close the item's tabs, unless one is working or blocked (spec §B; R8, R9).

        A lone tab is closed by closing its workspace only when that
        workspace's label is the item's group and it is not this runner's own
        workspace; every other tab goes with `tab close`.
        """
        tabs = _list_tabs()
        mine = _tabs_labelled(tabs, item.id)
        if not mine:
            return "absent"
        if any(t.get("agent_status") in _BUSY for t in mine):
            return "busy"
        group = item.payload.get("group")
        for tab in mine:
            workspace = tab.get("workspace_id")
            lone = sum(1 for t in tabs if t.get("workspace_id") == workspace) == 1
            if (
                group
                and lone
                and workspace
                and workspace != self.workspace_id
                and _workspace_label(str(workspace)) == group
            ):
                _run_herdr(["workspace", "close", str(workspace)])
            else:
                _run_herdr(["tab", "close", str(tab["tab_id"])])
        return "closed"

    def session_statuses(self, items: Sequence[WorkItem]) -> dict[str, SessionStatus]:
        """Each item's most urgent tab status, from one `tab list` (spec §B; R9)."""
        tabs = _list_tabs()
        return {item.id: _status_of(_tabs_labelled(tabs, item.id)) for item in items}

    def observe_sessions(self, items: Sequence[WorkItem]) -> dict[str, SessionObservation | str]:
        """`SessionObserver` (batch-worker-capacity l-errors-r8, r9): each item's status from
        one `tab list`, as `session_statuses` gives it, with no reason and no time (herdr
        gives neither), and for an idle or done one whether background work runs (spec
        2026-11-27-board-session-state R3: one `agent list`, then `_background_of`). An idle
        or done item whose agents cannot be listed, or whose pane cannot be read, has the
        cause instead (`_cause`), so one bad pane hides no other. A failed `tab list`
        raises."""
        tabs = _list_tabs()
        statuses = {i.id: _status_of(_tabs_labelled(tabs, i.id)) for i in items}
        out: dict[str, SessionObservation | str] = {
            k: SessionObservation(status=v) for k, v in statuses.items()
        }
        idle = [k for k, v in statuses.items() if v in ("idle", "done")]
        if not idle:
            return out
        try:
            agents = _list_agents()
        except Exception as exc:  # noqa: BLE001 - unread, never idle
            return {**out, **dict.fromkeys(idle, _cause("agent list", exc))}
        for key in idle:
            got = _background_of(tabs, agents, key)
            out[key] = got if isinstance(got, str) else (
                SessionObservation(status=statuses[key], background=got)
            )  # fmt: skip
        return out

    def focus(self, item: WorkItem) -> bool:
        """Select the item's workspace, then its tab; False when it has no tab (spec §B)."""
        mine = _tabs_labelled(_list_tabs(), item.id)
        if not mine:
            return False
        tab = mine[0]
        _run_herdr(["workspace", "focus", str(tab["workspace_id"])])
        _run_herdr(["tab", "focus", str(tab["tab_id"])])
        return True

    def message(self, item: WorkItem, text: str) -> None:
        """Prompt the item's agent with *text* (spec 2026-10-06-verification-strategies
        §G, R23; spec 2026-11-30-batch-driver-truth R6): `herdr agent prompt <pane> <text>`,
        the pane of the one agent in the item's labelled tab, so an agent with no name
        (a restarted one) is still reached. Zero or several agent panes raise."""
        # Every managed message shares restart's exclusive input ownership, not
        # only conflict handbacks. Save a handback before sending it.
        if os.environ.get("HERDR_SOCKET_PATH"):
            for tab in _tabs_labelled(_list_tabs(), item.id):
                for agent in _list_agents():
                    if agent.get("tab_id") == tab.get("tab_id"):
                        d = managed.load(str(agent["pane_id"]))
                        if d and d.item == item.id:
                            with managed.pane_lock(d.pane):
                                if d.checkpoint != "active" or managed.load(d.pane) != d:
                                    raise HerdrError("managed message has an unresolved operation")
                                fresh = [a for a in _list_agents() if a.get("pane_id") == d.pane]
                                if (
                                    len(fresh) != 1
                                    or fresh[0].get("name") != d.name
                                    or fresh[0].get("agent") != d.harness
                                ):
                                    raise HerdrError("managed message identity changed")
                                if (
                                    fresh[0].get("agent_status") not in {"idle", "done"}
                                    or fresh[0].get("interactive_ready") is not True
                                ):
                                    raise HerdrError("managed message target is not idle and ready")
                                if managed.is_handback(text):
                                    managed.save(managed.handback(d, text))
                                _run_herdr(["agent", "prompt", d.pane, text])
                                return
        _run_herdr(["agent", "prompt", self._agent_pane(item), text])

    @staticmethod
    def _agent_pane(item: WorkItem) -> str:
        """The pane of the one agent in the tabs labelled *item* (R6); else HerdrError."""
        tab_ids = {t.get("tab_id") for t in _tabs_labelled(_list_tabs(), item.id)}
        panes = [str(a["pane_id"]) for a in _list_agents() if a.get("tab_id") in tab_ids]
        if len(panes) != 1:
            what = "no agent pane" if not panes else f"{len(panes)} agent panes"
            raise HerdrError(f"{what} in the tabs labelled {item.id}")
        return panes[0]

    def replacement_session(self, request: ReplacementRequest) -> ReplacementOperation:
        from fr_herdr.replacement import Operation

        if request.recover:
            from fr_herdr.recovery import Operation as RecoveryOperation

            return RecoveryOperation(request)
        return Operation(request)

    def replacement_pending(self, item: str, pane: str) -> ReplacementRequest | None:
        from fr_dispatch.protocols import ReplacementRequest

        from fr_herdr.recovery import pending

        recovery = pending(item, pane)
        if recovery:
            return recovery

        d = managed.load(pane)
        if d and d.recovery_hold and d.source_pane:
            recovery = pending(item, d.source_pane)
            if recovery:
                return recovery
        if d is None or d.attempt is None or d.checkpoint in {"active", "aborted"}:
            return None
        if d.item != item or d.name != agent_name(item) or not d.old_harness or not d.old_model:
            raise managed.ManagedError("pending descriptor identity is not the batch's")
        return ReplacementRequest(
            d.item,
            d.pane,
            d.name,
            d.branch,
            d.checkout,
            d.old_harness,
            d.old_model,
            d.harness,
            d.model,
            d.attempt,
        )

    def restart_idle(self, *, exclude: Sequence[str] = ()) -> RestartSummary:
        """Restart every idle claude pane via the engine, `yes=True` (spec
        2026-10-06-driver-sessions §B); its report becomes a `RestartSummary`, lost names
        and unreadable ages included (2026-12-01-restart-fresh-sessions R4)."""
        from fr_dispatch.protocols import RestartSummary

        report = restart.restart_idle(yes=True, exclude=exclude)
        verdicts = [line.verdict for line in report.lines]
        return RestartSummary(
            ok=verdicts.count("ok"),
            skipped=verdicts.count("skip"),
            failed=tuple(
                (ln.pane_id, f"{ln.detail}; recover with: {ln.resume}" if ln.resume else ln.detail)
                for ln in report.lines
                if ln.verdict == "fail"
            ),
            unnamed=tuple(
                (ln.pane_id, ln.note.removeprefix("name not restored: "))
                for ln in report.lines
                if ln.verdict == "ok" and ln.note
            ),
            age_unreadable=sum(
                1 for ln in report.lines if ln.verdict == "skip" and ln.detail == "age unreadable"
            ),
        )

    def describe(self, tab: str) -> AdoptTarget | None:
        """The session in *tab*, or None when no tab has that id (spec §E)."""
        for target in self.list_sessions():
            if target.tab == tab:
                return target
        return None

    def list_sessions(self) -> list[AdoptTarget]:
        """Every tab of every workspace, with its single agent (one read of each list)."""
        tabs = _list_tabs()
        agents = _list_agents()
        groups = {
            str(w["workspace_id"]): (str(w["label"]) if w.get("label") is not None else None)
            for w in _list_workspaces()
            if w.get("workspace_id")
        }
        out = []
        for tab in tabs:
            tab_id = str(tab.get("tab_id"))
            held = [a for a in agents if a.get("tab_id") == tab_id]
            one = held[0] if len(held) == 1 else None
            out.append(
                AdoptTarget(
                    tab=tab_id,
                    label=str(tab.get("label") or ""),
                    group=groups.get(str(tab.get("workspace_id"))),
                    agent=_agent_ref(one) if one is not None else None,
                    status=str(tab.get("agent_status") or "unknown"),
                    cwd=agent_cwd(one) if one is not None else None,
                    session=agent_session(one) if one is not None else None,
                    harness=_HARNESSES.get(str(one.get("agent"))) if one is not None else None,
                )
            )
        return out

    def adopt(self, item: WorkItem, tab: str) -> str:
        """Rename *tab* to the item id and its agent to the item's agent name.

        Each rename is skipped when already done, so a second call changes
        nothing; returns the tab as the handle.
        """
        target = self.describe(tab)
        if target is None:
            raise HerdrError(f"herdr has no tab {tab}")
        if target.agent is None:
            raise HerdrError(f"tab {tab} does not hold exactly one agent")
        if target.harness == "omp":
            omp.require_integration(_run_herdr)
        if target.label != item.id:
            _run_herdr(["tab", "rename", tab, item.id])
        name = agent_name(item.id)
        if target.agent != name:
            _run_herdr(["agent", "rename", target.agent, name])
        return tab

    def can_dispatch(self, item: WorkItem) -> bool:
        return item.unit in self.units and item.payload.get("harness") in HARNESSES

    def dispatch(self, item: WorkItem) -> str:
        """Open the tab, start the harness with the model, submit the brief.

        Returns the root pane id as the handle once the agent has left `idle`.
        Each step raises `HerdrError` on failure, and nothing later runs. A
        failure after the tab exists closes it before re-raising (review r2p-f9):
        a labelled tab left behind would read as a live dispatch to
        `existing_dispatches` forever.
        """
        payload = item.payload
        harness = HARNESSES[str(payload["harness"])]
        try:
            validate_model(harness.kind, str(payload["model"]))
        except ValueError as exc:
            raise HerdrError(str(exc)) from exc
        if harness.kind == "omp":
            omp.require_integration(_run_herdr)
        checkout = stable_checkout(str(payload.get("checkout") or os.getcwd()))
        pane, cleanup = self._open_tab(item, checkout)
        descriptor = None
        try:
            name = agent_name(item.id)
            if harness.kind in ("opencode", "omp"):
                descriptor = managed.Descriptor.model_validate(
                    {
                        "server": managed.server_identity(),
                        "pane": pane,
                        "name": name,
                        "item": item.id,
                        "role": payload.get("kind", "batch"),
                        "branch": str(payload["branch"]),
                        "checkout": checkout,
                        "model": str(payload["model"]),
                        "brief": str(payload["brief"]),
                        "harness": harness.kind,
                        "checkpoint": "prepared",
                    }
                )
                descriptor = managed.handback(descriptor, descriptor.brief)
                managed.save(descriptor)
                session = (
                    omp.new_session()
                    if harness.kind == "omp"
                    else opencode.create_session(str(payload["model"]), checkout)
                )
                descriptor = descriptor.model_copy(update={"session": session})
                managed.save(descriptor)
            if descriptor is not None and descriptor.session and harness.kind == "omp":
                launch = omp.start_args(descriptor.session, descriptor.model)
            elif descriptor is not None and descriptor.session:
                launch = opencode.launch_args(descriptor.session)
            else:
                launch = harness.model_args(str(payload["model"]))
            _start_agent(
                [
                    "agent",
                    "start",
                    name,
                    "--kind",
                    harness.kind,
                    "--pane",
                    pane,
                    "--",
                    *launch,
                ]
            )
            if descriptor and harness.kind == "omp":
                omp.wait_ready(descriptor, run=_run_herdr)
            elif descriptor:
                opencode.wait_ready(descriptor, run=_run_herdr)
            if descriptor:
                descriptor = descriptor.model_copy(update={"checkpoint": "submission-started"})
                managed.save(descriptor)
            _submit(name, str(payload["brief"]), harness=harness.kind)
            if descriptor:
                managed.save(descriptor.model_copy(update={"checkpoint": "active"}))
        except BaseException:
            cleanup()
            raise
        return pane

    def _open_tab(self, item: WorkItem, checkout: str) -> tuple[str, Callable[[], None]]:
        """Open the item's tab: `(root pane id, cleanup to undo what this opened)`."""
        group = item.payload.get("group")
        if group:
            workspace = _group_workspace(str(group))
            if workspace is None:
                return self._create_group_workspace(item, str(group), checkout)
        else:
            workspace = str(self.workspace_id)
        created = _run_herdr(
            [
                "tab",
                "create",
                "--workspace",
                workspace,
                "--cwd",
                checkout,
                "--label",
                item.id,
                "--no-focus",
            ]
        )
        tab = _created_tab_id(created)
        try:
            return _root_pane(created, "tab create"), lambda: _close_tab(tab)
        except HerdrError:
            _close_tab(tab)
            raise

    def _create_group_workspace(
        self, item: WorkItem, group: str, checkout: str
    ) -> tuple[str, Callable[[], None]]:
        """Create the group's workspace; its first tab is renamed to the item id."""
        created = _run_herdr(
            ["workspace", "create", "--label", group, "--cwd", checkout, "--no-focus"]
        )
        result = created.get("result")
        workspace = None
        if isinstance(result, dict):
            holder = result.get("workspace")
            if isinstance(holder, dict) and holder.get("workspace_id"):
                workspace = str(holder["workspace_id"])

        def cleanup() -> None:
            _close_workspace(workspace)

        try:
            pane = _root_pane(created, "workspace create")
            tab = _created_tab_id(created)
            if tab is None:
                raise HerdrError(f"herdr workspace create returned no tab: {created!r}")
            _run_herdr(["tab", "rename", tab, item.id])
        except BaseException:
            cleanup()
            raise
        return pane, cleanup


def _start_agent(argv: list[str]) -> None:
    """`agent start`, retried while the new tab's shell is not up yet (gh#931)."""
    start_agent(argv, run=_run_herdr, sleep=_sleep, tries=PANE_BUSY_TRIES, wait=PANE_BUSY_WAIT)


def _submit(name: str, brief: str, *, harness: str = "claude") -> None:
    """Submit *brief* and confirm the agent took it up (gh#956).

    Without `--wait`, `agent prompt` reports success once the text and Enter are
    written, so a brief left in the input box read as a started session. On
    `agent_prompt_stalled` the brief may already be there: herdr's guidance is not to
    send it again, so one Enter submits what is there, and a turn must then begin.
    """
    try:
        _run_herdr(["agent", "prompt", name, brief, "--wait", *_STARTED,
                    "--timeout", str(PROMPT_TIMEOUT_MS)])  # fmt: skip
        return
    except HerdrError as exc:
        if exc.code != "agent_prompt_stalled":
            raise
        if harness == "omp":
            # No omp screen was captured: nothing proves the brief sits in its input box,
            # so an Enter is never sent into an unknown state (as for OpenCode below).
            raise HerdrError(
                "omp prompt uptake stalled; refusing an unverified Enter retry", code=exc.code
            ) from exc
        if harness == "opencode":
            # Live Commands overlays can still report idle/done/readiness. A
            # stalled prompt does not prove a focused textarea holds our brief;
            # never send Enter into an unknown interactive state.
            raise HerdrError(
                "OpenCode prompt uptake stalled; refusing an unverified Enter retry",
                code=exc.code,
            ) from exc
    # Enter cannot answer a dialog here: `agent start` returned only once the agent
    # was ready for input, and a dialog since would have read `blocked`, which the
    # wait above accepts, so a stall means an input box that holds the brief.
    _run_herdr(["agent", "send-keys", name, "enter"])
    try:
        _run_herdr(["agent", "wait", name, *_STARTED, "--timeout", str(ENTER_TIMEOUT_MS)])
    except HerdrError as exc:
        raise HerdrError(
            f"the brief to agent {name} was not submitted: no turn began after the "
            f"prompt or after Enter ({exc})",
            code=exc.code,
        ) from exc


def _root_pane(created: dict[str, Any], what: str) -> str:
    try:
        return str(created["result"]["root_pane"]["pane_id"])
    except (KeyError, TypeError) as exc:
        raise HerdrError(f"herdr {what} returned no root pane: {created!r}") from exc


_BUSY = frozenset({"working", "blocked"})
"""`agent_status` values that mean a session is mid-work: never closed."""


def _list_tabs() -> list[dict[str, Any]]:
    """Every tab of every workspace (`herdr tab list`, no `--workspace`). An answer that holds
    no list is refused: read as no tabs, it would report every session absent."""
    answer = _run_herdr(["tab", "list"])
    result = answer.get("result")
    tabs = result.get("tabs") if isinstance(result, dict) else None
    if not isinstance(tabs, list):
        raise HerdrError(f"herdr tab list returned no list of tabs: {answer!r}")
    return [t for t in tabs if isinstance(t, dict)]


def _list_agents() -> list[dict[str, Any]]:
    """Every agent herdr detects, launched by it or not (`herdr agent list`). An answer that
    holds no list is refused, as by `_list_tabs`: read as no agents, it would read no pane."""
    result = _run_herdr(["agent", "list"]).get("result")
    agents = result.get("agents") if isinstance(result, dict) else None
    if not isinstance(agents, list):
        raise HerdrError("herdr agent list returned no list of agents")
    return [a for a in agents if isinstance(a, dict)]


def _agent_ref(agent: dict[str, Any]) -> str:
    """How herdr addresses *agent*: its name when it has one, else its pane id."""
    return str(agent.get("name") or agent.get("pane_id"))


_HARNESSES = {"claude": "claude", "opencode": "opencode", "hermes": "hermes", "omp": "omp"}
"""The herdr agent kinds `AdoptTarget.harness` names; any other kind is None."""


_PRECEDENCE: tuple[SessionStatus, ...] = ("blocked", "working", "idle", "done", "unknown")
"""Most urgent first: what a session in several tabs reports."""


def _tabs_labelled(tabs: list[dict[str, Any]], item_id: str) -> list[dict[str, Any]]:
    return [t for t in tabs if t.get("label") == item_id]


def _status_of(tabs: list[dict[str, Any]]) -> SessionStatus:
    if not tabs:
        return "absent"
    seen = {t.get("agent_status") for t in tabs}
    for status in _PRECEDENCE:
        if status in seen:
            return status
    return "unknown"


def _list_workspaces() -> list[dict[str, Any]]:
    result = _run_herdr(["workspace", "list"]).get("result")
    workspaces = result.get("workspaces", []) if isinstance(result, dict) else []
    return [w for w in workspaces if isinstance(w, dict)]


def _workspace_label(workspace_id: str) -> str | None:
    for ws in _list_workspaces():
        if ws.get("workspace_id") == workspace_id:
            label = ws.get("label")
            return str(label) if label is not None else None
    return None


def _group_workspace(label: str) -> str | None:
    """The id of the first workspace labelled *label*, if any."""
    for ws in _list_workspaces():
        if isinstance(ws, dict) and ws.get("label") == label and ws.get("workspace_id"):
            return str(ws["workspace_id"])
    return None


def _created_tab_id(created: dict[str, Any]) -> str | None:
    """The id of the tab `herdr tab create` opened, from `.result.tab` or the root pane."""
    result = created.get("result")
    if not isinstance(result, dict):
        return None
    for holder in (result.get("tab"), result.get("root_pane")):
        if isinstance(holder, dict) and holder.get("tab_id"):
            return str(holder["tab_id"])
    return None


def _close_tab(tab: str | None) -> None:
    """Best-effort close of a tab this dispatch opened; never masks the real error."""
    if tab is None:
        return
    try:
        _run_herdr(["tab", "close", tab])
    except HerdrError:
        pass


def _background_of(
    tabs: list[dict[str, Any]], agents: list[dict[str, Any]], item_id: str
) -> bool | str:
    """Whether an item's idle tab has background work: one `pane read` per Claude agent pane
    of its tabs, asked of `restart.has_background_work`, stopping at the first that shows it.
    Another agent kind is never read, and a pane with no id is skipped. When no pane shows
    background work and one could not be read, why it could not (r1: one unreadable pane
    never loses a mark already found)."""
    panes = {str(t.get("tab_id")) for t in _tabs_labelled(tabs, item_id)}
    unread = ""
    for agent in agents:
        pane = agent.get("pane_id")
        if (
            str(agent.get("tab_id")) not in panes
            or _HARNESSES.get(str(agent.get("agent"))) != "claude"
            or not pane
        ):
            continue
        try:
            screen = str(
                _run_herdr(["pane", "read", str(pane), "--source", "visible", "--ansi"]).get(
                    "raw", ""
                )
            )
        except Exception as exc:  # noqa: BLE001 - said, never a free slot
            unread = unread or _cause("pane read", exc)
            continue
        if restart.has_background_work(screen):
            return True
    return unread or False


def _cause(command: str, exc: BaseException) -> str:
    """Why `herdr <command>` failed, short, on one line and in fr's own words: its error code
    or exit status, never herdr's output, which may quote what a pane shows (l-errors-r11)."""
    under = exc.__cause__
    if isinstance(exc, HerdrError) and exc.code:
        why = f"herdr error {exc.code}"
    elif isinstance(under, FileNotFoundError):
        why = "herdr is not on PATH"
    elif isinstance(under, subprocess.TimeoutExpired):
        why = "no answer in time"
    elif isinstance(under, subprocess.CalledProcessError):
        why = f"exit {under.returncode}"
    elif isinstance(exc, HerdrError):
        why = "no answer fr can read"
    else:
        why = type(exc).__name__
    return f"herdr {command} failed ({why})"


def _close_workspace(workspace: str | None) -> None:
    """Best-effort close of a workspace this dispatch created."""
    if workspace is None:
        return
    try:
        _run_herdr(["workspace", "close", workspace])
    except HerdrError:
        pass


if TYPE_CHECKING:
    from fr_dispatch.protocols import (
        Runner,
        SessionAdopter,
        SessionCloser,
        SessionFocuser,
        SessionInspector,
        SessionMessenger,
        SessionObserver,
        SessionRestarter,
    )

    # Conformance check: `Runner` is not runtime-checkable, so this assignment is
    # what makes CI's mypy fail when a signature here drifts from the protocol.
    _conforms: Runner = HerdrRunner()
    _closes: SessionCloser = HerdrRunner()
    _inspects: SessionInspector = HerdrRunner()
    _focuses: SessionFocuser = HerdrRunner()
    _messages: SessionMessenger = HerdrRunner()
    _restarts: SessionRestarter = HerdrRunner()
    _adopts: SessionAdopter = HerdrRunner()
    _observes: SessionObserver = HerdrRunner()
