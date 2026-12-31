"""The wave driver's conflict hand-back, conflict probe, red recovery and version drift
sections (spec 2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable, Sequence
from typing import Any

from rich.markup import escape

from fr.artifacts.paths import REPO
from fr.git import GitUnavailableError
from fr.run.ci_evidence import CiEvidenceRefused, SuitePolicy, suite_policy
from fr.settings import SettingsError
from fr.triage.batch import (
    batch_branch,
    batch_item_id,
    batch_pr,
    batch_repo,
    batch_workflow,
    last_dispatch,
    recorded_branch,
)
from fr.triage.batch_dispatch import LIVE_STAGES, conflict_brief, red_brief
from fr.triage.batch_drive import Snapshot
from fr.triage.batch_drive_types import Action
from fr.triage.batch_merge import MergeConflictError, trial_conflicts
from fr.triage.checkouts import cwd_origin
from fr.triage.code_identity import IdentityUnread, changed
from fr.triage.drive_errors import DriverRefusal, TransientPassFailure
from fr.triage.drive_limits import REHOMING
from fr.triage.driver import Mailbox
from fr.triage.errors import TriageError
from fr.triage.fresh_sessions import handles_of
from fr.triage.gitseam import GitError
from fr.triage.handback_rules import (
    ConflictDecision,
    conflict_decision,
    conflict_item_id,
    fresh_conflicts,
    red_decision,
    takes_message,
)
from fr.triage.model import (
    Batch,
    ConflictEvent,
    Facts,
    Judgements,
    Launch,
    PostMergeEvent,
    RedHandbackEvent,
    load_judgements,
)
from fr.triage.prerequisites import READ_ERRORS, clean_text, continuing
from fr.triage.recovery_tests import PolicyUnreadError, held_handback
from fr.triage.wave_driver_ports import DriverState, RestartCause
from fr.triage.wave_driver_reach import _fresh_config
from fr.triage.wave_driver_snapshot import _find

_VARIES = re.compile(r"(?<!HTTP )(?<!returned error: )\b[\w:.-]*\d[\w:.-]*")
"""A word with a digit in it, but for an HTTP status as `gh` (`HTTP 403`) and git (`The
requested URL returned error: 403`) write it: a request id, a time, a countdown."""


def _read_cause(exc: BaseException) -> str:
    """A stable key for why a test policy was refused: its words, and of a failed forge or git
    read, whose words may carry a request id or a time, those without them (l-errors-r3), so
    a second failure with another fix still has a key of its own (l-errors-r6)."""
    step: BaseException | None = exc
    while step is not None:
        if isinstance(step, (SettingsError, GitUnavailableError)):
            return _VARIES.sub("#", str(exc))
        step = step.__cause__
    return str(exc)


class RecoveryMixin(DriverState):
    """The conflict hand-back, conflict probe, red recovery and drift sections of `WaveDriver`."""

    def _conflict(
        self,
        exc: MergeConflictError,
        action: Action,
        facts: Facts,
        judgements: Judgements,
        batch: Batch,
        repo: str,
    ) -> tuple[str, bool]:
        """A real conflict (spec 2026-10-06-verification-strategies §G, R20-R22): the
        stop line, then what `conflict_decision` says, from the persisted events and
        the conflicts this pass's train met before it. Returns the line and whether
        it acted (wrote an event or handed back). The conflict itself is no failed
        write: the hand-back is the train working (gh#1099); a hand-back that fails
        reports itself."""
        stopped = self._stopped_line(batch, action, exc, failed=False)
        earlier = self._conflicts.setdefault(repo, [])
        decision = (
            ConflictDecision("handback")
            if exc.reissue  # R3: free, never skipped
            else conflict_decision(batch.events, exc.head, exc.paths, tuple(earlier))
        )
        earlier.append((batch.id, exc.paths))
        if decision.kind == "skip":
            return stopped, False
        if decision.kind == "wait-behind":
            return (
                f"{stopped}; waits behind {decision.behind}, whose conflict shares a path, "
                "before it is handed back",
                False,
            )
        if decision.kind == "held":
            self._append(judgements, facts, batch, self._conflict_event(exc, batch, "held"))
            return (
                f"{stopped}; held: its hand-backs since its dispatch are spent, it needs you",
                True,
            )
        return self._hand_back(exc, stopped, action, facts, judgements, batch, repo)

    # ------------------------------------------------- the conflict probe (R17)

    def _probe_conflict(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """A batch PR the forge reads as conflicting, other than an entry the wave merge
        queue holds (R17; the queue's own build ejects those): trial-merged with the
        default branch once per (PR, head, base sha) per process, then
        `conflict_decision`'s say and the session's status. A real conflict is messaged
        to an idle session (never a fresh one), waited on while the session works or
        cannot be read, and held when no session can take it. Writes no merge stop and
        builds no merge context. Returns the line ("" when nothing new) and whether it
        acted (wrote an event or messaged a session)."""
        if action.pr is None:
            return "", False
        if any(isinstance(e, ConflictEvent) and e.head == action.head for e in batch.events):
            return "", False  # the decision's `skip`, made with no I/O
        try:
            checkout = self._fetched_reader(repo)
            main = f"origin/{checkout.default_branch()}"
            config = facts.config_for(repo)
            generated, mirrors = tuple(config.generated), bool(config.mirrors)
            key = (repo, action.pr, action.head, checkout.rev_parse(main), generated, mirrors)
            paths = self._probed.get(key)
            if paths is None:
                paths = trial_conflicts(
                    checkout, main, config.version, action.head,
                    scratch_root=self.target / "probe", warn=self._probe_cleanup_failed,
                    generated=generated, mirrors=mirrors,
                )  # fmt: skip
                self._probed[key] = paths
        except (GitError, TriageError) as exc:
            why = f"the conflict probe could not run ({exc}): retried later"
            return self._said_once(batch, action, "probe", why), False
        if not paths:
            return "", False  # nothing merge would refuse
        earlier = self._conflicts.setdefault(repo, [])
        decision = conflict_decision(batch.events, action.head, paths, tuple(earlier))
        earlier.append((batch.id, tuple(paths)))
        said = f"PR #{action.pr} conflicts with {main} in {', '.join(paths)}"
        if decision.kind == "skip":
            return "", False
        if decision.kind == "wait-behind":
            return self._probe_said(
                batch,
                action,
                "behind\0" + str(decision.behind),
                f"{said}; waits behind {decision.behind}, whose conflict shares a path",
            ), False
        event = ConflictEvent(
            kind="conflict", at=self.ports.now_after(batch), head=action.head, paths=list(paths),
            delivered="held",
        )  # fmt: skip
        if decision.kind == "held":
            self._append(judgements, facts, batch, event)
            return f"{said}; held: its hand-backs since its dispatch are spent, it needs you", True
        name, target = self._session_target(facts, batch, repo)
        if name is None:  # nothing names a runner: no session can take it
            self._append(judgements, facts, batch, event)
            return f"{said}; no session can take it: it needs you", True
        if not self.adapter.carries(name):  # another driver's session
            return f"{said}; its session runs on {name}, which this driver lacks: left to that "\
                "runner's driver", False  # fmt: skip
        try:
            tests = self._suite_policy(repo)
        except PolicyUnreadError as exc:  # R6: nothing sent, nothing recorded, said once
            return self._policy_held("conflict", batch.id, action.head, exc, detail=said), False
        last = last_dispatch(batch)
        brief = conflict_brief(
            batch, tests=tests, pr=action.pr, head=action.head, paths=tuple(paths),
            branch=last.branch if last else batch_branch(batch), base=main,
            mirrors=facts.config_for(repo).mirrors,
        )  # fmt: skip
        status, failure = self._offer(name, target, brief, batch)
        if status == "failed":
            return self._probe_said(
                batch,
                action,
                "failed",
                f"{said}; hand-back to {target.id} failed, retried later: {failure}",
            ), False
        if takes_message(status):
            event = event.model_copy(update={"delivered": "session", "handle": target.id})
            self._append(judgements, facts, batch, event)
            pending = " (pending)" if isinstance(self.runner(name), Mailbox) else ""
            return f"{said}; handed back{pending} to its session {target.id}", True
        if status not in (None, "absent"):
            return self._probe_said(
                batch,
                action,
                f"wait\0{status}",
                f"{said}; its session is {status}: nothing sent, retried later",
            ), False
        self._append(judgements, facts, batch, event)  # no session can take it: it needs you
        return f"{said}; no session can take it: it needs you", True

    # ------------------------------------------------- red recovery (merge-train-safety §C)

    def _recover(self, action: Action, facts: Facts) -> tuple[str, bool]:
        """A failing batch PR the walk stepped over: what `red_decision` says, from the
        persisted events and the session's live status (R10, R11). Returns the line to
        print ("" when this pass has nothing new to say) and whether it acted (wrote an
        event or messaged the session)."""
        judgements = load_judgements(self.target / "judgements.yaml")
        batch = _find(self.ports, judgements.batches, action.batch)
        repo = batch_repo(batch, facts)
        if repo is None or action.pr is None:
            return action.detail, False
        if any(
            isinstance(e, RedHandbackEvent) and (e.pr, e.head) == (action.pr, action.head)
            for e in batch.events
        ):
            return "", False  # rule 1, decided with no I/O: a hand-back covers this head
        ctx = self._ctx_or_hold(facts, repo)
        if ctx is None:  # R13
            return "", False
        events = batch.events
        checks = action.checks
        # Rules 1-2 never read the session: ask it only when they leave the decision to it.
        decision = red_decision(events, action.pr, action.head, checks, "idle")
        runner: Any = None
        status = "idle"
        if decision == "handback":
            name, target = self._session_target(facts, batch, repo)
            if name is None:  # nothing names a runner: no session can take it
                status = "absent"
            elif not self.adapter.carries(name):  # another driver's session
                return self._said_once(
                    batch, action, "carries",
                    f"its session runs on {name}, which this driver lacks: left to that "
                    "runner's driver",
                ), False  # fmt: skip
            else:
                runner = self.runner(name)
                try:
                    read = self._read_session(name, target, batch)
                except Exception as exc_:  # noqa: BLE001 - retried later
                    return self._said_once(
                        batch, action, "status", f"its session could not be read: {exc_}"
                    ), False
                status = "absent" if read is None else read  # None: no session can take it
            decision = red_decision(events, action.pr, action.head, checks, status)
        if decision == "skip":
            return "", False
        if decision == "needs_you":
            event = self._red_event(action, batch, "none")
            self._append(judgements, facts, batch, event)
            return f"{action.detail}; no session can take it: it needs you", True
        if decision == "wait":
            line = self._said_once(
                batch, action, f"wait\0{status}",
                f"its session is {status}: nothing sent, retried later",
            )  # fmt: skip
            return line, False
        assert name is not None  # a hand-back needs a session, and a session needs a runner
        return self._red_hand_back(action, facts, judgements, batch, repo, name, target, runner)

    def _probe_cleanup_failed(self, why: str) -> None:
        """A probe's scratch worktree the cleanup could not clear: said once per driver."""
        if self._once("probe-cleanup", why):
            self.ports.err_console(f"[yellow]warning:[/yellow] {escape(why)}", soft_wrap=True)
            self.ports.log("transient", why)

    def _probe_said(self, batch: Batch, action: Action, cause: str, line: str) -> str:
        """A probe's whole *line*, once per (batch, head, *cause*)."""
        return self._once(f"probe\0{batch.id}\0{action.head}\0{cause}", line)

    def _said_once(self, batch: Batch, action: Action, cause: str, why: str) -> str:
        """The red warn line with *why*, once per (batch, head, *cause*): *why* may carry an
        error's text, which is no part of the key."""
        return self._once(f"red\0{batch.id}\0{action.head}\0{cause}", f"{action.detail}; {why}")

    def _suite_policy(self, repo: str) -> SuitePolicy | None:
        """*repo*'s test policy, read at its clone by the reader of the phase and `deliver`
        briefs (spec 2026-12-batch-handback-test-policy R1). One fr refuses, or a fast tier
        whose base git cannot name, is `PolicyUnreadError`: the hand-back is held (R6), and
        the next paced pass reads the repo again. The pages say why, until a read succeeds or
        a pass over the repo meets no such hold."""
        path = self.checkout(repo).path
        try:
            policy = suite_policy(path)
        except CiEvidenceRefused as exc:
            self._queue_again.add(repo)  # it may be a failed read of the protection rules
            self._policy_refused.add(repo)
            self._told.policy_unread[repo] = clean_text(str(exc))
            raise PolicyUnreadError(
                repo, str(exc), cause=_read_cause(exc), where=str(path)
            ) from exc
        self._told.policy_unread.pop(repo, None)
        return policy

    def _policy_held(
        self, kind: str, batch_id: str, head: str, exc: PolicyUnreadError, *,
        detail: str = "", again: str = "",
    ) -> str:  # fmt: skip
        """*detail* and why its hand-back of *kind* (`conflict` or `red`: a head may owe both)
        is held, once per (batch, head, cause) whichever path met it (R6); *again* after."""
        held = held_handback(exc)
        return self._once(
            f"policy\0{kind}\0{batch_id}\0{head}\0{exc.cause}",
            f"{detail}; {held}" if detail else held, again=again,
        )  # fmt: skip

    def _red_event(self, action: Action, batch: Batch, delivered: str) -> RedHandbackEvent:
        assert action.pr is not None
        return RedHandbackEvent(
            kind="red_handback", at=self.ports.now_after(batch), pr=action.pr, head=action.head,
            checks=list(action.checks), delivered=delivered,  # type: ignore[arg-type]
        )  # fmt: skip

    def _red_hand_back(
        self,
        action: Action,
        facts: Facts,
        judgements: Judgements,
        batch: Batch,
        repo: str,
        name: str,
        target: Any,
        runner: Any,
    ) -> tuple[str, bool]:
        """Message the red brief to the session. A policy that cannot be read raises
        `PolicyUnreadError` before anything is sent or recorded (R6): the pass's own red
        warning, the owed retry and the queue's eject each report it."""
        pr = batch_pr(batch, facts)
        brief = red_brief(
            batch, tests=self._suite_policy(repo), pr_url=pr.url if pr else f"PR #{action.pr}",
            head=action.head, checks=action.checks,
        )  # fmt: skip
        try:
            runner.message(target, brief)
        except Exception as exc_:  # noqa: BLE001 - retried later, never the drive's end
            failed = f"hand-back to {target.id} failed, retried later: {exc_}"
            return self._said_once(batch, action, "send", failed), False
        self._append(judgements, facts, batch, self._red_event(action, batch, "session"))
        if isinstance(runner, Mailbox):  # sent once the agent records it (§F)
            return f"{action.detail}; handed-back (pending) to its session {target.id}", True
        return f"{action.detail}; handed back to its session {target.id}", True

    def _conflict_event(
        self, exc: MergeConflictError, batch: Batch, delivered: str, handle: str | None = None
    ) -> ConflictEvent:
        return ConflictEvent(
            kind="conflict", at=self.ports.now_after(batch), head=exc.head, paths=list(exc.paths),
            delivered=delivered, handle=handle, onto=exc.onto or None,  # type: ignore[arg-type]
            reissue=exc.reissue,
        )  # fmt: skip

    def _hand_back_target(self, facts: Facts, batch: Batch, repo: str) -> tuple[str, Any, Launch]:
        """Where a hand-back goes (conflict or red): the runner's name, the work item of
        the latest fresh conflict session since the dispatch, else the batch's own session,
        and the launch the batch would start a fresh one with."""
        name, target = self._session_target(facts, batch, repo)
        launch = self._launch(facts, batch, repo)
        return str(name or launch.runner), target, launch

    def _session_runner(self, batch: Batch, last: Any) -> str | None:
        """The runner whose session a hand-back would message: the dispatch's, else what
        the adapter and the batch already say. None when nothing names one (no dispatch and
        no `launch.runner`): there is then no session, and resolving a launch (which needs
        a model) would only fail."""
        if last is not None:
            return str(last.runner)
        try:
            named = self.adapter.runner_for(batch)
        except TriageError:
            named = None
        named = named or batch.launch.runner
        return str(named) if named else None

    def _session_target(self, facts: Facts, batch: Batch, repo: str) -> tuple[str | None, Any]:
        """`_hand_back_target` without the launch: a message to a session (a red or probed
        hand-back) never starts one, so a batch with no model to launch with still gets
        its hand-back, or finds no session (a None name)."""
        last = last_dispatch(batch)
        name = self._session_runner(batch, last)
        since = fresh_conflicts(batch, since_dispatch=True)
        target = self.ports.work_item(
            id=conflict_item_id(repo, batch.id, fresh_conflicts(batch, since_dispatch=False))
            if since
            else batch_item_id(repo, batch.id),
            unit="run", workflow=batch_workflow(batch), repo=repo, parent=None, inputs=(),
            payload={"group": self.group_of(batch)}, tracking=None,
        )  # fmt: skip
        return name, target

    def _hand_back(
        self,
        exc: MergeConflictError,
        stopped: str,
        action: Action,
        facts: Facts,
        judgements: Judgements,
        batch: Batch,
        repo: str,
        brief: Callable[..., str] | None = None,
    ) -> tuple[str, bool]:
        """Deliver the brief (*brief* called with the repo's test policy as `tests`, else the
        conflict brief): to the target's session when it takes a message (idle or done, R3),
        else nothing while it is working or blocked, else to a fresh conflict session (R20,
        R23). A policy that cannot be read raises `PolicyUnreadError` before anything is
        sent or recorded, for the caller to report (handback-test-policy R6)."""
        last = last_dispatch(batch)
        name, target, launch = self._hand_back_target(facts, batch, repo)
        branch = last.branch if last else batch_branch(batch)
        ctx = self._ctx_or_hold(facts, repo)
        if ctx is None:  # R13
            return f"{stopped}; held: default branch unknown", False
        if not self.adapter.carries(name):  # p4-o2: another driver's session, before any read
            return (
                f"{stopped}; its session runs on {name}, which this driver lacks: left to "
                "that runner's driver",
                False,
            )
        tests = self._suite_policy(repo)
        text = brief(tests=tests) if brief is not None else conflict_brief(
            batch, tests=tests, pr=action.pr, head=exc.head, paths=exc.paths, branch=branch,
            base=ctx.main, mirrors=facts.config_for(repo).mirrors, onto=exc.onto,
            onto_ref=exc.onto_ref,
        )  # fmt: skip
        status, failure = self._offer(name, target, text, batch)
        if status == "failed":
            return (
                f"{stopped}; hand-back to {target.id} failed, retried later: {failure}",
                False,
            )
        if takes_message(status):
            event = self._conflict_event(exc, batch, "session", target.id)
            self._append(judgements, facts, batch, event)
            if isinstance(self.runner(name), Mailbox):  # sent once the agent records it (§F)
                return f"{stopped}; handed-back (pending) to its session {target.id}", True
            return f"{stopped}; handed back to its session {target.id}", True
        if status not in (None, "absent"):
            return f"{stopped}; its session is {status}: nothing sent, retried later", False
        return self._fresh_conflict(
            exc, stopped, judgements, facts, batch, repo, brief=text, name=name, launch=launch,
            branch=branch,
        )  # fmt: skip

    def _fresh_conflict(
        self,
        exc: MergeConflictError,
        stopped: str,
        judgements: Judgements,
        facts: Facts,
        batch: Batch,
        repo: str,
        *,
        brief: str,
        name: str,
        launch: Launch,
        branch: str,
    ) -> tuple[str, bool]:
        """Start `<repo>/run/conflict-<id>-<n>` through the batch's runner, the way a
        close-out is started; a live one (a pass killed before its event) is recorded. Never
        on a branch whose start lacks a landing its record names (prerequisite-ancestry R14)."""
        if why := self._continuing(repo, branch):
            return f"{stopped}; no fresh session: {why}", False
        item = self.ports.work_item(
            id=conflict_item_id(repo, batch.id, fresh_conflicts(batch, since_dispatch=False) + 1),
            unit="run",
            workflow=batch_workflow(batch),
            repo=repo,
            parent=None,
            inputs=(),
            payload={
                "kind": "conflict",
                "brief": brief,
                "harness": launch.harness,
                "model": launch.model,
                "branch": branch,
                "issues": list(batch.ids),
                "checkout": str(self.checkout(repo).main_worktree()),
                "group": self.group_of(batch),
            },
            tracking=None,
        )
        handle, live = self._start_fresh(name, item)
        self._append(judgements, facts, batch, self._conflict_event(exc, batch, "fresh", handle))
        if live:
            return f"{stopped}; recorded the live {item.id}", True
        return f"{stopped}; handed back to a fresh session {item.id}", True

    def _continuing(self, repo: str, branch: str) -> str | None:
        """`prerequisites.continuing` in *repo*'s clone: why a session of *branch* is not
        restarted or started afresh (R14); a clone that cannot be read is a reason too, for that
        session alone. With no `--checkout` for *repo* and a working directory that is in no clone,
        or in another repository's, this driver dispatched nothing there with a record: None
        (R15); a working-directory clone git cannot read is a reason, in git's words."""
        path = self.path_of(repo)
        if path is None:
            try:  # no clone, or no `origin` remote: another repository's (l-errors-r8)
                origin = cwd_origin(self.ports.make_checkout)
            except READ_ERRORS as exc:
                return f"the working directory's clone cannot be read: {clean_text(str(exc))}"
            if (origin or "").lower() != repo.lower():
                return None
        try:
            root = self.ports.make_checkout(path).main_worktree()
        except READ_ERRORS as exc:
            return f"{repo}'s clone cannot be read: {clean_text(str(exc))}"
        return continuing(root, branch)

    def _kept_sessions(self, snap: Snapshot) -> list[str]:
        """The handles the idle restart leaves out (R14): an in-flight batch's whose branch
        lacks a landing its record names, each said once."""
        kept: list[str] = []
        for b in snap.batches:
            repo = snap.repos.get(b.id)
            if repo is None or snap.stages.get(b.id) not in LIVE_STAGES:
                continue
            if why := self._continuing(repo, recorded_branch(b)):
                line = f"restart: the session of {b.id} is left out: {why}"
                self._report_once(f"restart-requires\0{b.id}\0{why}", line)
                kept.extend(handles_of(b))
        return kept

    def _read_session(self, name: str, target: Any, batch: Batch) -> str | None:
        """The one read every hand-back makes of its session (red, conflict probe, queue eject
        and its retry, archive conflict): its status. None: the runner can neither tell nor
        take a message. `REHOMING`: this pass re-homed *batch*, or its runner still holds that
        re-home (p1-r13), so nothing is sent, no event is written and no fresh session starts
        until a later pass (p1-r1). Raising is a failed read."""
        item = batch_item_id(str(getattr(target, "repo", "")), batch.id)
        if batch.id in self._rehomed_now or self._rehome_pending(name, item):
            return REHOMING
        runner = self.runner(name)
        if not (
            self.ports.session_supports(runner, "messenger")
            and self.ports.session_supports(runner, "inspector")
        ):
            return None
        return runner.session_statuses([target]).get(target.id, "unknown")

    def _offer(self, name: str, target: Any, brief: str, batch: Batch) -> tuple[str | None, str]:
        """The hand-back's session step, shared by batch-PR and archive conflicts: the
        target's status (`_read_session`), messaging it the brief when it takes one (`idle`,
        `done`). None: the runner can neither tell nor take a message (a fresh session follows,
        as on `absent`); `failed` with the error: retried later, never the drive's end."""
        runner = self.runner(name)
        try:
            status = self._read_session(name, target, batch)
            if takes_message(status) and self.ports.session_supports(runner, "messenger"):
                runner.message(target, brief)
        except Exception as exc:  # noqa: BLE001 - retried later, never the drive's end
            return "failed", str(exc)
        return status, ""

    def _start_fresh(self, name: str, item: Any) -> tuple[str, bool]:
        """Start *item* through runner *name*, the way a close-out is started: its
        handle, and whether it was live already (a pass killed before its event), in
        which case it is only recorded. A runner that refuses ends the pass."""
        runner = self.runner(name)
        if not runner.can_dispatch(item):
            raise DriverRefusal(
                f"runner-no-run-unit:{name}", f"runner `{name}` does not take run-unit work"
            )
        refusal = runner.preflight([item])
        if refusal:
            raise DriverRefusal(f"runner-refused:{name}", f"runner `{name}` refused: {refusal}")
        if item.id in runner.existing_dispatches([item]):
            return item.id, True
        try:
            handle = runner.dispatch(item)
        except Exception as err:  # the runner's own failure: nothing is written
            raise TransientPassFailure(
                f"dispatch-failed:{name}",
                f"runner `{name}` failed to dispatch {item.id}: {err}",
                code=1,
                original=err,
            ) from err
        return handle or item.id, False

    def _post_merge(
        self,
        facts: Facts,
        judgements: Judgements,
        batch: Batch,
        repo: str,
        also: Sequence[str] = (),
    ) -> tuple[str, bool]:
        """p4-r2: the repo's `post_merge`, at merge and apart from the close-out, so a
        gated batch's merged build is installed for its walk. From the fast-forwarded
        clone, through the driver adapter (R20); recorded as a `post_merge` event. The
        close-out does not wait for it (it writes the placement branch, in process; review
        p5-r5). A failure is said and retried later. The wave merge
        queue runs it once per landing (wave-merge-queue R33): *also* are the landing's
        other batches, each recorded as done by the one run."""
        foreign = self.adapter.refusal(batch)
        if foreign is not None:  # another driver's runner dispatched it: its post_merge too
            return f"left to the driver of runner {batch.launch.runner} ({foreign})", False
        checkout = self.checkout(repo)
        try:
            checkout.fast_forward()
            _fresh_config(self.ports, checkout, facts, repo)
        except TriageError as exc:
            return f"post_merge held: {exc}", False
        command = facts.config_for(repo).post_merge
        if not command:
            return "no post_merge configured", False
        from fr.config.protection import refusal_at

        why = refusal_at(checkout.path, self.client(facts, repo), "run post_merge")  # R7
        if why is not None:
            return f"post_merge held: {why}", False
        try:
            ran = self.adapter.post_merge(checkout, command)  # the host's (R20)
        except TriageError as exc:
            return f"post_merge failed, tried again later: {exc}", False
        if not ran:
            return "post_merge is not this driver's to run", False
        self._append(
            judgements,
            facts,
            batch,
            PostMergeEvent(kind="post_merge", at=self.ports.now_after(batch)),
        )
        if also:
            write = self.ports.event_writer(self.target, facts, read_errors=True)
            for other in also:
                write(other, PostMergeEvent(kind="post_merge", at=self.ports.now()))
        # a driver with no start identity never restarts: read nothing for it (p1-r2)
        what = None
        if self.start_code is not None:
            now = self.ports.installed_code()
            what = changed(self.start_code, now)
            if isinstance(now, IdentityUnread):  # never silent on old code (l-errors-r1)
                self._report_once(
                    f"identity\0{now.reason}",
                    f"could not read the installed fr's identity ({now.reason}); this driver "
                    "keeps its code and does not restart on what post_merge installed",
                )
        if what is not None:
            self.restart_to = RestartCause("post_merge", what)  # after this pass (gh#998)
        if facts.config_for(repo).post_merge_restart == "idle":
            name = str(self._launch(facts, batch, repo).runner)  # restarted at the pass's end
            self._restart.setdefault(
                name,
                self.ports.probe_item(repo, batch, closeout=True, prefix=self.workspace_prefix),
            )
        return f"ran {shlex.join(command)}", True

    def _drift(self, facts: Facts, snap: Snapshot) -> frozenset[str]:
        """R17, §G: read each live batch's run cursor from its PR head and ask its runner
        to re-home a run recorded under another fr major, once per (run, major) and once
        the session is idle or done; a run with no recorded version is reported once. Only runners
        this driver carries that can re-home are asked; anything that cannot be read is
        skipped this pass, never guessed. The batches it re-homed: each takes a worker slot
        before any start of the pass, and this driver remembers when, also when the ledger
        could not be written (batch-worker-capacity R6, R7)."""
        from fr.triage import drift

        release = self.fr_release
        if release is None:
            return frozenset()
        try:
            ledger = drift.load_ledger(self.target)
        except TriageError as exc:
            self._report_once(f"drift\0{exc}", f"version drift not checked: {exc}")
            return frozenset()
        runs: list[drift.RunVersion] = []
        runners: dict[str, Any] = {}
        for batch in snap.batches:
            repo, last = snap.repos.get(batch.id), last_dispatch(batch)
            if not repo or last is None or snap.stages.get(batch.id) not in LIVE_STAGES:
                continue
            if facts.release_refusal(repo):
                continue
            runner = self._try_runner(last.runner, "its runs are not checked for version drift")
            if runner is None or not callable(getattr(runner, "rehome", None)):
                continue
            pr = batch_pr(batch, facts)
            if pr is None or pr.state != "OPEN":
                continue  # no PR to read the run of yet
            # The batch's own launch values only: a re-home keeps the recorded session's
            # repo and branch, and drift must not refuse a batch whose launch defaults
            # the repo no longer resolves (the dispatch already happened).
            item = self.ports.probe(repo, batch, batch.launch)
            try:
                view = self.view_of_repo(repo)
            except TriageError as exc:
                self._report_once(
                    f"drift\0{batch.id}\0view\0{exc}",
                    f"batch {batch.id}: its run cursor could not be read ({exc}); version "
                    "drift is checked again later",
                )
                continue
            if view is None:
                self._report_once(
                    f"drift\0{batch.id}\0clone",
                    f"batch {batch.id}: no clone of {repo} to read its run cursor from; "
                    "version drift is not checked for it",
                )
                continue
            try:  # the feature's own cursor, by the PR's head branch (R4)
                commit = (pr.head_oid or pr.head_ref) if view.placement == REPO else None
                files = view.files("run", branch=last.branch, commit=commit)  # one read
                found = len(drift.branch_cursors(view, last.branch, commit, files))
                got = drift.cursor_for(view, last.branch, commit, files)
                status = (
                    runner.session_statuses([item]).get(item.id, "unknown")
                    if got is not None and self.ports.session_supports(runner, "inspector")
                    else "unknown"
                )
            except Exception as exc:  # noqa: BLE001 - retried later, never the drive's end
                self._report_once(
                    f"drift\0{batch.id}\0{exc}",
                    f"batch {batch.id}: its run cursor could not be read ({exc}); version "
                    "drift is checked again later",
                )
                continue
            if got is None:
                total = len(files)
                if not total:
                    continue  # no cursor on the branch yet
                self._report_once(
                    f"drift\0{batch.id}\0cursor\0{found}",
                    f"batch {batch.id}: its PR carries "
                    + ("no run cursor" if not found else f"{found} run cursors")
                    + f" of branch {last.branch} among {total}; version drift is not "
                    "checked for it",
                )
                continue
            run, version = got
            runs.append(
                drift.RunVersion(
                    batch=batch.id, item=item.id, branch=last.branch,
                    run=run, fr_version=version, status=status,
                )
            )  # fmt: skip
            runners[item.id] = (runner, item)
        plan = drift.plan_drift(runs, release, ledger)
        asked: list[drift.Rehome] = []
        for rehome in plan.rehomes:
            runner, item = runners[rehome.item]
            try:
                handle = runner.rehome(item, rehome.brief)
            except Exception as exc:  # noqa: BLE001 - asked again later
                self._report_once(
                    f"rehome\0{rehome.item}\0{exc}",
                    f"re-homing run {rehome.run} failed ({exc}); asked again later",
                )
                continue
            asked.append(rehome)
            self._rehomed[rehome.item] = self.ports.now()
            self.ports.say(
                f"rehome {rehome.batch}: run {rehome.run} started on fr {rehome.recorded}, the "
                f"latest release is {release}: asked to re-home its session ({handle})"
            )
        for unknown in plan.unknown:
            self.ports.say(
                f"drift {unknown.batch}: run {unknown.run} has no recorded fr version; "
                "reported, never re-homed"
            )
        if asked or plan.unknown:
            ledger = ledger.with_rehomes(asked, at=self.ports.now().isoformat()).with_reported(
                plan.unknown
            )
            try:
                drift.save_ledger(self.target, ledger)
            except OSError as exc:
                self._report_once(f"ledger\0{exc}", f"{drift.REHOMES_FILE} not written: {exc}")
        return frozenset(r.batch for r in asked)
