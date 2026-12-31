"""Load a repo's settings from the DEFAULT REF (spec 2026-11-04-repo-feature-settings, R2, R4).

The policy keys are read from the default branch's revision of `.fr/settings.yaml`,
never the working tree: a branch that edits them gets no effect until the edit lands
there, so a branch can never relax its own controls. An edit that has not landed is
reported (`pending_edit`), not applied.

R2's resolution order: (1) a remote WITH tracking refs reads its default (refusing
when none resolves); (2a) no remote reads the local default branch (defaults when there
is none); (2b) a remote never fetched is built-in defaults with a note, never a local
branch; (3) a CI context where none of these found a ref reads HEAD's committed tree,
with one stderr notice.
"""

from __future__ import annotations

import dataclasses
import os
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

import yaml
from pydantic import BaseModel

from fr.config.space import rel
from fr.git import (
    GitMissingError,
    GitRefusal,
    GitUnavailableError,
    broken_refs_refusal,
    broken_tracking_refs,
    git_answer,
    remote_default_ref,
    remote_name,
)
from fr.settings import SettingsError
from fr.settings.model import PLACEMENTS, Settings, parse_settings
from fr.yamlio import load_foreign

SETTINGS_PATH: Final = rel("settings")
SERVABLE_PLACEMENTS: Final = frozenset({"repo", "quiet", "stealth"})
"""The placements this fr can serve."""
STEALTH_GIT: Final = {"push": "ask", "pr": "ask"}
"""The git keys stealth sets itself (epic D7, alacarte R7): `fr push` of the product
branch and `fr pr create` wait for the operator's confirmation."""

Source = Literal["remote", "local", "head", "defaults", "quiet", "stealth"]
"""Where the policy came from: R2 step 1, step 2, the CI exception, nowhere, (quiet) the
`fr` branch's root `settings.yaml` (`fr.placement.quiet`), or (stealth) the target's file
on the tracking ref (`fr.placement.stealth`)."""


@dataclass(frozen=True)
class EffectiveSettings:
    settings: Settings
    sources: dict[str, str]
    """Dotted key -> `default` or `repo`, for every leaf key."""
    ref: str | None
    ref_note: str
    pending_edit: str | None
    source: Source = "defaults"
    """Which R2 step supplied `ref` (`fr settings show` reports it)."""
    contrary: tuple[str, ...] = ()
    """Under stealth, the forge keys (and `git.push`/`git.pr`) the tracking file sets
    explicitly to something other than stealth's own value (R5 refuses them,
    `stealth-forge-explicit`)."""
    config_pr: str | None = None
    """Under stealth, the tracking file's own `git.pr`, before stealth forces `ask`: the
    configuration-change PRs fr opens on the tracking repo follow it (alacarte R8)."""


_CACHE: dict[tuple[str, str], tuple[Settings, dict[str, str]]] = {}
_NOTICED: set[tuple[str, str]] = set()
"""(root, sha) pairs whose CI HEAD-source notice was printed: one notice per process."""


def _leaf_keys(model: Any, prefix: str = "") -> list[str]:
    keys: list[str] = []
    for name, field in type(model).model_fields.items():
        value = getattr(model, name)
        dotted = f"{prefix}{field.alias or name}"
        if isinstance(value, BaseModel):
            keys.extend(_leaf_keys(value, f"{dotted}."))
        else:
            keys.append(dotted)
    return keys


def _present(data: object, dotted: str) -> bool:
    node = data
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


_NO_REPOSITORY: Final = "not a git repository (or any"
"""git's words for "no repository here". They are its words for a damaged `.git` directory
too, so `_damaged_repository` looks before they are believed."""


def _in_repo(root: Path) -> bool:
    """Whether *root* is in a git repository. A git that fails for any other reason than
    finding none raises: its settings were not read, which is not "no settings"."""
    done = git_answer(root, "rev-parse", "--git-dir")
    if done.returncode == 0:
        return True
    if _NO_REPOSITORY in done.stderr:
        if damaged := _damaged_repository(root):
            raise SettingsError(f"git cannot read the repository at {damaged}")
        return False
    raise SettingsError(f"cannot read the repository at {root}: {done.stderr.strip()}")


def _damaged_repository(root: Path) -> Path | None:
    """The `.git` git passed over at *root* or above it, although it holds a repository's parts
    or cannot be listed. An empty `.git` directory is no repository, and one git reads when
    asked there is above where it was told to stop looking."""
    here = Path(root).resolve()
    for folder in (here, *here.parents):
        try:
            found = bool({"HEAD", "objects", "refs"} & set(os.listdir(folder / ".git")))
        except FileNotFoundError:
            continue
        except OSError:  # a linked worktree's `.git` file, or a directory nobody may list
            found = True
        if found:
            read = git_answer(folder, "rev-parse", "--git-dir").returncode == 0
            return None if read else folder / ".git"
    return None


def _unanswered(exc: GitUnavailableError) -> SettingsError:
    """git is there and did not answer (a timeout, an OS error): the settings are unread, and
    never the defaults, which may allow what they forbid (super-fr#2253)."""
    return SettingsError(f"cannot read the settings: {exc}")


_SHOWN: dict[tuple[str, str, str], str | None] = {}
"""(directory, commit sha, path) -> what `_show` read: a commit's tree never changes, and every
fr process loads the settings several times (#2354). The directory is part of the question:
`git ls-tree` answers relative to where it runs, and another repository may not hold the
commit. A read that failed is not kept, and a name that is no object id (`HEAD`) is asked of
git every time."""
_OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def _show(root: Path, sha: str, path: str = SETTINGS_PATH) -> str | None:
    """*path* at commit *sha*: None only when the commit's tree has no such path.

    Any other git failure is a read failure and raises: it must never read as "absent"
    (which means defaults).
    """
    if not _OBJECT_ID.fullmatch(sha):
        return _show_from_git(root, sha, path)
    key = (str(Path(root).resolve()), sha, path)
    if key not in _SHOWN:
        _SHOWN[key] = _show_from_git(root, sha, path)
    return _SHOWN[key]


def _show_from_git(root: Path, sha: str, path: str) -> str | None:
    listed = git_answer(root, "ls-tree", "--name-only", sha, "--", path)
    if listed.returncode != 0:
        raise SettingsError(
            f"cannot read {path} at {sha[:12]}: git ls-tree failed: {listed.stderr.strip()}"
        )
    if not listed.stdout.strip():
        return None
    done = git_answer(root, "show", f"{sha}:{path}")
    if done.returncode != 0:
        raise SettingsError(
            f"cannot read {path} at {sha[:12]}: git show failed: {done.stderr.strip()}"
        )
    return done.stdout


show_at_commit = _show
"""*path* at a commit: the reader the quiet switch (`fr.placement.quiet`) shares."""


def _commit_of(root: Path, qualified_ref: str) -> str | None:
    """The commit a FULLY QUALIFIED ref names, or None when there is no such ref. Never a
    short name: a local branch called `origin/main` would shadow the remote-tracking ref in
    git's DWIM order. A ref whose commit git cannot read refuses: it is not "no such ref"."""
    done = git_answer(root, "rev-parse", "--verify", "--quiet", f"{qualified_ref}^{{commit}}")
    if done.returncode == 0 and done.stdout.strip():
        return done.stdout.strip()
    bare = git_answer(root, "rev-parse", "--verify", "--quiet", qualified_ref)
    if (done.returncode, bare.returncode) == (1, 1) and not _ref_file(root, qualified_ref):
        return None
    why = (done.stderr or bare.stderr).strip() or "its commit is not readable"
    raise SettingsError(f"cannot read {qualified_ref} in {root}: {why}")


def _ref_file(root: Path, qualified_ref: str) -> bool:
    """Whether the repository holds *qualified_ref* although git says there is none: a file
    git calls broken (not a commit's name) or may not open. An unborn `HEAD` is no such ref."""
    from fr.placement.quiet import _ref_sha

    if not qualified_ref.startswith("refs/"):
        return False
    return _ref_sha(_common_dir(root), qualified_ref) is not None


def _common_dir(root: Path) -> Path:
    """The repository's common directory, asked of git: *root* may be below its toplevel."""
    done = git_answer(root, "rev-parse", "--git-common-dir")
    if done.returncode != 0:
        raise SettingsError(f"cannot read the repository at {root}: {done.stderr.strip()}")
    return root / done.stdout.strip()


def _init_default(root: Path) -> str:
    """git's `init.defaultBranch`, "" when it is not configured (exit 1, and no other)."""
    done = git_answer(root, "config", "init.defaultBranch")
    if done.returncode not in (0, 1):
        raise SettingsError(
            f"cannot read git's configuration in {root}: git config exited {done.returncode}: "
            f"{done.stderr.strip() or 'no output'}"
        )
    return done.stdout.strip()


def _has_tracking_refs(root: Path, remote: str) -> bool:
    """Whether anything was fetched from *remote*. git lists no ref it cannot read and still
    exits 0, so a ref file it did not list refuses: that remote is not "never fetched"."""
    prefix = f"refs/remotes/{remote}/"  # below it, names anyone may have pushed
    done = git_answer(
        root, "for-each-ref", "--count=1", "--format=%(refname)", prefix, errors="surrogateescape"
    )
    if done.returncode != 0:
        raise SettingsError(
            f"cannot list refs/remotes/{remote}/*: git for-each-ref failed: {done.stderr.strip()}"
        )
    if done.stdout.strip():
        return True
    broken = broken_tracking_refs(root, remote)
    if isinstance(broken, GitRefusal):
        raise SettingsError(broken.reason)
    if broken:
        raise SettingsError(broken_refs_refusal(remote, broken).reason)
    return False


def _head_source(root: Path) -> tuple[str | None, str | None, str, Source]:
    """R2's CI exception: HEAD's COMMITTED tree, never the working tree."""
    sha = _commit_of(root, "HEAD")
    if sha is None:
        return None, None, "CI, no default ref and no HEAD commit: defaults", "defaults"
    note = f"CI, no default ref: read from HEAD's committed tree ({sha[:12]})"
    key = (str(root), sha)
    if key not in _NOTICED:
        _NOTICED.add(key)
        print(f"fr: settings: {note}", file=sys.stderr)
    return "HEAD", sha, note, "head"


def _resolve_source(root: Path) -> tuple[str | None, str | None, str, Source]:
    """(qualified ref, commit sha, note, source) of the policy source, in R2's order."""
    from fr.artifacts.trigger import in_ci

    remote = remote_name(root)
    if isinstance(remote, GitRefusal):
        raise SettingsError(f"cannot establish the default branch: {remote.reason}")
    if remote is not None and _has_tracking_refs(root, remote):
        # Step 1: the policy source is the remote default, never a local branch (an
        # unpushed local edit would be a branch relaxing its own controls).
        named = remote_default_ref(root)
        if isinstance(named, GitRefusal):
            raise SettingsError(f"cannot establish the default branch: {named.reason}")
        if named is None:
            configured = _init_default(root)
            if configured:
                qualified = f"refs/remotes/{remote}/{configured}"
                if _commit_of(root, qualified) is not None:
                    named = f"{remote}/{configured}"
        if named is not None:
            qualified = f"refs/remotes/{named}"
            sha = _commit_of(root, qualified)
            if sha is None:
                raise SettingsError(f"{qualified} does not name a commit; run `git fetch {remote}`")
            return qualified, sha, f"read from {named}", "remote"
        if in_ci():
            return _head_source(root)
        raise SettingsError(
            f"cannot find the default branch of remote `{remote}`: no "
            f"refs/remotes/{remote}/HEAD and no {remote}/main or {remote}/master. "
            f"Run `git fetch {remote}` and "
            f"`git remote set-head {remote} -a`"
        )
    if remote is not None:
        # Step 2b: a remote with no tracking refs yet (the bootstrap state). Never a local
        # branch: deleting tracking refs locally must not hand the policy to one.
        if in_ci():
            return _head_source(root)
        return (
            None,
            None,
            f"remote `{remote}` has no tracking refs yet; using built-in defaults "
            "until it is fetched",
            "defaults",
        )
    # Step 2a: no remote at all reads the local default branch.
    configured = _init_default(root)
    for name in dict.fromkeys(n for n in (configured, "main", "master") if n):
        qualified = f"refs/heads/{name}"
        sha = _commit_of(root, qualified)
        if sha is not None:
            return qualified, sha, f"no origin default branch: read local {name}", "local"
    if in_ci():
        return _head_source(root)
    return None, None, "no default branch found: defaults", "defaults"


def parse_target_text(text: str | None, source: str) -> tuple[Any, Settings]:
    """A stealth target's settings file, validated: its YAML, its schema, and no
    `placement` other than `stealth`. One validation for the stealth settings read and the
    stealth `fr settings sync` (verification v-r4), as quiet's `parse_switch_text` is for
    the quiet switch. Raises `SettingsError`."""
    data = _yaml_of(text, source)
    settings = parse_settings(data, source=source)
    if _present(data, "placement") and settings.placement != "stealth":
        raise SettingsError(
            f"{source}: placement: {settings.placement} cannot be set in a target's stealth "
            "settings file; it says `placement: stealth` (or nothing)"
        )
    return data, settings


def default_commit(repo_root: Path) -> tuple[str, str] | None:
    """`(qualified ref, commit sha)` of the default ref `read_at_default` reads (None: no
    default ref). Raises `SettingsError` like it."""
    root = Path(repo_root)
    try:
        if not _in_repo(root):
            return None
        ref, sha, _, _ = _resolve_source(root)
    except GitMissingError:
        return None
    except GitUnavailableError as exc:
        raise _unanswered(exc) from exc
    return None if sha is None or ref is None else (ref, sha)


def read_at_default(repo_root: Path, path: str) -> str | None:
    """*path* as the default ref's commit has it (None: absent, or no default ref).

    The one reader of a policy-adjacent file: same SHA the settings come from, never
    the working tree. Raises `SettingsError` on a read failure or an unresolvable remote.
    """
    root = Path(repo_root)
    try:
        if not _in_repo(root):
            return None
        _, sha, _, _ = _resolve_source(root)
        return None if sha is None else _show(root, sha, path)
    except GitMissingError:
        return None
    except GitUnavailableError as exc:
        raise _unanswered(exc) from exc


def _pending(root: Path, committed: str | None) -> str | None:
    path = root / SETTINGS_PATH
    try:
        current = path.read_text() if path.is_file() else None
    except OSError:
        return None
    if current == committed:
        return None
    return (
        f"{SETTINGS_PATH} differs from the default branch's revision; the edit has no effect "
        "until it lands there"
    )


def _yaml_of(text: str | None, source: str) -> object:
    if text is None:
        return None
    try:
        return load_foreign(text)
    except yaml.YAMLError as e:
        raise SettingsError(f"{source}: not valid YAML: {e}") from e


yaml_of = _yaml_of


def unservable_placement(placement: str, source: str) -> SettingsError:
    """R4's refusal of a placement this fr cannot yet serve: the one wording, shared by
    the loader and the path resolver (`fr.artifacts.paths.space_for`)."""
    return SettingsError(
        f"{source}: placement: {placement} is not yet available in this fr (only "
        f"{', '.join(f'`{p}`' for p in sorted(SERVABLE_PLACEMENTS))} are served)"
    )


def _servable(settings: Settings, source: str) -> Settings:
    if settings.placement not in SERVABLE_PLACEMENTS:
        assert settings.placement in PLACEMENTS
        raise unservable_placement(settings.placement, source)
    return settings


def _repo_file(settings: Settings) -> Settings:
    """`.fr/settings.yaml` is the `repo` placement's file, so it says `repo` (§3.A: the
    placement must match where the file lives). Quiet is switched on by `fr-config`."""
    if settings.placement == "stealth":
        raise SettingsError(
            f"{SETTINGS_PATH}: placement: stealth cannot be set in repo settings: stealth is "
            "chosen per run, never by repo settings (R24). Start the run with "
            "`fr isolation up --stealth <tracking-repo>@<branch>` (or fr-goal mode=stealth)"
        )
    if settings.placement != "repo":
        raise SettingsError(
            f"{SETTINGS_PATH}: placement: {settings.placement} is not set here: this file is "
            "the `repo` placement's. Quiet is switched on by .fr/settings.yaml on the "
            "orphan `fr-config` branch. Remove the misplaced key and run "
            "`fr placement move --to quiet` to carry this repo's settings"
        )
    return settings


def _quiet(root: Path) -> EffectiveSettings | None:
    """R2 under quiet: the policy is the switch, `origin/fr-config:.fr/settings.yaml`
    (spec 2026-11-19-event-driven-a-la-carte R5), or the old root settings.yaml on `fr`
    when that is the only one (R13), read by commit. A `.fr/settings.yaml` on the default
    branch is ignored, and the note says so."""
    from fr.placement.quiet import switch

    found = switch(root)
    if found is None:
        return None
    settings = found.settings
    sources = {k: ("quiet" if _present(found.data, k) else "default") for k in _leaf_keys(settings)}
    note = f"quiet: read from {found.source} ({found.sha[:12]})"
    try:
        _, sha, _, _ = _resolve_source(root)
        ignored = sha is not None and _show(root, sha) is not None
    except SettingsError, GitUnavailableError:
        ignored = False
    if ignored:
        note += f"; {SETTINGS_PATH} on the default branch is ignored under quiet"
    return EffectiveSettings(settings, sources, found.ref, note, None, "quiet")


_STEALTH_NOTICED: set[str] = set()


def _stealth(root: Path) -> EffectiveSettings | None:
    """R2 under stealth: the policy is `<target-dir>/.fr/settings.yaml` on the tracking
    repo's `<branch>-config`, read by commit in the configuration clone (spec
    2026-11-19-event-driven-a-la-carte R5), or the old `<target-dir>/settings.yaml` on the
    tracking ref when the configuration branch holds none (R13); the two differing
    refuses, naming both (R6). Past the end of S1's transition (fr 9.2) the old file is not
    read: a target whose settings are only there is refused naming the migration, and the
    two are never compared (spec 2026-11-28-s1-followups R4). A target's
    `.fr/settings.yaml` is ignored and fr prints that it was. Stealth sets the forge keys
    itself (R5, R24): the effective values are always the quiet ones, and an explicit
    contrary value is reported in `contrary` for `fr settings check` and `fr run start`
    to refuse."""
    from fr.placement.stealth import (
        LEGACY_TARGET_SETTINGS,
        QUIET_FORGE,
        TARGET_SETTINGS,
        command_ref,
        config_ref,
        marker_tracking,
        worktree_path,
    )

    found = marker_tracking(root)
    if found is None:
        return None
    ref, target = found
    wt = worktree_path(root, ref)
    qualified = f"refs/remotes/origin/{ref.branch}"
    old_rel = f"{target}/{LEGACY_TARGET_SETTINGS}"
    sha = _commit_of(wt, qualified) if (wt / ".git").exists() else None
    if sha is None:
        raise SettingsError(
            f"placement stealth: cannot read the tracking ref {ref.shown} in {wt}; re-run "
            f"`fr isolation up --stealth {command_ref(ref.text)}` (R24 fail-fast)"
        )
    old_text = _show(wt, sha, old_rel)
    cref = config_ref(ref)
    clone = worktree_path(root, cref)
    new_rel = f"{target}/{TARGET_SETTINGS}"
    new_sha = (
        _commit_of(clone, f"refs/remotes/origin/{cref.branch}")
        if (clone / ".git").exists()
        else None
    )
    new_text = _show(clone, new_sha, new_rel) if new_sha is not None else None
    if new_text is not None and old_text is not None and new_text != old_text:
        from fr.placement.stealth import settle_differing_target

        settle_differing_target(root, ref, target, new_text, f"{new_sha or ''}"[:12], sha[:12])
    text: str | None
    if new_text is not None and new_sha is not None:
        text, rel_path, sha, source = new_text, new_rel, new_sha, f"{cref.shown}:{new_rel}"
        qualified = f"refs/remotes/origin/{cref.branch}"
    else:
        from fr.config import transition

        if old_text is not None and transition.refuses_old_read():
            # Past the end of S1's transition (spec 2026-11-28-s1-followups R4).
            raise transition.old_path_refusal(f"{ref.shown}:{old_rel}", f"{cref.shown}:{new_rel}")
        text, rel_path, source = old_text, old_rel, f"{ref.shown}:{old_rel}"
    data, settings = parse_target_text(text, source)
    contrary = tuple(
        f"forge.{key}"
        for key, value in QUIET_FORGE.items()
        if _present(data, f"forge.{key}") and getattr(settings.forge, key) != value
    ) + tuple(
        # D7 (alacarte R7): code reaches the target only after the operator confirms.
        f"git.{key}"
        for key, value in STEALTH_GIT.items()
        if _present(data, f"git.{key}") and getattr(settings.git, key) != value
    )
    config_pr = settings.git.pr
    settings = settings.model_copy(
        update={
            "placement": "stealth",
            "forge": settings.forge.model_copy(update=dict(QUIET_FORGE)),
            "git": settings.git.model_copy(update=dict(STEALTH_GIT)),
        }
    )
    sources = {k: ("stealth" if _present(data, k) else "default") for k in _leaf_keys(settings)}
    for key in QUIET_FORGE:
        sources[f"forge.{key}"] = "stealth"
    for key in STEALTH_GIT:
        sources[f"git.{key}"] = "stealth"
    note = f"stealth: read from {source} ({sha[:12]}); the forge keys are stealth's own"
    try:
        _, own, _, _ = _resolve_source(root)
        ignored = own is not None and _show(root, own) is not None
    except SettingsError, GitUnavailableError:
        ignored = False
    if ignored:
        note += f"; the target's {SETTINGS_PATH} is ignored under stealth"
        if str(root) not in _STEALTH_NOTICED:
            _STEALTH_NOTICED.add(str(root))
            print(
                f"fr: settings: placement stealth: the target's {SETTINGS_PATH} is ignored; "
                f"the tracking repo's {rel_path} wins (R24)",
                file=sys.stderr,
            )
    return EffectiveSettings(
        settings,
        sources,
        qualified,
        note,
        None,
        "stealth",
        contrary=contrary,
        config_pr=config_pr,
    )


def parse_settings_text(text: str | None, *, source: str, servable: bool = True) -> Settings:
    """A settings file's text (None: absent, the defaults) as `Settings`, by the same
    closed, strict model and placement check the checkout reader applies.

    `servable=False` skips only the placement check, for a caller that decides what a
    valid placement means itself (the `origin/fr` switch, `fr.artifacts.paths`)."""
    settings = parse_settings(_yaml_of(text, source), source=source)
    return _servable(settings, source) if servable else settings


_ONCE: ContextVar[dict[Path, EffectiveSettings] | None] = ContextVar(
    "fr_settings_once", default=None
)


@contextmanager
def read_once() -> Iterator[None]:
    """Inside, each root's settings are read once: for a check of commits nothing changes
    while it runs (`fr.placement.convert_check`), which asks for them at every run it judges
    (#2354). A refusal is not kept: it is asked again, and refused again."""
    token = _ONCE.set({})
    try:
        yield
    finally:
        _ONCE.reset(token)


def load_settings(repo_root: Path) -> EffectiveSettings:
    """The effective settings of *repo_root*, with per-key provenance.

    Raises `SettingsError` for an unparseable or invalid file, for a placement this
    fr cannot serve and for a git that is there but did not answer — the refusal is the
    loader's, so every reader gets it. With no git at all the defaults hold.
    """
    root = Path(repo_root)
    once = _ONCE.get()
    if once is not None and root in once:
        read = once[root]
        return dataclasses.replace(read, sources=dict(read.sources))
    try:
        read = _load(root)
    except GitMissingError:
        read = _defaults(root, "git unavailable: defaults")
    except GitUnavailableError as exc:
        raise _unanswered(exc) from exc
    if once is not None:
        once[root] = dataclasses.replace(read, sources=dict(read.sources))
    return read


def _defaults(root: Path, note: str) -> EffectiveSettings:
    settings = parse_settings({}, source="defaults")
    sources = dict.fromkeys(_leaf_keys(settings), "default")
    return EffectiveSettings(settings, sources, None, note, _pending(root, None))


def _load(root: Path) -> EffectiveSettings:
    if not _in_repo(root):
        return _defaults(root, "not a git repo")
    outside = _stealth(root) or _quiet(root)
    if outside is not None:
        return outside
    ref, sha, note, source = _resolve_source(root)
    if ref is None or sha is None:
        return _defaults(root, note)
    text = _show(root, sha)
    pending = _pending(root, text)
    key = (str(root), sha)
    cached = _CACHE.get(key)
    if cached is None:
        data = _yaml_of(text, SETTINGS_PATH)
        settings = _repo_file(_servable(parse_settings(data, source=SETTINGS_PATH), SETTINGS_PATH))
        sources = {k: ("repo" if _present(data, k) else "default") for k in _leaf_keys(settings)}
        cached = (settings, sources)
        _CACHE[key] = cached
    settings, sources = cached
    return EffectiveSettings(settings, dict(sources), ref, note, pending, source)
