"""The tester walker's host-side state (spec 2026-11-29-tester-gate-walker R17).

Per operator and per run, outside every checkout: each step's start time, each step's
snapshot files and the instances the walker passed and finished. JSON, written atomically
with mode 0600 (`fr.ops.trust`'s private writer). An unreadable file, or a recorded
snapshot file that is gone, refuses the walk naming the file and `--reset-step <n>`: it is
never read as empty.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

GATE_DIR_ENV = "FR_TESTER_GATE_DIR"


class TesterStateError(Exception):
    """The walker's host-side state cannot be trusted; the walk refuses (exit 2)."""


def tester_state_dir() -> Path:
    """`$FR_TESTER_GATE_DIR`, else `$XDG_STATE_HOME/fr/tester-gate`, else
    `~/.local/state/fr/tester-gate`."""
    override = os.environ.get(GATE_DIR_ENV)
    if override:
        return Path(override)
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "fr" / "tester-gate"


def tester_state_path(repo_root: Path, run_id: str) -> Path:
    from fr.ops import trust

    return tester_state_dir() / trust.repo_key(repo_root) / f"{run_id}.json"


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class HostTesterState:
    """The operator's own record of a run's tester walk."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @property
    def snapshots_dir(self) -> Path:
        return self.path.with_suffix(".snapshots")

    # -- the file -------------------------------------------------------------

    def _data(self) -> dict[str, Any]:
        try:
            text = self.path.read_text()
        except FileNotFoundError:
            return {}
        except OSError as exc:
            raise self._unreadable(str(exc)) from exc
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise self._unreadable(str(exc)) from exc
        if not isinstance(data, dict):
            raise self._unreadable("it is not a JSON object")
        for key, kind in _SHAPES.items():  # a known key of the wrong type is no empty record
            if key in data and not isinstance(data[key], kind):
                raise self._unreadable(f"`{key}` is not a {kind.__name__}")
        for n, step in self._section(data, "snapshots").items():
            if not isinstance(step, dict):
                raise self._unreadable(f"`snapshots` of step {n} is not a dict")
        return data

    def _unreadable(self, why: str) -> TesterStateError:
        return TesterStateError(
            f"the tester walker's state file {self.path} cannot be read ({why}); fix or remove it"
        )

    def _write(self, data: dict[str, Any]) -> None:
        from fr.ops.trust import _write_private

        _write_private(self.path, json.dumps(data, indent=2, sort_keys=True) + "\n")

    def _section(self, data: dict[str, Any], key: str) -> dict[str, Any]:
        raw = data.get(key)
        return dict(raw) if isinstance(raw, dict) else {}

    # -- step start times -----------------------------------------------------

    def started(self, n: int) -> str | None:
        raw = self._section(self._data(), "started").get(str(n))
        return str(raw) if raw is not None else None

    def start(self, n: int) -> str:
        """Save step *n*'s start time on its first walk and keep it across reruns."""
        data = self._data()
        started = self._section(data, "started")
        if str(n) not in started:
            started[str(n)] = _now()
            self._write({**data, "started": started})
        return str(started[str(n)])

    # -- snapshots ------------------------------------------------------------

    def save_snapshot(self, n: int, name: str, text: str) -> Path:
        """Save probe *name*'s snapshot of step *n*, mode 0600."""
        from fr.ops.trust import _write_private

        data = self._data()
        path = self.snapshots_dir / f"step-{n}--{_safe(name)}"
        _write_private(path, text)
        snaps = self._section(data, "snapshots")
        step = self._section(snaps, str(n))
        step[name] = path.name
        snaps[str(n)] = step
        self._write({**data, "snapshots": snaps})
        return path

    def snapshot(self, n: int, name: str) -> Path | None:
        """The saved snapshot file, None when none was taken; a recorded file that is gone
        refuses (R17)."""
        recorded = self._section(self._section(self._data(), "snapshots"), str(n)).get(name)
        if recorded is None:
            return None
        path = self.snapshots_dir / str(recorded)
        if not path.is_file():
            raise TesterStateError(
                f"step {n}'s snapshot file {path} is missing; forget the step with "
                f"`--reset-step {n}` and walk it again"
            )
        return path

    def reset_step(self, n: int) -> None:
        """Forget step *n*'s start time and snapshots."""
        data = self._data()
        started = self._section(data, "started")
        started.pop(str(n), None)
        snaps = self._section(data, "snapshots")
        step = self._section(snaps, str(n))
        for recorded in step.values():
            (self.snapshots_dir / str(recorded)).unlink(missing_ok=True)
        snaps.pop(str(n), None)
        self._write({**data, "started": started, "snapshots": snaps})

    # -- the instances --------------------------------------------------------

    def _names(self, key: str) -> set[str]:
        raw = self._data().get(key)
        return {str(i) for i in raw} if isinstance(raw, list) else set()

    def _add(self, key: str, instance: str) -> None:
        data = self._data()
        self._write({**data, key: sorted(self._names(key) | {instance})})

    def passed(self) -> set[str]:
        """The instances this walker passed."""
        return self._names("passed")

    def mark_passed(self, instance: str) -> None:
        self._add("passed", instance)

    def finished(self) -> set[str]:
        """The instances this walker passed and published."""
        return self._names("finished")

    def mark_finished(self, instance: str) -> None:
        self._add("finished", instance)

    def untouched(self) -> bool:
        """Whether the walker has recorded nothing for this run: no step started, no
        instance passed or finished. Only then may it record the artifact pin (spec
        2026-12-01-gate-blockers-shared R7)."""
        data = self._data()
        return not (self._section(data, "started") or self.passed() or self.finished())

    def forget_instance(self, instance: str) -> None:
        """Forget that *instance* was passed or finished: the PR holds it again."""
        data = self._data()
        for key in ("passed", "finished"):
            data[key] = sorted(self._names(key) - {instance})
        self._write(data)


_SHAPES: dict[str, type] = {
    "started": dict,
    "snapshots": dict,
    "passed": list,
    "finished": list,
}


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
