"""Hold the placement lock through a run command's closing commit, and turn an attempt's
refusal into an exit: 2, or `CI_PENDING_EXIT` while CI evidence is still pending."""

from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Any

import typer

from fr.commands.common import resolve_repo_root
from fr.git import GitUnavailableError
from fr.run.adopt import AdoptError
from fr.run.ci_evidence import CI_PENDING_EXIT, CiPending
from fr.run.model import RunStateError
from fr.run.verdict import RunRefusal
from fr.workflow.model import WorkflowError

Unlocked = Callable[[dict[str, Any]], bool]
"""Whether a call, by the options it was given, writes nothing (a preview): it then runs
without the lock."""


def serialized[**P](command: Callable[P, None]) -> Callable[P, None]:
    return _serialized(command, resolve_repo_root)


def serialized_unless[**P](unlocked: Unlocked) -> Callable[[Callable[P, None]], Callable[P, None]]:
    """`serialized`, but a call *unlocked* names runs as it is."""

    def wrap(command: Callable[P, None]) -> Callable[P, None]:
        return _serialized(command, resolve_repo_root, unlocked=unlocked)

    return wrap


def serialized_plan[**P](command: Callable[P, None]) -> Callable[P, None]:
    """Plan creation uses the given working directory, even outside a repository."""
    return _serialized(command, Path.cwd, standalone=True)


def _serialized[**P](
    command: Callable[P, None],
    root: Callable[[], Path],
    *,
    standalone: bool = False,
    unlocked: Unlocked | None = None,
) -> Callable[P, None]:
    @wraps(command)
    def under_lock(*args: P.args, **kwargs: P.kwargs) -> None:
        from fr.placement.drift import DriftError
        from fr.placement.quiet import run_lock

        if unlocked is not None and unlocked(kwargs):
            return command(*args, **kwargs)
        try:
            directory = root()
            if standalone and not (directory / ".git").exists():
                return command(*args, **kwargs)
            from fr.commands.push_cmd import refuse_closed_pr, request_ci_before_push
            from fr.run.publication import GUARDS

            with run_lock(directory, writing=standalone):
                token = GUARDS.set(
                    (
                        refuse_closed_pr,
                        lambda repo, branch, code: request_ci_before_push(
                            repo, branch, moves_head=code
                        ),
                    )
                )
                try:
                    command(*args, **kwargs)
                finally:
                    GUARDS.reset(token)
        except CiPending as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(CI_PENDING_EXIT) from error
        except (
            RunStateError,
            WorkflowError,
            AdoptError,
            GitUnavailableError,
            RunRefusal,
            # The lock resolves the placement first: a drifted workspace refuses naming its
            # remedy (`fr placement migrate-branch`), never a traceback. Any other settings
            # error keeps its own handling.
            DriftError,
        ) as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(2) from error

    return under_lock
