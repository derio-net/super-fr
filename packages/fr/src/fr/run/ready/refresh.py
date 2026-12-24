"""The fetch before a listing: remote-tracking refs move and nothing else does (spec
2026-12-batch-ready-tickets R8, R10). The one place the command and `RunSource` refresh from."""

from __future__ import annotations

import re
import shlex
import subprocess
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.artifacts.paths import _common_dir
from fr.git import GitUnavailableError, git_answer
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.isolation.types import IsolationState
    from fr.placement.stealth import StealthRef

NETWORK_SECONDS = 300.0
"""A first fetch of a large repository takes longer than a local git answer may."""
_ORIGIN = "refs/remotes/origin/"
NOT_HELD = (
    "does not hold the commit the origin reported: it moved meanwhile (run the command again), or "
    "this host's disk cannot tell its name from another branch's (rename one of them)"
)
"""A ref another push, or another name for the same file, has moved is read by nobody."""


class FetchError(SettingsError):
    """The origin could not be fetched."""


@dataclass(frozen=True)
class Refreshed:
    """What one refresh found, for the listing that follows it."""

    reported: Mapping[str, str] | None = None
    """The origin's branches -> the commit it reported; None when they were not asked for, or
    there is no origin."""
    unfetched: Mapping[str, str] = field(default_factory=dict)
    """The branch of each stealth workspace whose tracking repo did not answer -> why."""
    blocked: Mapping[str, str] = field(default_factory=dict)
    """Each branch of the origin whose remote-tracking ref does not hold what the origin
    reported -> why, and what to do. It is read from no ref."""
    tips: tuple[tuple[Path, str], ...] = ()
    """Each configuration branch as this read wants it, fetched or not to be: the checkout and
    the ref (`fr.config.protection.settled`). One that was fetched holds exactly what the origin
    reported."""

    @cached_property
    def branches(self) -> frozenset[str] | None:
        return None if self.reported is None else frozenset(self.reported)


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
    reported, blocked = _origin(main) if fetch else (None, {})
    unfetched, tips = _tracking(main, fetch=fetch)
    if not fetch or CONFIG_BRANCH in (reported or {}).keys() - blocked.keys():
        tips.append((main, f"{_ORIGIN}{CONFIG_BRANCH}"))
    return Refreshed(reported, unfetched, blocked, tuple(tips))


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


def _origin(main: Path) -> tuple[dict[str, str] | None, dict[str, str]]:
    """Each branch of the origin -> its commit there, fetched; and each this host does not hold
    so -> why. Whoever can push names them: one that would move or stand for another ref is
    never fetched."""
    if git_answer(main, "remote", "get-url", "origin").returncode:
        return None, {}
    listed = _network(main, "ls-remote", "--heads", "origin").stdout
    reported, blocked = {}, {}
    for line in listed.split("\n"):
        sha, _, ref = line.partition("\t")
        if not ref:
            continue
        branch = ref.removeprefix("refs/heads/")
        if (why := _no_branch(branch)) is not None:
            blocked[branch] = why
        else:
            reported[branch] = sha
    by_name = _read_by_name(main)
    held, symbolic = _held(main)
    blocked |= _like_anothers(main, reported, by_name)
    # a name with a twin is blocked first: to put its ref back would overwrite the twin's
    for name, sha in _hidden(main, held, reported.keys() - blocked.keys()).items():
        # a fetch compares with what git lists, so it would leave the other commit there
        git_answer(main, "update-ref", f"{_ORIGIN}{name}", held[name], sha)
    live = reported.keys() - blocked.keys()
    moved = [b for b in reported if b in live and held.get(b) != reported[b]]
    blocked |= _blocked(held.keys() - live, moved, _key(main))
    store = _common_dir(main) or main
    for branch in moved:
        if branch in symbolic or _is_symbolic(store / f"{_ORIGIN}{branch}"):
            blocked[branch] = "is not fetched: here its remote-tracking ref is a symbolic one"
    said = ""
    if wanted := [b for b in moved if b not in blocked]:
        said = _fetch(main, wanted)
        held, _ = _held(main)
    held |= dict.fromkeys(_hidden(main, held, reported.keys() - blocked.keys()), "")
    # beside `Feat/x`, a disk that ignores case keeps `feat/y` as `Feat/y`: listed so, and read
    # by its own name all the same
    unlisted = _by_name(main, [b for b in reported if b not in blocked and b not in held])
    held |= {branch: sha for branch, sha in unlisted.items() if sha == reported[branch]}
    blocked |= {
        b: _unheld(main, said, f"{_ORIGIN}{b}")
        for b in reported
        if b not in blocked and held.get(b) != reported[b]
    }
    return reported, blocked


def _unheld(repo: Path, fetch: str, ref: str) -> str:
    """Why *ref* of *repo* does not hold what the origin reported after a fetch said *fetch*: a lock
    a killed git left, which git itself does not name, else git's own words about that ref."""
    store = _common_dir(repo) or repo
    locks = [lock for lock in (f"{ref}.lock", "packed-refs.lock") if (store / lock).exists()]
    named = re.compile(rf"{re.escape(ref)}(?![\w./-])")
    said = [line.strip() for line in fetch.split("\n") if named.search(line)]
    if locks:
        why = f"its git directory holds {' and '.join(locks)}; remove it if no git runs there"
    elif said:
        why = f"git could not store it: {'; '.join(said)}"
    else:
        return NOT_HELD
    return (
        f"does not hold the commit the origin reported: {why}, or pass --no-fetch to read what "
        "was last fetched"
    )


_FETCH = (
    "fetch", "-q", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules", "--refmap=",
)  # fmt: skip
"""`--refmap=`: the refs the refspec names move, and none the clone's own configuration adds."""


def _fetch(main: Path, branches: list[str]) -> str:
    """Fetch *branches* and give what git said. It stops at some refs it cannot store and leaves
    the rest: then each half is fetched alone, so one ref keeps no other out."""
    specs = "".join(f"{_spec(b)}\n" for b in branches)
    done = _network(main, *_FETCH, "--stdin", "origin", stdin=specs, partly=True)
    if done.returncode in (0, 1) or len(branches) == 1:
        return done.stderr
    half = len(branches) // 2
    return _fetch(main, branches[:half]) + _fetch(main, branches[half:])


def _spec(branch: str) -> str:
    """Forced: a rewritten branch is no failure."""
    return f"+refs/heads/{branch}:{_ORIGIN}{branch}"


def _network(
    where: Path, *args: str, stdin: str | None = None, partly: bool = False
) -> subprocess.CompletedProcess[str]:
    """One network command. *partly*: exit 1, or a failure that names a remote-tracking ref, is
    git's word for refs it could not store: an answer, and the caller looks at each."""
    try:
        done = git_answer(
            where, *args, timeout=NETWORK_SECONDS, stdin=stdin, errors="surrogateescape"
        )
    except (GitUnavailableError, OSError) as exc:
        raise FetchError(f"the origin did not answer: {exc}") from exc
    if done.returncode and not (partly and (done.returncode == 1 or _ORIGIN in done.stderr)):
        said = done.stderr.strip() or f"git exit {done.returncode}"
        raise FetchError(f"the origin did not answer: {said}")
    return done


def _read_by_name(main: Path) -> tuple[str, ...]:
    """The branches of the origin every listing rests on: `fr`, `fr-config` and the default one."""
    from fr.config.space import CONFIG_BRANCH
    from fr.placement.merged import default_ref

    default = (default_ref(main)[0] or "").removeprefix(_ORIGIN)
    return tuple(filter(None, ("fr", CONFIG_BRANCH, default)))


def _held(repo: Path) -> tuple[dict[str, str], set[str]]:
    """Each remote-tracking branch of *repo* -> its commit, and the names of the symbolic ones,
    which are no branches."""
    done = git_answer(
        repo, "for-each-ref", "--format=%(objectname) %(refname) %(symref)", _ORIGIN,
        errors="surrogateescape",
    )  # fmt: skip
    if done.returncode:
        raise SettingsError(f"cannot read the refs of {repo}: {done.stderr.strip()}")
    held, symbolic = {}, set()
    for line in filter(None, done.stdout.split("\n")):
        sha, ref, target = line.split(" ", 2)
        name = ref.removeprefix(_ORIGIN)
        if target or name == "HEAD":
            symbolic.add(name)
        else:
            held[name] = sha
    return held, symbolic


def _hidden(repo: Path, held: Mapping[str, str], by_name: Iterable[str]) -> dict[str, str]:
    """Each of *by_name* whose name reads as another commit than git lists for it (*held*) ->
    what it reads as: where the filesystem ignores case, the file of `FR` hides a packed `fr`."""
    read = _by_name(repo, [name for name in by_name if name in held])
    return {name: sha for name, sha in read.items() if sha != held[name]}


def _by_name(repo: Path, branches: list[str]) -> dict[str, str]:
    """What the remote-tracking ref of each of *branches* reads as by its name."""
    if not branches:
        return {}
    read = git_answer(
        repo, "cat-file", "--batch-check=%(objectname)", errors="surrogateescape",
        stdin="".join(f"{_ORIGIN}{name}\n" for name in branches),
    )  # fmt: skip
    if read.returncode:
        raise SettingsError(f"cannot read the refs of {repo}: {read.stderr.strip()}")
    return dict(zip(branches, read.stdout.split("\n"), strict=False))


def _no_branch(name: str) -> str | None:
    """Why the origin's *name* is never taken for a branch. `HEAD` here is the symbolic ref to
    the default branch, on some filesystems in any case: a fetch into it moves that branch."""
    if name.partition("/")[0].casefold() == "head":
        return "is never fetched: here its name is the pointer to the default branch"
    if not name.isascii() and any("\udc80" <= char <= "\udcff" for char in name):
        return "is never fetched: its name is not UTF-8"
    return None


def _is_symbolic(ref: Path) -> bool:
    """Whether the file git would write *ref* to, however the filesystem spells it, points at
    another ref, one that is gone included."""
    try:
        with ref.open("rb") as file:
            return file.read(4) == b"ref:"
    except OSError:
        return False


def _like_anothers(main: Path, branches: Iterable[str], by_name: Iterable[str]) -> dict[str, str]:
    """Where the filesystem ignores case, `FR` and `fr` are one ref: each branch that would
    stand for one of *by_name* or in its way, any others that are one ref, and a `Feat` in the
    way of every `feat/x`."""
    if _key(main) is not _folded:
        return {}
    twins: dict[str, list[str]] = {}
    above: dict[str, str] = {}
    for branch in branches:
        twins.setdefault(_folded(branch), []).append(branch)
        above |= {_folded(up): branch for up in _above(branch)}
    like = {}
    for folded, names in twins.items():
        for branch in names:
            if branch not in by_name and len(names) > 1:
                like[branch] = next(name for name in names if name != branch)
            elif branch not in by_name and folded in above:
                like[branch] = above[folded]
            for own in by_name:
                alike = folded == _folded(own) or folded.startswith(f"{_folded(own)}/")
                if alike and branch != own and not branch.startswith(f"{own}/"):
                    like[branch] = own
    why = "is never fetched: this host cannot tell its name from"
    return {branch: f"{why} {name}" for branch, name in like.items()}


def _above(branch: str) -> set[str]:
    return {branch[:i] for i, char in enumerate(branch) if char == "/"}


def _key(main: Path) -> Callable[[str], str]:
    """What two names of one file share on this host's filesystem."""
    asked = git_answer(main, "config", "--type=bool", "--get", "core.ignorecase")
    return _folded if asked.stdout == "true\n" else str


def _folded(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def _blocked(
    stale: Iterable[str], branches: Iterable[str], key: Callable[[str], str]
) -> dict[str, str]:
    """git keeps no ref `topic` beside `topic/x`, and nothing is pruned here: each of *branches*
    that a *stale* ref keeps out (its branch is gone, or never fetched), with the command that
    removes it."""
    from fr.reason_text import safe_reason

    left = sorted((key(ref), ref) for ref in stale)
    out = {}
    for branch in branches:
        above, below = _above(key(branch)), f"{key(branch)}/"
        if found := [ref for name, ref in left if name in above or name.startswith(below)]:
            remove = " && ".join(
                f"git update-ref -d {shlex.quote(f'{_ORIGIN}{ref}')}" for ref in found
            )
            out[branch] = f"cannot be fetched beside {', '.join(found)}, whose ref is left here"
            if safe_reason(remove, limit=len(remove)) == remove:  # else it names another ref
                out[branch] += f"; remove its ref: `{remove}`"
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
                failed.setdefault(state.branch, why)
    return failed, tips


def _fetched(repo: Path, branch: str) -> str | None:
    """Fetch *branch* into *repo*: why its ref does not hold what the tracking repo reports
    now, or None."""
    head, ref = f"refs/heads/{branch}", f"{_ORIGIN}{branch}"
    try:
        listed = _network(repo, "ls-remote", "--heads", "origin", head).stdout
        rows = (line.partition("\t") for line in listed.split("\n"))
        reported = next((sha for sha, _, name in rows if name == head), None)
        if reported is None:
            return f"its tracking repo has no branch {branch}"
        if _commit(repo, ref) != reported:
            done = _network(repo, *_FETCH, "origin", _spec(branch), partly=True)
            if _commit(repo, ref) != reported:
                return f"origin/{branch} of its tracking clone {_unheld(repo, done.stderr, ref)}"
    except (FetchError, GitUnavailableError, OSError) as exc:
        return f"its tracking repo did not answer: {exc}"
    return None


def _commit(repo: Path, ref: str) -> str:
    return git_answer(repo, "rev-parse", "--verify", "--quiet", ref).stdout.strip()
