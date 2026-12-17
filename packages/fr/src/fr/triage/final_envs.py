"""The one reader of a repo's environments for the queue (spec 2026-12-09-gates-and-queue
R36a, R36b; review p8-r4): the driver calls it on each repo's clone and the board on the
clone its command runs in, so both judge a gated PR from the same answer.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path


def read_final_envs(path: Path) -> tuple[Mapping[str, bool] | None, str | None]:
    """The environments of the clone at *path* and whether each holds a final, read from its
    settings as `fr.settings.load_settings` resolves them: `(envs, None)`, `(None, None)`
    when the repo lists none (every instance holds a final), or `(None, why)` when the
    settings could not be read (every instance holds too, and a view says why)."""
    from fr.settings import SettingsError, load_settings

    try:
        return load_settings(Path(path)).settings.final_envs(), None
    except SettingsError as exc:
        return None, " ".join(str(exc).split()) or type(exc).__name__
