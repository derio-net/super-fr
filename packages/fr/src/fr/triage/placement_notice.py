"""The notice that the batch engine leaves the `repo` placement (spec
2026-12-09-quiet-cutover R30).

Every `fr triage batch` and `fr triage queue` command whose scope covers a repo read as
placement `repo` prints, once per process and on stderr, that the next major release refuses
the batch engine there (the refusal itself is spec 2026-12-09-gates-and-queue R30), naming
that repo and the move. The repo judged is the one the command acts on (review p4-r7): the
scope is known once `fr.commands.triage_cmd._scope` builds it, which calls `notice`. fr reads
a placement from a checkout, so the checkout at the working directory is judged only when
its origin is a repo of the scope. A placement fr cannot read (no checkout of a scope repo
here, an unreadable switch) prints nothing: the notice is advice, and advice on a guess
would be wrong half the time.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final, TextIO

if TYPE_CHECKING:
    from fr.triage.model import Scope

GROUPS: Final = frozenset({"batch", "queue"})
"""The `fr triage` groups the batch engine is."""
TEXT: Final = (
    "fr: notice: {repo} is placement: repo, and the next major release of fr refuses "
    "`fr triage batch` and `fr triage queue` on it; move it first with "
    "`fr placement move --to quiet`"
)
_SAID: list[bool] = []


def reset() -> None:
    """Forget that the notice was printed (tests)."""
    _SAID.clear()


def mark_said() -> None:
    """Count the notice as printed, so this process prints it no more (tests: the suite
    runs from this repo's own checkout, where it would otherwise print once per worker)."""
    if not _SAID:
        _SAID.append(True)


def origin_slug(root: Path) -> str | None:
    """`owner/repo` of the checkout's origin, or None when its URL names no forge repo."""
    from fr._hosts import slug_from_url
    from fr.triage import gitseam

    try:
        url = gitseam.git(["config", "--get", "remote.origin.url"], root).strip()
    except gitseam.GitError:
        return None
    if not url or not ("://" in url or "@" in url) or url.startswith("file://"):
        return None
    slug = slug_from_url(url)
    return slug.removesuffix(".git") if slug else None


def covers(scope: Scope, slug: str) -> bool:
    """Whether *scope* acts on the repo *slug* (case-insensitive)."""
    want = slug.lower()
    if scope.kind == "org":
        return want.partition("/")[0] == scope.target.lower()
    if scope.kind == "group":
        return want in {r.lower() for r in scope.repos}
    return want == scope.target.lower()


def notice(scope: Scope, cwd: Path | None = None, *, stream: TextIO | None = None) -> bool:
    """Print the notice when the checkout at *cwd* (default: the working directory) is a
    repo *scope* acts on, reads as placement `repo`, and the notice was not printed yet in
    this process; whether it printed."""
    if _SAID:
        return False
    from fr.artifacts.paths import outside_repo
    from fr.settings import SettingsError
    from fr.triage import gitseam

    start = Path.cwd() if cwd is None else Path(cwd)
    try:
        root = gitseam.toplevel(start) if start.is_dir() else None
        slug = origin_slug(root) if root is not None else None
        if root is None or slug is None or not covers(scope, slug):
            return False
        if outside_repo(root) is not None:
            return False
    except SettingsError, OSError:
        return False
    _SAID.append(True)
    print(TEXT.format(repo=slug), file=stream or sys.stderr)
    return True
