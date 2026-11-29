"""When `fr pr settle` first exited 75 on a head (spec 2026-11-29-batch-ci-evidence-truth
§D, R11, R12).

One JSON file per repository, `$HOME/.cache/fr/settle/<owner--repo>.json`, holding
`{"<branch>": {"head": <sha>, "since": <ISO UTC>}}`. It lives in the host cache, never
in the repository. A malformed entry is dropped and the good ones kept; an unreadable
or malformed file reads as empty and is rewritten. Either discard prints one warning on
stderr naming the file (lens l-errors-r2). A cache that cannot be written (a read-only
or full HOME) is warned about once on stderr and costs only the cap: `note` returns 0
and `clear` does nothing (review p3-r5).

The read-modify-write is not locked: two `fr pr settle` runs on one repository at once
can lose one's update (a branch's first-pending record, or its clearing). The cap is
advisory, so a lost update only moves when it fires; it never changes a verdict.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Final

from fr.artifacts.atomic import write_text_atomic

__all__ = ["PENDING_CAP_SECONDS", "clear", "note"]

PENDING_CAP_SECONDS: Final = 45 * 60
"""How long one head may stay pending before `fr pr settle` exits 2 instead of 75 (R11)."""


def _path(repo: str) -> Path:
    return Path.home() / ".cache" / "fr" / "settle" / f"{repo.replace('/', '--')}.json"


def _discarded(path: Path, what: str) -> None:
    print(f"fr pr settle: warning: {path}: {what} discarded", file=sys.stderr)


def _read(path: Path) -> dict[str, dict[str, str]]:
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError, NotADirectoryError:
        return {}  # no file to discard (the write that follows reports a blocked path)
    except OSError, ValueError:
        _discarded(path, "unreadable or malformed cache")
        return {}
    if not isinstance(data, dict):
        _discarded(path, "malformed cache (not an object)")
        return {}
    good: dict[str, dict[str, str]] = {}
    for branch, entry in data.items():
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("head"), str)
            and isinstance(entry.get("since"), str)
            and _since(entry["since"]) is not None
        ):
            good[branch] = {"head": entry["head"], "since": entry["since"]}
    dropped = sorted(str(b) for b in data if b not in good)
    if dropped:
        _discarded(
            path, f"malformed entr{'y' if len(dropped) == 1 else 'ies'} {', '.join(dropped)}"
        )
    return good


def _since(text: str) -> datetime | None:
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


_NO_CAP: Final = "no pending cap applies"
_STALE: Final = (
    "a stale record may remain there and fire the cap early on a later pending of this "
    "head; delete it"
)


def _write(path: Path, data: dict[str, dict[str, str]], *, failed: str = _NO_CAP) -> None:
    """Write the cache, or warn once on stderr: the cap is advisory, never the verb's.
    *failed* says what a failed write leaves behind (lens l-errors-r3)."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(path, json.dumps(data, indent=2, sort_keys=True) + "\n")
    except OSError as e:
        print(f"fr pr settle: warning: cannot write {path} ({e}); {failed}", file=sys.stderr)


def note(repo: str, branch: str, head: str, *, now: datetime) -> float:
    """Record that `branch` is pending on `head` and return the seconds since its first
    pending result on that head (0 for the first, or for a new head)."""
    path = _path(repo)
    data = _read(path)
    entry = data.get(branch)
    since = _since(entry["since"]) if entry is not None and entry["head"] == head else None
    if since is not None:
        return max(0.0, (now - since).total_seconds())
    data[branch] = {"head": head, "since": now.isoformat()}
    _write(path, data)
    return 0.0


def clear(repo: str, branch: str) -> None:
    """Forget `branch`'s pending record (a verdict that exits 0 or 4, R12)."""
    path = _path(repo)
    data = _read(path)
    if branch not in data:
        return
    del data[branch]
    _write(path, data, failed=_STALE)
