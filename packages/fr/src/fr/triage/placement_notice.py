"""The notice that the batch engine leaves the `repo` placement (spec
2026-12-09-quiet-cutover R30).

Every `fr triage batch` and `fr triage queue` command run in a repo read as placement `repo`
prints, once per process and on stderr, that the next major release refuses the batch engine
there (the refusal itself is spec 2026-12-09-gates-and-queue R30), naming the move. A
placement fr cannot read, or a working directory in no git checkout, prints nothing: the
notice is advice, and advice on a guess would be wrong half the time.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Final, TextIO

GROUPS: Final = frozenset({"batch", "queue"})
"""The `fr triage` groups the batch engine is."""
TEXT: Final = (
    "fr: notice: this repo is placement: repo, and the next major release of fr refuses "
    "`fr triage batch` and `fr triage queue` on it; move it first with "
    "`fr placement move --to quiet`"
)
_SAID: list[bool] = []


def reset() -> None:
    """Forget that the notice was printed (tests)."""
    _SAID.clear()


def notice(cwd: Path | None = None, *, stream: TextIO | None = None) -> bool:
    """Print the notice when the checkout at *cwd* (default: the working directory) reads
    as placement `repo` and it was not printed yet in this process; whether it printed."""
    if _SAID:
        return False
    from fr.artifacts.paths import outside_repo
    from fr.settings import SettingsError
    from fr.triage import gitseam

    start = Path.cwd() if cwd is None else Path(cwd)
    try:
        root = gitseam.toplevel(start) if start.is_dir() else None
        if root is None or outside_repo(root) is not None:
            return False
    except SettingsError, OSError:
        return False
    _SAID.append(True)
    print(TEXT, file=stream or sys.stderr)
    return True
