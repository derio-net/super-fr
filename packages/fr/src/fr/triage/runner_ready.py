"""Whether a runner will start a batch's item now, asked before any claim or launch (spec
2026-12-batch-worker-capacity R10). In a driver pass a refusal, or a runner that raises while
it is asked, is a start that did not happen: the pass goes on to the next batch. A session the
runner already holds live, with no dispatch recorded, still ends the driver.

This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NoReturn


class RunnerDispatchError(Exception):
    """A start that did not happen, nothing written: `dispatch` raised, or in a driver pass the
    runner refused, raised while asked, or could not be loaded (gh#931, R10, l-errors-r1).
    Reported per cause, tried again later."""


def runner_ready(
    runner: Any, name: str, item: Any, fail: Callable[[str], NoReturn], *, in_pass: bool
) -> None:
    """Ask runner *name* whether it takes *item* (`can_dispatch`, `preflight`) and whether it
    already holds it live (`existing_dispatches`). A refusal, or in a pass a raised read,
    is `RunnerDispatchError` in a pass and *fail* outside one; a live session is *fail*."""
    try:
        refusal = "" if runner.can_dispatch(item) else "does not take run-unit work"
        refusal = refusal or (f"refused: {why}" if (why := runner.preflight([item])) else "")
        live = not refusal and item.id in runner.existing_dispatches([item])
    except Exception as exc:
        if not in_pass:
            raise
        raise RunnerDispatchError(
            f"runner `{name}` could not be asked about {item.id}: {exc}"
        ) from exc
    if refusal and in_pass:  # a driver pass goes on to the next batch (R10)
        raise RunnerDispatchError(f"runner `{name}` {refusal}")
    if refusal:
        fail(f"runner `{name}` {refusal}")
    if live:
        fail(f"runner `{name}` already holds {item.id} live; nothing written")
