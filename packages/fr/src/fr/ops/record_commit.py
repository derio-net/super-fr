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
- under quiet, only a post-merge op's record is pushed: before the gate's first pushed stage
  nothing of a stage reaches the remote. The grant of `fr ops trust` is pushed with the next
  stage.

A commit or push that fails is one stderr line: the record is on disk, and the gate commits
what is left on the host (`Gate.keep_records`). Only stealth, whose push is the record
itself, refuses.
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
    print(line, file=sys.stderr, flush=True)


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
    """Where a record of plan *slug* is written: its live journal, or the archived one."""
    from fr.journal.model import archived_journal_path, journal_path

    return [journal_path(root, "plan", slug), archived_journal_path(root, "plan", slug)]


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

    def __init__(self, root: Path, slug: str) -> None:
        self.root = Path(root)
        self.slug = slug
        self._push = False

    def _dirty_now(self) -> bool:
        from fr.git import GitUnavailableError

        try:
            return any(_dirty(p) for p in _journals(self.root, self.slug))
        except GitUnavailableError:
            return True

    def write(self, append: Callable[[], Any], *, phase: str | None = None) -> Any:
        """Run *append*, which writes one entry to the plan's journal, and commit it; the
        entry. The journal is judged right before the write, every time: an op may have
        touched it since the last one."""
        held = self._dirty_now()
        entry = append()
        self._commit(entry, held=held, phase=phase)
        return entry

    def _commit(self, entry: Any, *, held: bool, phase: str | None) -> None:
        from fr.artifacts.commit import QuietProductWriteError
        from fr.records_commit import commit_records

        paths = [p for p in _journals(self.root, self.slug) if p.is_file()]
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
        except QuietProductWriteError as exc:
            # the op itself moved the placement under this workspace: the record is written
            _say(f"fr: {entry.id} recorded but not committed: {exc}")
            return
        self._push = self._push or (done.committed and phase == "post-merge")

    def send(self) -> None:
        """Under quiet, push `fr` once for what was committed; a refusal is said."""
        from fr.artifacts import paths
        from fr.git_policy.push import PushRefusedError, atomic_push
        from fr.placement.quiet import QUIET_BRANCH
        from fr.settings import SettingsError

        if not self._push:
            return
        try:
            if paths.outside_repo(self.root) != paths.QUIET:
                return
            fr_root = paths.space_for(self.root).root
            atomic_push(fr_root, fr_root, "origin", QUIET_BRANCH, code=False)
        except (PushRefusedError, SettingsError) as exc:
            _say(
                f"fr: the record is committed on the local `{QUIET_BRANCH}` branch but not "
                f"pushed: {exc}; `fr push` or the gate's next stage sends it"
            )


@contextmanager
def recording(root: Path, slug: str) -> Iterator[Recording]:
    """The records a command writes for plan *slug*; pushed (quiet) when it ends, however
    it ends."""
    rec = Recording(root, slug)
    try:
        yield rec
    finally:
        rec.send()
