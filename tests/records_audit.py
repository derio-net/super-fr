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

The hook is cheap on the paths it ignores: before it resolves anything (`os.getcwd`,
`os.path.realpath`), it returns unless the path's text names `superpowers` or `acceptance`.
Its `busy` guard (set while it resolves a path, so its own calls are not audited) is per
thread, so a thread inside the hook never blinds another; what a read is charged to is not:
a read from any thread is charged to the item running now, which catches a test's own
worker threads.

Stated limits, each a test this module cannot see; mark such a test by hand:

- a read made by a subprocess (fr reads merged records through `git`);
- a check that only stats a path (`Path.exists`, `is_file`, `is_dir`, `os.stat`): CPython
  raises no audit event for `os.stat`;
- a record reached by a path whose text names neither `superpowers` nor `acceptance` (a
  symlink with another name, a relative path opened from inside a record tree);
- a read made once and cached by a module- or session-scoped fixture or a process cache,
  charged only to the first test that triggered it in that worker;
- a thread an earlier test left running: its read is charged to the test running now.

`register(config)` registers this module's hooks as a plugin; `tests/conftest.py` calls both.
The same hooks turn `reads_records(timeout=N)` into `pytest.mark.timeout(N)` only in a session
that passes `--timeout` (R22), so no other session gets a per-test limit, and, when
`FR_RECORDS_LIST=<path>` is set, write `{node id: timeout or null}` for every `reads_records`
item to that file when collection finishes: the budget guard's list of the lane (R21, R22).
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

MARKER = "reads_records"
TREES = (ARTIFACT_ROOT, "docs/acceptance")
_EVENTS = frozenset({"open", "os.listdir", "os.scandir"})
# The fast path (lens l-tests-r5): a path whose text names neither tree's last part is no
# record unless a symlink or the working directory hides it, a stated limit.
# A last part counts only as a whole path component, so a root named `fr` does not match
# every `fr-suite-*` temporary directory.
_WORDS = re.compile("|".join(f"(?:^|/){re.escape(t.rsplit('/', 1)[-1])}(?:/|$)" for t in TREES))
_WORDS_B = re.compile(_WORDS.pattern.encode())
LIST_ENV = "FR_RECORDS_LIST"


class _State:
    hooks = 0
    prefixes: tuple[str, ...] = ()
    """Each record tree's real path, and the same with a trailing separator."""
    target: object | None = None
    """What a read is charged to now: an item, a collector, or None (nothing is charged).
    Process-wide on purpose: a read from a test's own worker thread is charged to it."""
    hits: dict[object, str] = {}
    """The first record path charged to each item or collector."""


_local = threading.local()
"""`busy`, per thread: this thread is inside the hook (lens l-errors-r2)."""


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
    if target is None or target in _State.hits:
        return
    raw = args[0] if args else None
    if raw is None or isinstance(raw, int):
        return
    try:
        text = os.fspath(raw)
    except TypeError:
        return
    if isinstance(text, bytes):
        if not _WORDS_B.search(text):
            return
    elif not _WORDS.search(text):
        return
    if getattr(_local, "busy", False):
        return
    _local.busy = True
    try:
        path = os.path.realpath(os.path.join(os.getcwd(), os.fsdecode(text)))
        if _under_records(path):
            _State.hits[target] = path
    except TypeError, ValueError, OSError:
        pass
    finally:
        _local.busy = False


def _message(path: str, who: str) -> str:
    return (
        f"{who} read {path}, under this checkout's {ARTIFACT_ROOT}/ or docs/acceptance/, "
        f"without the `{MARKER}` marker: add @pytest.mark.{MARKER} to the test, its class or "
        "its module (spec 2026-11-29-run-state-ci-cost R19, R20)"
    )


def _marked(item: pytest.Item) -> bool:
    return item.get_closest_marker(MARKER) is not None


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(
    collector: pytest.Collector,
) -> Generator[None, pytest.CollectReport, pytest.CollectReport]:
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
            setattr(child, "_records_audit_path", path)
    if unmarked:
        report.outcome = "failed"
        report.longrepr = _message(path, ", ".join(unmarked))
        report.result = []
    return report


def _charged(item: pytest.Item) -> Generator[None]:
    outer = _State.target
    _State.target = item
    try:
        yield
    finally:
        _State.target = outer


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None]:
    yield from _charged(item)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None]:
    yield from _charged(item)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item: pytest.Item, nextitem: pytest.Item | None) -> Generator[None]:
    try:
        yield from _charged(item)
    except BaseException as exc:
        # Lens l-errors-r1: a teardown that raised still reports the missing marker, on the
        # teardown's own error, which stays the one reported.
        path = _State.hits.pop(item, None)
        if path is not None and not _marked(item):
            exc.add_note(_message(path, item.nodeid))
        raise
    path = _State.hits.pop(item, None)
    if path is not None and not _marked(item):
        pytest.fail(_message(path, item.nodeid), pytrace=False)


def pytest_collection_finish(session: pytest.Session) -> None:
    """R21, R22: with `FR_RECORDS_LIST` set, the lane's tests and their timeouts, as JSON."""
    target = os.environ.get(LIST_ENV)
    if not target:
        return
    listed: dict[str, int | float | None] = {}
    for item in session.items:
        marker = item.get_closest_marker(MARKER)
        if marker is not None:
            listed[item.nodeid] = marker.kwargs.get("timeout")
    partial = f"{target}.{os.getpid()}.tmp"
    with open(partial, "w", encoding="utf-8") as fh:
        json.dump(listed, fh, indent=0, sort_keys=True)
    os.replace(partial, target)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """R22: `reads_records(timeout=N)` becomes `timeout(N)`, only under `--timeout`."""
    if not config.getoption("timeout", None):
        return
    for item in items:
        marker = item.get_closest_marker(MARKER)
        if marker is not None and "timeout" in marker.kwargs:
            item.add_marker(pytest.mark.timeout(marker.kwargs["timeout"]))
