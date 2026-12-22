"""Private, per-user authorizations. No location or defaults from a checkout."""

from __future__ import annotations

import json
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, PositiveInt

from fr.settings import SettingsError

SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+")
SHA = re.compile(r"[0-9a-f]{40}")


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    version: Literal[1]
    host: Literal["github.com"]
    repo: str
    repo_id: PositiveInt
    owner_id: PositiveInt
    owner_type: Literal["User", "Organization"]
    user_id: PositiveInt
    default_branch: str
    sha: str


def directory() -> Path:
    return Path.home() / ".config/fr/config-trust"


def present(repo: str) -> bool:
    """A cheap hint for optional readers, never permission to use a record."""
    return bool(SLUG.fullmatch(repo)) and _filename(repo).exists()


def _filename(repo: str) -> Path:
    return directory() / (repo.lower().replace("/", "@") + ".json")


def _path(repo: str, *, create: bool = False) -> Path:
    if not SLUG.fullmatch(repo) or repo.split("/")[1] in (".", ".."):
        raise SettingsError("expected a GitHub owner/repository")
    home = Path.home()
    folder = directory()
    path = _filename(repo)
    if not create and not folder.exists() and not folder.is_symlink():
        return path
    if not home.is_absolute() or home.resolve() != home.absolute():
        raise SettingsError("unsafe grant home: use a real directory outside a checkout")
    for parent in (*reversed(folder.parents), folder):
        if (parent / ".git").exists() or (parent / ".git").is_symlink():
            raise SettingsError("grant storage must be outside any checkout")
        if not parent.is_relative_to(home):
            continue
        if create and parent != home:
            parent.mkdir(mode=0o700, exist_ok=True)
        info = parent.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & (0o077 if parent == folder else 0o022)
        ):
            raise SettingsError(
                "unsafe grant directory: use private, user-owned directories without links"
            )
    return path


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs) or type(obj.get("version")) is not int:
        raise ValueError("invalid grant")
    return obj


def load(repo: str) -> Grant | None:
    try:
        path = _path(repo)
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_size > 8192
        ):
            raise SettingsError("unsafe grant file (expected a private, unlinked 0600 file)")
        record = Grant.model_validate(json.loads(path.read_bytes(), object_pairs_hook=_unique))
        if record.repo != repo.lower() or not SHA.fullmatch(record.sha):
            raise ValueError("wrong grant")
        return record
    except (OSError, ValueError, RecursionError) as exc:
        raise SettingsError(
            "invalid or unreadable local owner grant; revoke it before granting again"
        ) from exc


def save(record: Grant) -> None:
    try:
        path = _path(record.repo, create=True)
        load(record.repo)  # never silently replace an unsafe or malformed file
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            try:
                os.fchmod(out.fileno(), 0o600)
                out.write(record.model_dump_json().encode())
                out.flush()
                os.replace(out.name, path)
            finally:
                Path(out.name).unlink(missing_ok=True)
    except OSError as exc:
        raise SettingsError("cannot store the grant privately under ~/.config/fr") from exc


def revoke(repo: str) -> None:
    try:
        _path(repo).unlink(missing_ok=True)
    except OSError as exc:
        raise SettingsError("cannot remove the grant under ~/.config/fr") from exc
