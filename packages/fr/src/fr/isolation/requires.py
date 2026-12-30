"""The landings a branch requires (spec 2026-12-batch-prerequisite-ancestry R7, R8, R15).

A **landing** is the commit a prerequisite's merged pull request put on the default
branch. The landings a branch requires are kept in the clone's git configuration, one
value per landing: `branch.<branch>.fr-requires = <full sha> <label>`, the label being
the prerequisite's batch id. Every worktree of the clone reads it, a devcontainer sees it
through the mounted git directory, and git drops it with the branch.
`branch.<branch>.fr-start` holds the commit the driver made the branch at.

The triage driver writes the record; `fr isolation up` and `fr run start` read it and
refuse a checkout that lacks a landing. A branch with no record is never refused here.
This module imports nothing of `fr.triage`, `fr.commands` or `typer`.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import IsolationError, default_worktree_path, load_state

_FULL_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")

StartKind = Literal["workspace", "local", "remote", "new", "external"]
"""Where a refused start was found: an existing workspace, a local branch with none, a
branch only on origin, a new branch, or an external checkout (which ignores `--base`)."""


class RequiresError(IsolationError):
    """A record that cannot be written or read, or a checkout that lacks a landing."""


@dataclass(frozen=True)
class Landing:
    sha: str
    label: str


@dataclass(frozen=True)
class Start:
    """The commit a branch's checkout starts from, and where it was found: the
    workspace's path, the local branch's name, or `origin/<branch>`."""

    sha: str
    kind: Literal["workspace", "local", "remote"]
    where: str


@dataclass(frozen=True)
class Missing:
    """A landing the commit does not contain. `why` is `absent` (not in the clone),
    `not contained`, or git's own words; `shallow` says a shallow clone answered."""

    landing: Landing
    why: str
    shallow: bool


def _key(branch: str, name: str) -> str:
    return f"branch.{branch}.{name}"


def _words(what: str, result: subprocess.CompletedProcess[str]) -> str:
    lines = [ln for ln in (result.stderr or "").splitlines() if ln.strip()]
    head = f"{what} exited {result.returncode}"
    return f"{head}: {lines[-1].strip()}" if lines else head


def full_commit_id(value: str) -> str:
    """*value*, when it is a full commit id; otherwise a RequiresError."""
    if not _FULL_ID.fullmatch(value):
        raise RequiresError(f"{value!r} is not a full commit id (40 or 64 lowercase hex digits)")
    return value


def _git(run: Runner, root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return run(["git", *args], cwd=root)


def record(
    root: Path,
    branch: str,
    landings: Iterable[Landing],
    start: str | None = None,
    *,
    run: Runner = subprocess_runner,
) -> tuple[Landing, ...]:
    """Add to *branch*'s record the landings not there yet (each keeps the label it was
    first recorded with), and its `fr-start` when given. The landings added. Every value
    and the branch name are checked before anything is written."""
    wanted = [Landing(full_commit_id(ln.sha), ln.label) for ln in landings]
    if start is not None:
        full_commit_id(start)
    named = _git(run, root, "check-ref-format", "--branch", branch)
    if named.returncode != 0:
        raise RequiresError(
            f"{branch!r} is not a valid branch name: {_words('git check-ref-format', named)}"
        )
    have = {ln.sha for ln in required(root, branch, run=run)}
    added: list[Landing] = []
    for landing in wanted:
        if landing.sha in have:
            continue
        value = f"{landing.sha} {landing.label}".rstrip()
        res = _git(run, root, "config", "--local", "--add", _key(branch, "fr-requires"), value)
        if res.returncode != 0:
            raise RequiresError(
                f"could not record {branch}'s landings: {_words('git config', res)}"
            )
        have.add(landing.sha)
        added.append(landing)
    if start is not None:
        res = _git(run, root, "config", "--local", _key(branch, "fr-start"), start)
        if res.returncode != 0:
            raise RequiresError(f"could not record {branch}'s start: {_words('git config', res)}")
    return tuple(added)


def _read_all(run: Runner, root: Path, branch: str, name: str) -> list[str]:
    """Every value of `branch.<branch>.<name>` in the clone's own configuration; exit 1 is
    none. `--local` makes a repository git will not read (dubious ownership) or none at
    all exit 128, which raises, never "no record"."""
    res = _git(run, root, "config", "--local", "--get-all", _key(branch, name))
    if res.returncode == 1:
        return []
    if res.returncode != 0:
        raise RequiresError(
            f"could not read {branch}'s record in {root}: {_words('git config', res)}"
        )
    return (res.stdout or "").splitlines()  # an empty value stays, and is refused


def required(root: Path, branch: str, *, run: Runner = subprocess_runner) -> tuple[Landing, ...]:
    """The landings recorded for *branch*, in the order they were recorded."""
    out: list[Landing] = []
    for value in _read_all(run, root, branch, "fr-requires"):
        sha, _, label = value.strip().partition(" ")
        if not _FULL_ID.fullmatch(sha):
            raise RequiresError(
                f"{_key(branch, 'fr-requires')} holds {value.strip()!r}, whose first word is "
                "not a full commit id"
            )
        out.append(Landing(sha, label.strip()))
    return tuple(out)


def fr_start(root: Path, branch: str, *, run: Runner = subprocess_runner) -> str | None:
    """The commit the driver made *branch* at (`fr-start`), or None."""
    values = _read_all(run, root, branch, "fr-start")
    return values[-1].strip() if values else None


def forget_start(root: Path, branch: str, *, run: Runner = subprocess_runner) -> str | None:
    """Drop *branch*'s `fr-start` once its first worktree is made: from then on it is the
    branch's own, whose preserved records a later `up` restores. Why it failed, or None."""
    res = _git(run, root, "config", "--local", "--unset-all", _key(branch, "fr-start"))
    return None if res.returncode in (0, 5) else _words("git config", res)


def commit_at(root: Path, ref: str, *, run: Runner = subprocess_runner) -> str | None:
    """The commit *ref* names in *root*, None when it names none; a git failure raises."""
    res = _git(run, root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    sha = (res.stdout or "").strip()
    if res.returncode == 0 and sha:
        return sha
    if res.returncode == 1 and not (res.stderr or "").strip():
        return None
    raise RequiresError(f"could not read {ref} in {root}: {_words('git rev-parse', res)}")


def head_of(path: Path, *, run: Runner = subprocess_runner) -> str:
    """The commit the checkout at *path* is at; anything else raises."""
    sha = commit_at(path, "HEAD", run=run)
    if sha is None:
        raise RequiresError(f"the checkout at {path} has no commit at HEAD")
    return sha


def start_of(root: Path, branch: str, *, run: Runner = subprocess_runner) -> Start | None:
    """The start of *branch*: its workspace's HEAD, else its local branch, else
    `origin/<branch>`; None when none exists. What cannot be read raises."""
    try:
        state = load_state(root, branch)
    except (OSError, ValueError) as e:
        raise RequiresError(f"could not read the workspace record of {branch}: {e}") from e
    if state is not None and Path(state.worktree).is_dir():
        return Start(head_of(Path(state.worktree), run=run), "workspace", str(state.worktree))
    local = commit_at(root, f"refs/heads/{branch}", run=run)
    if local is not None:
        return Start(local, "local", branch)
    remote = commit_at(root, f"refs/remotes/origin/{branch}", run=run)
    if remote is not None:
        return Start(remote, "remote", f"origin/{branch}")
    return None


def missing(
    root: Path, commit: str, landings: Iterable[Landing], *, run: Runner = subprocess_runner
) -> tuple[Missing, ...]:
    """Each landing *commit* does not contain. Only exit 0 of `merge-base
    --is-ancestor` is a yes; a landing not in the clone is `absent`."""
    found: list[tuple[Landing, str]] = []
    for landing in landings:
        present = _git(run, root, "cat-file", "-e", landing.sha)
        if present.returncode == 1 and not (present.stderr or "").strip():
            found.append((landing, "absent"))
            continue
        if present.returncode != 0:
            found.append((landing, _words("git cat-file", present)))
            continue
        res = _git(run, root, "merge-base", "--is-ancestor", landing.sha, commit)
        if res.returncode == 0:
            continue
        found.append(
            (landing, "not contained" if res.returncode == 1 else _words("git merge-base", res))
        )
    if not found:
        return ()
    probe = _git(run, root, "rev-parse", "--is-shallow-repository")
    shallow = probe.returncode == 0 and (probe.stdout or "").strip() == "true"
    return tuple(Missing(landing, why, shallow) for landing, why in found)


def _named(landing: Landing) -> str:
    return f"{landing.label} {landing.sha}" if landing.label else landing.sha


class StartRefusedError(RequiresError):
    """A start refused for a landing it lacks, with the way out. One wording for every
    caller: `str()` is the text `fr isolation up` prints, `text("run")` the one `fr run
    start` prints. Each step is one command or one action; the last is to run the same
    command again, so every option it had (`--stealth`, `--repo`, `--profile`) stays."""

    def __init__(
        self,
        root: Path,
        branch: str,
        problem: str,
        steps: Iterable[str],
        landings: tuple[Landing, ...],
        suspects: Iterable[Landing],
    ) -> None:
        self.root, self.branch, self.problem = root, branch, problem
        self.steps, self.landings, self.suspects = tuple(steps), landings, tuple(suspects)
        super().__init__(self.text("up"))

    def text(self, command: Literal["up", "run"]) -> str:
        b = self.branch
        if command == "up":
            flags = " ".join(f"--requires {ln.sha}" for ln in self.landings)
            last = f"run the same `fr isolation up` again with `{flags}` added"
            base = "Or give `--base` a commit that holds them, the same way"
        else:  # the record stays in this clone, so the same command checks it again
            last = "run the same `fr run start` again"
            base = (
                "Or first run `fr isolation up` with this command's `--branch` and options "
                "(such as `--stealth`) and `--base` naming a commit that holds them"
            )
        steps = [*self.steps, last]
        numbered = " ".join(f"{i}. {step}." for i, step in enumerate(steps, 1))
        r, key = shlex.quote(str(self.root)), shlex.quote(f"branch.{b}.fr-requires")
        unset = " or ".join(
            f"`git -C {r} config --local --unset-all {key} {shlex.quote('^' + ln.sha)}` "
            f"({_named(ln)})"
            for ln in self.suspects
        )
        offer_base = any(_WAIT in s for s in self.steps)
        return (
            f"{self.problem}. No branch or worktree was made or switched and no file changed. "
            f"The record of {b}'s landings stays in this clone's git config, so every later "
            f"`fr isolation up` and `fr run start` of {b} here checks it. To recover: "
            f"{numbered}{f' {base}.' if offer_base else ''} A landing recorded by mistake "
            f"comes out alone with {unset}"
        )


_WAIT = "wait until origin's default branch holds them"


def _origin_default(root: Path, run: Runner) -> tuple[list[str], str]:
    """The steps that make `origin/HEAD` name origin's default branch, and the ref to
    merge: none and `origin/<default>` when the clone already knows it."""
    res = _git(run, root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    name = (res.stdout or "").strip()
    if res.returncode == 0 and name:
        return [], name
    return [f"`git -C {shlex.quote(str(root))} remote set-head origin --auto`"], "origin/HEAD"


def _steps(
    root: Path,
    branch: str,
    kind: StartKind,
    gaps: tuple[Missing, ...],
    run: Runner,
    checkout: Path | None,
) -> list[str]:
    """One way out where the start was found: origin's default branch merged into the
    branch. Nothing is deleted and origin is never written."""
    r, b = shlex.quote(str(root)), shlex.quote(branch)
    shallow = any(m.shallow for m in gaps)
    fetch = f"`git -C {r} fetch{' --unshallow' if shallow else ''} origin`"
    if kind == "new":
        return [_WAIT]
    if kind == "external":
        shas = " ".join(m.landing.sha for m in gaps)
        head = _git(run, root, "rev-parse", "--abbrev-ref", "HEAD")
        if (head.stdout or "").strip() == branch:
            move = []
        elif commit_at(root, f"refs/heads/{branch}", run=run) is not None:
            move = [f"`git -C {r} switch {b}`"]
        else:  # the branch is made from HEAD: merge on a detached HEAD, moving no branch
            move = [f"`git -C {r} switch --detach`"]
        first = [fetch] if shallow or any(m.why == "absent" for m in gaps) else []
        return [*first, *move, f"`git -C {r} merge --no-edit {shas}`"]
    set_head, ref = _origin_default(root, run)
    if kind == "workspace":
        w = shlex.quote(str(checkout))
        return [fetch, *set_head, _merge(w, ref)]
    scratch = default_worktree_path(root, branch)
    p = shlex.quote(str(scratch.with_name(f"{scratch.name}--merge")))
    add = (
        f"`git -C {r} worktree add {p} {b}`"
        if kind == "local"
        else f"`git -C {r} worktree add -b {b} {p} {shlex.quote(f'origin/{branch}')}`"
    )
    return [fetch, *set_head, add, _merge(p, ref), f"`git -C {r} worktree remove {p}`"]


def _merge(where: str, ref: str) -> str:
    return (
        f"`git -C {where} merge --no-edit {ref}`; if it stops on a conflict, resolve it in "
        f"{where} and `git -C {where} commit --no-edit`"
    )


def check(
    root: Path,
    branch: str,
    commit: str,
    where: str,
    landings: tuple[Landing, ...],
    *,
    kind: StartKind,
    checkout: Path | None = None,
    run: Runner = subprocess_runner,
) -> None:
    """Refuse a start of *branch* at *commit* (found at *where*, a start of *kind*; an
    existing workspace's or external checkout's path is *checkout*) that lacks one of
    *landings*."""
    if not landings:
        return
    gaps = missing(root, commit, landings, run=run)
    if not gaps:
        return
    raise StartRefusedError(
        root,
        branch,
        f"{branch} would start at {where} ({commit[:12]}), which lacks a landing recorded for "
        "the branch: " + "; ".join(f"{_named(m.landing)} ({m.why})" for m in gaps),
        _steps(root, branch, kind, gaps, run, checkout),
        landings,
        [m.landing for m in gaps],
    )


def local_head_refusal(
    root: Path, branch: str, landings: tuple[Landing, ...], reason: str
) -> StartRefusedError:
    """The refusal of a new branch with recorded landings that would start at local
    HEAD because origin's default branch could not be had (*reason*)."""
    return StartRefusedError(
        root,
        branch,
        f"{branch} requires {', '.join(_named(ln) for ln in landings)}, and fr will not start "
        f"{branch} from local HEAD: {reason}",
        [f"make origin's default branch reachable ({reason}), then {_WAIT}"],
        landings,
        landings,
    )


def check_checkout(
    root: Path,
    branch: str,
    checkout: Path,
    *,
    kind: StartKind = "workspace",
    run: Runner = subprocess_runner,
) -> None:
    """Refuse the existing *checkout* of *branch* (a workspace, or an external checkout)
    when its HEAD lacks a landing recorded for the branch; without a record nothing is
    read beyond the record."""
    landings = required(root, branch, run=run)
    if landings:
        head = head_of(checkout, run=run)
        where = f"its workspace {checkout}" if kind == "workspace" else f"HEAD of {checkout}"
        check(root, branch, head, where, landings, kind=kind, checkout=checkout, run=run)
