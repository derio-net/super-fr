"""The wave driver's export section: archive conflicts (merge-truth R12, section E) and
state export (R13), with the pure helpers only they use (spec
2026-11-28-arch-triage-ports R4, R5).

The methods are `WaveDriver`'s own, unchanged; every command-layer effect they take is read
through `self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rich.markup import escape

from fr.hostclient import FORGE_ERRORS
from fr.triage.batch import batch_workflow, save_exports
from fr.triage.batch_dispatch import archive_conflict_brief
from fr.triage.batch_drive import action_line, closeout_event, closeout_item_id
from fr.triage.batch_drive_export import export_branch
from fr.triage.batch_drive_types import Action
from fr.triage.drive_errors import classify
from fr.triage.driver import Mailbox
from fr.triage.errors import TriageError
from fr.triage.export_remotes import remote_slug
from fr.triage.handback_rules import (
    archive_conflict_decision,
    archive_conflict_item_id,
    takes_message,
)
from fr.triage.merge_stops import (
    MergeStop,
    archive_stop_key,
    clear_stop,
    export_stop_key,
    record_stop,
)
from fr.triage.model import (
    ArchiveConflictEvent,
    Batch,
    ConflictDelivery,
    Export,
    Facts,
    Judgements,
    load_judgements,
)
from fr.triage.privacy import EXPORT_DESTINATION, durable_files, guard_state
from fr.triage.scope_config import scope_id
from fr.triage.state_sync import check_scope_name, clear_drift_stop, export_state, stop_on
from fr.triage.wave_driver_ports import DriverState

_GUARD_UNREADABLE: tuple[type[BaseException], ...] = (OSError, *FORGE_ERRORS)
"""What can fail while the export guard builds its client or reads the state: a refusal."""


class ExportMixin(DriverState):
    """Archive-conflict hand-back and the state export of a wave."""

    # ------------------------------------- archive conflicts (merge-truth R12, §E)

    def _archive_conflict(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """A conflicting archive PR is never merged: handed to the close-out once per
        head, at most twice per close-out, then held for the operator with a stop."""
        assert action.pr is not None
        decision = archive_conflict_decision(batch.events, action.head)
        if decision == "skip":
            return f"archive PR #{action.pr} at {action.head[:12]} was handed back already", False
        if decision == "held":
            self._append(
                judgements, facts, batch, self._archive_conflict_event(action, batch, "held")
            )
            stamp = datetime.now(UTC).isoformat(timespec="seconds")
            reason = f"archive PR #{action.pr} conflicts"
            stop = MergeStop(action.head, reason, stamp)
            record_stop(self.target, archive_stop_key(batch.id), stop)
            return f"{reason} and its hand-backs are spent: held for the operator", True
        return self._hand_back_archive(action, facts, judgements, batch, repo)

    def _archive_conflict_event(
        self, action: Action, batch: Batch, delivered: ConflictDelivery, handle: str | None = None
    ) -> ArchiveConflictEvent:
        assert action.pr is not None
        return ArchiveConflictEvent(
            kind="archive_conflict", at=self.ports.now_after(batch), head=action.head, pr=action.pr,
            delivered=delivered, handle=handle,
        )  # fmt: skip

    def _hand_back_archive(
        self, action: Action, facts: Facts, judgements: Judgements, batch: Batch, repo: str
    ) -> tuple[str, bool]:
        """Deliver the brief to the close-out: its session when it takes a
        message (idle or done, R3), else nothing while it is
        working or blocked, else a fresh archive-conflict session (R12)."""
        assert action.pr is not None
        event = closeout_event(batch)
        launch = self._launch(facts, batch, repo)
        name = str(event.runner if event is not None and event.runner != "hand" else launch.runner)
        if not self.adapter.carries(name):  # before the brief: it reads the merge context
            return (
                f"its close-out runs on {name}, which this driver lacks: left to that "
                "runner's driver",
                False,
            )
        ctx = self._ctx_or_hold(facts, repo)
        if ctx is None:  # R13
            return "held: default branch unknown", False
        brief = archive_conflict_brief(
            batch, pr=action.pr, head=action.head, branch=action.branch, base=ctx.main,
        )  # fmt: skip
        target = self.ports.work_item(
            id=closeout_item_id(repo, batch.id), unit="run", workflow=batch_workflow(batch),
            repo=repo, parent=None, inputs=(), payload={"group": self.group_of(batch)},
            tracking=None,
        )  # fmt: skip
        status, failure = self._offer(name, target, brief)
        if status == "failed":
            return f"hand-back to {target.id} failed, retried next pass: {failure}", False
        if takes_message(status):
            self._append(
                judgements, facts, batch,
                self._archive_conflict_event(action, batch, "session", target.id),
            )  # fmt: skip
            if isinstance(self.runner(name), Mailbox):  # sent once the agent records it (§F)
                return f"handed-back (pending) to its close-out session {target.id}", True
            return f"handed back to its close-out session {target.id}", True
        if status not in (None, "absent"):
            return f"its close-out session is {status}: nothing sent, retried next pass", False
        fresh = sum(
            1 for e in batch.events
            if isinstance(e, ArchiveConflictEvent) and e.delivered == "fresh"
        )  # fmt: skip
        item = self.ports.work_item(
            id=archive_conflict_item_id(repo, batch.id, fresh + 1),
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
                "branch": action.branch,
                "issues": list(batch.ids),
                "checkout": str(self.checkout(repo).main_worktree()),
                "group": self.group_of(batch),
            },
            tracking=None,
        )
        handle, live = self._start_fresh(name, item)
        self._append(
            judgements, facts, batch,
            self._archive_conflict_event(action, batch, "fresh", handle),
        )  # fmt: skip
        if live:
            return f"recorded the live {item.id}", True
        return f"handed back to a fresh session {item.id}", True

    def _export_conflict(self, action: Action) -> str:
        """A conflicting export PR: no session owns it, so it goes straight to the
        operator with a stop keyed `export:<repo>` (R12)."""
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        reason = f"export PR #{action.pr} conflicts"
        record_stop(
            self.target, export_stop_key(action.batch), MergeStop(action.head, reason, stamp)
        )
        return action.detail

    # ------------------------------------------------------- state export (R13)

    def _export_act(self, action: Action, facts: Facts) -> str:
        assert action.wave is not None
        if action.kind == "export":
            return self._export(action, facts, action.batch, action.wave)
        if action.kind == "export-reconcile":  # merged outside the driver (p4-r1)
            assert action.pr is not None
            self._mark(action.batch, action.pr, merged=True)
            clear_stop(self.target, export_stop_key(action.batch))  # its stop is over (R12)
            return f"recorded export PR #{action.pr} as merged"
        if action.kind == "export-closed":  # closed unmerged: said once (p4-r6)
            assert action.pr is not None
            self._mark(action.batch, action.pr, closed=True)
            clear_stop(self.target, export_stop_key(action.batch))  # its stop is over (R12)
            self.ports.err_console(
                f"[yellow]warning:[/yellow] {escape(action.detail)}", soft_wrap=True
            )
            return f"recorded export PR #{action.pr} as closed; its waves are owed again"
        raise AssertionError(f"not an export action: {action.kind}")

    def _record_export(
        self, repo: str, waves: tuple[str, ...], *, pr: int | None, head: str | None = None
    ) -> None:
        """Record one `exports:` entry per covered wave (§G, R13), all with the same PR
        and head, replacing earlier entries of those waves; a refused write exits 2."""
        path = self.target / "judgements.yaml"
        read = load_judgements(path).exports
        at = self.ports.now()
        new = [Export(wave=w, repo=repo, at=at, pr=pr, head=head) for w in waves]
        kept = [e for e in read if not (e.repo == repo and e.wave in waves)]
        self._save_exports(path, [*kept, *new], read)

    def _mark(self, repo: str, pr: int, *, merged: bool = False, closed: bool = False) -> None:
        """Mark every entry carrying export PR *pr* merged (or closed): a PR covers all
        its waves, so all of them move together."""
        path = self.target / "judgements.yaml"
        read = load_judgements(path).exports
        update = {"merged": True} if merged else {"closed": True}
        marked = [e.model_copy(update=update) if (e.repo, e.pr) == (repo, pr) else e for e in read]
        self._save_exports(path, marked, read)

    @staticmethod
    def _save_exports(path: Path, exports: list[Export], read: list[Export]) -> None:
        try:
            save_exports(path, exports, read=read)
        except TriageError as exc:
            raise classify(exc) from exc  # the loop's boundary decides (R2, R3)

    @staticmethod
    def _export_remote_refusal(checkout: Any, repo: str) -> str | None:
        """Why the export may not be pushed to *checkout*'s `origin`: the guard judged
        *repo*, so the fetch URL and every push URL must name *repo* on github.com (R6).
        None when they do; unreadable remotes refuse like a mismatch."""
        try:
            for url in checkout.remote_urls("origin"):
                slug = remote_slug("origin", url)
                if slug.lower() != repo.lower():
                    # The slug only: a remote URL can carry `user:token@` (l-security-r2).
                    return (
                        f"the checkout's origin fetches from or pushes to {slug}, not the "
                        f"exported repo {repo}; the export would go to a repo that was not guarded"
                    )
        except TriageError as exc:  # GitError, VisibilityUnreadable
            return f"cannot read the export destination's remote URLs: {exc}"
        return None

    def _export_failed(self, wave: str, message: str) -> str:
        """A git or forge write of the export failed (gh#1025): as a refused archive
        merge (gh#921), reported in full once per wave and cause and tried again on a
        later pass; `--once` exits 1. Not a refusal: the export stays owed, not blocked."""
        self.failed_write = True
        self._export_failures += 1
        key = f"export\0{wave}\0{message}"
        if key in self.reported:
            return "stopped again (reported above)"
        self.reported.add(key)
        return f"stopped: {message}"

    def _export(self, action: Action, facts: Facts, repo: str, wave: str) -> str:
        """§I: export the state into a worktree of `origin/<default>`, commit only
        `<path>/<scope>/`, force-push the wave's export branch and open a ready PR.
        A repo-side root that a symlink or a `..` would take outside the worktree is
        refused before any write (a warn; the drive goes on). A git or forge write
        that fails stops the export for this pass; a later pass tries again."""
        config = facts.config_for(repo).export
        assert config is not None
        if (why := self.unattended_hold(repo)) is not None:  # push-settings-gate R8: a warn
            self._export_refusals += 1  # still owed; only the operator can move it
            return f"skipped, nothing committed or pushed: {why}"
        try:  # R6: the repo the export lands in, read live, before any worktree or write
            client = self.ports.visibility_client()
            guard_state(
                self.target,
                scope=self.scope,
                state_repo=repo,
                client_for=lambda _r: client,
                carried=durable_files(self.target),
                target_kind=EXPORT_DESTINATION,
            )
        except TriageError as exc:  # PrivacyError, VisibilityUnreadable: owed, never retried
            self._export_refusals += 1
            return f"refused, nothing committed or pushed: {exc}"
        except _GUARD_UNREADABLE as exc:  # no client, a forge or disk error (p3-r3, l-errors-r1)
            # Transient, not a policy answer: a failed write this pass, tried again later,
            # never an operator-only block. Nothing was written yet.
            return self._export_failed(
                wave, f"cannot read the export destination's visibility: {exc}"
            )
        checkout = self.checkout(repo)
        if (why := self._export_remote_refusal(checkout, repo)) is not None:
            self._export_refusals += 1
            return f"refused, nothing committed or pushed: {why}"
        where = self.target / "export" / wave
        branch = export_branch(wave, scope_id(self.scope))
        try:
            checkout.fetch()
            default = checkout.default_branch()
            if (where / ".git").exists():  # a pass that died left it: driver-owned
                checkout.remove_worktree(where)
            if where.exists():  # fr's own scratch, not a worktree: replaced (p4-r10)
                shutil.rmtree(where)
            worktree = checkout.add_worktree(where, f"origin/{default}")
            at = checkout.rev_parse(f"origin/{default}")  # read before, never in a handler
        except (TriageError, OSError) as exc:
            return self._export_failed(wave, f"export wave {wave}: {exc}")
        try:
            rel = f"{config.path}/{check_scope_name(self.scope.name)}"
            try:
                report = export_state(
                    self.target, worktree.path, rel, owner=scope_id(self.scope)
                )  # never takes over another scope's export (gh#1101), never forced (R4)
            except TriageError as exc:  # an ExportBlocked records its stop and Need (R4)
                self._export_refusals += 1
                text = stop_on(exc, self.target, repo, self.scope_args, path=config.path, at=at)
                return f"refused, nothing committed or pushed: {text}"
            if (why := clear_drift_stop(self.target, repo)) is not None:  # R4, l-errors-r1
                self.ports.say(action_line(Action("warn", repo, why, wave=wave)))
            try:
                # Never forced past the repo's .gitignore (p4-r9): named, not staged.
                left = worktree.ignored([f"{rel}/{p}" for p in report.copied])
                head = worktree.commit_paths(
                    [rel], f"chore(triage): export the triage state after wave {wave}"
                )
            except TriageError as exc:
                return self._export_failed(wave, f"export wave {wave}: {exc}")
            note = _ignored_note(left)
            if left:
                self.ports.say(action_line(Action("warn", repo, note, wave=wave)))
            suffix = f"; {_ignored_note(left, short=True)}" if left else ""
            if head is None:
                self._record_export(repo, _covers(action), pr=None)
                if action.pr is not None:  # p4-r13: left open, said once (never recorded)
                    stale = (f"export PR #{action.pr} on {branch} is stale: the state on the "
                             "default branch is already current; it can be closed")  # fmt: skip
                    self.ports.say(
                        action_line(Action("warn", repo, stale, pr=action.pr, wave=wave))
                    )
                return f"{rel} is unchanged; recorded with no PR{suffix}"
            try:
                worktree.push(branch, force=True)
            except TriageError as exc:
                return self._export_failed(wave, f"export wave {wave}: {exc}")
            if action.pr is not None:  # reuse (p4-r12): the PR now carries OUR commit
                self._record_export(repo, _covers(action), pr=action.pr, head=head)
                return f"pushed {head[:12]} to {branch}; reused PR #{action.pr}{suffix}"
            client = self.client(facts, repo)
            try:
                number = client.pr_create(
                    repo,
                    head=branch,
                    base=default,
                    title=f"chore(triage): triage state after wave {wave}",
                    body=(
                        f"The triage state of `{self.scope.target}` once wave {wave} finished, "
                        f"exported under `{rel}/` by `fr triage batch drive` "
                        "(`fr triage state import` reads it back).\n\n"
                        "Facts and rendered pages are not exported; they are rebuilt."
                        + (f"\n\n{_ignored_count(left)}" if left else "")
                    ),
                )
            except FORGE_ERRORS as exc:
                return self._export_failed(
                    wave, f"export wave {wave}: the forge refused the PR: {exc}"
                )
            self._record_export(repo, _covers(action), pr=number, head=head)  # the pin
            return f"opened PR #{number} from {branch} at {head[:12]}{suffix}"
        finally:
            try:
                checkout.remove_worktree(where)
            except TriageError:
                pass  # scratch: the next export replaces it


# The actions a pass plans only from what it read live this pass (R10): a carried repo's
# batches get none of them.


def _ignored_note(paths: tuple[str, ...], *, short: bool = False) -> str:
    """What the export left out because the target repo ignores it (p4-r9), the first
    few named: the warn's words, or (*short*) the export line's."""
    n = len(paths)
    shown = ", ".join(paths[:5]) + (f", and {n - 5} more" if n > 5 else "")
    files = "file" if n == 1 else "files"
    if short:
        return f"{n} durable {files} ignored by the target repo not exported: {shown}"
    verb = "is" if n == 1 else "are"
    return f"{n} durable {files} {verb} ignored by the target repo and were not exported: {shown}"


def _ignored_count(paths: tuple[str, ...]) -> str:
    """The PR body's line about ignored files: a count, never a name (p4-r14). The
    body is public; the names stay in the local line and warn."""
    n = len(paths)
    if n == 1:
        return "1 durable file is ignored by this repo and was not exported."
    return f"{n} durable files are ignored by this repo and were not exported."


def _covers(action: Action) -> tuple[str, ...]:
    """The waves an export or adoption records: every one its PR covers (R13)."""
    return action.covers or ((action.wave,) if action.wave is not None else ())
