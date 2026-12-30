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
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import IsolationError, load_state

_FULL_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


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
    first recorded with), and its `fr-start` when given. The landings added."""
    wanted = [Landing(full_commit_id(ln.sha), ln.label) for ln in landings]
    if start is not None:
        full_commit_id(start)
    have = {ln.sha for ln in required(root, branch, run=run)}
    added: list[Landing] = []
    for landing in wanted:
        if landing.sha in have:
            continue
        value = f"{landing.sha} {landing.label}".rstrip()
        res = _git(run, root, "config", "--add", _key(branch, "fr-requires"), value)
        if res.returncode != 0:
            raise RequiresError(
                f"could not record {branch}'s landings: {_words('git config', res)}"
            )
        have.add(landing.sha)
        added.append(landing)
    if start is not None:
        res = _git(run, root, "config", _key(branch, "fr-start"), start)
        if res.returncode != 0:
            raise RequiresError(f"could not record {branch}'s start: {_words('git config', res)}")
    return tuple(added)


def _read_all(run: Runner, root: Path, branch: str, name: str) -> list[str]:
    """Every value of `branch.<branch>.<name>`; exit 1 is none, any other failure raises."""
    res = _git(run, root, "config", "--get-all", _key(branch, name))
    if res.returncode == 1:
        return []
    if res.returncode != 0:
        raise RequiresError(
            f"could not read {branch}'s record in {root}: {_words('git config', res)}"
        )
    return [ln for ln in (res.stdout or "").splitlines() if ln.strip()]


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


def refusal(problem: str, steps: Iterable[str]) -> RequiresError:
    """The one refusal of a start, for every caller (`up` in each mode, `fr run start`):
    what is wrong, that nothing changed, and how to recover."""
    return RequiresError(
        f"{problem}. Nothing was made, switched or changed. To recover: {'; '.join(steps)}; "
        "then run this again"
    )


def check(
    root: Path,
    branch: str,
    commit: str,
    where: str,
    landings: tuple[Landing, ...],
    *,
    existing: bool,
    run: Runner = subprocess_runner,
) -> None:
    """Refuse a start of *branch* at *commit* (found at *where*) that lacks one of
    *landings*; *existing* says the branch or its workspace is already there."""
    if not landings:
        return
    gaps = missing(root, commit, landings, run=run)
    if not gaps:
        return
    lacks = "; ".join(f"{_named(m.landing)} ({m.why})" for m in gaps)
    steps: list[str] = []
    if any(m.why == "absent" for m in gaps):
        steps.append("`git fetch origin` brings a commit the clone lacks")
    if any(m.shallow for m in gaps):
        steps.append("`git fetch --unshallow` gives this shallow clone the history to answer")
    if existing:
        steps.append(
            f"merge the default branch from origin into {branch} in its workspace, or delete "
            f"the branch when it holds nothing to keep (`git branch -D {branch}`, which drops "
            "its record too)"
        )
    else:
        steps.append(
            "fetch origin once its default branch holds them, or give --base a commit that does"
        )
    raise refusal(
        f"{branch} would start at {where} ({commit[:12]}), which lacks a landing recorded for "
        f"the branch: {lacks}",
        steps,
    )


def local_head_refusal(branch: str, landings: tuple[Landing, ...], reason: str) -> RequiresError:
    """The refusal of a new branch with recorded landings that would start at local
    HEAD because origin's default branch could not be had (*reason*)."""
    return refusal(
        f"{branch} requires {', '.join(_named(ln) for ln in landings)}, and fr will not start "
        f"{branch} from local HEAD: {reason}",
        ["retry once origin answers, or give --base a commit that holds them"],
    )


def check_checkout(
    root: Path, branch: str, checkout: Path, *, run: Runner = subprocess_runner
) -> None:
    """Refuse the existing *checkout* of *branch* when its HEAD lacks a landing recorded
    for the branch; without a record nothing is read beyond the record."""
    landings = required(root, branch, run=run)
    if landings:
        head = head_of(checkout, run=run)
        check(root, branch, head, f"its workspace {checkout}", landings, existing=True, run=run)
