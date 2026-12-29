"""The one `herdr-app` subprocess seam (spec 2026-12-batch-herdr-visible-workers), beside
`_hc` for hc.

fr runs two app commands and no other: `herdr-app ls` (`window`) and `herdr-app do tab.rename`
(`name_tab`). Neither shows, focuses, opens or closes anything, so fr cannot move the person's
view (R5). Every call ends within `TIMEOUT` seconds (R12). Each failure is a `WindowError`
whose `kind` says which: `missing` (no `herdr-app` on PATH), `no-window` (no app runs),
`no-answer` (the app runs, its window does not answer), `timeout`, `refused` (the app answered
an error) or `unreadable` (an answer of another shape). Tests replace `PROGRAM` or `_run_app`;
the answers are the captures under `tests/fixtures/herdr-app/`.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any

PROGRAM = "herdr-app"
TIMEOUT = 5.0


class WindowError(Exception):
    """A `herdr-app` call failed; *kind* names how (see the module docstring)."""

    def __init__(self, message: str, kind: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Pane:
    """One terminal the window lists in a tab: its hc address, its hc name, its pane id."""

    terminal: str
    name: str | None
    pane: str


@dataclass(frozen=True)
class Tab:
    id: str
    name: str
    position: int  # 1 = first in its space
    panes: tuple[Pane, ...]


@dataclass(frozen=True)
class Space:
    id: str
    name: str
    tabs: tuple[Tab, ...]


def _run_app(args: list[str]) -> dict[str, Any]:
    """Run `herdr-app <args>` and return its JSON object, or raise `WindowError`."""
    what = f"herdr-app {' '.join(args[:2])}"
    try:
        done = subprocess.run(
            [PROGRAM, *args], capture_output=True, text=True, check=False, timeout=TIMEOUT
        )
    except FileNotFoundError as exc:
        raise WindowError("herdr-app is not on PATH", "missing") from exc
    except subprocess.TimeoutExpired as exc:
        raise WindowError(f"{what} did not answer within {TIMEOUT:g} seconds", "timeout") from exc
    except OSError as exc:  # not executable, not a program: no window fr can read
        raise WindowError(f"{what} could not run: {exc}", "unreadable") from exc
    except UnicodeDecodeError as exc:
        raise WindowError(f"{what} printed output that is not UTF-8", "unreadable") from exc
    try:
        parsed = json.loads(done.stdout) if done.stdout.strip() else None
    except ValueError:
        parsed = None
    error = parsed.get("error") if isinstance(parsed, dict) else None
    if done.returncode != 0 or error is not None:
        if error == "the window did not answer":
            raise WindowError(f"{what}: the Herdr window did not answer", "no-answer")
        if error is not None:
            raise WindowError(f"{what} refused: {error}", "refused")
        detail = " ".join((done.stderr or done.stdout or "").split())[:300]
        if "no Herdr window" in detail:
            raise WindowError(f"no Herdr window is open ({detail})", "no-window")
        raise WindowError(f"{what} failed (exit {done.returncode}): {detail}", "unreadable")
    if not isinstance(parsed, dict):
        raise WindowError(f"{what} printed no JSON object: {done.stdout[:200]!r}", "unreadable")
    return parsed


def _text(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(value)
    return value


def _space(raw: object) -> Space:
    if not isinstance(raw, dict) or not isinstance(raw.get("tabs"), list):
        raise ValueError(raw)
    tabs = []
    for position, tab in enumerate(raw["tabs"], start=1):
        if not isinstance(tab, dict) or not isinstance(tab.get("terminals"), list):
            raise ValueError(tab)
        panes = []
        for term in tab["terminals"]:
            if not isinstance(term, dict):
                raise ValueError(term)
            name = term.get("name")
            if name is not None and not isinstance(name, str):
                raise ValueError(term)
            panes.append(Pane(_text(term.get("terminal")), name, _text(term.get("pane"))))
        tabs.append(Tab(_text(tab.get("id")), str(tab.get("name") or ""), position, tuple(panes)))
    return Space(_text(raw.get("id")), str(raw.get("name") or ""), tuple(tabs))


def window() -> tuple[Space, ...]:
    """The spaces, tabs and panes the open window lists (`herdr-app ls`)."""
    reply = _run_app(["ls"])
    spaces = reply.get("spaces")
    try:
        if not isinstance(spaces, list):
            raise ValueError(spaces)
        return tuple(_space(s) for s in spaces)
    except ValueError as exc:
        raise WindowError(
            f"herdr-app ls answered a listing fr cannot read: {str(reply)[:200]!r}", "unreadable"
        ) from exc


def name_tab(tab: str, name: str) -> None:
    """Rename tab *tab* to *name* (`herdr-app do tab.rename`); focus does not change."""
    reply = _run_app(["do", "tab.rename", "--id", tab, "--name", name])
    if reply.get("ok") is not True:
        raise WindowError(f"herdr-app do tab.rename answered {str(reply)[:200]!r}", "unreadable")
