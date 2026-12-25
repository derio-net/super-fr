"""The stealth placement (spec 2026-11-04-repo-feature-settings R2, R24; §3.E).

**Chosen per run.** Stealth is never read from repo settings: `fr isolation up` or `fr
run start` is given `--stealth <tracking-repo>@<branch>` (or, run from the tracking repo,
`--target <path>`), and the workspace's isolation state and `.fr-isolation` marker record
`placement: stealth` and the tracking ref. Every fr command run there reads the marker
(`fr.artifacts.paths.space_for`), so none falls back to `repo`.

**The tracking worktree.** A clone of the tracking repo on its branch, at
`~/.cache/fr/worktrees/<repo>/stealth--<tracking-slug>`. Each target has its own
directory there, `<host>--<owner>--<repo>/` (a target with a local-path origin, or none,
is `local--<dirname>`), and a feature's artifacts sit below
`<target-dir>/features/<YYYY-MM>/<name>/` (`fr.artifacts.clean_layout`).

**Fail-fast and fatal.** An unreachable tracking repo, or a missing branch, refuses
before anything is written; every state write commits in the tracking worktree and is
pushed compare-and-swap (`fr.triage.gitseam.push_ref_cas`), and a push that does not
land refuses the command, with the tracking worktree put back as it was
(`commit_and_push`). It is never only a warning.

**Privacy.** A tracking repo more visible than the target is refused
(`fr.triage.privacy.more_visible`); a visibility that cannot be read refuses too.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlparse

from fr.artifacts import paths
from fr.artifacts.layout import tree_of
from fr.config import transition
from fr.config.space import CONFIG_SUFFIX, SPACE_DIR, rel
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.artifacts.commit import CommitOutcome
    from fr.config.change import Opened

STEALTH: Final = "stealth"
WORKTREE_PREFIX: Final = "stealth--"
TARGET_SETTINGS: Final = rel("settings")
"""`<target-dir>/.fr/settings.yaml` on the configuration branch `<branch>-config`, in the
configuration clone: the target's policy (spec 2026-11-19-event-driven-a-la-carte R5)."""
LEGACY_TARGET_SETTINGS: Final = "settings.yaml"
"""`<target-dir>/settings.yaml` on the tracking `<branch>`: where an fr below S1 reads the
policy. Read when the configuration branch holds none (R13), written in step (R6)."""
QUIET_FORGE: Final = {"labels": "off", "comments": "off", "issues": "off", "pr_body": "minimal"}
"""The forge values stealth sets itself (R5, R24 "what reaches the target")."""
_NETWORK_TIMEOUT_S: Final = 60
_PUSH_ATTEMPTS: Final = 3

Network = Callable[[list[str], Path], "subprocess.CompletedProcess[str]"]
"""Runs one git argv (cwd given) that talks to the tracking repo, bounded, never
prompting."""
Visibility = Callable[[str, "Path | None"], "str | None"]
"""A repo (URL or local path), and a checkout of it when fr has one -> `private` |
`internal` | `public`, or None unreadable."""


@dataclass(frozen=True)
class StealthRef:
    """A tracking ref: the tracking repo (URL or local path) and its branch."""

    repo: str
    branch: str

    @property
    def text(self) -> str:
        return f"{self.repo}@{self.branch}"

    @property
    def shown_repo(self) -> str:
        """`repo` for a message: a URL's credentials are left out."""
        from fr._hosts import redact_url

        return redact_url(self.repo)

    @property
    def shown(self) -> str:
        """`text` for a message. Never what git, the marker or a comparison takes."""
        return f"{self.shown_repo}@{self.branch}"


def _said(text: str) -> str:
    """What git said, for a message: a remote's reply may repeat a credential."""
    from fr.debt.render import redact

    return redact(text.strip())


def shown_ref(text: str) -> str:
    """A recorded tracking ref for a message: `StealthRef.shown`, or, when it is none, what is
    left without credentials."""
    try:
        return parse_ref(text).shown
    except SettingsError:
        return _said(text)


def command_ref(text: str) -> str:
    """A recorded tracking ref for a command the reader is to run. The URL is part of what names
    the clone, so one without its credentials would make another clone: a ref that has any is
    named by where it is kept."""
    try:
        repo = parse_ref(text).repo
        parts = urlparse(repo)
        has_secret = "@" in parts.netloc and (parts.password is not None or parts.scheme != "ssh")
    except SettingsError, ValueError:
        has_secret = True
    return "<the tracking ref, with its credentials>" if has_secret else text


def parse_ref(text: str) -> StealthRef:
    """`<repo>@<branch>`, split at the LAST `@` (an scp-like URL has one of its own)."""
    repo, sep, branch = text.strip().rpartition("@")
    # Neither part may start with `-`: both reach git's argv, where `--upload-pack=<cmd>` runs
    # a command, and a ref also comes from a checkout's own marker file.
    if (
        not sep
        or not repo
        or not branch
        or ":" in branch
        or text.strip()[0] == "-"
        or branch[0] == "-"
    ):
        raise SettingsError(
            f"--stealth {_said(text)!r}: name the tracking repo and its branch as "
            "`<repo>@<branch>` (e.g. `git@example.com:me/track.git@main`)"
        )
    return StealthRef(repo, branch)


def is_local(repo: str) -> bool:
    """A local path (or `file://`), not a forge URL."""
    if repo.startswith(("/", "./", "../", "~", "file://")):
        return True
    return ":" not in repo


def _strip_git(name: str) -> str:
    return name[: -len(".git")] if name.endswith(".git") else name


def dir_name(repo: str | None, fallback: Path) -> str:
    """`<host>--<owner>--<repo>` for a forge URL, `local--<dirname>` for a local path (or
    no remote at all: *fallback* is the checkout whose name is used)."""
    from fr._hosts import _REMOTE_HOST_RE, slug_from_url

    if repo is None or is_local(repo):
        base = Path(repo.removeprefix("file://")).name if repo else Path(fallback).name
        return f"local--{_strip_git(base) or 'repo'}"
    host = urlparse(repo).hostname if "://" in repo else None
    if host is None:
        match = _REMOTE_HOST_RE.match(repo)
        host = match.group(1) if match else "host"
    slug = slug_from_url(repo) or _strip_git(repo.rstrip("/").rsplit("/", 1)[-1])
    return "--".join([host, *(_strip_git(s) for s in slug.split("/") if s)])


def tracking_slug(ref: StealthRef) -> str:
    """The tracking worktree's name below `stealth--`: the tracking repo and its branch."""
    return f"{dir_name(ref.repo, Path(ref.repo))}--{paths.feature_id(ref.branch)}"


def origin_url(root: Path) -> str | None:
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(root, "config", "--get", "remote.origin.url")
    except GitUnavailableError:
        return None
    return done.stdout.strip() or None if done.returncode == 0 else None


def target_dir(root: Path) -> str:
    """The target checkout's directory name in the tracking worktree."""
    from fr.isolation.types import _git_common_dir

    common = _git_common_dir(Path(root).resolve())
    main = common.parent if common.name == ".git" else Path(root).resolve()
    return dir_name(origin_url(root), main)


def worktree_path(root: Path, ref: StealthRef) -> Path:
    """`~/.cache/fr/worktrees/<repo>/stealth--<tracking-slug>`, beside the target's own
    worktrees (the same `<repo>` as the quiet `fr` worktree)."""
    from fr.placement.quiet import worktree_path as quiet_path

    return quiet_path(Path(root).resolve()).parent / f"{WORKTREE_PREFIX}{tracking_slug(ref)}"


def _default_network(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    from fr.git import git_env

    env = git_env({"GIT_TERMINAL_PROMPT": "0"})
    try:
        return subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=_NETWORK_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 124, "", "timed out")
    except OSError as e:
        return subprocess.CompletedProcess(argv, 127, "", str(e))


network: Network = _default_network
"""The seam tests replace; every git call that talks to the tracking repo goes through it."""


def _url_arg(repo: str) -> str:
    return str(Path(repo).expanduser()) if is_local(repo) and not repo.startswith("file:") else repo


def check_reachable(ref: StealthRef, cwd: Path) -> None:
    """R24 fail-fast: the tracking repo answers and has the branch, or refuse."""
    probe = network(
        ["git", "ls-remote", "--exit-code", "--", _url_arg(ref.repo), f"refs/heads/{ref.branch}"],
        cwd,
    )
    if probe.returncode == 0:
        return
    if probe.returncode == 2:
        raise SettingsError(
            f"placement stealth: the tracking repo {ref.shown_repo} has no branch {ref.branch!r}; "
            "fr refuses before writing anything (R24 fail-fast). Create the branch there "
            "and retry"
        )
    why = _said(probe.stderr or probe.stdout or "git ls-remote failed")
    raise SettingsError(
        f"placement stealth: the tracking repo {ref.shown_repo} is unreachable ({why}); fr "
        "refuses before writing anything (R24 fail-fast)"
    )


_REACHED: set[str] = set()
"""Tracking refs found reachable this process: `space_for` checks each once."""


_PRIVACY_OK: set[tuple[str, str]] = set()
"""(tracking ref, target remote) pairs `check_privacy` passed this process. The push seam
refuses a pair that is not here without asking first, so no caller can skip the guard."""


def reset_caches() -> None:
    """Forget every per-process answer (tests, a long-lived process)."""
    _REACHED.clear()
    _PRIVACY_OK.clear()


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    from fr.git import GitUnavailableError, git_answer

    try:
        return git_answer(cwd, *args)
    except GitUnavailableError as e:
        raise SettingsError(f"placement stealth: {e}") from e


def _same_repo(a: str, b: str) -> bool:
    if is_local(a) and is_local(b):
        return Path(_url_arg(a)).resolve() == Path(_url_arg(b)).resolve()
    return a.rstrip("/") == b.rstrip("/")


def _fetch(path: Path, ref: StealthRef) -> None:
    done = network(
        ["git", "fetch", "--quiet", "--no-tags", "origin", _refspec(ref)],
        path,
    )
    if done.returncode != 0:
        raise SettingsError(
            f"placement stealth: cannot fetch {ref.shown} into {path}: "
            f"{_said(done.stderr or 'git fetch failed')} (R24 fail-fast)"
        )


def _refspec(ref: StealthRef) -> str:
    return f"+refs/heads/{ref.branch}:{_remote_ref(ref)}"


def _remote_ref(ref: StealthRef) -> str:
    return f"refs/remotes/origin/{ref.branch}"


def _copy_identity(root: Path, path: Path) -> None:
    """fr's commits in the tracking clone use the target checkout's git identity, when it
    has one of its own (a CI runner may have no global identity)."""
    for key in ("user.name", "user.email"):
        value = _git(root, "config", "--get", key)
        if value.returncode == 0 and value.stdout.strip():
            _git(path, "config", key, value.stdout.strip())


def _is_ancestor(path: Path, a: str, b: str) -> bool:
    return _git(path, "merge-base", "--is-ancestor", a, b).returncode == 0


def _replay(path: Path, onto: str) -> bool:
    """Rebase this clone's unpushed commits onto *onto* (features' paths are disjoint, so
    a conflict means something is wrong); a rebase that fails is aborted. Whether it
    landed."""
    if _git(path, "rebase", "--quiet", "--autostash", onto).returncode == 0:
        return True
    _git(path, "rebase", "--abort")
    return False


def sync(path: Path, ref: StealthRef) -> None:
    """Bring the tracking clone at *path* to the tracking ref's tip (review p4-r1), the
    caller holding its lock: fetch, then fast-forward a clone that is behind, keep one
    that is only ahead (its unpushed commits ride the next push, a fast-forward), and
    replay unpushed commits onto a tip that moved meanwhile. A fast-forward or a replay
    that cannot run refuses: a stale clone is never read, or pushed, as the state."""
    _fetch(path, ref)
    remote = _remote_ref(ref)
    if _is_ancestor(path, "HEAD", remote):
        done = _git(path, "merge", "--ff-only", "--quiet", remote)
        if done.returncode != 0:
            raise SettingsError(
                f"placement stealth: cannot bring the tracking worktree {path} to the tip of "
                f"{ref.shown}: {_said(done.stderr or done.stdout or 'git merge failed')}. "
                "Resolve it there (fr will not read a stale clone as the state) and retry"
            )
        return
    if _is_ancestor(path, remote, "HEAD"):
        return
    if not _replay(path, remote):
        raise SettingsError(
            f"placement stealth: the tracking worktree {path} holds unpushed commits that "
            f"do not replay on the tip of {ref.shown} (another host pushed meanwhile). fr "
            "refuses rather than read or push them as the state: inspect them there "
            f"(`git log {remote}..HEAD`), then drop or rebase them and retry"
        )


def ensure_worktree(root: Path, ref: StealthRef) -> Path:
    """The tracking worktree for *ref*: cloned on demand, else checked (it is a clone of
    the tracking repo, on the branch), fetched and fast-forwarded. Never a force flag."""
    path = worktree_path(root, ref)
    if (path / ".git").exists():
        url = origin_url(path)
        head = _git(path, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
        if url is None or not _same_repo(url, ref.repo) or head != ref.branch:
            from fr._hosts import redact_url

            raise SettingsError(
                f"placement stealth: {path} is not the tracking worktree of {ref.shown} (its "
                f"origin is {redact_url(url or 'unset')}, its branch {head or 'detached'}). Move "
                "it away and retry"
            )
        from fr.placement.quiet import fr_worktree_lock

        with fr_worktree_lock(path):
            sync(path, ref)
        return path
    if path.exists() and any(path.iterdir()):
        raise SettingsError(
            f"placement stealth: {path} exists and is not the tracking worktree; move it "
            "away and retry"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    done = network(
        [
            "git",
            "clone",
            "--quiet",
            "--no-tags",
            "--single-branch",
            "--branch",
            ref.branch,
            "--",
            _url_arg(ref.repo),
            str(path),
        ],
        path.parent,
    )
    if done.returncode != 0:
        raise SettingsError(
            f"placement stealth: cannot clone {ref.shown} to {path}: "
            f"{_said(done.stderr or 'git clone failed')} (R24 fail-fast)"
        )
    _copy_identity(root, path)
    return path


# --- the local record ---------------------------------------------------------------


def marker_tracking(root: Path) -> tuple[StealthRef, str] | None:
    """The tracking ref and target directory a stealth marker at *root* records, or None
    when the checkout is not a stealth workspace."""
    from fr.isolation.marker import marker_at

    marker = marker_at(Path(root))
    if not marker or marker.get("placement") != STEALTH:
        return None
    tracking = marker.get("tracking")
    if not isinstance(tracking, dict) or not isinstance(tracking.get("ref"), str):
        raise SettingsError(
            f"{Path(root) / '.fr-isolation'}: placement: stealth without its `tracking` ref; "
            "re-run `fr isolation up --stealth <repo>@<branch>`"
        )
    target = tracking.get("target")
    return parse_ref(tracking["ref"]), (
        target if isinstance(target, str) and target else target_dir(root)
    )


def marker_entry(ref: StealthRef, target: str) -> dict[str, str]:
    """The marker's (and the state's) record of the tracking ref."""
    return {"ref": ref.text, "target": target}


def root_in(wt: Path, target: str) -> Path:
    """The placement's root in the tracking worktree *wt*: its directory *target*, refused when
    that is a link. It is on the tracking branch, which others push, and all that judges a
    path below it takes it as given (gh#2027)."""
    from fr.artifacts.clean_layout import unlinked

    return unlinked(wt, wt / target)


def stealth_space(root: Path, *, create: bool = True) -> paths.ArtifactSpace:
    """The stealth `ArtifactSpace` of the workspace at *root*: `<tracking worktree>/
    <target-dir>`, and the feature its branch names. The tracking repo is checked
    reachable once per process (R24 fail-fast), before any caller writes.

    `create=False` (`fr settings paths --no-create`, the hooks' read, review p6-r4)
    only computes the space: no reachability check, no sync, and no refusal for a
    tracking worktree that is gone (its path is still the answer)."""
    from fr.isolation.marker import marker_at
    from fr.placement.quiet import branch_of, check_branch

    root = Path(root)
    found = marker_tracking(root)
    assert found is not None
    ref, target = found
    wt = worktree_path(root, ref)
    if create and not (wt / ".git").exists():
        raise SettingsError(
            f"placement stealth: the tracking worktree {wt} is gone; re-create it with "
            f"`fr isolation up --stealth {command_ref(ref.text)}` (R24 fail-fast)"
        )
    if create and ref.text not in _REACHED:
        from fr.placement.quiet import fr_worktree_lock

        check_reachable(ref, wt)
        with fr_worktree_lock(wt):
            sync(wt, ref)  # p4-r1: never read an unpushed or stale clone as the state
        _REACHED.add(ref.text)
    branch = branch_of(root)
    if branch is None:
        raise SettingsError(
            f"placement stealth: {root} has a detached HEAD and no marker branch; a stealth "
            "feature is named by its branch"
        )
    check_branch(branch)
    from fr.placement.own import clean_space

    return clean_space(STEALTH, root_in(wt, target), root, branch, marker_at(root))


def preview_problem(root: Path) -> str | None:
    """Why a read-only preview (`fr archive --dry-run`, review p3-r5) cannot see what a
    real run at the stealth workspace *root* would read, or None when it can. The real run
    checks the tracking repo reachable and syncs the clone before it reads; a preview may
    do neither write, so a clone that is gone, a repo that does not answer, and a clone
    that is behind (or diverged from) the tracking ref's tip are each a reason."""
    found = marker_tracking(Path(root))
    if found is None:
        return "this checkout is not a stealth workspace"
    ref, _ = found
    wt = worktree_path(root, ref)
    if not (wt / ".git").exists():
        return f"the tracking clone {wt} is gone (the real run refuses until it is re-created)"
    try:
        check_reachable(ref, wt)
    except SettingsError as e:
        return str(e)
    probe = network(["git", "ls-remote", "--", _url_arg(ref.repo), f"refs/heads/{ref.branch}"], wt)
    tip = (probe.stdout or "").split()[0] if probe.returncode == 0 and probe.stdout else ""
    if not tip:
        return f"the tip of {ref.shown} could not be read"
    head = _git(wt, "rev-parse", "--verify", "--quiet", "HEAD").stdout.strip()
    if head != tip and not _is_ancestor(wt, tip, "HEAD"):
        return (
            f"the tracking clone {wt} is not synced with {ref.shown} (the real run brings it "
            "to the tip before it reads)"
        )
    return None


def tracking_root(space: paths.ArtifactSpace) -> Path:
    """The tracking worktree of a stealth space (its root is `<worktree>/<target-dir>`)."""
    return space.root.parent


# --- what reaches the target -----------------------------------------------------------

FR_OWNED_PATHS: Final = (
    *(f"{d}/" for d in paths.OWNED_DIRS),
    *(d for d in paths.OWNED_DIRS if "." in d.rsplit("/", 1)[-1]),  # a file fr writes
    f"{SPACE_DIR}/",
    ".fr-isolation",
    ".claude/agents/fr-",
    ".claude/rules/acceptance-matrix.md",
    ".devcontainer/fr-profiles.yaml",
    "scripts/validate-plans.sh",
)
"""Path prefixes only fr writes in a repo: its artifact trees and the repository
configuration it scaffolds (decision quiet-placement-bound-vs-repo-config). A stealth
push refuses a commit that touches one (R24 "no fr file reaches the target")."""


def refuse_repo_config(repo_root: Path, command: str, what: str) -> None:
    """R24 "what reaches the target": under stealth no fr file reaches the target, so a
    command that writes repository configuration INTO the target (*what*) refuses, exit
    2, before it writes anything (review p4-r3). Under quiet such a file is written for the
    operator to commit (decision quiet-placement-bound-vs-repo-config), except by `fr init
    scaffold`, which prints it (gh#2147)."""
    if paths.outside_repo(Path(repo_root)) != STEALTH:
        return
    raise SettingsError(
        f"{command} is not available under placement stealth: it writes {what} into the "
        "target, and no fr file reaches a stealth target (R24). Nothing was written"
    )


def refuse_forge_writes(repo_root: Path, command: str) -> None:
    """R24 "what reaches the target": only the code and one minimal draft PR. A command
    that writes issues, labels or comments to the target's forge refuses under stealth,
    exit 2, before any forge call (review p4-r5). The forge clients refuse the same
    writes underneath (`fr.placement.forge_guard`); this names the command."""
    from fr.placement.forge_guard import StealthForgeWriteError, in_stealth

    if not in_stealth(Path(repo_root)):
        return
    raise StealthForgeWriteError(
        f"{command} is not available under placement stealth: it writes to the target's "
        "forge, which receives only the code and one minimal draft PR (R24). Nothing was "
        "written"
    )


def is_fr_owned(rel: str) -> bool:
    """Whether the repo-relative path *rel* is one only fr writes (`FR_OWNED_PATHS`).
    Case-folded: on a case-insensitive filesystem `Docs/Superpowers/` IS fr's tree, and a
    case-sensitive one gains nothing from telling them apart here."""
    folded = rel.casefold()
    return folded.startswith(tuple(p.casefold() for p in FR_OWNED_PATHS))


FR_NAMING: Final = re.compile(
    r"\((?:fr|placement)\)"  # fr's own commit scopes: chore(fr), chore(placement)
    r"|^Fr-Commit:"  # the trailer every fr commit template keeps
    r"|\bfr (?:push|placement|isolation|run|journal|plan|pr|acceptance)\b"
    r"|\bplacement:? (?:stealth|quiet)\b"
    r"|\bsuper-fr\b",
    re.IGNORECASE | re.MULTILINE,
)
"""What names fr in a commit message reaching a stealth target (R24 "only the code
commits"; review pr1431-r1, r4): fr's own subjects and trailer, an fr command, the
placement. Narrow on purpose: `(fr)` alone would refuse a French-locale scope."""


def fr_naming(text: str) -> list[str]:
    """The lines of a commit message that name fr, stripped, in order."""
    return [line.strip() for line in text.splitlines() if FR_NAMING.search(line)]


def fr_paths_in(root: Path, commits: Sequence[str]) -> list[str]:
    """The paths among *commits*' changes that only fr writes (`FR_OWNED_PATHS`). Read
    NUL-separated with quoting off, so no path is C-quoted or split at a newline in it."""
    from fr.git import git_argv, git_env

    found: list[str] = []
    for sha in commits:
        argv = git_argv(
            Path(root),
            "-c", "core.quotePath=false", "diff-tree", "-z", "--no-commit-id", "--name-only",
            "-r", "-m", "--root", sha,
        )  # fmt: skip
        done = subprocess.run(argv, cwd=root, env=git_env(), capture_output=True, check=False)
        if done.returncode != 0:  # fail closed: a commit fr cannot read is not pushed
            raise SettingsError(
                f"placement stealth: cannot list the paths of commit {sha}: "
                f"{done.stderr.decode(errors='replace').strip()}"
            )
        for raw in done.stdout.split(b"\0"):
            rel = raw.decode("utf-8", "surrogateescape")
            if rel and is_fr_owned(rel) and rel not in found:
                found.append(rel)
    return found


# --- privacy ------------------------------------------------------------------------


def https_form(repo: str) -> str | None:
    """The `https://<host>/<path>` form of a forge remote: a URL (any scheme, its user and
    port dropped) or an scp-like `user@host:path` (review p4-r7); None when no host."""
    if "://" in repo:
        parsed = urlparse(repo)
        if not parsed.hostname:
            return None
        return f"https://{parsed.hostname}/{parsed.path.lstrip('/')}"
    hostpart, sep, path = repo.partition(":")
    host = hostpart.rsplit("@", 1)[-1]
    if not sep or not host or not path:
        return None
    return f"https://{host}/{path.lstrip('/')}"


_PINNABLE_BACKENDS: Final = frozenset({"github", "gitlab"})
"""Backends whose client fr can point at a given host (`gh` GH_HOST, `glab` --hostname).
`tea` resolves its own login, so a gitea visibility is unreadable here (fail closed)."""


def _bare_host(host: str) -> str:
    """Lowercased, any `user@` and `:port` dropped."""
    host = host.strip().lower().rsplit("@", 1)[-1]
    if host.startswith("["):
        return host.split("]", 1)[0] + "]"
    return host.split(":", 1)[0]


def _url_host(repo: str) -> str:
    """The bare host of a forge remote's URL, "" when it has none."""
    url = https_form(repo)
    return (urlparse(url).hostname or "").lower() if url else ""


def _checkout_host(root: Path) -> str:
    """The bare host a checkout's forge names: declared, else its origin's. Raw
    hostnames, never the SaaS-filtered ones (review p4-r7)."""
    from fr import _hosts

    return _bare_host(_hosts.declared_host(root) or _hosts.origin_hostname(root) or "")


def _speaks_for(repo: str, root: Path | None) -> Path | None:
    """*root* when that checkout's forge names *repo*'s host, else None. One host is one
    forge instance, so a checkout's declared forge type is also the type of every other
    repo on its host: the one way a tracking repo with no checkout of its own escapes
    the URL-only reading, which takes every self-hosted host for GitHub (gh#1527)."""
    if root is None or is_local(repo):
        return None
    try:
        host = _url_host(repo)
        return root if host and _checkout_host(root) == host else None
    except Exception:  # noqa: BLE001 - an unreadable checkout speaks for nothing
        return None


def _forge_visibility(repo: str, checkout: Path | None = None) -> str | None:
    """*repo*'s visibility from its forge, always asked on the host of *repo*'s own URL
    (the slug's host). With a *checkout* of it, its declared forge type picks the client
    (review p4-r7), and a checkout whose forge names a different host is unreadable.
    None when it cannot be read (which refuses)."""
    from fr._hosts import slug_from_url
    from fr.triage.privacy import live_visibility

    if is_local(repo):
        return "private"
    slug = slug_from_url(repo)
    if slug is None:
        return None
    url = https_form(repo)
    url_host = _url_host(repo)
    if url is None or not url_host:
        return None
    try:
        from fr import _hosts, hostclient

        if checkout is None:
            backend = _hosts.backend_for_url(url)
        else:
            # The slug is the remote's, so the host asked must be the remote's too: a
            # checkout whose forge names another host would answer for another repo of
            # the same name (review p4-r7).
            root = Path(checkout)
            if _checkout_host(root) != url_host:
                return None
            backend = _hosts.detect_backend(root)
        saas = _hosts.DEFAULT_HOST_BACKENDS.get(url_host)
        if saas is not None and saas != backend:
            return None  # a SaaS host has one forge: any other client answers wrongly
        if backend not in _PINNABLE_BACKENDS:
            return None  # its client cannot be pinned to url_host (tea asks its own login)
        client = hostclient.client_for_backend(backend, host=url_host)
    except Exception:  # noqa: BLE001 - an unbuildable client is "unreadable", which refuses
        return None
    return live_visibility(client, slug)


visibility: Visibility = _forge_visibility
"""The visibility port (tests replace it; nothing here calls a forge in a test)."""


def check_privacy(
    ref: StealthRef, target_remote: str | None, *, target_root: Path | None = None
) -> None:
    """R24 privacy: refuse a tracking repo more visible than the target, and either
    visibility unreadable (fail closed, naming the repo). A local path is private, so a
    local pair passes. *target_root*, the target's checkout, has its visibility read by
    its own forge client (review p4-r7), and so has a tracking repo on the same forge
    host (gh#1527); a tracking repo elsewhere is placed by its URL."""
    from fr._hosts import redact_url
    from fr.triage.privacy import more_visible

    target = target_remote or "."
    if (ref.text, target) in _PRIVACY_OK:
        return
    seen: dict[str, str] = {}
    for repo in (ref.repo, target):
        if repo == target and repo != ref.repo:
            checkout = target_root
        else:
            checkout = _speaks_for(repo, target_root)
        answer = "private" if repo == "." else visibility(repo, checkout)
        if answer is None:
            raise SettingsError(
                f"placement stealth: cannot read the visibility of {redact_url(repo)}; fr refuses "
                "to put a target's state in a tracking repo it cannot place (R24 privacy)"
            )
        seen[repo] = answer
    if more_visible(seen[ref.repo], seen[target]):
        raise SettingsError(
            f"placement stealth: the tracking repo {ref.shown_repo} is {seen[ref.repo]} and the "
            f"target {redact_url(target)} is {seen[target]}: its state would be more visible than "
            "its code (R24 privacy). Use a tracking repo no more visible than the target"
        )
    _PRIVACY_OK.add((ref.text, target))


# --- entering stealth -----------------------------------------------------------------


# --- the configuration clone (spec 2026-11-19-event-driven-a-la-carte R1, R5, R6) ----


def config_ref(ref: StealthRef) -> StealthRef:
    """The configuration branch of *ref*'s tracking repo: `<branch>-config`. Its clone is
    `worktree_path(root, config_ref(ref))`, the tracking clone's name plus `-config`
    (`fr.config.space.stealth_checkout`)."""
    return StealthRef(ref.repo, f"{ref.branch}{CONFIG_SUFFIX}")


def _remote_has(ref: StealthRef, cwd: Path) -> bool:
    """Whether the tracking repo has *ref*'s branch; an unreachable repo refuses."""
    probe = network(
        ["git", "ls-remote", "--exit-code", "--", _url_arg(ref.repo), f"refs/heads/{ref.branch}"],
        cwd,
    )
    if probe.returncode in (0, 2):
        return probe.returncode == 0
    why = _said(probe.stderr or probe.stdout or "git ls-remote failed")
    raise SettingsError(
        f"placement stealth: the tracking repo {ref.shown_repo} is unreachable ({why}); fr "
        "refuses before writing anything (R24 fail-fast)"
    )


def _at_tip(clone: Path, ref: StealthRef, rel_path: str) -> str | None:
    """*rel_path* at the last fetched tip of *ref* in *clone*; None when absent."""
    from fr.settings.load import show_at_commit

    sha = _git(clone, "rev-parse", "--verify", "--quiet", f"{_remote_ref(ref)}^{{commit}}")
    if sha.returncode != 0 or not sha.stdout.strip():
        return None
    return show_at_commit(clone, sha.stdout.strip(), rel_path)


def _create_branch(
    root: Path,
    wt: Path,
    ref: StealthRef,
    files: dict[str, str],
    message: str,
    *,
    executable: Collection[str] = (),
) -> None:
    """Create *ref*'s branch on the tracking repo as one orphan commit holding *files*,
    made with plumbing in the tracking clone *wt* and pushed create-only. A branch another
    host created meanwhile stands (the lease is lost, nothing is forced)."""
    from fr.placement.quiet import _orphan_commit
    from fr.triage.gitseam import GitError, push_ref_cas, push_verb

    check_privacy(ref, origin_url(root), target_root=root)
    commit = _orphan_commit(wt, files, message, executable=executable)
    try:
        landed = push_ref_cas(wt, "origin", commit, f"refs/heads/{ref.branch}", expected_old=None)
    except GitError as e:
        raise SettingsError(
            f"placement stealth: the tracking repo {ref.shown_repo} {push_verb(e)} the new branch "
            f"{ref.branch!r} ({_said(str(e))}); nothing was written here (R24)"
        ) from e
    if not landed:
        from fr.settings import BranchRaceError

        raise BranchRaceError(
            f"placement stealth: another host created {ref.branch!r} on {ref.shown_repo} first "
            "(the create-only lease was lost); nothing was forced (review p4-r1)"
        )


def create_config_branch(
    root: Path,
    ref: StealthRef,
    files: dict[str, str],
    message: str,
    *,
    executable: Collection[str] = (),
) -> None:
    """Create the tracking repo's `<branch>-config` as one orphan commit holding *files*
    (S1 R10): the migration's creation of the stealth configuration space. A branch the
    tracking repo refuses raises `SettingsError`; nothing is forced."""
    _create_branch(
        root, ensure_worktree(root, ref), config_ref(ref), files, message, executable=executable
    )


def target_settings_texts(
    root: Path, ref: StealthRef, target: str
) -> tuple[str | None, str | None]:
    """(the configuration branch's `<target>/.fr/settings.yaml`, the tracking branch's
    `<target>/settings.yaml`), each None when absent. The configuration clone is read as
    it was last fetched; it is absent until `adopt_config_clone` (or a write) made it."""
    cref = config_ref(ref)
    clone = worktree_path(root, cref)
    wt = worktree_path(root, ref)
    new = _at_tip(clone, cref, f"{target}/{TARGET_SETTINGS}") if (clone / ".git").exists() else None
    old = _at_tip(wt, ref, f"{target}/{LEGACY_TARGET_SETTINGS}") if (wt / ".git").exists() else None
    return new, old


_CHECK_REF: Final = "refs/fr/config-check"
"""Where `check_config_branch` fetches `<branch>-config` into the tracking clone."""


def check_config_branch(root: Path, ref: StealthRef) -> None:
    """Refuse a `<branch>-config` on the tracking repo that is not a configuration branch
    (review p2-r2): fetched into the tracking clone, its tree must lie below
    `<target-dir>/.fr/` and none of its commits be reachable from `<branch>`
    (`fr.placement.quiet.refuse_foreign_config`). Reads only; nothing is pushed."""
    from fr.placement.quiet import refuse_foreign_config

    cref = config_ref(ref)
    wt = ensure_worktree(root, ref)
    done = network(
        ["git", "fetch", "--quiet", "--no-tags", "origin",
         f"+refs/heads/{cref.branch}:{_CHECK_REF}"],
        wt,
    )  # fmt: skip
    if done.returncode != 0:
        raise SettingsError(
            f"placement stealth: cannot fetch {cref.shown} to inspect it: "
            f"{_said(done.stderr or 'git fetch failed')} (R24 fail-fast)"
        )
    try:
        refuse_foreign_config(
            wt, _CHECK_REF, branch=cref.branch, depth=1, product_refs=[_remote_ref(ref)]
        )
    finally:
        _git(wt, "update-ref", "-d", _CHECK_REF)


def adopt_config_clone(root: Path, ref: StealthRef) -> Path | None:
    """The configuration clone for *ref* (R5) when `<branch>-config` exists: cloned on
    demand, else fetched and fast-forwarded (`ensure_worktree`). None when the tracking
    repo has no such branch. It never creates the branch nor pushes anything: entering a
    run fetches only (spec 2026-11-19-event-driven-a-la-carte §B; plan decision
    p2-create-at-init-and-migration). fr creates the branch at `fr settings init
    --stealth` and at the migration; until then a configuration read refuses
    (`fr.config.space.ConfigSpace._missing`)."""
    cref = config_ref(ref)
    if not (worktree_path(root, cref) / ".git").exists() and not _remote_has(cref, root):
        return None
    check_config_branch(root, ref)
    return ensure_worktree(root, cref)


def _commit_file(
    root: Path, ref: StealthRef, clone: Path, rel_path: str, text: str, message: str
) -> None:
    """Write *rel_path* = *text* in *clone* and push it compare-and-swap; nothing when it
    already holds those bytes."""
    path = clone / rel_path
    try:
        if path.read_text() == text:
            return
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    before = path.read_text() if path.exists() else None
    path.write_text(text)
    try:
        outcome = commit_and_push(
            ref, clone, [path], message, plain_commit, target_remote=origin_url(root),
            target_root=root,
        )  # fmt: skip
    except BaseException:
        _put_back(path, before)
        raise
    if not outcome.committed and not outcome.unchanged:
        _put_back(path, before)
        raise SettingsError(f"placement stealth: {outcome.reason}")


def _put_back(path: Path, before: str | None) -> None:
    if before is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(before)


def write_target_settings(
    root: Path, ref: StealthRef, target: str, text: str, message: str
) -> Opened | None:
    """Write the target's settings (R5, R6; plan decision p2-config-changes-by-pr).

    When the tracking repo has no `<branch>-config`, this is its creation: an orphan
    holding `<target>/.fr/settings.yaml`, then the same bytes as `<target>/settings.yaml`
    on `<branch>` (`write_legacy_target`). When `<branch>-config` already holds *text*,
    only the legacy copy is landed (a retry converges). Any other change is reviewed: a
    pull request on the TRACKING repo from `fr-config-change/<slug>` into
    `<branch>-config`, whose URL is returned; the legacy copy follows after the merge.
    The legacy copy is kept only before fr 9.2: past the end of S1's transition
    (`fr.config.transition.keeps_old_copy`) only `<branch>-config` is written, and the old
    file is never rewritten or deleted (spec 2026-11-28-s1-followups R4)."""
    cref = config_ref(ref)
    wt = ensure_worktree(root, ref)
    new_rel = f"{target}/{TARGET_SETTINGS}"
    created = False
    if not (worktree_path(root, cref) / ".git").exists() and not _remote_has(cref, root):
        from fr.settings import BranchRaceError

        try:
            _create_branch(root, wt, cref, {new_rel: text}, message)
            created = True
        except BranchRaceError:
            pass  # another host's branch stands: read it like any existing one
        else:
            ensure_worktree(root, cref)
    if not created:
        check_config_branch(root, ref)
        clone = ensure_worktree(root, cref)
        if _at_tip(clone, cref, new_rel) != text:
            from fr.config.change import describe, open_change

            check_privacy(ref, origin_url(root), target_root=root)
            url = open_change(
                clone, product=root, remote=ref.repo, base_branch=cref.branch,
                base_ref=_remote_ref(cref), rel=new_rel, text=text, message=message,
            )  # fmt: skip
            after = (
                f"; once it merges, fr brings {ref.shown}:{target}/{LEGACY_TARGET_SETTINGS} in "
                "step (before fr 9.2)"
                if transition.keeps_old_copy()
                else ""
            )
            print(
                f"fr: {describe(url)}: the change to {new_rel} waits for review on "
                f"{cref.shown}{after}",
                file=sys.stderr,
            )
            return url
    if transition.keeps_old_copy():
        write_legacy_target(root, ref, target, text, message)
    return None


def settle_differing_target(
    root: Path, ref: StealthRef, target: str, new_text: str, new_sha: str, old_sha: str
) -> None:
    """The target's two settings files differ (R6): refuse, saying whether the old one
    lags (an earlier first-parent version of the configuration branch's file, naming
    `fr settings sync`) or neither matches. Never writes; the quiet twin is
    `fr.placement.quiet._settle_differing`. Past the end of S1's transition the old file is
    not kept, so nothing is compared (spec 2026-11-28-s1-followups R4)."""
    from fr.placement.quiet import _blob, lag_refusal, legacy_lags, mismatch_refusal

    if not transition.keeps_old_copy():
        return

    del new_text
    cref = config_ref(ref)
    new_at = f"{cref.shown}:{target}/{TARGET_SETTINGS} ({new_sha})"
    old_at = f"{ref.shown}:{target}/{LEGACY_TARGET_SETTINGS} ({old_sha})"
    old_blob = _blob(
        worktree_path(root, ref), f"{_remote_ref(ref)}:{target}/{LEGACY_TARGET_SETTINGS}"
    )
    what = "the target's two settings files"
    if legacy_lags(
        worktree_path(root, cref), _remote_ref(cref), f"{target}/{TARGET_SETTINGS}", old_blob
    ):
        raise lag_refusal(what, new_at, old_at)
    raise mismatch_refusal(what, new_at, old_at)


def sync_plan_target(root: Path, ref: StealthRef, target: str) -> Any:
    """The stealth `fr settings sync` preview: syncs both clones and fetches the tracking
    repo's change branches into the configuration clone, then reads."""
    from fr.placement.quiet import (
        CHANGE_REFSPEC,
        SyncPlan,
        _blob,
        change_fetch_problem,
        changes_since,
        legacy_lags,
    )

    cref = config_ref(ref)
    wt = ensure_worktree(root, ref)
    clone = worktree_path(root, cref)
    new_rel, old_rel = f"{target}/{TARGET_SETTINGS}", f"{target}/{LEGACY_TARGET_SETTINGS}"
    new_at, old_at = f"{cref.shown}:{new_rel}", f"{ref.shown}:{old_rel}"
    if not (clone / ".git").exists():
        return SyncPlan(new_at, old_at, "none")
    ensure_worktree(root, cref)
    unlabelled = change_fetch_problem(
        network(
            ["git", "fetch", "--quiet", "--no-tags", "--prune", "origin", CHANGE_REFSPEC], clone
        )
    )
    new_text, old_text = target_settings_texts(root, ref, target)
    if new_text is None:
        return SyncPlan(new_at, old_at, "none")
    tip = _git(clone, "rev-parse", _remote_ref(cref)).stdout.strip()
    blob = _blob(clone, f"{_remote_ref(cref)}:{new_rel}") or ""
    new_at, old_at = f"{new_at} ({tip[:12]})", f"{old_at}"
    if old_text is None:
        # lens review l-errors-r1: a write stopped between its two pushes; the old file
        # follows from the tip the operator checks (`--yes --expect <tip>`). It is copied
        # as it is, so it must be a valid target settings file first (verification v-r4,
        # as quiet checks `parse_switch_text`): a malformed one refuses here.
        from fr.settings.load import parse_target_text

        parse_target_text(new_text, f"{cref.shown}:{new_rel}")
        commits = changes_since(clone, _remote_ref(cref), new_rel, "")
        return SyncPlan(
            new_at, f"{old_at} (absent)", "absent", commits, new_text, tip, blob, unlabelled
        )
    if new_text == old_text:
        return SyncPlan(new_at, old_at, "in-step", tip=tip, blob=blob)
    old_blob = _blob(wt, f"{_remote_ref(ref)}:{old_rel}")
    if old_blob is None or not legacy_lags(clone, _remote_ref(cref), new_rel, old_blob):
        return SyncPlan(new_at, old_at, "mismatch", tip=tip, blob=blob)
    commits = changes_since(clone, _remote_ref(cref), new_rel, old_blob)
    return SyncPlan(new_at, old_at, "lags", commits, new_text, tip, blob, unlabelled)


def sync_legacy_target(root: Path, ref: StealthRef, target: str, *, expect: str | None) -> Any:
    """`fr settings sync --yes --expect <tip>` under stealth: refuse unless the fetched
    tip is *expect* and the old file lags, then `write_legacy_target`."""
    from fr.placement.quiet import expect_refusal, mismatch_refusal, settled_message

    plan = sync_plan_target(root, ref, target)
    if plan.state == "mismatch":
        raise mismatch_refusal("the target's two settings files", plan.new_at, plan.old_at)
    if plan.state in ("lags", "absent") and plan.text is not None:
        refused = expect_refusal(plan, expect)
        if refused is not None:
            raise refused
        message = settled_message(root, plan.text, f"bring {target}'s old settings in step")
        write_legacy_target(root, ref, target, plan.text, message)
    return plan


_LEGACY_ATTEMPTS: Final = 3


def write_legacy_target(root: Path, ref: StealthRef, target: str, text: str, message: str) -> None:
    """`<target>/settings.yaml` on the tracking `<branch>` = *text* (R6), robust against
    the branch moving: the tracking clone is synced (fetched, fast-forwarded or replayed)
    immediately before the commit, and a compare-and-swap push lost to another host is
    retried a bounded number of times. Nothing is forced."""
    from fr.artifacts.commit import StealthPushError

    rel = f"{target}/{LEGACY_TARGET_SETTINGS}"
    last: Exception | None = None
    for _ in range(_LEGACY_ATTEMPTS):
        wt = ensure_worktree(root, ref)  # sync: fetch, then fast-forward or replay
        try:
            _commit_file(root, ref, wt, rel, text, message)
            return
        except StealthPushError as e:
            last = e
            continue
    raise SettingsError(
        f"placement stealth: {ref.shown} kept moving while fr wrote {rel}; "
        f"{_LEGACY_ATTEMPTS} compare-and-swap pushes were lost. Nothing was forced; run the "
        "command again"
    ) from last


def enter(root: Path, branch: str, ref: StealthRef) -> dict[str, str]:
    """Everything `up` and `run start` do under stealth before anything is written in the
    target: the tracking repo reachable with its branch, privacy, a branch that can name a
    feature, then the tracking worktree. Returns the marker's `tracking` entry."""
    from fr.placement.quiet import check_branch

    root = Path(root)
    check_reachable(ref, root)
    check_privacy(ref, origin_url(root), target_root=root)
    check_branch(branch)
    target = target_dir(root)
    ensure_worktree(root, ref)
    adopt_config_clone(root, ref)
    _REACHED.add(ref.text)
    return marker_entry(ref, target)


def from_tracking_repo(cwd: Path) -> StealthRef:
    """The tracking ref of the checkout at *cwd*, for a run started FROM the tracking repo:
    its origin (or its own path) and its current branch."""
    from fr.placement.quiet import head_branch

    shown = _git(Path(cwd), "rev-parse", "--show-toplevel")
    top = (
        Path(shown.stdout.strip()) if shown.returncode == 0 and shown.stdout.strip() else Path(cwd)
    )
    branch = head_branch(top)
    if branch is None:
        raise SettingsError(
            f"placement stealth: the tracking checkout {top} has a detached HEAD; name the "
            "tracking ref with --stealth <repo>@<branch>"
        )
    return StealthRef(origin_url(top) or str(top.resolve()), branch)


# --- the fatal state push ---------------------------------------------------------


def restore_files(wt: Path, files: Sequence[Path]) -> None:
    """Put each of *files* (written by THIS operation, in the tracking worktree *wt*) back
    to its bytes at HEAD, deleting one HEAD does not hold, with its index entry; empty
    directories it leaves are removed. Nothing else in *wt* is touched (review p4-r2: a
    concurrent workspace's pending file is not fr's to reset)."""
    top = wt.resolve()
    for f in files:
        path = Path(f).resolve()
        try:
            rel = path.relative_to(top).as_posix()
        except ValueError:
            continue
        if _git(wt, "cat-file", "-e", f"HEAD:{rel}").returncode == 0:
            _git(wt, "checkout", "HEAD", "--", rel)
            continue
        _git(wt, "rm", "--cached", "--quiet", "--ignore-unmatch", "--", rel)
        path.unlink(missing_ok=True)
        parent = path.parent
        while parent != top and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent


def _rollback(wt: Path, old: str, files: Sequence[Path]) -> None:
    """Drop the one commit this operation made (when it made one) and put *files* back as
    they were: a soft reset moves only the branch, so no other path's bytes or index entry
    move (review p4-r2: never `reset --hard`, which wiped a concurrent workspace's pending
    file). A commit already replayed on a newer tip keeps that tip under it."""
    if _git(wt, "rebase", "--abort").returncode != 0:
        pass  # no rebase in progress: the common case
    if _git(wt, "rev-parse", "HEAD").stdout.strip() != old:
        _git(wt, "reset", "--quiet", "--soft", "HEAD~1")
    restore_files(wt, files)


def _push(wt: Path, ref: StealthRef, *, expected_tip: str | None = None) -> None:
    """Push HEAD to the tracking branch compare-and-swap, and only as a fast-forward of
    the tip fr last saw (a HEAD beside that tip is replayed onto it first, p4-r1); on a
    lost race fetch, replay this commit on the new tip (features' paths are disjoint)
    and retry, bounded. Any other failure raises `StealthPushError`."""
    from fr.artifacts.commit import StealthPushError
    from fr.triage.gitseam import GitError, push_ref_cas, push_verb

    for _ in range(_PUSH_ATTEMPTS):
        old = _git(wt, "rev-parse", "--verify", "--quiet", _remote_ref(ref)).stdout.strip()
        if expected_tip is not None and (old != expected_tip or not _is_ancestor(wt, old, "HEAD")):
            raise StealthPushError("tracking tip changed; recheck the archive before retrying")
        if old and not _is_ancestor(wt, old, "HEAD") and not _replay(wt, old):
            # p4-r1: the lease alone would force HEAD over a tip it does not descend from
            raise StealthPushError(
                f"placement stealth: cannot replay this state commit on the tip of "
                f"{ref.shown}; the step is NOT recorded (R24)"
            )
        head = _git(wt, "rev-parse", "HEAD").stdout.strip()
        from fr.git_policy.boundaries import protect
        from fr.git_policy.push import PushRefusedError as BoundaryRefused

        try:
            protect(wt, _remote_ref(ref), head, code=False)
        except BoundaryRefused as exc:
            raise StealthPushError(str(exc)) from exc
        try:
            landed = push_ref_cas(
                wt, "origin", head, f"refs/heads/{ref.branch}", expected_old=old or None
            )
        except GitError as e:
            raise StealthPushError(
                f"placement stealth: the tracking repo {ref.shown_repo} {push_verb(e)} the state "
                f"push ({_said(str(e))}); the step is NOT recorded here (R24)"
            ) from e
        if landed:
            _git(wt, "update-ref", _remote_ref(ref), head)
            return
        if expected_tip is not None:
            raise StealthPushError("tracking tip changed; recheck the archive before retrying")
        try:
            _fetch(wt, ref)
        except SettingsError as e:
            raise StealthPushError(f"{e}; the step is NOT recorded (R24)") from e
        if not _replay(wt, _remote_ref(ref)):
            raise StealthPushError(
                f"placement stealth: cannot replay this state commit on the new tip of "
                f"{ref.shown}; the step is NOT recorded (R24)"
            )
    raise StealthPushError(
        f"placement stealth: {ref.shown} kept moving ({_PUSH_ATTEMPTS} attempts); the step is "
        "NOT recorded (R24)"
    )


def _dirty_elsewhere(wt: Path, mine: Sequence[Path]) -> list[str]:
    """Uncommitted changes in *wt* fr did not write: anything outside a feature's path.
    A change below `<target>/features/<id>/` is another workspace's pending write (it
    commits under this lock next), never in the way of a pathspec commit, and left alone
    (review p4-r2)."""
    status = _git(wt, "status", "--porcelain", "--untracked-files=no")
    if status.returncode:
        raise SettingsError(f"cannot read git status in {wt}: {status.stderr.strip()}")
    owned = {p.resolve() for p in mine}
    out = []
    for line in status.stdout.splitlines():
        rel = line[3:].split(" -> ")[-1]
        parts = Path(rel).parts
        if parts and tree_of(paths.STEALTH, parts[0]).holds(rel):
            continue
        if (wt / rel).resolve() not in owned:
            out.append(rel)
    return out


def commit_and_push(
    ref: StealthRef,
    wt: Path,
    files: Sequence[Path],
    message: str,
    commit: Callable[[Path, Sequence[Path], str], CommitOutcome],
    *,
    target_remote: str | None,
    target_root: Path | None = None,
    expected_tip: str | None = None,
) -> CommitOutcome:
    """R24: commit *files* in the tracking worktree *wt*, then push that commit
    compare-and-swap. A push that does not land rolls the worktree back to its bytes
    before this commit and raises `StealthPushError` (exit 2): the cursor never moves
    locally while the tracking ref did not.

    The privacy guard is held HERE, at the one push seam: a tracking repo more visible
    than *target_remote* (the target's origin) refuses before anything is committed,
    whichever caller got this far (R24 "privacy")."""
    from fr.artifacts.commit import CommitOutcome
    from fr.placement.quiet import fr_worktree_lock

    check_privacy(ref, target_remote, target_root=target_root)
    with fr_worktree_lock(wt):
        stray = _dirty_elsewhere(wt, files)
        if stray:
            return CommitOutcome(
                committed=False,
                reason=(
                    f"refusing to commit: the tracking worktree {wt} has uncommitted changes "
                    f"to {stray[0]}, which fr did not write; commit or discard them there"
                ),
            )
        old = _git(wt, "rev-parse", "HEAD").stdout.strip()
        from fr.git_policy.templates import fr_commit_kind

        outcome = commit(wt, files, message)
        # Publication and reconciliation belong to the run transaction for a
        # boundary. Its containing commit must survive even a rejected push.
        if not outcome.committed or fr_commit_kind(message) == "boundary":
            return outcome
        try:
            if expected_tip is None:
                _push(wt, ref)
            else:
                _push(wt, ref, expected_tip=expected_tip)
        except BaseException:
            _rollback(wt, old, files)
            raise
    return outcome


def push_pending(
    ref: StealthRef, wt: Path, *, target_remote: str | None, target_root: Path | None = None
) -> bool:
    """Push the tracking worktree's HEAD when it holds a commit the tracking ref does not
    (one whose push never ran: a crash between commit and push), under the worktree's
    lock and the privacy guard; True when it pushed. `StealthPushError` when refused."""
    from fr.placement.quiet import fr_worktree_lock

    check_privacy(ref, target_remote, target_root=target_root)
    with fr_worktree_lock(wt):
        head = _git(wt, "rev-parse", "HEAD").stdout.strip()
        tip = _git(wt, "rev-parse", "--verify", "--quiet", _remote_ref(ref)).stdout.strip()
        if not head or head == tip or (tip and _is_ancestor(wt, head, tip)):
            return False
        _push(wt, ref)
    return True


def plain_commit(wt: Path, files: Sequence[Path], message: str) -> CommitOutcome:
    """Commit exactly *files* in the tracking worktree (no product-branch policy applies:
    this is the tracking repo's branch, which may be its default)."""
    from fr.artifacts.commit import CommitOutcome

    rels = [str(Path(f).resolve().relative_to(wt.resolve())) for f in files]
    added = _git(wt, "add", "--", *rels)
    if added.returncode != 0:
        return CommitOutcome(committed=False, reason=added.stderr.strip())
    if not _git(wt, "diff", "--cached", "--name-only", "--", *rels).stdout.strip():
        return CommitOutcome(committed=False, reason="nothing to commit", unchanged=True)
    done = _git(wt, "commit", "--quiet", "--no-verify", "-m", message, "--", *rels)
    if done.returncode != 0:
        return CommitOutcome(committed=False, reason=done.stderr.strip())
    sha = _git(wt, "rev-parse", "HEAD").stdout.strip()
    return CommitOutcome(
        committed=True, reason="committed", paths=tuple(files), message=message, sha=sha
    )


# --- the product head (R24 "resume") ----------------------------------------------


def product_head(root: Path, branch: str) -> str | None:
    """The pushed head of the product branch (`refs/remotes/origin/<branch>`): the state
    only ever describes code that is already pushed (R24: code before state)."""
    done = _git(Path(root), "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}")
    return done.stdout.strip() or None if done.returncode == 0 else None


def write_product_head(
    root: Path, run_id: str, branch: str, *, before: Callable[[Path], None] = lambda path: None
) -> list[Path]:
    """Write the run's `heads.json` beside its cursor (R24 of spec 2026-11-04 "resume"): the
    target's remote and branch and the product head this state describes. The head is added to
    the feature's own `heads` too, where it outlives the branch; after the feature's merge there
    alone, below `after-merge/` (R5). *before* is given each file before it is written. The
    caller commits them with the step."""
    from fr.artifacts.bookkeeping import is_full_sha
    from fr.artifacts.layout import layout_for
    from fr.placement.ledger import known_merged

    layout = layout_for(root)
    path = layout.path("heads", run_id)
    head = product_head(root, branch)
    body = {
        "target_remote": origin_url(root),
        "target_branch": branch,
        "product_head": head,
    }
    home = layout.home_of(path)
    if home is not None and known_merged(root, home.feature):
        late = layout.bookkeeping(home.feature)
        for file in late.snapshot():
            before(file)
        full = head is not None and is_full_sha(head)
        wrote = late.add_head(str(head), merged=True) if full else None
        return [] if wrote is None else [wrote]
    before(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(body, indent=2, sort_keys=True) + "\n"
    if not path.is_file() or path.read_text() != text:
        path.write_text(text)
    if home is None or head is None or not is_full_sha(head):
        return [path]
    book = layout.bookkeeping(home.feature)
    for file in book.snapshot():
        before(file)
    added = book.add_head(head)
    return [path] if added is None else [path, added]


def read_placement_file(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise SettingsError(f"{path}: unreadable stealth placement file: {e}") from e
    if not isinstance(data, dict):
        raise SettingsError(f"{path}: unreadable stealth placement file: not an object")
    return data


@dataclass(frozen=True)
class Reconciled:
    """What resume found: `equal`, `branch-ahead` (the last step's bookkeeping is redone)
    or `state-ahead` (refused)."""

    verdict: str
    recorded: str | None
    branch_head: str | None


def reconcile(root: Path, recorded: str | None, branch: str) -> Reconciled:
    """R24 "resume": compare the product head the state recorded with the branch's pushed
    head. A state describing a commit the branch does not hold refuses, naming it."""
    head = product_head(root, branch)
    if recorded == head:
        return Reconciled("equal", recorded, head)
    if recorded is None:
        return Reconciled("branch-ahead", recorded, head)
    have = _git(Path(root), "cat-file", "-e", f"{recorded}^{{commit}}").returncode == 0
    if (
        head is not None
        and have
        and _git(Path(root), "merge-base", "--is-ancestor", recorded, head).returncode == 0
    ):
        return Reconciled("branch-ahead", recorded, head)
    raise SettingsError(
        f"placement stealth: the state describes product commit {recorded}, which "
        f"origin/{branch} does not hold (its head is {head or 'absent'}): the state is ahead "
        "of the code. Push that commit to the target, or resume on a host that has it (R24)"
    )


def note(message: str) -> None:
    print(f"fr: placement stealth: {message}", file=sys.stderr)


@dataclass(frozen=True)
class Resume:
    """What `fr isolation up --stealth … --resume <run-id>` found in the tracking repo."""

    branch: str
    placement_file: Path
    reconciled: Reconciled


def find_run(root: Path, ref: StealthRef, run_id: str) -> Path:
    """The placement file of *run_id* (its id, or the one it had before a conversion) in this
    target's directory of the tracking worktree, whichever feature holds it, or refuse naming
    where fr looked."""
    from fr.placement.unconverted import reader_layout

    wt = worktree_path(root, ref)
    try:
        layout = reader_layout(root, paths.STEALTH, root_in(wt, target_dir(root)))
        found = layout.find("heads", run_id)
    except paths.AmbiguousArtifactError as exc:
        raise SettingsError(f"placement stealth: {exc}; nothing to resume") from exc
    if found is None:
        raise SettingsError(
            f"placement stealth: {ref.shown} holds no run {run_id!r} for this target (looked "
            f"below {wt / target_dir(root)}); nothing to resume"
        )
    return found[1]


def prepare_resume(root: Path, ref: StealthRef, run_id: str) -> Resume:
    """R24 "resume", before any worktree of the target is made: the tracking repo checked
    (reachable, private enough), the run found, the product branch fetched from the
    target's remote, and the recorded product head reconciled with it. A state that is
    ahead of the code refuses here, naming the missing commit."""
    from fr.artifacts.bookkeeping import is_full_sha

    root = Path(root)
    check_reachable(ref, root)
    check_privacy(ref, origin_url(root), target_root=root)
    ensure_worktree(root, ref)
    _REACHED.add(ref.text)
    path = find_run(root, ref, run_id)
    data = read_placement_file(path)
    branch = data.get("target_branch")
    if not isinstance(branch, str) or not branch:
        raise SettingsError(f"{path}: records no target_branch; cannot resume {run_id}")
    if paths.unsafe_branch(branch) is not None:  # tracking-repo input (l-security-r2)
        raise SettingsError(
            f"{path}: its target_branch is no safe branch name "
            f"({paths.unsafe_branch(branch)}); cannot resume {run_id}"
        )
    fetched = network(
        ["git", "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{branch}:"
         f"refs/remotes/origin/{branch}"],
        root,
    )  # fmt: skip
    if fetched.returncode != 0:
        raise SettingsError(
            f"placement stealth: cannot fetch {branch!r} from the target's origin "
            f"({_said(fetched.stderr or 'git fetch failed')}); resume needs the code"
        )
    recorded = data.get("product_head")
    if recorded is not None and not (isinstance(recorded, str) and is_full_sha(recorded)):
        raise SettingsError(
            f"{path}: its product_head is no full commit sha; cannot resume {run_id}"
        )
    verdict = reconcile(root, recorded, branch)
    return Resume(branch, path, verdict)
