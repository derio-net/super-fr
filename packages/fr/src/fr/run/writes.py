"""The run write ledger: what a mutating `fr run` command wrote, committed once.

Spec 2026-11-27-run-write-ledger. gh#610 §3.C: fr commits its own record writes.

Every mutating command (start/adopt/advance/resolve/claim) is wrapped in
`commits_run_writes`: while it runs, each cursor save and each journal
append it makes is noted here, and on the way out — success, refusal or
traceback alike, since a write that landed must not be lost to an exit path —
every noted path is committed ONCE, per repo root, through `commit_records`,
which never fails the command. `save_run_state` and `adopt_run` stay pure.

Engine code: no `typer`, no `rich` and no `fr.commands` import
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import functools
import io
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import nullcontext, redirect_stdout
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar, cast

from fr.artifacts.commit import CommitOutcome
from fr.records_commit import commit_records
from fr.run import boundary
from fr.run.model import (
    RunState,
    RunStateConflictError,
    RunStateError,
    Ticket,
    dump_run_state,
    run_path,
    save_run_state,
    workflow_schema,
)


def restore(before: dict[Path, bytes | None]) -> None:
    for path, data in before.items():
        if data is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{path.name}.fr-restore")
            tmp.write_bytes(data)
            tmp.replace(path)


@dataclass
class ResolveGuard:
    """What the step-record engine needs to undo a `resolve` it drove (p3-r3).

    `originals` holds the bytes of every path this command wrote — the cursor,
    the usage capture, the spec journal a `--no-questions` clears into, the PR
    render — remembered BEFORE the write, so a refusal or a crash can put each
    one back. `landed` turns true once any commit landed: from then on the
    tree must stay equal to HEAD, never be restored behind it.
    `before_commit` runs once, immediately before the first commit, and names
    extra paths to record in it (the engine's tracked record file, deleted).
    """

    originals: dict[Path, bytes | None] = field(default_factory=dict)
    landed: bool = False
    before_commit: Callable[[], list[Path]] | None = None
    prepared: bool = False
    journaled: frozenset[tuple[str, str]] = frozenset()
    """`(scope, id)` of each journal entry the record holds: gone again when it is refused."""


@dataclass
class RunWrites:
    verb: str
    step: str | None = None
    item: str | None = None
    # The state word the subject ends in, when the command knows it better
    # than the cursor does (p3-r1): a member resolve/claim has no record of its
    # own in `steps`, and a cleared cli gate is `pending` again on disk.
    outcome: str | None = None
    loaded_cursor: str | None = None
    last: RunState | None = None
    paths: dict[Path, list[Path]] = field(default_factory=dict)
    # The outcome of the last commit this command made — the step-record
    # engine reports it in its one line (spec 2026-09-25 §5.C.2.4).
    last_outcome: CommitOutcome | None = None
    guard: ResolveGuard | None = None
    returning: tuple[Ticket, str, str] | None = None
    strict: bool = False
    # p3-r10: the step-record engine prints its own one line naming the
    # commit, so `commit_records`' "fr: committed …" echo would be a second.
    quiet: bool = False
    # `adopt --supersede`: the run this command replaced. Its subject names it
    # (spec 2026-10-05-run-upgrade-midflight §C), so the replaced cursor is
    # findable in history.
    supersedes: str | None = None
    # The journal entries an abandoned review keeps (spec 2026-12-batch-review-convergence
    # R15), `(journal, slug, entry)`: written by the next cursor save, with it or not at all.
    held: list[tuple[Path, str, Any]] = field(default_factory=list)
    # What to say of them on stderr once they are written: a refused command kept nothing.
    held_notes: list[str] = field(default_factory=list)

    def remember(self, path: Path) -> None:
        """Keep `path`'s bytes as they are now, before this command writes it."""
        if self.guard is not None and path not in self.guard.originals:
            self.guard.originals[path] = path.read_bytes() if path.is_file() else None

    def note(self, repo_root: Path, path: Path) -> None:
        self.paths.setdefault(repo_root, []).append(path)

    def message(self) -> str:
        run = self.last.run if self.last is not None else "?"
        if self.supersedes is not None:
            return f"chore(fr): run {run} — adopt, supersedes {self.supersedes}"
        step = self.step or self.loaded_cursor or (self.last.cursor if self.last else None)
        parts = [self.verb]
        if step:
            parts.append(step)
        if self.item:
            parts.append(self.item)
        record = self.last.steps.get(step) if (self.last is not None and step) else None
        if self.outcome is not None:
            parts.append(self.outcome)
        elif record is not None:
            parts.append(record.state)
        return f"chore(fr): run {run} — {' '.join(parts)}"

    def commit(self) -> CommitOutcome | None:
        """Commit what has been noted so far, once per repo root, and forget it.

        Returns the last root's `CommitOutcome`, or `None` when nothing was
        pending — a caller deciding whether to print "push it" (p4-r1) must
        tell "nothing to commit" from "committed" from "refused".
        """
        if not self.paths:
            return None
        guard = self.guard
        if self.strict and guard:
            from fr.artifacts.paths import space_for

            root = next(iter(self.paths))
            checkout = space_for(root).checkout
            parent = boundary.head(checkout)
            try:
                result = self._commit()
                if not result or not (
                    result.committed or (result.unchanged and not self.returning)
                ):
                    raise RunStateError(
                        f"run not committed: {result.reason if result else 'no result'}"
                    )
            except BaseException:
                self.paths.clear()
                # A signal or failed acknowledgement can interrupt commit_records
                # after git moved HEAD but before it returned the CommitOutcome.
                if not guard.landed and boundary.head(checkout) != parent:
                    guard.landed = True
                if not guard.landed:
                    if self.last:
                        cursor = run_path(root, self.last.run)
                        if (
                            not cursor.is_file()
                            or cursor.read_bytes() != dump_run_state(self.last).encode()
                        ):
                            # Never overwrite the winner of a concurrent replacement.
                            guard.originals.pop(cursor, None)
                    restore(guard.originals)
                    guard.originals.clear()
                raise
            self.guard = ResolveGuard()
            self.returning = None
            return result
        return self._commit()

    def _commit(self) -> CommitOutcome | None:
        guard = self.guard
        if guard is not None and not guard.prepared and self.paths:
            guard.prepared = True
            if guard.before_commit is not None:
                root = next(iter(self.paths))
                for path in guard.before_commit():
                    self.note(root, path)
        pending, self.paths = self.paths, {}
        for root in pending:
            pending[root] += self._stealth_head(root)
        outcome: CommitOutcome | None = None
        for root, paths in pending.items():
            message = self.message()
            receipt = None
            if self.returning and self.last:
                assert guard
                receipt = boundary.prepare(root, self.last, self.returning, paths, guard.originals)
                message += receipt.trailers()
            outcome = commit_records(root, paths, message, quiet=self.quiet or self.strict)
            if guard is not None and outcome.committed:
                guard.landed = True
                if receipt and self.last:
                    from fr.run.publication import reconcile

                    reconcile(root, self.last, receipt)
        if outcome is not None:
            self.last_outcome = outcome
        return outcome

    def _stealth_head(self, root: Path) -> list[Path]:
        """Under stealth, every run write records the product head it describes beside
        the cursor (its `heads.json`, R24 "resume"): the pushed head of the
        product branch, so the state never describes code that is not pushed yet."""
        from fr.artifacts.paths import STEALTH, outside_repo
        from fr.placement import stealth

        if self.last is None or outside_repo(root) != STEALTH:
            return []
        return stealth.write_product_head(
            root, self.last.run, self.last.branch, before=self.remember
        )


RUN_WRITES: ContextVar[RunWrites | None] = ContextVar("fr_run_writes", default=None)


def note_record_write(repo_root: Path, path: Path, state: RunState | None = None) -> None:
    """Record that this command wrote `path` (a no-op outside a wrapped command)."""
    writes = RUN_WRITES.get()
    if writes is None:
        return
    writes.note(repo_root, path)
    if state is not None:
        writes.last = state


def remember(path: Path) -> None:
    """Keep `path`'s current bytes for the step-record engine's restore
    (a no-op unless the engine drives this command)."""
    writes = RUN_WRITES.get()
    if writes is not None:
        writes.remember(path)


def note_outputs(root: Path, emitted: dict[str, str]) -> None:
    if (writes := RUN_WRITES.get()) and writes.returning:
        for path in boundary.outputs(root, emitted):
            writes.note(root, path)


def note_subject(*, step: str, item: str | None, outcome: str) -> None:
    """Name the unit this command acted on in its commit subject (p3-r1)."""
    writes = RUN_WRITES.get()
    if writes is not None:
        writes.step, writes.item, writes.outcome = step, item, outcome


def commit_run_writes_now() -> CommitOutcome | None:
    """Commit this command's writes BEFORE it prints a dispatch brief.

    The brief is the line a naive `tail -1` parses (see `_print_member_dispatch`),
    so `commit_records`' stderr report must not land after it — in a harness
    that merges stdout and stderr it would become the last line.

    Returns the `CommitOutcome` (or `None` if nothing was pending) so a caller
    that goes on to print a "push it" line knows whether this invocation's
    commit actually landed (p4-r1).
    """
    writes = RUN_WRITES.get()
    if writes is not None:
        return writes.commit()
    return None


def note_loaded(repo_root: Path, state: RunState) -> None:
    """The cursor as the command found it — the step `advance` acted on. That of a merged
    feature takes no write, and is refused before the command does anything."""
    from fr.placement.frozen import refuse

    writes = RUN_WRITES.get()
    if writes is not None and writes.loaded_cursor is None:
        refuse(repo_root, [run_path(repo_root, state.run)])
        writes.loaded_cursor = state.cursor
        if workflow_schema(state) == 2:
            from fr.run.publication import reconcile, waiting

            if writes.verb in {"advance", "resolve"}:
                recovered = reconcile(repo_root, state)
                if (
                    recovered
                    and writes.verb == "advance"
                    and state.steps[state.cursor].state == "failed"
                ):
                    raise RunStateError(
                        f"{state.cursor}: published the failed result without repeating work; "
                        "advance again to retry the step"
                    )
            elif reason := waiting(repo_root, state):
                raise RunStateError(reason)
            writes.strict = True
            if writes.guard is None:
                writes.guard = ResolveGuard()


_Cmd = TypeVar("_Cmd", bound=Callable[..., None])


def commits_run_writes(
    verb: str,
    outcome: Callable[[dict[str, Any]], str | None] | None = None,
    after: Callable[[RunWrites, dict[str, Any]], None] | None = None,
) -> Callable[[_Cmd], _Cmd]:
    """Commit every record the wrapped command wrote, once, on every exit path.

    `outcome` reads the subject's closing state word off the command's own
    arguments (`resolve --state`, `claim --abandoned`) — the state the command
    was asked to record, which the cursor alone cannot always say (p3-r1).
    `after` runs only when the command RETURNED (not on a refusal), before the
    commit, so whatever it writes lands in the same commit.
    """

    def decorate(fn: _Cmd) -> _Cmd:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> None:
            writes = RunWrites(
                verb=verb,
                step=kwargs.get("step_id"),
                item=kwargs.get("item"),
                outcome=outcome(kwargs) if outcome is not None else None,
            )
            token = RUN_WRITES.set(writes)
            # A flag return prints its result before this decorator captures usage.
            # Do not let that line escape before the whole transaction has landed.
            held = io.StringIO() if verb in ("resolve", "claim") else None
            try:
                with redirect_stdout(held) if held is not None else nullcontext():
                    fn(*args, **kwargs)
                    if after is not None:
                        after(writes, kwargs)
            except BaseException:
                if writes.strict and writes.guard:
                    writes.paths.clear()
                    if not writes.guard.landed:
                        restore(writes.guard.originals)
                if held is not None and not writes.strict:
                    sys.stdout.write(held.getvalue())
                raise
            finally:
                RUN_WRITES.reset(token)
                writes.commit()
            if held is not None:
                sys.stdout.write(held.getvalue())

        return cast(_Cmd, wrapper)

    return decorate


def now() -> str:
    return _dt.datetime.now(_dt.UTC).replace(microsecond=0).isoformat()


def fr_version() -> str:
    """The running fr's version, recorded by `fr run start` (R16)."""
    from fr import __version__

    return __version__


def capture_usage(
    repo_root: Path, state: RunState, at: str, *, require_sessions: bool = False
) -> None:
    """Write this host's usage capture and note it for the command's commit.
    Never raises (`fr.usage.capture.capture`)."""
    from fr.usage.capture import capture
    from fr.usage.file import usage_path

    remember(usage_path(repo_root, state.run))
    # `ambient=True`: a step resolve's caller is the run's orchestrator, so its
    # own session is evidence (spec 2026-10-02-opencode-observe-2 §C).
    path = capture(
        repo_root, state, at, os.environ, ambient=True, require_sessions=require_sessions
    )
    if path is not None:
        note_record_write(repo_root, path)


def hold_entries(path: Path, slug: str, entries: list[Any], notes: Sequence[str] = ()) -> None:
    """Hold journal `entries` for `path` until this command saves the cursor, which writes
    them first (`save_run_state_noted`), and says `notes` on stderr then; both at once outside a
    wrapped command."""
    from fr.journal.model import append_journal_entry

    writes = RUN_WRITES.get()
    if writes is None:
        for entry in entries:
            append_journal_entry(path, slug, entry)
        _say(notes)
        return
    writes.held_notes += [n for n in notes if n not in writes.held_notes]
    known = {e.id for _p, _s, e in writes.held}
    writes.held += [(path, slug, e) for e in entries if e.id not in known]


def _say(notes: Sequence[str]) -> None:
    for note in notes:
        print(note, file=sys.stderr)


def held_entries() -> list[Any]:
    """The journal entries this command holds for its next cursor save."""
    writes = RUN_WRITES.get()
    return [e for _p, _s, e in writes.held] if writes is not None else []


def save_run_state_noted(repo_root: Path, state: RunState) -> Path:
    """`save_run_state`, noted for the command's closing commit, after the journal entries
    the command holds (`hold_entries`): a failure of either write restores both.

    `RunStateConflictError` propagates: the CLI wrapper turns it into exit 2.
    """
    path = run_path(repo_root, state.run)
    writes = RUN_WRITES.get()
    texts = held_texts()
    before = {p: (p.read_bytes() if p.is_file() else None) for p in {path, *texts}}
    remember(path)
    try:
        _write_held(repo_root, texts)
        save_run_state(repo_root, state)
    except RunStateConflictError:
        restore({p: b for p, b in before.items() if p != path})
        if writes is not None and writes.guard:
            writes.guard.originals.pop(path, None)
        raise
    except BaseException:
        restore(before)
        raise
    if writes is not None:
        writes.held.clear()
        _say(writes.held_notes)
        writes.held_notes.clear()
    note_record_write(repo_root, path, state)
    return path


def held_texts() -> dict[Path, str]:
    """What each journal holds once this command's held entries are appended, for the ones
    that change: an entry its journal holds already is not appended again. A review issued
    in this command pins these texts as its inputs (`fr.run.tickets.Decision.issue`)."""
    from fr.journal.model import appended_journal_text, parse_journal

    writes = RUN_WRITES.get()
    held = writes.held if writes is not None else []
    texts: dict[Path, str] = {}
    for journal in dict.fromkeys(p for p, _s, _e in held):
        prior = journal.read_text() if journal.is_file() else None
        text, known = prior, {e.id for e in parse_journal(prior or "")}
        for p, slug, entry in held:
            if p == journal and entry.id not in known:
                text = appended_journal_text(text, slug, entry)
        if text != prior and text is not None:
            texts[journal] = text
    return texts


def _write_held(repo_root: Path, texts: Mapping[Path, str]) -> None:
    from fr.artifacts.atomic import write_text_atomic

    for journal, text in texts.items():
        remember(journal)
        journal.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(journal, text)
        note_record_write(repo_root, journal)
