"""The `reads_records` marker's runtime audit (spec 2026-11-29-run-state-ci-cost R19, R20, R22).

A test that reads a file or lists a directory under this checkout's `docs/superpowers/` or
`docs/acceptance/` carries `reads_records`: those are the only paths a bookkeeping push changes,
so they are the only tests whose result such a push can move, and the bookkeeping lane runs
exactly them. This module keeps the marker true at run time.

`install(root)` adds ONE `sys.addaudithook` per process (a hook cannot be removed, so a second
call only re-points the root). The hook acts on `open`, `os.listdir` and `os.scandir`, returning
after one membership test for every other event, and only while something is being charged: a
read during a test's setup, call or teardown is charged to that test; a read during the
collection of a module (a module-level read, a parametrize list built at import) is charged to
every item that module yields. A charged item without `reads_records` (on the test, its class
or its module) fails: at teardown for its own read, at collection for its module's, naming the
first path and the marker.

Stated limits: a read made by a subprocess (fr reads merged records through `git`) is invisible,
and a read made once and cached by a module- or session-scoped fixture or a process cache is
charged only to the first test that triggered it in that worker. Mark such a test by hand.

`register(config)` registers this module's hooks as a plugin; `tests/conftest.py` calls both.
The same hooks turn `reads_records(timeout=N)` into `pytest.mark.timeout(N)` only in a session
that passes `--timeout` (R22), so no other session gets a per-test limit.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

MARKER = "reads_records"
TREES = ("docs/superpowers", "docs/acceptance")
_EVENTS = frozenset({"open", "os.listdir", "os.scandir"})


class _State:
    hooks = 0
    prefixes: tuple[str, ...] = ()
    """Each record tree's real path, and the same with a trailing separator."""
    target: object | None = None
    """What a read is charged to now: an item, a collector, or None (nothing is charged)."""
    busy = False
    hits: dict[object, str] = {}
    """The first record path charged to each item or collector."""


def install(root: Path) -> None:
    """Point the audit at `root`'s record trees; add the process's one hook on first call."""
    real = os.path.realpath(root)
    prefixes: list[str] = []
    for tree in TREES:
        base = os.path.join(real, *tree.split("/"))
        prefixes += [base, base + os.sep]
    _State.prefixes = tuple(prefixes)
    if _State.hooks == 0:
        sys.addaudithook(_audit)
        _State.hooks = 1


def hooks_installed() -> int:
    return _State.hooks


def register(config: pytest.Config) -> None:
    """Register this module's pytest hooks once per session."""
    module = sys.modules[__name__]
    if not config.pluginmanager.is_registered(module):
        config.pluginmanager.register(module, "records_audit")


def _under_records(path: str) -> bool:
    prefixes = _State.prefixes
    for i in range(0, len(prefixes), 2):
        if path == prefixes[i] or path.startswith(prefixes[i + 1]):
            return True
    return False


def _audit(event: str, args: tuple[Any, ...]) -> None:
    if event not in _EVENTS:
        return
    target = _State.target
    if target is None or _State.busy or target in _State.hits:
        return
    raw = args[0] if args else None
    if raw is None:
        raw = "."
    if isinstance(raw, int):
        return
    _State.busy = True
    try:
        path = os.fsdecode(os.fspath(raw))
        path = os.path.realpath(os.path.join(os.getcwd(), path))
        if _under_records(path):
            _State.hits[target] = path
    except TypeError, ValueError, OSError:
        pass
    finally:
        _State.busy = False


def _message(path: str, who: str) -> str:
    return (
        f"{who} read {path}, under this checkout's docs/superpowers/ or docs/acceptance/, "
        f"without the `{MARKER}` marker: add @pytest.mark.{MARKER} to the test, its class or "
        "its module (spec 2026-11-29-run-state-ci-cost R19, R20)"
    )


def _marked(item: pytest.Item) -> bool:
    return item.get_closest_marker(MARKER) is not None


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector) -> Iterator[None]:
    outer = _State.target
    _State.target = collector
    try:
        report = yield
    finally:
        _State.target = outer
    path = _State.hits.pop(collector, None)
    inherited = getattr(collector, "_records_audit_path", None)
    path = path or inherited
    if path is None or report.outcome != "passed":
        return report
    unmarked: list[str] = []
    for child in report.result:
        if isinstance(child, pytest.Item):
            if not _marked(child):
                unmarked.append(child.nodeid)
        else:
            # A class collected later: its items are charged with this module's read.
            child._records_audit_path = path  # type: ignore[attr-defined]
    if unmarked:
        report.outcome = "failed"
        report.longrepr = _message(path, ", ".join(unmarked))
        report.result = []
    return report


def _charged(item: pytest.Item) -> Iterator[None]:
    outer = _State.target
    _State.target = item
    try:
        return (yield)
    finally:
        _State.target = outer


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Iterator[None]:
    return (yield from _charged(item))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    return (yield from _charged(item))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item: pytest.Item, nextitem: pytest.Item | None) -> Iterator[None]:
    result = yield from _charged(item)
    path = _State.hits.pop(item, None)
    if path is not None and not _marked(item):
        pytest.fail(_message(path, item.nodeid), pytrace=False)
    return result


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """R22: `reads_records(timeout=N)` becomes `timeout(N)`, only under `--timeout`."""
    if not config.getoption("timeout", None):
        return
    for item in items:
        marker = item.get_closest_marker(MARKER)
        if marker is not None and "timeout" in marker.kwargs:
            item.add_marker(pytest.mark.timeout(marker.kwargs["timeout"]))
