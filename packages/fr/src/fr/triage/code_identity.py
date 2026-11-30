"""The identity of the code a driver runs (spec 2026-11-30-batch-driver-resilience R1-R3).

A `post_merge` can reinstall `fr` under a running driver, which keeps the code it
imported. The driver records this identity at its start and compares it with the
installed one to decide whether to restart. This module is pure: the process that
reads the installed identity lives in `fr.binary_identity`, so no `subprocess` is
imported under `fr.triage` (`tests/unit/test_tripwire_declared_commands.py`).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import fr


@dataclass(frozen=True)
class CodeIdentity:
    version: str
    package_dir: str
    fingerprint: str  # sha256 over sorted (relpath, bytes), no __pycache__ / *.pyc


def fingerprint(package_dir: Path) -> str:
    """A sha256 over every file's relative POSIX path and bytes, sorted;
    `__pycache__` directories and `*.pyc` files are left out."""
    digest = hashlib.sha256()
    files = sorted(
        (p for p in package_dir.rglob("*") if p.is_file()),
        key=lambda p: p.relative_to(package_dir).as_posix(),
    )
    for path in files:
        rel = path.relative_to(package_dir)
        if "__pycache__" in rel.parts or path.suffix == ".pyc":
            continue
        name = rel.as_posix().encode()
        digest.update(len(name).to_bytes(8, "big") + name)
        data = path.read_bytes()
        digest.update(len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()


def running() -> CodeIdentity:
    """The code this process imported."""
    package_dir = Path(fr.__file__).resolve().parent
    return CodeIdentity(fr.__version__, str(package_dir), fingerprint(package_dir))


def parse_identity(line: str) -> tuple[str, str] | None:
    """`<version> <directory>` (what `fr --identity` prints), else None."""
    version, _, where = line.strip().partition(" ")
    if not version or not where.strip():
        return None
    return version, where.strip()


@dataclass(frozen=True)
class IdentityUnread:
    """The installed fr's identity could not be read, and why (lens l-errors-r1): never a
    restart, but said, so a driver left on old code is never silent."""

    reason: str


def changed(start: CodeIdentity | None, now: CodeIdentity | IdentityUnread | None) -> str | None:
    """What differs between the code a driver started on and the installed code, as R3's
    `<what>`; None when either is unknown or unread, or all three parts are equal."""
    if start is None or not isinstance(now, CodeIdentity) or start == now:
        return None
    if start.version != now.version:
        return f"fr {now.version}"
    return f"new code at fr {now.version}"
