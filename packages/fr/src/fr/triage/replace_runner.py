"""Which runner a `fr triage batch replace` acts through (spec 2026-12-herdr-core-runner R9-R11).

Pure decisions for the replace verb, kept apart from the command module: the runner in place
is the batch's current runner, the one its latest dispatch event names; only `--recover
--to herdr-core` moves a batch, from classic herdr; and a moved batch's success is recorded as
a replacement event followed by a dispatch event, as adoption records one.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from fr.triage.model import BatchEvent, DispatchEvent, ReplacementEvent

REPLACING_RUNNERS = frozenset({"herdr", "herdr-core"})
MOVES = frozenset({("herdr", "herdr-core")})


def runners_for(
    current: str,
    to: str | None,
    recover: bool,
    repair: bool = False,
    source_gone: bool = False,
    harness: str | None = None,
) -> tuple[str, str]:
    """`(old, new)` runner of a replacement, or `ValueError` naming why it is refused: a new
    recovery's harness is checked against the runner it recovers onto."""
    if current not in REPLACING_RUNNERS:
        raise ValueError(
            f"replacement requires a herdr or herdr-core runner; the batch's latest dispatch "
            f"names {current!r}"
        )
    new = to or current
    if new != current and not (recover or repair):
        raise ValueError(
            f"an in-place replacement keeps the batch's runner ({current}); move a batch whose "
            f"session is gone with --recover --to {new}"
        )
    if new != current and (current, new) not in MOVES:
        raise ValueError(f"--recover --to {new} from {current} is unsupported")
    if source_gone and (current, new) not in MOVES:
        raise ValueError("--source-gone belongs to --recover --to herdr-core from herdr")
    if recover and not repair and (why := recover_harness_refusal(harness, new)):
        raise ValueError(why)
    return current, new


def recover_harness_refusal(harness: str | None, runner: str) -> str | None:
    """Why `--recover --harness <harness>` is refused on *runner*, or None (R10)."""
    allowed = {"opencode", "omp", "claude"} if runner == "herdr-core" else {"opencode", "omp"}
    if harness in allowed:
        return None
    return f"--recover on {runner} requires --harness {'|'.join(sorted(allowed))}" + (
        "; claude is recovered only onto herdr-core" if harness == "claude" else ""
    )


def moved(
    audit: ReplacementEvent, *, handle: str, at: datetime, original: DispatchEvent
) -> list[BatchEvent]:
    """The two events that move a batch onto *audit*'s new runner, in order (R11)."""
    return [
        audit,
        DispatchEvent(
            kind="dispatch",
            at=at,
            runner=str(audit.new.runner),
            handle=handle,
            branch=original.branch,
            reserved_version=original.reserved_version,
        ),
    ]


class Attempted(Protocol):
    """A runner's pending replacement request, as far as triage reads it."""

    @property
    def attempt(self) -> str: ...


def is_move(audit: object, dispatch: DispatchEvent) -> bool:
    """Whether *dispatch* is the second of the two events `moved` wrote for *audit*: a
    runner-changing success, at the same instant, onto the same runner and handle (R11)."""
    return (
        isinstance(audit, ReplacementEvent)
        and audit.result == "success"
        and audit.old.runner != audit.new.runner
        and audit.new.runner == dispatch.runner
        and audit.target_pane == dispatch.handle
        and audit.at == dispatch.at
    )


def continues_move(events: Sequence[object], i: int) -> bool:
    """Whether `events[i]` is a move's own dispatch: the dispatch `moved` wrote right after its
    moving success. It names the runner and handle every later read uses, but the batch's work
    goes on: its hand-back budget, a held conflict, its PRs, its age and its running mark carry
    over, as across an in-place replacement (review p3-r6)."""
    event = events[i]
    return isinstance(event, DispatchEvent) and i > 0 and is_move(events[i - 1], event)


def continued_move(
    events: Sequence[BatchEvent], dispatch: DispatchEvent, pending: Attempted | None, to: str | None
) -> tuple[ReplacementEvent, DispatchEvent, str, str] | None:
    """A repair's view of a committed move whose activation failed (R11): the move's success
    event, the dispatch it moved the batch from, and the repair's `(old, new)` runners, when
    *dispatch* is the move's own dispatch, nothing was replaced since, and the *pending*
    request is the move's attempt. None otherwise. Repaired from these, the move is never
    given a second success event, and its request names the runner it moved from."""
    i = list(events).index(dispatch)
    audit = events[i - 1] if i else None
    if (
        pending is None
        or not isinstance(audit, ReplacementEvent)
        or audit.attempt != pending.attempt
        or not is_move(audit, dispatch)
        or any(isinstance(e, ReplacementEvent) for e in events[i + 1 :])
    ):
        return None
    prior = next((e for e in reversed(events[: i - 1]) if isinstance(e, DispatchEvent)), None)
    if prior is None:
        return None
    # The first `runners_for` admitted *to* from the moved-onto runner, so it is that runner
    # or None, and this call cannot refuse; None leaves the repair to ask for `--to`.
    return (audit, prior, *runners_for(prior.runner, to, False, True))


def replaced_sessions(audits: Sequence[ReplacementEvent]) -> tuple[str, ...]:
    """The sessions that successful replacements since the batch's current dispatch recorded:
    a cross-host recovery takes a classic Claude descriptor only when it names one (R11)."""
    return tuple(e.session for e in audits if e.result == "success" and e.session)
