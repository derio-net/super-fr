"""Translate attempt refusals and hold the placement lock through the closing commit."""

from collections.abc import Callable
from functools import wraps

import typer

from fr.commands.common import resolve_repo_root
from fr.git import GitUnavailableError
from fr.run.adopt import AdoptError
from fr.run.model import RunStateError
from fr.run.verdict import RunRefusal
from fr.workflow.model import WorkflowError


def serialized[**P](command: Callable[P, None]) -> Callable[P, None]:
    @wraps(command)
    def under_lock(*args: P.args, **kwargs: P.kwargs) -> None:
        from fr.placement.quiet import run_lock

        try:
            with run_lock(resolve_repo_root()):
                command(*args, **kwargs)
        except (RunStateError, WorkflowError, AdoptError, GitUnavailableError, RunRefusal) as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(2) from error

    return under_lock
