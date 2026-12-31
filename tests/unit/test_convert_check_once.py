"""The conversion check asks thousands of questions of two commits nothing changes while it
runs (#2354): it read the settings again for every run, dated and migrated the same cursor text
at every reading and asked git whether the same branch name is valid once per cursor and plan.
Each is done once now, and the check says what it said.
"""

from __future__ import annotations

import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import fr.artifacts.runner as runner
import fr.debt.engine as engine
import fr.settings.load as load
import pytest

from tests.unit.test_placement_convert_check import _fresh, asked, made, repo

__all__ = ["_fresh", "repo"]


def _counted(monkeypatch: pytest.MonkeyPatch) -> Counter[tuple[Any, ...]]:
    """Every settings read (by root), text migrated or dated (by kind and text) and branch name
    git is asked to check in one reading of the cursors (by reading and name)."""
    seen: Counter[tuple[Any, ...]] = Counter()
    settings, migrate, version = load._load, runner._migrate_text, runner._text_version
    readings = iter(range(1_000_000))
    reading = [0]
    run = subprocess.run

    def counting(key: Any, real: Any) -> Any:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            seen[key(*args, **kwargs)] += 1
            return real(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(load, "_load", counting(lambda root: ("settings", str(root)), settings))
    branches = engine.open_plan_branches

    def one_reading(*args: Any, **kwargs: Any) -> Any:
        reading[0] = next(readings)
        return branches(*args, **kwargs)

    monkeypatch.setattr(engine, "open_plan_branches", one_reading)
    monkeypatch.setattr(
        runner, "_migrate_text", counting(lambda kind, text, *a: ("migrate", kind, text), migrate)
    )
    monkeypatch.setattr(
        runner, "_text_version", counting(lambda kind, text, *a: ("version", kind, text), version)
    )

    def checked_names(argv: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(argv, list) and "check-ref-format" in argv:
            seen["ref-format", reading[0], argv[-1]] += 1
        return run(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", checked_names)
    return seen


def test_the_check_reads_each_thing_once_and_says_what_it_said(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = made(repo)
    seen = _counted(monkeypatch)
    said = asked(repo, built)
    assert said.problems == () and said.expected == () and said.unread == ()
    assert dict(said.counts) == {
        "files": 25, "added": 0, "old names": 16, "features": 5, "merged": 4,
        "frozen files": 19, "rows": 7, "rows that wait for a label": 2, "debt lines": 9,
        "runs whose gates were compared": 2, "artifacts checked": 30,
        "stale artifacts a migration moves": 10,  # main's ops artifact 4 made ops.yaml one
    }  # fmt: skip
    kinds = Counter(key[0] for key in seen)
    assert kinds["settings"] == 1 and kinds["migrate"] > 0 and kinds["ref-format"] > 0, seen
    repeated = {str(key)[:120]: n for key, n in seen.items() if n > 1}
    assert repeated == {}, repeated
