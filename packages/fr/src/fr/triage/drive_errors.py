"""The looping driver's failure vocabulary (spec 2026-11-19-batch-train-truth R1-R5).

Every failure that reaches the loop's one boundary is one of two things:

- a `DriverRefusal`: only the operator can fix it (another writer moved the state ref,
  another driver holds the scope, a forge operation the backend does not support, a config
  fr refuses strictly, a runner that refuses). The loop stops with exit 2 and says how to
  resume;
- a `TransientPassFailure`: everything else. The pass ends, the state stays local, and the
  next pass starts after a backoff.

`classify` is the one place that decides which, from `REFUSALS`, one table. A cause is a
stable id for the ledger and the report memory: it never carries the message text, because
messages carry heads, paths and hosts.
"""

from __future__ import annotations

import re
import shlex
from types import TracebackType

import typer

from fr.forgeapi import ForgeApiError
from fr.ghclient import UnsupportedForgeOperation
from fr.triage.errors import ConfigError, NewerStateSchema, TriageError
from fr.triage.gitseam import GitError
from fr.triage.lease import LeaseExpired, LeaseHeld
from fr.triage.privacy import PrivacyError, VisibilityUnreadable
from fr.triage.state_ref import StateRefConflict, StateRefPushFailed, StateRefPushRefused
from fr.triage.state_writer import StateWriterUnconfirmed

RESUME = "fix it, then run `fr triage batch drive --yes` again"
"""The resume line of a refusal whose fix is the operator's own."""


FAIL_MESSAGE = "fr_message"
"""The attribute a `_fail` helper's `typer.Exit` carries its message in (p1a-r1): `str()` of
an `Exit` is its exit code, so the text is read from here, never from `str(exc)`."""


def fail_exit(message: str, code: int = 2) -> typer.Exit:
    """The `typer.Exit` a `_fail` helper raises once it printed *message*: it carries the
    message (`FAIL_MESSAGE`), so the boundary records it and does not print it again."""
    exit_ = typer.Exit(code=code)
    setattr(exit_, FAIL_MESSAGE, message)
    return exit_


def fail_text(exc: BaseException, who: str = "") -> str:
    """The message of *exc*: what a `fail_exit` carries (`FAIL_MESSAGE`), else `str(exc)`; a
    bare `typer.Exit` names its exit code (prefixed by *who* when given), never empty."""
    if isinstance(exc, typer.Exit):
        said = str(getattr(exc, FAIL_MESSAGE, "") or "")
        return said or f"{who or 'exit'} exited {exc.exit_code}".strip()
    return str(exc) or type(exc).__name__


class DriverRefusal(Exception):  # noqa: N818 - the name the spec gives it
    """A failure only the operator can fix: the looping driver stops (exit *code*).
    *said* is true when the message was already printed where it was raised."""

    def __init__(
        self, cause: str, message: str, resume: str = RESUME, code: int = 2, *,
        said: bool = False, original: BaseException | None = None,
    ) -> None:  # fmt: skip
        super().__init__(message)
        self.cause, self.message, self.resume, self.code = cause, message, resume, code
        self.said, self.original = said, original


class TransientPassFailure(Exception):  # noqa: N818 - the name the spec gives it
    """A failure one more pass may heal: the pass ends; `--once` exits with *code*."""

    def __init__(
        self,
        cause: str,
        message: str,
        code: int = 2,
        original: BaseException | None = None,
        *,
        said: bool = False,
    ) -> None:
        super().__init__(message)
        self.cause, self.message, self.code = cause, message, code
        self.original, self.said = original, said


# The refusal classes, most specific first: (class, cause, resume). `None` as the cause
# names the class itself (`config:<Class>`). `StateWriterUnconfirmed` resumes with the
# command that confirms its own directory (`classify`).
REFUSALS: tuple[tuple[type[BaseException], str | None, str], ...] = (
    (
        StateWriterUnconfirmed,
        "state-writer-unconfirmed",
        "confirm the scope's state directory with `fr triage state writer --yes`, then run "
        "`fr triage batch drive --yes` again",
    ),
    (
        StateRefConflict,
        "state-ref-conflict",
        "another writer moved the state ref: look at what it wrote, then run "
        "`fr triage batch drive --yes` again (it fetches first)",
    ),
    (
        LeaseHeld,
        "lease-held",
        "another driver holds the scope (`fr triage lease show`): stop it, or wait for it "
        "to stop, then run `fr triage batch drive --yes` again",
    ),
    (LeaseExpired, "lease-expired", "fr triage lease take --yes"),
    (UnsupportedForgeOperation, "unsupported-forge-operation", RESUME),
    (ConfigError, None, RESUME),
    (ForgeApiError, None, RESUME),
)

# Transient classes with a cause of their own, checked before the general rules.
TRANSIENTS: tuple[tuple[type[BaseException], str], ...] = (
    (StateRefPushRefused, "push-refused"),
    (StateRefPushFailed, "push-failed"),
    (VisibilityUnreadable, "visibility-unreadable"),
)

FAIL_HELPERS = frozenset({"_fail", "fail", "_port_call"})
"""The functions that only raise the `Exit` a caller asked for, or hand it on (`_port_call`
is the command module's port forwarder, `ports.fail`'s frame): never the one named."""

_GIT_VALUE_OPTIONS = frozenset({"-C", "-c", "--git-dir", "--work-tree"})


def classify(exc: BaseException) -> DriverRefusal | TransientPassFailure:
    """*exc* as a refusal or a transient failure (R2-R4); an already classified one as is.
    State a newer fr wrote is a refusal wherever it ended the pass (2026-11-30 R5, R6)."""
    found = newer_schema(exc)
    if found is not None:
        return DriverRefusal(
            "state:newer-schema",
            str(found),
            f"install an fr that reads schema {found.found}, then run "
            "`fr triage batch drive --yes` again",
            original=found,
            # a `fail` that wrapped it already printed its text: never print it twice (p1-r4)
            said=bool(getattr(exc, FAIL_MESSAGE, "")) or bool(getattr(exc, "said", False)),
        )
    if isinstance(exc, DriverRefusal | TransientPassFailure):
        return exc
    message = str(exc) or type(exc).__name__  # never an empty message (l-errors-r1)
    for transient, cause in TRANSIENTS:
        if isinstance(exc, transient):
            return TransientPassFailure(cause, message, original=exc)
    for refusal, named, resume in REFUSALS:
        if isinstance(exc, refusal):
            if isinstance(exc, StateWriterUnconfirmed):
                resume = (
                    f"if it is the scope's live state directory, run `{exc.command}`, then "
                    "`fr triage batch drive --yes` again"
                )
            return DriverRefusal(named or f"config:{type(exc).__name__}", message, resume)
    if isinstance(exc, PrivacyError):  # after VisibilityUnreadable, its transient subclass
        return DriverRefusal("privacy", message)
    if isinstance(exc, typer.Exit):  # its str() is the code: the text is `_fail`'s (p1a-r1)
        raiser = _raiser(exc.__traceback__)
        cause = f"exit:{raiser}"
        # `_fail` printed its text as it raised; a bare `Exit` is raised after its site
        # printed its own reason, so the fallback (never an empty message) is not printed
        text = fail_text(exc, raiser)
        said = True
        if exc.exit_code == 2:
            return DriverRefusal(cause, text, said=said)
        return TransientPassFailure(cause, text, code=exc.exit_code, original=exc, said=said)
    if isinstance(exc, GitError):
        return TransientPassFailure(f"git:{git_op(message)}", message, original=exc)
    if isinstance(exc, TriageError):
        return TransientPassFailure(f"triage:{type(exc).__name__}", message, original=exc)
    return TransientPassFailure(f"unexpected:{type(exc).__name__}", message, original=exc)


def newer_schema(exc: BaseException) -> NewerStateSchema | None:
    """The `NewerStateSchema` *exc* is, wraps or follows: *exc* itself, a classified
    failure's `original`, and the `__cause__`/`__context__` chain, each once (a cycle ends
    the walk)."""
    seen: set[int] = set()
    todo: list[BaseException | None] = [exc]
    while todo:
        cur = todo.pop()
        if cur is None or id(cur) in seen:
            continue
        seen.add(id(cur))
        if isinstance(cur, NewerStateSchema):
            return cur
        original = getattr(cur, "original", None)  # only an exception is walked (p1-r3)
        if isinstance(original, BaseException):
            todo.append(original)
        todo += [cur.__cause__, cur.__context__]
    return None


def unexpected(failure: DriverRefusal | TransientPassFailure) -> BaseException | None:
    """The original exception of an unexpected failure (an fr bug, `unexpected:<Class>`),
    else None: a single pass re-raises it, so it keeps its traceback and exit 1 (R6)."""
    if isinstance(failure, TransientPassFailure) and failure.cause.startswith("unexpected:"):
        return failure.original
    return None


def _raiser(tb: TracebackType | None) -> str:
    """The innermost function of an `fr.` module in *tb* that is not a fail helper."""
    name = "unknown"
    while tb is not None:
        frame = tb.tb_frame
        module = str(frame.f_globals.get("__name__", ""))
        if module.startswith("fr.") and frame.f_code.co_name not in FAIL_HELPERS:
            name = frame.f_code.co_name
        tb = tb.tb_next
    return name


def git_op(message: str) -> str:
    """The git subcommand a `GitError` message names (`fetch`, `push`), else `run`."""
    match = re.match(r"`([^`]*)`", message)
    if match is None:
        return "run"
    try:
        words = shlex.split(match.group(1))
    except ValueError:
        return "run"
    if not words or words[0] != "git":
        return "run"
    rest = iter(words[1:])
    for word in rest:
        if word in _GIT_VALUE_OPTIONS:
            next(rest, None)
        elif not word.startswith("-"):
            return word
    return "run"
