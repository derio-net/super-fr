"""The notes Batches and Overview show under their title (spec
2026-12-batch-archived-worker-slots R7-R12): a warning is something to act on, information
needs no action. Each cause behind a note is given once, in details the reader opens.

Every sentence the pages say of the sessions they could not read and of the limits is written
here, once: `session_notes`, `limits_notes`, `fallback_note`, `lost_notes`. `notes_html` is their
markup.

It is pure: it imports no command module, no `fr_dispatch` and no `typer`, and reads no clock,
no file and no runner.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC
from html import escape
from typing import Literal

from fr.triage.drive_limits import (
    NO_LEDGER,
    NO_REPO,
    UNKNOWN,
    Look,
    Record,
    counts_line,
    record_lines,
)

NoteKind = Literal["warning", "info"]

# Each note's key: what it is about, never made from its text, its batches or its place.
SESSIONS = "unread-sessions"
FINISHED = "unread-finished"
NO_REPO_KEY = "unread-no-repo"
NO_LEDGER_KEY = "unread-no-ledger"
LIMITS = "limits"
FALLBACK = "driver-record"

_REMARK = (
    "A runner's own words are quoted as it said them: any advice in them is for new work and "
    "does not move a running session."
)


@dataclass(frozen=True)
class Note:
    """One note: *key* says what it is about (one note per key, and the id of its details),
    *kind* whether it needs action, *text* the line itself, *details* what the reader opens."""

    key: str
    kind: NoteKind
    text: str
    details: tuple[str, ...] = ()


@dataclass(frozen=True)
class Unread:
    """Runner *runner* could not read the sessions of *batches*: *cause* in fr's words, and
    *said*, the runner's own text, when it gave one."""

    runner: str
    cause: str
    batches: tuple[str, ...]
    said: str | None = None


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}{'es' if word.endswith('ch') else 's'}"


def _named(batches: Iterable[str], waves: Mapping[str, int | None]) -> str:
    """`b1 (wave 40), b2 (no wave)`."""

    def one(b: str) -> str:
        wave = waves.get(b)
        return f"{b} ({'no wave' if wave is None else f'wave {wave}'})"

    return ", ".join(one(b) for b in batches)


def _runners(names: Iterable[str]) -> str:
    return " and ".join(f"`{n}`" for n in sorted(set(names)))


def _cause_line(unread: Unread) -> str:
    """One cause: fr's words, then the runner's own, quoted as its own."""
    line = f"runner `{unread.runner}` {unread.cause}"
    return f"{line}; it said: “{unread.said}”" if unread.said else line


def _causes(lines: Iterable[str], quoted: bool) -> tuple[str, ...]:
    """Each distinct cause once, in the order met, and the remark when a runner is quoted."""
    out = tuple(dict.fromkeys(lines))
    return (*out, _REMARK) if quoted else out


def warns(batch: str, looked_at: Mapping[str, Look], archived: Collection[str]) -> bool:
    """Whether a session of *batch* that cannot be read needs action (R8, R9): the driver still
    looks at it, unless it is archived and past its 24 hours (only watched)."""
    return batch in looked_at and not (batch in archived and looked_at[batch] == "watched")


def session_notes(
    unread: Sequence[Unread],
    looked_at: Mapping[str, Look],
    waves: Mapping[str, int | None],
    limits: Record | None,
    archived: Collection[str] = frozenset(),
) -> list[Note]:
    """What a page says of the sessions it could not read (R8-R10) and of those the driver's
    last reading (*limits*) left `state unknown`.

    A batch the driver still looks at (*looked_at*, `drive_limits.looked_at`) is in the one
    warning, with its wave, what it costs and what to do; an archived batch past its 24 hours
    is not, also while the record watches it. The rest are one line of information. A record
    entry of a batch no longer looked at gives nothing; one whose repo is not in the facts, or
    whose re-homes ledger cannot be read, is a warning of its own, with no advice."""

    def live(b: str) -> bool:
        return warns(b, looked_at, archived)

    warned: dict[str, None] = {}
    warned_causes: list[str] = []
    told: dict[str, None] = {}
    told_causes: list[str] = []
    runners: set[str] = set()
    quoted = told_quoted = False
    for u in unread:
        if hits := [b for b in u.batches if live(b)]:
            warned.update(dict.fromkeys(hits))
            warned_causes.append(_cause_line(u))
            runners.add(u.runner)
            quoted |= bool(u.said)
        if rest := [b for b in u.batches if not live(b)]:
            told.update(dict.fromkeys(rest))
            told_causes.append(_cause_line(u))
            told_quoted |= bool(u.said)
    own: dict[str, list[str]] = {NO_REPO: [], NO_LEDGER: []}
    for b, words in sorted((limits.workers if limits is not None else {}).items()):
        why = words.removeprefix(f"{UNKNOWN}: ")
        if why == words or not live(b):
            continue
        if why in own:
            own[why].append(b)
        else:
            warned[b] = None
            warned_causes.append(f"the driver's last reading: {why}")
    for b in warned:
        told.pop(b, None)
    notes = []
    if warned:
        notes.append(_warning(list(warned), looked_at, waves, runners,
                              _causes(warned_causes, quoted)))  # fmt: skip
    for why, key in ((NO_REPO, NO_REPO_KEY), (NO_LEDGER, NO_LEDGER_KEY)):
        if own[why]:
            notes.append(Note(key, "warning", (
                f"The driver could not read the session of {_named(own[why], waves)}: {why}. "
                "Each keeps a worker slot while it is in flight."
            )))  # fmt: skip
    if told:
        notes.append(Note(FINISHED, "info", (
            f"Runner {_runners(u.runner for u in unread if set(u.batches) & told.keys())} could "
            f"not be read, only for {_plural(len(told), 'batch')} out of flight for over 24 "
            "hours: they hold no worker slot. No action is needed."
        ), (f"Batches: {_named(told, waves)}.", *_causes(told_causes, told_quoted))))  # fmt: skip
    return notes


def _warning(
    batches: list[str],
    looked_at: Mapping[str, Look],
    waves: Mapping[str, int | None],
    runners: set[str],
    details: tuple[str, ...],
) -> Note:
    keep = [b for b in batches if looked_at.get(b) != "watched"]
    watched = [b for b in batches if looked_at.get(b) == "watched"]
    one = len(batches) == 1
    parts = [
        f"fr could not read the session of {_plural(len(batches), 'batch')} the driver still "
        f"looks at: {_named(batches, waves)}. {'Its card shows' if one else 'Their cards show'} "
        "unknown."
    ]
    both = bool(keep and watched)  # name each group only when they differ

    def lead(group: list[str], one: str, many: str) -> str:
        word = one if len(group) == 1 else many
        return f"{_named(group, waves)}: {word.lower()}" if both else word.capitalize()

    if keep:
        parts.append(
            f"{lead(keep, 'it keeps', 'each keeps')} a worker slot while in flight, and for 24 "
            "hours after it lands, is cancelled or last moves."
        )
    if watched:
        parts.append(
            f"{lead(watched, 'it was', 'each was')} last seen working or blocked, past its 24 "
            "hours: it holds no worker slot now, and the next pass reads it again."
        )
    where = f"runner {_runners(runners)}" if runners else "the runner"
    parts.append(
        f"What to do: check that {where} can be reached from this host. Leave the "
        f"{'batch' if one else 'batches'} as {'it is' if one else 'they are'}: a session may "
        "still work."
    )
    return Note(SESSIONS, "warning", " ".join(parts), details)


def limits_notes(record: Record | None, unusable: str | None) -> list[Note]:
    """What a page says of the limits (R7): the last driver's counts on this host, or that
    there is none, as information; a record that is there and cannot be read, as a warning."""
    if record is None:
        (line,) = record_lines(None, unusable)
        text = line.replace("limits: ", "Limits: ", 1) + "."
        if unusable:
            return [
                Note(LIMITS, "warning", f"{text} A pass of a driver on this host writes it again.")
            ]
        return [Note(LIMITS, "info", f"{text} No action is needed.")]
    counts = counts_line(len(record.outstanding), record.max_inflight, len(record.workers),
                         record.max_workers)  # fmt: skip
    full = [
        name
        for name, n, limit in (
            ("outstanding", len(record.outstanding), record.max_inflight),
            ("worker", len(record.workers), record.max_workers),
        )
        if n >= limit
    ]
    state = (
        "; both limits are full" if len(full) == 2 else f"; the {full[0]} limit is full" if full
        else ""
    )  # fmt: skip
    text = (
        f"Limits as the driver ran at {record.at.astimezone(UTC):%Y-%m-%d %H:%M} UTC: "
        f"{counts}{state}. No action is needed: the driver starts the next batch when a slot "
        "frees."
    )
    return [Note(LIMITS, "info", text, tuple(x.strip() for x in record_lines(record)))]


def lost_notes(runner: str, why: str) -> str:
    """A runner's own notes of its blocked sessions could not be read: a plain warning, the
    statuses it read stand."""
    return f"runner `{runner}` could not read its blocked sessions' notes: {why}"


def fallback_note(age: str) -> Note:
    """R11: the page shows the driver's record of the sessions it could not read."""
    return Note(FALLBACK, "info", (
        f"For the sessions this page could not read, it shows the driver's record, last read "
        f"{age} ago. No action is needed."
    ))  # fmt: skip


def _item(note: Note) -> str:
    warning = note.kind == "warning"
    head = f"<b>Warning:</b> {escape(note.text)}" if warning else escape(note.text)
    more = (
        f'<details id="note-{escape(note.key)}" data-remember><summary>Details</summary><ul>'
        + "".join(f"<li>{escape(d)}</li>" for d in note.details)
        + "</ul></details>"
        if note.details
        else ""
    )
    return f'<li class="{"warn" if warning else "info"}">{head}{more}</li>'


def notes_html(notes: Sequence[Note | str]) -> str:
    """The masthead's list: warnings first, each starting with the word, then information; a
    text is a warning with no details. Every text is escaped; each note's details are a closed
    block the page remembers open or closed by the note's key (`FOLD_SCRIPT`)."""
    items = [n if isinstance(n, Note) else Note("", "warning", n) for n in notes]
    ordered = [n for n in items if n.kind == "warning"] + [n for n in items if n.kind == "info"]
    return '<ul class="notes">' + "".join(map(_item, ordered)) + "</ul>" if ordered else ""
