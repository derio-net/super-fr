"""Commit an `fr ops` record as soon as it is written (gh#1990, gh#1978, gh#2001).

`fr ops apply`, `attest`, `prove` and `trust` append to the plan journal. Left uncommitted
until the gate's stage finished, that entry made the gate's own next step refuse: a placement
move refuses any dirty workspace, the stage-3 rebase a dirty tree, and under quiet the next
stage a feature root holding anything uncommitted. So the command that writes a record
commits it, through `fr.records_commit` (the ops workspace's branch under `repo`, the `fr`
worktree under quiet, the tracking clone under stealth).

Two limits:

- a journal that already had uncommitted changes BEFORE the record is left alone and said: a
  commit takes the whole file, and an edit nobody committed must never become evidence
  (`fr.ops.placement_writes.require_clean`);
- under quiet, only the record of an op declared `post-merge` is pushed at once. The gate
  pushes the others before it runs its next op (`fr.ops.placement_writes.keep_partial`), and
  the grant of `fr ops trust` goes with a later push. A push of the shared `fr` branch carries
  whatever is committed there (fr's artifacts, never PR code).

A commit or push that fails, whatever the reason, is one stderr line and never replaces the
op's own result: the record is on disk, the command's next record commits it too, and the
gate commits what is left before its next op and when the stage stops
(`fr.ops.placement_writes.keep_partial`). Only stealth, whose push is the record itself,
refuses and takes the entry back.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_IDENTITY = {
    "GIT_AUTHOR_NAME": "fr ops",
    "GIT_AUTHOR_EMAIL": "fr-ops@users.noreply.invalid",
    "GIT_COMMITTER_NAME": "fr ops",
    "GIT_COMMITTER_EMAIL": "fr-ops@users.noreply.invalid",
}
"""Who commits where git names nobody: an ops container has the repo's own configuration
but not the operator's global one, and git refuses to commit without an identity."""


def _say(line: str) -> None:
    from fr.ops.mask import strip_control

    print(strip_control(line), file=sys.stderr, flush=True)


@contextmanager
def _identity(root: Path) -> Iterator[None]:
    """`_IDENTITY` in the environment while git can name no committer itself."""
    from fr.git import git_answer

    known = all(
        git_answer(root, "var", var).returncode == 0
        for var in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT")
    )
    missing = {} if known else {k: v for k, v in _IDENTITY.items() if not os.environ.get(k)}
    before = {k: os.environ.get(k) for k in missing}
    os.environ.update(missing)
    try:
        yield
    finally:
        for key, value in before.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _journals(root: Path, slug: str) -> list[Path]:
    """Where a record of plan *slug* is written."""
    from fr.ops.placement_writes import ops_journal

    return [ops_journal(root, slug)]


def _dirty(path: Path) -> bool:
    """Whether *path* has uncommitted changes in the checkout that holds it. Unknown reads
    as dirty: fr commits only what it can tell it wrote."""
    from fr.git import git_answer

    folder = path.parent
    while not folder.is_dir():
        folder = folder.parent
    done = git_answer(folder, "status", "--porcelain", "--untracked-files=all", "--", str(path))
    return done.returncode != 0 or bool(done.stdout.strip())


class Recording:
    """The records one command writes to one plan's journal."""

    def __init__(self, root: Path, slug: str, journal: Path | None = None) -> None:
        self.root = Path(root)
        self.slug = slug
        self._journal = journal
        """A planless run's evidence file (`fr.ops.source.OpsSource.journal`); None: the plan's."""
        self._push = False
        self._left: dict[Path, bytes] = {}
        """What this command itself wrote and could not commit: still its own while the
        file holds exactly these bytes (review d-r7)."""
        self._walked: list[Path] = []
        """The acceptance fragments the walks of this command's records went to, committed
        with the record that settled them (spec 2026-12-batch-premerge-ops-coverage R10)."""

    def _dirty_now(self) -> bool:
        from fr.git import GitUnavailableError

        try:
            return any(
                _dirty(p) and not (p in self._left and p.read_bytes() == self._left[p])
                for p in self._files()
            )
        except GitUnavailableError, OSError:
            return True

    def _files(self) -> list[Path]:
        return [self._journal] if self._journal is not None else _journals(self.root, self.slug)

    def write(
        self,
        append: Callable[[], Any],
        *,
        phase: str | None = None,
        after: Callable[[Any], list[Path]] | None = None,
    ) -> Any:
        """Run *append*, which writes one entry to the plan's journal, then *after* (the walks
        of the rows the entry settles, `fr.ops.row_walks.OpRows.after`), and commit both in one
        commit; the entry. The journal is judged right before the write, every time: an op may
        have touched it since the last one."""
        held = self._dirty_now()
        entry = append()
        if after is not None:
            self._walked += [p for p in after(entry) if p not in self._walked]
        self._commit(entry, held=held, phase=phase)
        return entry

    def walks(self, write: Callable[[], list[Path]], what: str) -> None:
        """Run *write*, which writes the walks an op closed earlier still owes (R13), and commit
        them as a record is: never over a journal that already had uncommitted changes."""
        held = self._dirty_now()
        written = write()
        if not written:
            return
        self._walked += [p for p in written if p not in self._walked]
        self._commit(_Named(f"walk-{what}"), held=held, phase=None)

    def _commit(self, entry: Any, *, held: bool, phase: str | None) -> None:
        from fr.artifacts.commit import StealthPushError
        from fr.ops.placement_writes import commit_records

        paths = [p for p in (*self._files(), *self._walked) if p.is_file()]
        if held:
            _say(
                f"fr: {entry.id} recorded but not committed: the journal of {self.slug} "
                "already had uncommitted changes this command did not write; check and "
                f"commit {', '.join(str(p) for p in paths)}"
            )
            return
        try:
            with _identity(self.root):
                done = commit_records(
                    self.root, paths, f"chore(ops): {self.slug} {entry.id}", quiet=True
                )
        except StealthPushError:
            raise  # R24: the entry was taken back, so the command must fail
        except Exception as exc:  # noqa: BLE001 — the record is written; the op's result stands
            _say(f"fr: {entry.id} recorded but not committed: {type(exc).__name__}: {exc}")
            self._left = {p: p.read_bytes() for p in paths}
            return
        self._left = {} if done.committed else {p: p.read_bytes() for p in paths}
        if done.committed:
            self._walked = []
        self._push = self._push or (done.committed and phase == "post-merge")

    def send(self) -> None:
        """Under quiet, push `fr` once for what was committed. Any failure is said: raised, it
        would replace the result of an op that ran (review d-r3)."""
        from fr.artifacts import paths
        from fr.git_policy.push import atomic_push
        from fr.placement.quiet import QUIET_BRANCH

        if not self._push:
            return
        try:
            if paths.outside_repo(self.root) != paths.QUIET:
                return
            fr_root = paths.space_for(self.root).root
            atomic_push(fr_root, fr_root, "origin", QUIET_BRANCH, code=False)
        except Exception as exc:  # noqa: BLE001 — a timeout included
            _say(
                f"fr: the record is committed on the local `{QUIET_BRANCH}` branch but not "
                f"pushed: {exc}; `fr push` or the gate's next stage sends it"
            )


class _Named:
    """What a commit of walks alone is named by (`Recording.walks`)."""

    def __init__(self, id: str) -> None:  # noqa: A002 — the name an entry carries
        self.id = id


@contextmanager
def recording(root: Path, slug: str, journal: Path | None = None) -> Iterator[Recording]:
    """The records a command writes for plan *slug* (or, with *journal*, a planless run's
    evidence file); pushed (quiet) when it ends, however it ends."""
    rec = Recording(root, slug, journal)
    try:
        yield rec
    finally:
        rec.send()
