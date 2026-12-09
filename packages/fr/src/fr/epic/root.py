"""The epic root under the quiet and stealth placements (spec 2026-12-09-epics-off-repo R2-R6,
R8).

Every epic and its journal live in one shared directory, `epics/` at the top of the
placement branch (`fr` under quiet, `<target-dir>/epics/` on the tracking branch under
stealth). Many branches write it over an epic's life, so it never freezes, and two hosts
can write it at once. `commit_epic` is its one writer (R3):

- under the placement's lock, fetch the placement branch and bring its worktree to the
  fetched tip (a worktree holding commits the remote does not, or uncommitted changes in
  the epic root, refuses: nothing is ever left "push pending" in a shared root);
- run *build* on that tip; it writes the change and returns the files it wrote;
- commit exactly those files and push the commit compare-and-swap against the tip it was
  built on, never replaying it on another tip (a replay would land a change whose checks
  ran against a state that no longer holds);
- on a refused push take the commit back, so the local branch is as it was; when the
  remote moved and *retry* is set, build again on the new tip, at most three attempts.
  Any other refusal, or a third, raises `EpicRootRefused` with nothing written.

Pure of the CLI: no `typer`, no console, no `fr.commands`. A refusal is a `SettingsError`.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.settings import SettingsError

ATTEMPTS = 3
"""At most this many attempts for a write fr builds itself (R3)."""

Build = Callable[[Path], Sequence[Path]]
"""Writes the change below the epic root it is given; returns every file it wrote."""


class EpicRootRefused(SettingsError):  # noqa: N818 - reads as the state it names
    """A write to the epic root that did not happen: nothing was written."""


@dataclass(frozen=True)
class Home:
    """Where the epic root of one checkout is written: the git worktree that holds the
    placement branch, the epic root inside it, and that branch as the remote names it."""

    placement: str
    worktree: Path
    epic_root: Path
    branch: str

    @property
    def tracking(self) -> str:
        return f"refs/remotes/origin/{self.branch}"


def home(repo_root: Path) -> Home:
    """The epic root's writer home for the checkout at *repo_root*. `EpicRootRefused`
    under `repo`, which has no epic root of its own: an epic there is a file on the branch."""
    space = paths.space_for(Path(repo_root))
    if space.placement == paths.QUIET:
        from fr.placement.quiet import QUIET_BRANCH

        return Home(paths.QUIET, space.root, space.root / paths.EPIC_ROOT_DIR, QUIET_BRANCH)
    if space.placement == paths.STEALTH:
        from fr.placement import stealth

        found = stealth.marker_tracking(Path(repo_root))
        if found is None:
            raise EpicRootRefused("placement stealth: no tracking ref is recorded")
        stealth.check_privacy(found[0], stealth.origin_url(repo_root), target_root=repo_root)
        wt = stealth.tracking_root(space)
        return Home(paths.STEALTH, wt, space.root / paths.EPIC_ROOT_DIR, found[0].branch)
    raise EpicRootRefused(
        "the repo placement has no epic root: an epic there is a file on the branch, "
        "edited and committed like any other"
    )


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    from fr.git import GitUnavailableError, git_answer

    try:
        return git_answer(cwd, *args)
    except GitUnavailableError as e:
        raise EpicRootRefused(str(e)) from e


def _words(done: subprocess.CompletedProcess[str]) -> str:
    return (done.stderr or done.stdout or f"exit {done.returncode}").strip()


def _sha(cwd: Path, ref: str) -> str | None:
    done = _git(cwd, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return done.stdout.strip() or None if done.returncode == 0 else None


def _rel(h: Home) -> str:
    return h.epic_root.relative_to(h.worktree).as_posix()


def fetch(h: Home) -> str:
    """Fetch the placement branch into its tracking ref; the fetched tip."""
    spec = f"+refs/heads/{h.branch}:{h.tracking}"
    done = _git(h.worktree, "fetch", "--quiet", "--no-tags", "origin", spec)
    if done.returncode != 0:
        raise EpicRootRefused(
            f"cannot fetch the placement branch `{h.branch}` into {h.worktree}: {_words(done)}; "
            "nothing was written"
        )
    tip = _sha(h.worktree, h.tracking)
    if tip is None:
        raise EpicRootRefused(f"origin has no branch `{h.branch}`; nothing was written")
    return tip


def _to_tip(h: Home) -> str:
    """Fetch, and bring the worktree to the fetched tip; the tip. Refuses a worktree that
    is mid-rebase, that holds commits the remote does not, or whose epic root holds
    changes git has not committed."""
    from fr.placement.quiet import fr_worktree_problem

    problem = fr_worktree_problem(h.worktree, dirty=False)
    if problem is not None:
        raise EpicRootRefused(f"{problem}; nothing was written")
    dirty = _git(h.worktree, "status", "--porcelain", "--untracked-files=all", "--", _rel(h))
    if dirty.returncode != 0 or dirty.stdout.strip():
        first = dirty.stdout.strip().splitlines()[0][3:] if dirty.stdout.strip() else _words(dirty)
        raise EpicRootRefused(
            f"the epic root in {h.worktree} has uncommitted changes ({first}): fr writes it "
            "only from the branch's tip. Discard them there (an epic is hand-edited with "
            "`fr epic edit` and `fr epic save`) and retry; nothing was written"
        )
    tip = fetch(h)
    head = _sha(h.worktree, "HEAD")
    if head == tip:
        return tip
    if (
        head is not None
        and _git(h.worktree, "merge-base", "--is-ancestor", head, tip).returncode == 0
    ):
        done = _git(h.worktree, "merge", "--ff-only", "--quiet", tip)
        if done.returncode != 0:
            raise EpicRootRefused(
                f"cannot bring {h.worktree} to the tip of `{h.branch}`: {_words(done)}; "
                "nothing was written"
            )
        return tip
    raise EpicRootRefused(
        f"the `{h.branch}` branch in {h.worktree} holds commits that are not on the remote: "
        "the epic root is shared, so fr writes it only on the remote's tip. Push them first "
        "(`fr push`), or drop them there, and retry; nothing was written"
    )


def _put_back(h: Home, base: str) -> None:
    """Take this attempt back: the branch to *base* (a commit made on it dropped), and the
    epic root to *base*'s bytes, files the attempt added removed. The epic root was clean
    at *base* (`_to_tip`), so nothing of anyone else's is lost."""
    if _sha(h.worktree, "HEAD") != base:
        _git(h.worktree, "reset", "--quiet", "--keep", base)
    rel = _rel(h)
    _git(h.worktree, "restore", "--quiet", "--source=HEAD", "--staged", "--worktree", "--", rel)
    _git(h.worktree, "clean", "-fdq", "--", rel)


def _commit(h: Home, files: Sequence[Path], message: str) -> str | None:
    """Commit exactly *files* (each below the epic root); the commit, or None when they
    change nothing."""
    top = h.epic_root.resolve()
    rels = []
    for f in files:
        path = Path(f).resolve()
        if not path.is_relative_to(top):
            raise EpicRootRefused(f"{f} is not below the epic root {h.epic_root}")
        rels.append(path.relative_to(h.worktree.resolve()).as_posix())
    if not rels:
        return None
    added = _git(h.worktree, "add", "--all", "--", *rels)
    if added.returncode != 0:
        raise EpicRootRefused(f"cannot stage the epic root's change: {_words(added)}")
    if not _git(h.worktree, "diff", "--cached", "--name-only", "--", *rels).stdout.strip():
        return None
    done = _git(h.worktree, "commit", "--quiet", "--no-verify", "-m", message, "--", *rels)
    if done.returncode != 0:
        raise EpicRootRefused(f"cannot commit the epic root's change: {_words(done)}")
    return _sha(h.worktree, "HEAD")


def _push(h: Home, head: str, base: str) -> bool:
    """Push *head* to the placement branch only while the remote still holds *base*;
    whether it landed (False: the remote moved). Any other refusal raises."""
    from fr.triage.gitseam import GitError, PushRefusedError, push_ref_cas

    try:
        landed = push_ref_cas(
            h.worktree, "origin", head, f"refs/heads/{h.branch}", expected_old=base
        )
    except (PushRefusedError, GitError) as e:
        raise EpicRootRefused(
            f"origin refused the push of the epic root's change to `{h.branch}` "
            f"({str(e).strip()}); nothing was written"
        ) from e
    if landed:
        _git(h.worktree, "update-ref", h.tracking, head)
    return landed


def commit_epic(repo_root: Path, build: Build, message: str, *, retry: bool) -> str | None:
    """Write the epic root through *build* and land it in one pushed commit (R3); the
    commit, or None when *build* changed nothing. *retry*: build again on the new tip
    when the remote moved, at most `ATTEMPTS` attempts in all. `EpicRootRefused` (or the
    refusal *build* raised) with nothing written otherwise."""
    from fr.placement.quiet import fr_worktree_lock

    h = home(repo_root)
    attempts = ATTEMPTS if retry else 1
    for _ in range(attempts):
        with fr_worktree_lock(h.worktree):
            base = _to_tip(h)
            try:
                written = list(build(h.epic_root))
                head = _commit(h, written, message)
            except BaseException:
                _put_back(h, base)
                raise
            if head is None:
                _put_back(h, base)
                return None
            try:
                if _push(h, head, base):
                    return head
            except BaseException:
                _put_back(h, base)
                raise
            _put_back(h, base)
            if fetch(h) == base:
                raise EpicRootRefused(
                    f"origin did not take the push to `{h.branch}`, and its tip did not "
                    "move; nothing was written"
                )
    tries = f"{attempts} attempts" if attempts > 1 else "1 attempt"
    raise EpicRootRefused(
        f"the `{h.branch}` branch moved under this write ({tries}: another writer pushed "
        "first); nothing was written. Run the command again"
    )


__all__ = ["ATTEMPTS", "Build", "EpicRootRefused", "Home", "commit_epic", "fetch", "home"]
