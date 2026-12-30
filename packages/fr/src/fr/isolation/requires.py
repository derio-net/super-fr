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
from fr.isolation.types import IsolationError, load_state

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


def rerun(branch: str, landings: Iterable[Landing]) -> str:
    """The `up` a recovery ends with: it carries every recorded landing, so a recovery that
    deletes the branch (and its record with it) cannot start the branch without them."""
    flags = " ".join(f"--requires {ln.sha}" for ln in landings)
    return f"fr isolation up --branch {shlex.quote(branch)} {flags}"


def refusal(
    root: Path,
    branch: str,
    problem: str,
    ways: Iterable[str],
    landings: tuple[Landing, ...],
    suspects: Iterable[Landing],
    first: Iterable[str] = (),
) -> RequiresError:
    """The one refusal of a start, for every caller (`up` in each mode, `fr run start`):
    what is wrong, what it left alone, that the record stays, the ways out (each ending in
    its rerun) and how a landing recorded by mistake comes out alone."""
    r, key = shlex.quote(str(root)), shlex.quote(f"branch.{branch}.fr-requires")
    unset = " or ".join(
        f"`git -C {r} config --local --unset-all {key} {shlex.quote('^' + ln.sha)}` ({_named(ln)})"
        for ln in suspects
    )
    before = "".join(f"first {step}; then " for step in first)
    return RequiresError(
        f"{problem}. No branch or worktree was made or switched and no file changed. The "
        f"record of {branch}'s landings stays in the clone's git config, so every later "
        f"`fr isolation up` and `fr run start` of {branch} checks it. To recover: {before}"
        f"{'; or '.join(ways)}. A landing recorded by mistake comes out alone with {unset}"
    )


def _origin_note(
    root: Path, branch: str, landings: tuple[Landing, ...], run: Runner
) -> tuple[bool, str]:
    """Whether deleting the local branch is a way out, and what `up` then checks out: a
    stale `origin/<branch>` makes the rerun refuse again, so a delete is not offered."""
    remote = commit_at(root, f"refs/remotes/origin/{branch}", run=run)
    if remote is None:
        return True, ""
    if missing(root, remote, landings, run=run):
        return False, (
            f" (a delete is no way out: origin/{branch} ({remote[:12]}) lacks them too, and "
            "`up` would check it out)"
        )
    return True, f" (`up` then checks out origin/{branch} ({remote[:12]}), which holds them)"


def _scratch_merge(root: str, add: str, shas: str) -> str:
    return (
        f'`t="$(mktemp -d)/m" && git -C {root} worktree add {add} && git -C "$t" merge '
        f'--no-edit {shas} && git -C {root} worktree remove "$t"`'
    )


def _ways(
    root: Path,
    branch: str,
    kind: StartKind,
    shas: str,
    landings: tuple[Landing, ...],
    checkout: Path | None,
    run: Runner,
) -> list[str]:
    """Ways out that work where the start was found; none rewrites origin, and each one
    that discards work says so."""
    r, b, again = shlex.quote(str(root)), shlex.quote(branch), f"`{rerun(branch, landings)}`"
    if kind == "new":
        return [
            f"wait until origin's default branch holds them, then run {again}",
            f"start from a commit that holds them: `{rerun(branch, landings)} --base <commit>`",
        ]
    if kind == "remote":
        origin = shlex.quote(f"origin/{branch}")
        add = f'-b {b} "$t" {origin}'
        return [
            f"make the local branch from origin/{branch} with them merged, which leaves origin "
            f"as it is: {_scratch_merge(r, add, shas)}, then run {again}"
        ]
    if kind == "external":
        head = _git(run, root, "rev-parse", "--abbrev-ref", "HEAD")
        if (head.stdout or "").strip() == branch:
            merge = f"merge them into the checkout: `git -C {r} merge --no-edit {shas}`"
        elif commit_at(root, f"refs/heads/{branch}", run=run) is not None:
            merge = (
                f"switch to the branch and merge them: `git -C {r} switch {b} && "
                f"git -C {r} merge --no-edit {shas}`"
            )
        else:
            merge = (
                "merge them on a detached HEAD, which moves no branch: "
                f"`git -C {r} switch --detach && git -C {r} merge --no-edit {shas}`"
            )
        return [f"{merge}, then run {again}"]
    deletable, note = _origin_note(root, branch, landings, run)
    if kind == "workspace":
        ways = [
            f"merge them in its workspace: `git -C {shlex.quote(str(checkout))} merge "
            f"--no-edit {shas}`, then run {again}"
        ]
        delete = (
            "when the branch holds nothing to keep, take its workspace down, then delete the "
            f"branch, which discards its commits: `fr isolation down --branch {b}`, then "
            f"`git -C {r} branch -D {b}`, then run {again}{note}"
        )
    else:
        add = f'"$t" {b}'
        ways = [
            "merge them into the branch through a scratch worktree, removed after: "
            f"{_scratch_merge(r, add, shas)}, then run {again}"
        ]
        delete = (
            "when the branch holds nothing to keep, delete it, which discards its commits: "
            f"`git -C {r} branch -D {b}`, then run {again}{note}"
        )
    return [*ways, delete] if deletable else [f"{ways[0]}{note}"]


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
    r = shlex.quote(str(root))
    first = []
    if any(m.why == "absent" for m in gaps):
        first.append(f"`git -C {r} fetch origin`, which brings a commit the clone lacks")
    if any(m.shallow for m in gaps):
        first.append(f"`git -C {r} fetch --unshallow`, so this shallow clone can answer")
    shas = " ".join(m.landing.sha for m in gaps)
    raise refusal(
        root,
        branch,
        f"{branch} would start at {where} ({commit[:12]}), which lacks a landing recorded for "
        "the branch: " + "; ".join(f"{_named(m.landing)} ({m.why})" for m in gaps),
        _ways(root, branch, kind, shas, landings, checkout, run),
        landings,
        [m.landing for m in gaps],
        first,
    )


def local_head_refusal(
    root: Path, branch: str, landings: tuple[Landing, ...], reason: str
) -> RequiresError:
    """The refusal of a new branch with recorded landings that would start at local
    HEAD because origin's default branch could not be had (*reason*)."""
    return refusal(
        root,
        branch,
        f"{branch} requires {', '.join(_named(ln) for ln in landings)}, and fr will not start "
        f"{branch} from local HEAD: {reason}",
        [
            f"retry once origin answers: `{rerun(branch, landings)}`",
            f"start from a commit that holds them: `{rerun(branch, landings)} --base <commit>`",
        ],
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
