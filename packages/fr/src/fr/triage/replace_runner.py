"""Which runner a `fr triage batch replace` acts through (spec 2026-12-herdr-core-runner R9-R11).

Pure decisions for the replace verb, kept apart from the command module: the runner in place
is the batch's current runner, the one its latest dispatch event names; only `--recover
--to herdr-core` moves a batch, from classic herdr; and a moved batch's success is recorded as
a replacement event followed by a dispatch event, as adoption records one.
"""

from __future__ import annotations

from datetime import datetime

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
