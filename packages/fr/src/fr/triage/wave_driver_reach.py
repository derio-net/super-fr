"""The wave driver's reaching-out and lease sections (spec 2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from rich.markup import escape

from fr.artifacts.view import ArtifactView
from fr.ghclient import BaseRules, GhClient
from fr.git_policy import writer as git_writer
from fr.hostclient import FORGE_ERRORS
from fr.settings.remote import RepoPolicy
from fr.triage.batch_dispatch import (
    TRIAGE_CONFIG_PATH,
    check_config_fresh,
)
from fr.triage.batch_dispatch import (
    ForgeReadError as ForgeReadError,  # defined with dispatch_batch, which raises it
)
from fr.triage.batch_dispatch import (
    RunnerDispatchError as RunnerDispatchError,
)
from fr.triage.batch_drive import wave_group
from fr.triage.batch_merge import MergeContext, choose_method_source
from fr.triage.batch_preflight import _host_of as _host_of
from fr.triage.cursor import answer_at, plan_read_failed
from fr.triage.drive_errors import DriverRefusal, classify
from fr.triage.driver import Mailbox
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout, GitError
from fr.triage.label_trust import TrustReader
from fr.triage.lease import LeaseLost, acquire, check_held, mark_pass, release
from fr.triage.model import Batch, CursorAnswer, Facts, PullRequest, TriageConfig
from fr.triage.operation_lock import driver_state_lock, pass_state_lock
from fr.triage.privacy import VisibilityUnreadable
from fr.triage.runview import placement_tip
from fr.triage.scope_config import scope_id
from fr.triage.wave_driver_ports import DriverPorts, DriverState, RunnerLike
from fr.verification.lifecycle import Lifecycle


@dataclass(frozen=True)
class SinglePass:
    """`--once --yes` on the host (gh#1127): *notice* says what one pass leaves undone and
    carries the looping command; *allowed* is `--single-pass`, the operator's word that
    the single pass is deliberate."""

    notice: str
    allowed: bool


@dataclass(frozen=True)
class LeaseTerms:
    """The lease a driver holds while it runs (cloud-triage R9, §D): whose, for how long
    each renewal lasts, and the driver session's generation (p6-r4; 0 for a host)."""

    identity: str
    duration: timedelta
    generation: int = 0


class DefaultBranchUnknown(ForgeReadError):  # noqa: N818 - the spec's name (R13)
    """*repo*'s clone cannot name its default branch because origin cannot answer: the
    fetch, or `checkout.default_branch()`, failed (merge-truth R13, gh#1176). Raised
    ONLY by those two reads in `merge_ctx` and `_base_rules`; every other
    `ForgeReadError` (a merge-methods or config read) behaves as before (gh#921). Each
    caller catches this type alone, holds the repo for the pass and goes on."""

    def __init__(self, repo: str, cause: object) -> None:
        super().__init__(f"{repo} default branch unknown ({cause})", code=2)
        self.repo = repo


def _config_fresh(
    ports: DriverPorts,
    checkout: Checkout,
    facts: Facts,
    owner_repo: str,
    *,
    hold_unknown: bool = False,
) -> str:
    """The §3.I rule without the fetch (triage-intake R9, #1213: the driver fetches once
    per pass and checks here): resolve the default branch and compare the collected
    `.fr/triage.yaml` with `origin/<default>`'s. Returns that ref."""
    try:
        default = f"origin/{checkout.default_branch()}"
    except GitError as exc:
        if not hold_unknown:
            raise
        raise DefaultBranchUnknown(owner_repo, exc) from exc
    collected = facts.config.get(owner_repo)
    ignored = check_config_fresh(collected, *_triage_on_origin(checkout, default, collected))
    if ignored:
        ports.err_console(
            f"[yellow]warning:[/yellow] {escape(owner_repo)}: ignoring {TRIAGE_CONFIG_PATH} "
            f"keys this fr does not know: {escape(', '.join(ignored))} (written for a newer fr)",
            soft_wrap=True,
        )
    return default


def _triage_on_origin(
    checkout: Checkout, default: str, collected: TriageConfig | None
) -> tuple[str | None, bool]:
    """The `.fr/triage.yaml` the collected config is compared with, and whether its guarded
    keys are left out of the comparison. Under repo: *default*'s. Under quiet and stealth: the
    configuration branch's (spec 2026-11-19-event-driven-a-la-carte R1); when the collected
    config carries no guarded key (`fr.config.protection.GUARDED_TRIAGE_KEYS`, which collect
    drops from an unprotected branch, R7), the branch's are left out too, so a dropped key is
    no change. Their executors ask the protection again before running."""
    from fr.config.protection import GUARDED_TRIAGE_KEYS
    from fr.config.space import config_space
    from fr.settings import SettingsError

    try:
        space = config_space(checkout.path)
        if space.ref is None:
            return checkout.show(default, TRIAGE_CONFIG_PATH), False
        text = space.at_default("triage")
    except SettingsError as exc:
        raise TriageError(f"{TRIAGE_CONFIG_PATH} cannot be read: {exc}") from exc
    carried = collected is not None and bool(collected.model_fields_set & set(GUARDED_TRIAGE_KEYS))
    return text, not carried


SINGLE_PASS_RESUME = "run the looping command the notice names, or add --single-pass"
"""How the single-pass guard's refusal is resumed (spec 2026-11-19-batch-train-truth R2)."""


def _fresh_config(
    ports: DriverPorts,
    checkout: Checkout,
    facts: Facts,
    owner_repo: str,
    *,
    hold_unknown: bool = False,
) -> str:
    """Fetch, then hold the §3.I rule: the collected `.fr/triage.yaml` must be the
    one on `origin/<default>` now. Returns that ref. The read ignores a top-level
    key this `fr` does not know (R4). *hold_unknown*: a failed fetch or default-branch
    read raises `DefaultBranchUnknown` (the merge path's, R13) rather than a `GitError`."""
    try:
        checkout.fetch()
    except GitError as exc:
        if not hold_unknown:
            raise
        raise DefaultBranchUnknown(owner_repo, exc) from exc
    return _config_fresh(ports, checkout, facts, owner_repo, hold_unknown=hold_unknown)


class ReachMixin(DriverState):
    """The wave driver's reaching-out and lease sections."""

    _single_pass_warned: bool

    # -------------------------------------------------------------- reaching out

    def cursor_at(self, pr: PullRequest) -> CursorAnswer:
        """*pr*'s head cursor and read status (`cursor.answer_at`, R1): a read head is cached,
        an `unread` one is read again next call, its cause said once per head (l-errors-r2).
        The memo is keyed on the placement's commit beside the head (gates-and-queue R29b): the
        answer carries the plan's verdict, which a later commit there may change."""
        has_clone = self.path_of(pr.repo) is not None
        clone: Checkout | None = None
        tip: str | None = ""
        if has_clone:
            try:
                clone = self._reader(pr.repo)
                tip = placement_tip(clone)
            except TriageError:
                tip = None  # cannot tell the commit: read, and keep nothing
        key = (pr.repo, f"{pr.number}:{pr.head_ref}:{pr.head_oid}@{tip}")
        if tip is not None and key in self._cursors:
            return self._cursors[key]
        opened = clone
        from fr.triage.debug_cutover import confirmed

        def cutover() -> str | None:
            if not self.leased:
                return None
            self.lease_check()
            return confirmed(self.target, scope_id(self.scope), pr.repo)

        got = answer_at(
            pr, (lambda: opened or self._reader(pr.repo)) if has_clone else None, cutover=cutover
        )
        if got.read == "unread":
            said = f"{pr.repo}#{pr.number}: run cursor not read: {got.detail}"
            self._report_once(f"cursor\0{pr.repo}\0{pr.head_oid}", said)
        # A delivered missing-plan read can also depend on the configuration branch's
        # workflow override, which can move without either of these two commits moving.
        pos = got.position
        reconsider = pos is not None and pos.kind == "deliver-done" and pos.pre_ops_unread
        keeps = got.read == "read" and not plan_read_failed(pos)
        if keeps and tip is not None and not (tip and reconsider):
            self._cursors[key] = got
        return got

    def client(self, facts: Facts, repo: str) -> GhClient:
        if repo not in self._clients:
            self._clients[repo] = self.ports.make_client(f"https://{_host_of(facts, repo)}/{repo}")
        return self._clients[repo]

    def trust(self, facts: Facts, repo: str) -> TrustReader:
        """The pass's one label-trust reader for *repo* (release-app-hardening-2 R1-R3). An
        approval waits on a read that failed, so the next pass reads the repo again (R14a). It
        carries the repo's `approvers:` list, which only an approval label is asked by."""
        if repo not in self._trust:
            self._trust[repo] = TrustReader(
                self.client(facts, repo),
                repo,
                approvers=facts.config_for(repo).approvers,
                failed=lambda: self._queue_again.add(repo),
            )
        return self._trust[repo]

    def pr_lifecycle(self, facts: Facts, repo: str, number: int) -> Lifecycle:
        """The typed obligations and passes trusted writers left on PR #*number* (§D).
        A failed forge read raises; it is never read as "nothing owed"."""
        from fr.triage.approval import marker_writer, read_lifecycle_markers

        comments = self.ports.read_comments(self.client(facts, repo), repo, number)
        return read_lifecycle_markers(comments, marker_writer(self.trust(facts, repo)))

    def group_of(self, batch: Batch) -> str:
        """The runner group of *batch*'s sessions: its CURRENT wave's workspace."""
        return wave_group(self.workspace_prefix, batch.wave)

    def path_of(self, repo: str) -> Path | None:
        return self.checkout_paths.get(repo.lower())

    def view_of_repo(self, repo: str) -> ArtifactView | None:
        """Where *repo*'s features' artifacts are read (`fr.artifacts.view`, spec
        2026-12-03-metadata-off-product-branch R4), made once per repo per pass. None when
        this driver has no clone of it; a placement that cannot be told is a `TriageError`
        with its reason, never "no clone"."""
        from fr.settings import SettingsError

        key = repo.lower()
        if key not in self._views:
            if (path := self.path_of(repo)) is None:
                return None
            try:
                self._views[key] = self.ports.make_checkout(path).view()
            except SettingsError as exc:
                raise TriageError(f"the artifacts of {repo} cannot be located: {exc}") from exc
        return self._views[key]

    def policy(self, facts: Facts, repo: str) -> RepoPolicy | str:
        """*repo*'s forge policy this pass (R9): its checkout's when the driver has one,
        else its `.fr/settings.yaml` read at the default branch through the forge. A read
        that fails is the reason the write is refused (a str), never the defaults."""
        from fr.settings import SettingsError
        from fr.settings.remote import local_policy, remote_policy

        key = repo.lower()
        if key not in self._policies:
            path = self.path_of(repo)
            try:
                self._policies[key] = (
                    local_policy(path)
                    if path is not None
                    else remote_policy(self.client(facts, repo), repo)
                )
            except SettingsError as exc:
                return f"its forge policy is unknown, so nothing was written: {exc}"
        return self._policies[key]

    def forge_off(self, facts: Facts, repo: str, *kinds: str) -> str | None:
        """The setting under which *repo* takes no tracker write of *kinds* (R9), or why
        its policy could not be read; None when every kind may be written."""
        policy = self.policy(facts, repo)
        return policy if isinstance(policy, str) else policy.first_block(*kinds)

    def ledger_off(self, facts: Facts, repo: str, kind: str) -> str | None:
        """`forge_off` for the PR gate ledger: only `forge.<kind>` decides (R9)."""
        policy = self.policy(facts, repo)
        return policy if isinstance(policy, str) else policy.ledger_block(kind)

    def unattended_hold(self, repo: str) -> str | None:
        """Why this driver runs no queue in *repo* this pass, None when it may (spec
        2026-11-30-push-settings-gate R8): its effective settings, read from the checkout
        the driver pushes from, say `ask` for git.push or git.pr. Read once per pass, and
        only after this pass's fetch (review p3-r2): the settings come from the clone's
        remote default ref, so a repo turned to ask between passes is held at once. A
        fetch that fails is recorded for the pass (R19), whose own holds then take the repo
        (default branch unknown); the settings are still read from the last fetched ref."""
        key = repo.lower()
        if key not in self._under_ask:
            checkout = self.checkout(repo)
            try:
                self._fetch_once(repo, checkout)
            except GitError:
                pass  # recorded: every later fetch of the repo this pass raises it again
            self._under_ask[key] = git_writer.refuse_unattended_under_ask(checkout.path)
        return self._under_ask[key]

    def checkout(self, repo: str) -> Checkout:
        if repo not in self._checkouts:
            self._checkouts[repo] = self.ports.open_checkout(self.path_of(repo), repo)
        return self._checkouts[repo]

    def runner(self, name: str) -> RunnerLike:
        if not self.adapter.carries(name):  # p4-o2: not even to ask it a question
            raise TriageError(f"runner `{name}` is not this driver's ({self.adapter.name})")
        if name not in self._runners:
            loaded = self.ports.load_runner(name)
            if isinstance(loaded, Mailbox):  # its requests live in this scope's state (§F)
                loaded.open_mailbox(self.target, self.statuses)
            self._runners[name] = loaded
        return self._runners[name]

    def outbox(self) -> list[dict[str, Any]]:
        """Every request the mailbox runners this driver loaded hold pending (§E step 6)."""
        out: list[dict[str, Any]] = []
        for runner in self._runners.values():
            if isinstance(runner, Mailbox):
                out += runner.outbox()
        return out

    # ------------------------------------------------------------------ the lease

    def take_lease(self) -> None:
        """Before a pass: fetch the state ref, then take or renew the lease and push it
        as a compare-and-swap (R9, R12), so a second driver loses before it acts. A lease
        another driver holds, or a lost push, refuses (exit 2). It holds the state-write
        lock like a pass (R12): inside a pass it takes nothing more; a renewal while the loop
        waits takes it for the renewal alone. A driver with no lease terms is refused here,
        before it reads the queue: the queue runs only under the scope's lease
        (gates-and-queue R34a)."""
        if self.lease is None:
            raise DriverRefusal(
                "lease:none",
                "this driver holds no drive lease of the scope, and the merge queue runs only "
                "under one (gates-and-queue R34a); nothing was read or written",
                "run `fr triage batch drive --yes` (or `batch merge --yes`), which takes it",
            )
        terms, scope, target = self.lease, self.scope, self.target
        with pass_state_lock(target, yes=True, say=self.ports.say, what="lease renewal"):
            try:
                self.ports.fetch_now(scope, target)
                acquire(
                    target,
                    terms.identity,
                    self.ports.now(),
                    scope_id=scope_id(scope),
                    duration=terms.duration,
                    generation=terms.generation,
                    push=lambda: self.ports.push_now(scope, target),
                )
            except VisibilityUnreadable as exc:  # a looping drive skips the pass (gh#1134)
                raise ForgeReadError(str(exc), code=2) from exc
            except TriageError as exc:
                raise classify(exc) from exc  # the loop's boundary decides (R2, R3)
        self.leased = True

    def lease_check(self) -> None:
        """The queue's lease port (gates-and-queue R34a), read just before each landing: the
        lease this driver renewed at the pass's start must still be its own, here and on the
        state ref. Another holder's is a `DriverRefusal` naming it: the driver stops, pushes
        nothing and writes no state. One that cannot be read raises the `TriageError`, which
        the landing turns into "nothing landed this pass"."""
        if self.lease is None:
            raise LeaseLost("this driver holds no drive lease", "")
        try:
            check_held(self.target, self.lease.identity, scope_id=scope_id(self.scope))
        except LeaseLost as exc:
            raise DriverRefusal(
                "lease:lost", f"{exc}", "stop this driver; the lease's holder drives the scope"
            ) from exc

    def save_pass(self) -> None:
        """After a pass: record it on the lease and push the state ref, every pass of a
        long-running drive, not only when the command ends (cloud-triage §B). Under the
        state-write lock (R12): inside `one_pass`'s hold, it takes nothing more."""
        if not self.leased:
            return
        with pass_state_lock(self.target, yes=True, say=self.ports.say, what="pass save"):
            try:
                mark_pass(self.target, self.ports.now())
                self.ports.push_now(self.scope, self.target)
            except VisibilityUnreadable as exc:  # the next pass pushes what this one left
                raise ForgeReadError(str(exc), code=2) from exc
            except TriageError as exc:
                raise classify(exc) from exc  # the loop's boundary decides (R2, R3)

    def warn_single_pass(self) -> None:
        """Once: the single-pass notice, when this pass planned a dispatch (R4). It is
        called when the pass ends, and when a refusal inside it (a runner's preflight)
        ends it, so the warning follows whichever way the pass exits."""
        if self.single_pass is None or not self.single_pass.allowed:
            return  # refused (the error carries the notice) or no guard
        if not self.planned_dispatch or self._single_pass_warned:
            return
        self._single_pass_warned = True
        self.ports.err_console(
            f"[yellow]warning:[/yellow] {escape(self.single_pass.notice)}", soft_wrap=True
        )

    @contextmanager
    def releasing_lease(self) -> Iterator[None]:
        """`release_lease` however the body ends, a refusal or an exception too: for a command
        that holds the lease only while it runs, such as `fr triage batch merge` (p7-r1). The
        looping drive keeps its lease on a refusal and releases it itself."""
        try:
            yield
        finally:
            self.release_lease()

    def release_lease(self) -> None:
        """On a clean stop: remove this driver's lease, locally and then on the state ref
        by a release that carries nothing else (R7, R8), under the state-write lock (R12).
        Soft: a lease that could not be removed there, or a lock that cannot be taken, is a
        warning, and the lease expires on its own. The state the last push did not carry is
        named, with the command that pushes it (R9)."""
        if not self.leased or self.lease is None:
            if self.yes:
                self.warn_unpushed_state()  # R9 on every stop (l-errors-r2)
            return
        self.leased = False
        released, outcome, reason = True, "nothing", ""
        try:
            with driver_state_lock(self.target, say=self.ports.say, what="lease release"):
                released = release(self.target, self.lease.identity, scope_id=scope_id(self.scope))
                if released:
                    outcome, reason = self.ports.release_now(
                        self.scope, self.target, self.lease.identity
                    )
        except (TriageError, OSError) as exc:  # soft, also inside the stop's handler (p2-r3)
            outcome, reason = "nothing", str(exc)
        else:
            if not released:
                self.warn_unpushed_state()  # R9 belongs to the stop, not the release (p2-r4)
                return
        line = _release_line(outcome, reason)  # worded per outcome (l-errors-r4)
        if line:
            self.ports.err_console(f"[yellow]warning:[/yellow] {escape(line)}", soft_wrap=True)
        self.warn_unpushed_state()

    def warn_unpushed_state(self) -> None:
        """R9, on every stop: local state the last push did not carry stays local until a
        push succeeds. A check that cannot be made says so (l-errors-r3)."""
        from fr.triage.scope_config import load_durable
        from fr.triage.state_ref import unpushed_changes

        try:
            if load_durable(self.target).state_repo is None or not unpushed_changes(self.target):
                return
        except (TriageError, OSError) as exc:
            self.ports.err_console(
                f"[yellow]warning:[/yellow] could not tell whether local state was pushed "
                f"({escape(str(exc))}); run `fr triage state push` to be sure",
                soft_wrap=True,
            )
            return
        self.ports.err_console(
            "[yellow]warning:[/yellow] local state was not pushed; it stays local until a "
            "push succeeds (`fr triage state push`)",
            soft_wrap=True,
        )

    def _try_runner(
        self, name: str, consequence: str = "its sessions are not closed"
    ) -> RunnerLike | None:
        """Runner *name*, or None (reported once) when it cannot be loaded: closing and
        the idle probe are best effort, so a load failure never ends the drive (R10).
        *consequence* names what the caller loses, so the warning says the right thing."""
        if name in self._unloadable or not self.adapter.carries(name):
            return None  # another driver's runner: its sessions are that driver's (p4-o2)
        runner, reason = self.ports.try_load(name, self.runner)
        if runner is not None:
            return runner
        self._unloadable.add(name)
        self.ports.err_console(
            f"[yellow]warning:[/yellow] runner `{escape(name)}` could not be loaded "
            f"({escape(reason or 'no reason given')}); {escape(consequence)}",
            soft_wrap=True,
        )
        return None

    def merge_ctx(self, facts: Facts, repo: str) -> MergeContext:
        """*repo*'s merge context, checked against origin once per pass (triage-intake R9,
        #1213). The first use in a pass fetches (unless this pass already did) and re-checks
        the triage config; a failure holds the repo for the rest of the pass (every later
        use raises `DefaultBranchUnknown` at once, with no second fetch). Every use
        refreshes what a pass's own verdict is: `ci_none`, `rules`, `version`, `method`."""
        if repo in self._ctx_held:
            raise self._ctx_held[repo]
        client, checkout = self.client(facts, repo), self.checkout(repo)
        if repo not in self._ctx_checked:
            try:
                self._fetch_once(repo, checkout)
                _config_fresh(self.ports, checkout, facts, repo, hold_unknown=True)
            except GitError as exc:
                self._ctx_held[repo] = DefaultBranchUnknown(repo, exc)
                raise self._ctx_held[repo] from exc
            except DefaultBranchUnknown as exc:
                self._ctx_held[repo] = exc
                raise
            except TriageError as exc:  # main's config moved under the pass
                raise ForgeReadError(str(exc), code=2) from exc
            self._ctx_checked.add(repo)
        if repo not in self._merge:
            try:
                self._allowed[repo] = client.repo_merge_methods(repo)
                method, self._method_source[repo] = choose_method_source(
                    self.method_override,
                    self._allowed[repo],
                    configured=facts.config_for(repo).merge_method,
                )
            except TriageError as exc:
                raise classify(exc) from exc  # the loop's boundary decides (R2, R3)
            except FORGE_ERRORS as exc:
                raise ForgeReadError(f"a forge read failed: {exc}", code=1) from exc
            self._merge[repo] = MergeContext(
                client=client,
                checkout=checkout,
                repo=repo,
                version=facts.config_for(repo).version,
                method=method,
            )
        ctx = self._merge[repo]
        # Read each pass, as the pass's own verdict is: the context outlives a pass.
        ctx.ci_none = self._ci_none(repo)
        config = facts.config_for(repo)
        ctx.version = config.version
        try:  # the allowed methods were read at the build: no forge read here
            ctx.method, self._method_source[repo] = choose_method_source(
                self.method_override, self._allowed[repo], configured=config.merge_method
            )
        except TriageError as exc:
            raise classify(exc) from exc  # the loop's boundary decides (R2, R3)
        return ctx

    def _base_rules(self, facts: Facts, repo: str) -> BaseRules:
        """*repo*'s base branch's rules, once per repo per pass (merge-train-safety §D, R12)."""
        if repo not in self._rules:
            try:
                self._rules[repo] = self.client(facts, repo).base_rules(
                    repo, self._reader(repo).default_branch()
                )
            except GitError as exc:  # R13: origin cannot name it
                raise DefaultBranchUnknown(repo, exc) from exc
            except FORGE_ERRORS as exc:
                raise ForgeReadError(f"a forge read failed: {exc}", code=1) from exc
        return self._rules[repo]

    def _ctx_or_hold(self, facts: Facts, repo: str) -> MergeContext | None:
        """`merge_ctx`, or None with *repo* held for the pass (R13): the one catch-and-say
        every merge-path caller shares. Only `DefaultBranchUnknown` is held."""
        try:
            return self.merge_ctx(facts, repo)
        except DefaultBranchUnknown as exc:
            if repo not in self._unknown_said:
                self._unknown_said.add(repo)
                self.ports.err_console(
                    f"[yellow]warning:[/yellow] held: {escape(str(exc))}", soft_wrap=True
                )
            return None


def _release_line(outcome: str, reason: str) -> str:
    """The stop's line for a lease release *outcome* (l-errors-r4): "" when there is nothing
    to say (released, a local-only scope, no lease on the ref)."""
    if outcome in ("local", "absent") or (outcome == "pushed" and not reason):
        return ""
    if outcome == "pushed":
        return f"the remote lease was released; {reason}"
    if outcome == "foreign":
        return f"the remote lease is not this driver's, so it was left as it is ({reason})"
    if outcome == "unconfirmed":
        return f"the remote lease may be there until it expires ({reason})"
    return f"the remote lease was left to expire ({reason or outcome})"
