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

if TYPE_CHECKING:
    from fr.config.protection import Answer, NotEnforced
    from fr.config.space import ConfigSpace

PROFILE_KEPT_TOP: Final = ("schema_version", "default", "profiles")
"""The top-level keys of `profiles.yaml` an unprotected configuration branch keeps."""
PROFILE_KEPT_ENTRY: Final = ("purpose",)
"""The keys of one profile an unprotected configuration branch keeps."""

_SAID: set[str] = set()
"""Lines this process has said, so a command says each once."""

_BUILDING_CLIENT: ContextVar[bool] = ContextVar("fr_config_degraded_client", default=False)
"""True while the protection read itself builds the forge client: that client resolves the
forge from `profiles.yaml`, and must take the degraded view (an unprotected `forge.host`
must never choose the forge that answers whether the branch is protected)."""


def _say(line: str) -> None:
    if line not in _SAID:
        _SAID.add(line)
        print(f"fr: {line}", file=sys.stderr)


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


def _branch_known_absent(space: ConfigSpace) -> bool:
    """Whether *space*'s configuration branch is known not to exist. `_origin_lacks_branch`
    reads a stealth clone that is not there as "not created yet"; a clone can also be deleted,
    so here the tracking repo is asked then, and one that cannot answer refuses."""
    if space.placement != "stealth" or (space.checkout / ".git").exists():
        return _origin_lacks_branch(space)
    from fr.placement.stealth import _remote_has, config_ref, parse_ref

    assert space.tracking is not None
    return not _remote_has(config_ref(parse_ref(space.tracking)), space.product)


def _checkout_text(space: ConfigSpace, name: str) -> str | None:
    """Under `repo`, *name* as the checkout has it. None: no such file. The stand-in for
    `ConfigSpace.text` (#2196) until main has it: the one place that takes it."""
    from fr.config.space import rel
    from fr.settings import SettingsError

    try:
        return space.file(name).read_text(encoding="utf-8")
    except FileNotFoundError, NotADirectoryError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise SettingsError(f"{rel(name)} is unusable: {exc}") from exc


def usable_text(space: ConfigSpace, name: str, what: str) -> str | None:
    """The configuration file *name* (a `SPACE_FILES` key) to use, or None: use the shipped
    one. Under `repo`, the checkout's file. Under quiet and stealth: an owner grant's commit;
    None when the configuration branch is known not to exist; None, said once when the branch
    or the checkout has the file, when the branch is not protected; else the fetched tip's
    file (None when the tip has none, said when the checkout has one). A missing
    configuration checkout changes no answer. A failed fetch, protection read, git read or
    decode refuses (`SettingsError`, `ProtectionError`): it never reads as no file."""
    from fr.config import protection
    from fr.config.space import _REPO, _below, branch_fetched
    from fr.settings import SettingsError

    if space.placement == _REPO:
        return _checkout_text(space, name)
    below = _below(name)
    granted, text = _granted(space, below)
    if granted:
        return text
    if not branch_fetched(space) and _branch_known_absent(space):
        return None  # no configuration branch yet: the space declares nothing
    answer = _answer(space, what)
    if isinstance(answer, protection.NotEnforced):
        try:
            on_branch = space.at_default(name) is not None
        except UnicodeDecodeError:
            on_branch = True
        except SettingsError:  # no fetched tip here: the shipped one is used either way
            _say(
                f"cannot tell whether {space.ref} holds {below}, and {answer.branch} on "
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
    use the shipped one (said once). Under `repo`, the file. Under quiet and stealth, the
    fetched tip's bytes when the configuration branch is enforced; None when it is not, when
    the file is not on the tip (the checkout's copy is not reviewed), or when *path* is an
    old path in the product. A failed fetch or protection read refuses (`ProtectionError`)."""
    from fr.config import protection
    from fr.config.space import _REPO, config_space

    space = config_space(Path(root))
    if space.placement == _REPO:
        return path.read_bytes() if path.is_file() else None
    if not path.is_relative_to(space.dir):
        if not path.is_file():
            return None
        _say(f"ignoring {path} ({what}): {_old_path_reason(space)}; the shipped one is used")
        return None
    below = path.relative_to(space.dir).as_posix()
    granted, text = _granted(space, below)
    if granted:
        return text.encode() if text is not None else None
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


def manifest_listing(root: Path, repo_dir: Path, shipped: list[Path]) -> list[tuple[str, Path]]:
    """An owner grant makes the authorized tree, not the checkout, the repo inventory."""
    from fr import _shipped
    from fr.config import protection, trust
    from fr.config.space import config_space

    space = config_space(root)
    if not repo_dir.is_relative_to(space.dir) or (grant := trust.snapshot(space)) is None:
        return _shipped.listing(repo_dir, shipped)
    prefix = space.tree_path(repo_dir.relative_to(space.dir).as_posix()) + "/"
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


def _origin_lacks_branch(space: ConfigSpace) -> bool:
    """Whether *space*'s configuration branch is known to be absent: its clone does not
    exist yet (stealth before creation), or origin answers `ls-remote` with no such branch
    (exit 2). A failed probe is not "absent" (lens review l-errors-r7)."""
    from fr.placement.quiet import _default_network

    repo = space.checkout if space.placement == "stealth" else space.product
    if space.ref is None or not (repo / ".git").exists():
        return True
    branch = space.ref.removeprefix("origin/")
    probe = _default_network(repo)(
        ["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"]
    )
    return probe.returncode == 2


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
        except protection.ProtectionError:
            pass  # no forge protects the branch, so fr never fetches it: the last fetched tip
        if not branch_fetched(space):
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
