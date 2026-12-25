"""Executable and trust configuration that DEGRADES, never locks out (spec
2026-11-19-event-driven-a-la-carte R7 as amended; review finding p4-r3, plan decision
p4-degraded-not-lockout).

Under quiet and stealth three more kinds are executable or trust configuration: the repo's
workflow shapes (a `kind: cli` step's argv), its verification strategies (install and
scenario commands) and the profile declarations. When the configuration branch is not
enforced (`fr.config.protection`) and there is no independently authorized owner
snapshot under quiet (`fr.config.trust`), none of them refuses the command:

- a repo workflow shape or strategy is ignored, and the SHIPPED one of the same name is
  used (`usable_bytes` answers None), with the reason said once; so is one guarded file
  whose fallback is a shipped one, `.fr/stations.yaml` (`usable_text`);
- `profiles.yaml` is read, but every key outside `PROFILE_KEPT` is dropped, named, with
  the reason (`read_profiles`): each profile's `secrets` (the env-file names a container
  receives) and `ops` (the ops-trust mount and `FR_PROFILE`), the `forge`, `ci` and
  `tracking` blocks (a type or host override decides where fr sends credentials), the
  version-1 `backend` and `host`, and any key fr does not know. Profile names, purposes,
  the default profile and the stamp stay, so `fr isolation up`, `fr services` and the ops
  commands keep working on a free-plan private repo.

The same rule holds for R13's old paths in the product checkout: no configuration branch's
protection covers them, so their executable and trust content is degraded the same way.

A failed protection read (network, auth, a 5xx) or a failed fetch of the tip is not "not
enforced": an executor still refuses. Only a read-only caller (`fr services`, the forge
consumers of `fr._hosts`) takes the degraded view then, saying "protection unknown".
"""

from __future__ import annotations

import sys
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from fr.forge_body import escape_hidden

if TYPE_CHECKING:
    from fr.config.protection import Answer, NotEnforced
    from fr.config.space import ConfigSpace

PROFILE_KEPT_TOP: Final = ("schema_version", "default", "profiles")
"""The top-level keys of `profiles.yaml` an unprotected configuration branch keeps."""
PROFILE_KEPT_ENTRY: Final = ("purpose",)
"""The keys of one profile an unprotected configuration branch keeps."""

_SAID: set[str] = set()
"""Lines this process has said, so a command says each once."""

_TIP_FILES: dict[tuple[Path, str | None], frozenset[str]] = {}
"""`_tip_files` by product checkout and branch; cleared by `fr.config.protection` when it
fetches a tip or forgets its answers."""

_LACKS: dict[tuple[Path, str], bool] = {}
"""`_origin_lacks_branch` of a stealth space with no clone, asked of the network once: every
forge lookup reads the profiles."""

_WHOLE: set[Path] = set()
"""Product checkouts `usable_bytes` found to lack no branch. A refusal is never kept: the
remedy it names is a fetch."""

_BUILDING_CLIENT: ContextVar[bool] = ContextVar("fr_config_degraded_client", default=False)
"""True while the protection read itself builds the forge client: that client resolves the
forge from `profiles.yaml`, and must take the degraded view (an unprotected `forge.host`
must never choose the forge that answers whether the branch is protected)."""


def _say(line: str) -> None:
    """*line* once, as one line: it may hold a name or a message of a file nobody reviewed."""
    if line not in _SAID:
        _SAID.add(line)
        print(f"fr: {escape_hidden(line)}", file=sys.stderr)


def _old_path_reason(space: ConfigSpace) -> str:
    return (
        f"it is at its old path in the product checkout, which no {space.placement} "
        "configuration branch's protection covers; run `fr migrate artifacts --yes`"
    )


def _granted(space: ConfigSpace, below: str) -> tuple[bool, str | None]:
    """Whether an owner grant holds for *space* (spec 2026-12-quiet-config-trust), and *below*
    as the granted commit has it (None: not there)."""
    from fr.config import trust

    grant = trust.snapshot(space)
    if grant is None:
        return False, None
    return True, trust.read(space, grant.sha, below)


def _answer(space: ConfigSpace, what: str) -> Answer | None:
    """*space*'s protection answer; a failed read refuses, naming *what* fr will not do."""
    from fr.config import protection

    try:
        return protection.protection_of(space)
    except protection.ProtectionReadError as exc:
        raise protection.ProtectionReadError(f"fr will not {what}: {exc}") from exc


def _ignore_unprotected(space: ConfigSpace, below: str, answer: NotEnforced) -> None:
    from fr.config import protection

    where = f"{below} on {space.ref}"
    _say(f"{protection.ignored_line([below], answer, where)}; the shipped one is used")


def _unreviewed(path: Path, what: str, space: ConfigSpace) -> None:
    _say(
        f"ignoring {path} ({what}): it is not on the fetched tip of {space.ref}, so it is "
        "not reviewed; the shipped one is used"
    )


def usable_text(space: ConfigSpace, name: str, what: str) -> str | None:
    """The configuration file *name* (a `SPACE_FILES` key) to use, or None: use the shipped
    one. Under `repo`, the checkout's file, never in a clone that may lack the configuration
    branch (a quiet repo looks like a `repo` one there, so the file would be read unguarded):
    that refuses, file or no file. Under quiet, an owner grant's commit. Else:
    None when the configuration branch is known not to exist; None, said once when the branch
    or the checkout has the file, when the branch is not protected; else the fetched tip's
    file (None when the tip has none, said when the checkout has one). A missing
    configuration checkout changes no answer. A failed fetch, protection read, git read or
    decode refuses (`SettingsError`, `ProtectionError`): it never reads as no file."""
    from fr.config import protection
    from fr.config.space import _REPO, _below, branch_fetched
    from fr.settings import SettingsError

    if space.placement == _REPO:
        space.require_whole_clone(name, guarded=True)
        return space.text(name)
    below = _below(name)
    granted, text = _granted(space, below)
    if granted:  # the granted commit is the fetched tip
        if text is None and space.file(name).is_file():
            _unreviewed(space.file(name), what, space)
        return text
    if not branch_fetched(space) and _origin_lacks_branch(space):
        return None  # no configuration branch yet: the space declares nothing
    answer = _answer(space, what)
    if isinstance(answer, protection.NotEnforced):
        try:
            on_branch = space.at_default(name) is not None
        except UnicodeDecodeError:
            on_branch = True
        except SettingsError as exc:  # the shipped one is used either way
            _say(
                f"cannot tell whether {space.ref} holds {below} ({exc}), and {answer.branch} on "
                f"{answer.repo} is not protected ({answer.reason}); the shipped one is used"
            )
            return None
        if on_branch:
            _ignore_unprotected(space, below, answer)
        elif space.file(name).is_file():
            _unreviewed(space.file(name), what, space)
        return None
    protection.fetch_tip(space, what)
    try:
        text = space.at_default(name)
    except UnicodeDecodeError as exc:
        raise SettingsError(f"{space.tree_path(name)} on {space.ref} is not UTF-8") from exc
    if text is None and space.file(name).is_file():
        _unreviewed(space.file(name), what, space)
    return text


def usable_bytes(root: Path, path: Path, what: str) -> bytes | None:
    """The bytes of the repo workflow shape or strategy *path* to use, or None: ignore it and
    use the shipped one (said once). Under `repo`, the file, never in a clone that may lack the
    configuration branch, where it refuses as `usable_text` does; a file that is not there asks
    nothing, so a shipped one resolves in every clone. Under quiet and stealth, the
    fetched tip's bytes when the configuration branch is enforced; None when it is not, when
    the file is not on the tip (the checkout's copy is not reviewed), or when *path* is an
    old path in the product. With no configuration checkout the fetched branch says whether
    there is a file. A failed fetch or protection read refuses (`ProtectionError`)."""
    from fr.config import protection
    from fr.config.space import _REPO, config_space
    from fr.settings import SettingsError

    space = config_space(Path(root))
    if space.placement == _REPO:
        if not path.is_file():
            return None
        if space.product not in _WHOLE:  # a fold resolves a strategy per row: git is asked once
            space.require_whole_clone(f"{path.parent.name}/{path.name}", guarded=True)
            _WHOLE.add(space.product)
        return path.read_bytes()
    if not path.is_relative_to(space.dir):
        if not path.is_file():
            return None
        _say(f"ignoring {path} ({what}): {_old_path_reason(space)}; the shipped one is used")
        return None
    below = path.relative_to(space.dir).as_posix()
    granted, text = _granted(space, below)
    if granted:
        return text.encode() if text is not None else None
    if not space.checked_out:
        try:
            if below not in _tip_files(space):
                return None
        except SettingsError:
            pass  # `usable_text` says what an unreadable branch means here
        text = usable_text(space, below, what)
        return None if text is None else text.encode()
    if not path.is_file():
        return None
    answer = _answer(space, what)
    if isinstance(answer, protection.NotEnforced):
        _ignore_unprotected(space, below, answer)
        return None
    protection.fetch_tip(space, what)
    text = space.at_default(below)
    if text is None:
        _unreviewed(path, what, space)
        return None
    return text.encode()


def _tip_files(space: ConfigSpace) -> frozenset[str]:
    """Every file of the configuration branch's fetched tip, relative to `.fr/`: none when the
    branch is known not to exist. Asked of git once until something is fetched, for a fold
    looks a strategy up per row. Raises `SettingsError` when the tip cannot be read."""
    from fr.config.space import branch_fetched

    key = (space.product, space.tracking or space.ref)
    if key not in _TIP_FILES:
        lacks = not branch_fetched(space) and _origin_lacks_branch(space)
        _TIP_FILES[key] = frozenset(() if lacks else space.names_at_default(""))
    return _TIP_FILES[key]


def _tip_manifests(space: ConfigSpace, below: str) -> set[str]:
    """The manifests of the directory *below* on the fetched tip, for a space with no checkout.
    No names when the branch is known not to exist; one that cannot be read refuses, unless it is
    not protected: its files are ignored then, whatever they are."""
    from fr.config import protection
    from fr.settings import SettingsError

    try:
        files = _tip_files(space)
    except SettingsError as exc:
        answer = _answer(space, f"list {below}")
        if not isinstance(answer, protection.NotEnforced):
            raise
        _say(
            f"cannot list {below} on {space.ref} ({exc}), and {answer.branch} on {answer.repo} "
            f"is not protected ({answer.reason}); the shipped ones are used"
        )
        return set()
    paths = (Path(name) for name in files)
    return {p.stem for p in paths if p.parent == Path(below) and p.suffix == ".yaml"}


def manifest_listing(root: Path, repo_dir: Path, shipped: list[Path]) -> list[tuple[str, Path]]:
    """The names of a manifest kind and where each comes from. An owner grant makes the
    authorized tree, not the checkout, the repo inventory; with no configuration checkout the
    fetched tip is."""
    from fr import _shipped
    from fr.config import protection, trust
    from fr.config.space import config_space

    space = config_space(root)
    if not repo_dir.is_relative_to(space.dir):
        return _shipped.listing(repo_dir, shipped)
    below = repo_dir.relative_to(space.dir).as_posix()
    if (grant := trust.snapshot(space)) is None:
        found = None if space.checked_out else _tip_manifests(space, below)
        return _shipped.listing(repo_dir, shipped, repo_names=found)
    prefix = space.tree_path(below) + "/"
    names = protection._git_out(
        root, "--no-replace-objects", "ls-tree", "-z", "--name-only", grant.sha, "--", prefix
    )
    if names is None:
        raise protection.UncheckedTipError(f"cannot list {prefix} at {grant.sha}")
    repo_names = {Path(name).stem for name in names.split("\0") if name.endswith(".yaml")}
    return _shipped.listing(repo_dir, shipped, repo_names=repo_names)


def degrade_profiles(data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """*data* (a parsed `profiles.yaml`) without its security-relevant keys, and the dotted
    names of every key dropped."""
    kept: dict[str, Any] = {}
    dropped: list[str] = []
    for key, value in data.items():
        if key not in PROFILE_KEPT_TOP:
            dropped.append(str(key))
        elif key == "profiles" and isinstance(value, dict):
            entries: dict[str, Any] = {}
            for name, entry in value.items():
                if not isinstance(entry, dict):
                    entries[name] = entry
                    continue
                entries[name] = {k: v for k, v in entry.items() if k in PROFILE_KEPT_ENTRY}
                dropped += [f"profiles.{name}.{k}" for k in entry if k not in PROFILE_KEPT_ENTRY]
            kept[key] = entries
        else:
            kept[key] = value
    return kept, dropped


def lacks_configuration(space: ConfigSpace) -> bool:
    """Whether *space* is known to have no configuration branch yet, so it declares nothing."""
    from fr.config.space import branch_fetched

    return (
        space.ref is not None
        and not space.checked_out
        and not branch_fetched(space)
        and _origin_lacks_branch(space)
    )


def _origin_lacks_branch(space: ConfigSpace) -> bool:
    """Whether *space*'s configuration branch is known to be absent: origin answers
    `ls-remote` with no such branch (exit 2). Under stealth with no configuration clone the
    tracking repo is asked: a clone not made yet and one that was deleted look the same. A
    failed probe is not "absent" (lens review l-errors-r7)."""
    from fr.placement.quiet import _default_network
    from fr.settings import SettingsError

    repo = space.checkout if space.placement == "stealth" else space.product
    if space.ref is None:
        return True
    if not (repo / ".git").exists():
        if space.tracking is None:
            return True
        from fr.placement.stealth import _remote_has, config_ref, parse_ref

        key = (space.product, space.tracking)
        if key not in _LACKS:
            try:
                there = _remote_has(config_ref(parse_ref(space.tracking)), space.product)
            except SettingsError as exc:
                _say(f"cannot ask whether {space.ref.removeprefix('origin/')} exists: {exc}")
                there = True
            _LACKS[key] = not there
        return _LACKS[key]
    branch = space.ref.removeprefix("origin/")
    probe = _default_network(repo)(
        ["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"]
    )
    return probe.returncode == 2


def _harmless_services(product: Path, data: dict[str, Any]) -> dict[str, Any]:
    """The service declarations of *data* that send fr nowhere it would not go without them: a
    service that is off (dropping it would allow what it forbids), and a forge type for the
    origin's own host, which no file makes another forge when the host is a known one: a client
    of the wrong type asks its own default host."""
    from fr._hosts import DEFAULT_HOST_BACKENDS, origin_hostname

    def is_origins(type_: object, host: object) -> bool:
        origin = (origin_hostname(product) or "").lower()
        if not origin or (host is not None and str(host).lower() != origin):
            return False
        return DEFAULT_HOST_BACKENDS.get(origin, type_) == type_

    kept = {
        key: data[key]
        for key in ("ci", "tracking")
        if isinstance(data.get(key), dict) and data[key].get("type") == "none"
    }
    forge = data.get("forge")
    if isinstance(forge, dict) and is_origins(forge.get("type"), forge.get("host")):
        kept["forge"] = forge
    if "backend" in data and is_origins(data["backend"], data.get("host")):  # version 1
        kept |= {key: data[key] for key in ("backend", "host") if key in data}
    return kept


def product_profiles(space: ConfigSpace, cfg: Path, *, unknown_ok: bool = False) -> Any:
    """The profile declarations *cfg* under `repo`. In a clone that may lack the configuration
    branch the repo may be a quiet one and the file an old, unreviewed one: that refuses, or,
    with *unknown_ok* (read-only callers), keeps only what an unprotected branch keeps and the
    `_harmless_services`, with the reason said."""
    import yaml

    from fr.config.space import PROFILES
    from fr.settings import SettingsError

    there = cfg.is_file()
    unknown: SettingsError | None = None
    try:
        space.require_whole_clone(PROFILES, guarded=there)
    except SettingsError as exc:
        if not unknown_ok:
            raise
        unknown = exc
    data = (yaml.safe_load(cfg.read_text()) or {}) if there else {}
    if unknown is None:
        return data
    kept, dropped = degrade_profiles(data) if isinstance(data, dict) else ({}, [PROFILES])
    harmless = _harmless_services(space.product, data) if isinstance(data, dict) else {}
    kept |= harmless
    dropped = [key for key in dropped if key not in harmless]
    if not _BUILDING_CLIENT.get():
        if dropped:
            _say(f"ignoring {', '.join(dropped)} in {cfg}: {unknown}")
        elif not there:
            _say(f"reading no profile declarations: {unknown}")
    return kept


def read_profiles(space: ConfigSpace, cfg: Path, *, unknown_ok: bool = False) -> Any:
    """The profile declarations *cfg* under quiet or stealth (see the module docstring): the
    fetched tip's file in the configuration space, or an old path's file as the product's
    default branch has it committed. *unknown_ok* (read-only callers) takes the degraded view
    when the tip cannot be fetched or protection cannot be read, instead of refusing."""
    import yaml

    from fr.config import protection, trust
    from fr.config.space import PROFILES, branch_fetched

    what = "read the profile declarations (secrets, ops, services)"
    unknown: str | None = None
    in_space = cfg == space.file(PROFILES)
    if in_space:
        try:
            grant = trust.snapshot(space)
            if grant is not None:
                text = trust.read(space, grant.sha, PROFILES)
                return None if text is None else yaml.safe_load(text) or {}
        except protection.ProtectionError as exc:
            if not unknown_ok:
                raise
            unknown = str(exc)
        known = branch_fetched(space)
        try:
            protection.fetch_tip(space, what)
        except protection.UncheckedTipError as exc:
            if not known and _origin_lacks_branch(space):
                return {}  # no configuration branch yet: the space declares nothing
            if not unknown_ok:  # lens review l-errors-r7: unknown is not absent
                raise
            if not known:
                _say(f"reading no profile declarations: protection unknown ({exc})")
                return {}
            unknown = str(exc)
        except protection.ProtectionError as exc:
            # No forge protects the branch, so fr never fetches it: the last fetched tip.
            if not known:
                if _origin_lacks_branch(space):
                    return {}
                if not unknown_ok:
                    raise
                _say(f"reading no profile declarations: {space.ref} was never fetched ({exc})")
                return {}
        text = space.at_default(PROFILES)
        where = f"{PROFILES} on {space.ref}"
    else:
        if not cfg.is_file():
            return {}
        from fr.settings.load import read_at_default

        rel = cfg.relative_to(space.product).as_posix()
        text = read_at_default(space.product, rel)
        where = f"{rel} on the default branch"
    if text is None:
        return {}
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        return data
    kept, dropped = degrade_profiles(data)
    if not dropped or _BUILDING_CLIENT.get():
        return kept if dropped else data
    if not in_space:
        reason = _old_path_reason(space)
    elif unknown is not None:
        reason = f"protection unknown ({unknown})"
    else:
        try:
            answer = protection.protection_of(space)
        except protection.ProtectionReadError as exc:
            if not unknown_ok:
                raise protection.ProtectionReadError(f"fr will not {what}: {exc}") from exc
            answer = None
            reason = f"protection unknown ({exc})"
        if isinstance(answer, protection.Enforced):
            return data
        if isinstance(answer, protection.NotEnforced):
            reason = (
                f"{answer.branch} on {answer.repo} is not protected ({answer.reason}); "
                f"{protection.fix_text(answer.branch)}"
            )
    _say(f"ignoring {', '.join(dropped)} in {where}: {reason}")
    return kept
