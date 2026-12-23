"""The fetch before a listing: remote-tracking refs move and nothing else does (spec
2026-12-batch-ready-tickets R8, R10). The one place the command and `RunSource` refresh from."""

from __future__ import annotations

import shlex
import subprocess
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.git import GitUnavailableError, git_answer
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.isolation.types import IsolationState
    from fr.placement.stealth import StealthRef

NETWORK_SECONDS = 300.0
"""A first fetch of a large repository takes longer than a local git answer may."""
_ORIGIN = "refs/remotes/origin/"


class FetchError(SettingsError):
    """The origin could not be fetched."""


@dataclass(frozen=True)
class Refreshed:
    """What one refresh found, for the listing that follows it."""

    branches: frozenset[str] | None = None
    """The origin's branches; None when they were not asked for, or there is no origin."""
    unfetched: Mapping[str, str] = field(default_factory=dict)
    """The branch of each stealth workspace whose tracking repo did not answer -> why."""
    blocked: Mapping[str, str] = field(default_factory=dict)
    """Each branch of the origin that a stale remote-tracking ref keeps out -> what to do."""
    tips: tuple[tuple[Path, str], ...] = ()
    """Each configuration branch as this read wants it, fetched or not to be: the checkout and
    the ref (`fr.config.protection.settled`)."""


def main_checkout(root: Path) -> Path:
    """The main checkout of the repository *root* is a checkout of."""
    found = git_answer(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    common = Path(found.stdout.strip())
    if found.returncode or not common.is_dir():
        raise SettingsError(f"{root} is no git checkout")
    return common.parent if common.name == ".git" else common


def refresh(root: Path, *, fetch: bool = True) -> Refreshed:
    """Fetch every branch of the origin and the branches of each stealth workspace's tracking
    repo, or with *fetch* off start no network process. The listing that is given the answer
    fetches none of the configuration branches named in it again. `FetchError` when the origin
    does not answer."""
    from fr.config.space import CONFIG_BRANCH

    main = main_checkout(root)
    branches, blocked = _origin(main) if fetch else (None, {})
    unfetched, tips = _tracking(main, fetch=fetch)
    if not fetch or CONFIG_BRANCH in (branches or frozenset()) - blocked.keys():
        tips.append((main, f"{_ORIGIN}{CONFIG_BRANCH}"))
    return Refreshed(branches, unfetched, blocked, tuple(tips))


def records(main: Path) -> tuple[list[IsolationState], list[str]]:
    """Every workspace record of the repository, and the file of each this fr cannot read."""
    from fr.isolation.types import IsolationState, state_dir

    states, unread = [], []
    for record in sorted(state_dir(main).glob("*.json")):
        try:
            states.append(IsolationState.model_validate_json(record.read_text()))
        except OSError, ValueError:
            unread.append(record.name)
    return states, unread


def tracking_of(state: IsolationState) -> tuple[StealthRef, Path, Path] | None:
    """The tracking branch a record names, this host's clone of it and that of its
    configuration, there or not; None when it names none. `SettingsError` when what it names
    is no tracking branch."""
    from fr.config.space import stealth_checkout
    from fr.placement import stealth

    if not state.tracking:
        return None
    ref = stealth.parse_ref(state.tracking)
    clone = stealth.worktree_path(state.worktree, ref)
    return ref, clone, stealth_checkout(state.worktree, clone)


def _origin(main: Path) -> tuple[frozenset[str] | None, dict[str, str]]:
    if git_answer(main, "remote", "get-url", "origin").returncode:
        return None, {}
    listed = _network(main, "ls-remote", "--heads", "origin")
    branches = frozenset(
        line.split("\t", 1)[1].removeprefix("refs/heads/")
        for line in listed.splitlines()
        if "\t" in line
    )
    blocked = _blocked(main, branches)
    if wanted := sorted(branches - blocked.keys()):
        _network(main, *_FETCH, "origin", *(_spec(b) for b in wanted))
    return branches, blocked


_FETCH = ("fetch", "-q", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules")


def _spec(branch: str) -> str:
    """Forced: a rewritten branch is no failure."""
    return f"+refs/heads/{branch}:{_ORIGIN}{branch}"


def _network(where: Path, *args: str) -> str:
    try:
        done = git_answer(where, *args, timeout=NETWORK_SECONDS)
    except GitUnavailableError as exc:
        raise FetchError(f"the origin did not answer: {exc}") from exc
    if done.returncode:
        raise FetchError(f"the origin did not answer: {_said(done)}")
    return done.stdout


def _said(done: subprocess.CompletedProcess[str]) -> str:
    return done.stderr.strip() or f"git exit {done.returncode}"


def _blocked(main: Path, branches: Iterable[str]) -> dict[str, str]:
    """git keeps no ref `topic` beside `topic/x`, and nothing is pruned here: each branch that
    the ref of a branch gone from the origin keeps out, with the command that removes it."""
    known = git_answer(main, "for-each-ref", "--format=%(refname)", _ORIGIN).stdout.split()
    branches = set(branches)
    stale = {ref.removeprefix(_ORIGIN) for ref in known} - branches
    out = {}
    for branch in branches:
        above = {branch[:i] for i, char in enumerate(branch) if char == "/"}
        if found := sorted(s for s in stale if s in above or s.startswith(f"{branch}/")):
            remove = " && ".join(
                f"git update-ref -d {shlex.quote(f'{_ORIGIN}{ref}')}" for ref in found
            )
            out[branch] = (
                f"cannot be fetched beside {', '.join(found)}, gone from the origin; "
                f"remove its ref: `{remove}`"
            )
    return out


def _tracking(main: Path, *, fetch: bool) -> tuple[dict[str, str], list[tuple[Path, str]]]:
    """The tracking branch of each stealth workspace, and its configuration branch, where a
    clone of it is here: why each workspace's could not be fetched, and the configuration refs
    that need no other fetch. A record or a workspace that cannot be read is the listing's to
    name (`fr.run.ready.host`)."""
    from fr.config.space import CONFIG_SUFFIX

    failed: dict[str, str] = {}
    answers: dict[tuple[Path, str], str | None] = {}
    tips: list[tuple[Path, str]] = []
    for state in records(main)[0]:
        if state.placement != paths.STEALTH or state.acts_for or not state.worktree.is_dir():
            continue
        try:
            found = tracking_of(state)
        except SettingsError, OSError:
            continue
        if found is None:
            continue
        ref, clone, config = found
        for repo, branch in ((clone, ref.branch), (config, f"{ref.branch}{CONFIG_SUFFIX}")):
            if not (repo / ".git").exists():
                continue
            if (repo, branch) not in answers:
                why = answers[repo, branch] = _fetched(repo, branch) if fetch else None
                if repo == config and why is None:
                    tips.append((repo, f"{_ORIGIN}{branch}"))
            if why := answers[repo, branch]:
                failed.setdefault(state.branch, f"its tracking repo did not answer: {why}")
    return failed, tips


def _fetched(repo: Path, branch: str) -> str | None:
    """Why *branch* could not be fetched into *repo*, or None."""
    try:
        done = git_answer(repo, *_FETCH, "origin", _spec(branch), timeout=NETWORK_SECONDS)
    except (GitUnavailableError, OSError) as exc:
        return str(exc)
    return _said(done) if done.returncode else None
