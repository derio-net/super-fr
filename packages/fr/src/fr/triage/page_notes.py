"""The notes the pages show under their title (spec
2026-12-batch-archived-worker-slots R7-R12): a warning is something to act on, information
needs no action. Each cause behind a note is given once on the page, in details the reader
opens.

Every sentence the pages say of the sessions they could not read and of the limits is written
here, once: `session_notes`, `limits_notes`, `fallback_note`, `lost_notes`; what the facts may
miss is `warning_lines`. `notes_html` is their markup.

It is pure: it imports no command module, no `fr_dispatch` and no `typer`, and reads no clock,
no file and no runner.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape
from typing import TYPE_CHECKING, Literal

from fr.triage.drive_limits import (
    BLOCKED,
    NO_LEDGER,
    NO_REPO,
    UNKNOWN,
    WAITS,
    WORKING,
    Look,
    Record,
    counts_line,
    record_lines,
    unknown_words,
)

if TYPE_CHECKING:
    from fr.triage.model import Facts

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
_GIVEN = "the cause is in a note above"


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


def sentence(text: str) -> str:
    """*text* as a sentence of its own: its first letter upper case, ending in a stop."""
    text = text[:1].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else f"{text}."


def warning_lines(facts: Facts) -> list[str]:
    """The facts' own warnings, one line for each list that may have been cut: on Overview,
    Roadmap and Issues, beside `components.skew_banner`."""
    return [sentence(w.describe(w.target)) for w in facts.warnings]


def _named(batches: Iterable[str], waves: Mapping[str, int | None]) -> str:
    """`b1 (wave 40), b2 (no wave)`."""

    def one(b: str) -> str:
        wave = waves.get(b)
        return f"{b} ({'no wave' if wave is None else f'wave {wave}'})"

    return ", ".join(one(b) for b in batches)


def _runners(names: Iterable[str]) -> str:
    return " and ".join(f"`{n}`" for n in sorted(set(names)))


def _when(at: datetime) -> str:
    return f"{at.astimezone(UTC):%Y-%m-%d %H:%M} UTC"


def _cause_line(unread: Unread) -> str:
    """One cause: fr's words, then the runner's own, quoted as its own."""
    line = f"runner `{unread.runner}` {unread.cause}"
    return f"{line}; it said: “{unread.said}”" if unread.said else line


def warns(batch: str, looked_at: Mapping[str, Look], archived: Collection[str]) -> bool:
    """Whether a session of *batch* that cannot be read needs action (R8, R9): the driver still
    looks at it, unless it is archived and past its 24 hours (only watched)."""
    return batch in looked_at and not (batch in archived and looked_at[batch] == "watched")


def _causes(unread: Iterable[Unread], driver: Iterable[str]) -> tuple[str, ...]:
    """Each distinct error once: what the *driver*'s last reading gave, and what the runners
    answered this page, but for an answer the driver's line already holds; then the remark
    when a runner is quoted."""
    lines = dict.fromkeys(f"the driver's last reading: {why}" for why in driver)
    asked = dict.fromkeys(
        _cause_line(u) for u in unread if not (u.said and any(u.said in d for d in lines))
    )
    quoted = any(u.said for u in unread)
    return (*asked, *lines, _REMARK) if quoted else (*asked, *lines)


def session_notes(
    unread: Sequence[Unread],
    looked_at: Mapping[str, Look],
    waves: Mapping[str, int | None],
    limits: Record | None,
    archived: Collection[str] = frozenset(),
    shown: Collection[str] = frozenset(),
) -> list[Note]:
    """What a page says of the sessions it could not read (R8-R10) and of those the driver's
    last reading (*limits*) left `state unknown`.

    A batch the driver still looks at (*looked_at*, `drive_limits.looked_at`) is in the one
    warning, with its wave, what it costs and what to do; an archived batch past its 24 hours
    is not, also while the record watches it. *shown* are the batches whose card shows the
    status of their own session, so nothing is said of their card. The rest are one line of
    information. A record entry of a batch no longer looked at gives nothing; one whose repo is
    not in the facts, or whose re-homes ledger cannot be read, is a warning of its own, with no
    advice, unless the one warning names the batch already."""

    def live(b: str) -> bool:
        return warns(b, looked_at, archived)

    hot = [u for u in unread if any(live(b) for b in u.batches)]
    cold = [u for u in unread if not all(live(b) for b in u.batches)]
    missed = list(dict.fromkeys(b for u in hot for b in u.batches if live(b)))
    left = {  # the batches the driver's last reading left unknown, each with why
        b: words.removeprefix(f"{UNKNOWN}: ")
        for b, words in sorted((limits.workers if limits is not None else {}).items())
        if words.startswith(UNKNOWN) and live(b)
    }
    own = {
        why: [b for b, w in left.items() if w == why and b not in missed]
        for why in (NO_REPO, NO_LEDGER)
    }
    lost = [b for b in left if b not in missed and b not in own[NO_REPO] + own[NO_LEDGER]]
    notes = []
    if missed or lost:
        named = {*missed, *lost}
        causes = _causes(hot, (why for b, why in left.items() if b in named))
        notes.append(_warning(missed, lost, looked_at, waves, limits, shown,
                              {u.runner for u in hot}, causes))  # fmt: skip
    if repo := own[NO_REPO]:
        notes.append(Note(NO_REPO_KEY, "warning", (
            f"The driver could not look for the session of {_named(repo, waves)}: {NO_REPO}. "
            f"{'It keeps' if len(repo) == 1 else 'Each keeps'} a worker slot while in flight."
        )))  # fmt: skip
    if ledger := own[NO_LEDGER]:
        notes.append(Note(NO_LEDGER_KEY, "warning", (
            f"Because {NO_LEDGER}, {_named(ledger, waves)} "
            f"{'keeps' if len(ledger) == 1 else 'each keep'} a worker slot while in flight."
        )))  # fmt: skip
    told = list(dict.fromkeys(b for u in cold for b in u.batches if not live(b)))
    if told:
        notes.append(_information(told, cold, {u.runner for u in hot}, waves, notes, limits))
    return notes


def _warning(
    missed: list[str],
    lost: list[str],
    looked_at: Mapping[str, Look],
    waves: Mapping[str, int | None],
    limits: Record | None,
    shown: Collection[str],
    runners: set[str],
    details: tuple[str, ...],
) -> Note:
    """The one warning (R8): the batches this page *missed* and those only the driver *lost*;
    what the cards show; which batches hold a worker slot, by the driver's own record when
    there is one; and what to do."""
    batches = [*missed, *lost]
    parts = []
    if missed:
        parts.append(f"This page could not read the session of {_named(missed, waves)}.")
    if lost:
        assert limits is not None  # only a record leaves a batch unknown
        parts.append(
            f"The driver could not read the session of {_named(lost, waves)} at its last pass, "
            f"{_when(limits.at)}."
        )
    if blank := [b for b in batches if b not in shown]:
        one = len(blank) == 1
        whose = "" if blank == batches else f" of {', '.join(blank)}"
        parts.append(
            f"The {'card' if one else 'cards'}{whose} {'shows' if one else 'show'} unknown."
        )
    counted = limits.workers if limits is not None else {}
    past = [b for b in batches if looked_at[b] == "watched"]
    held = _read_active(past, limits)
    watched = [b for b in past if b not in held]
    free = [b for b in batches if b not in past and limits is not None and b not in counted]
    keep = [b for b in batches if b not in past and b not in free]
    for group, one_, many in (
        (keep, "keeps a worker slot while in flight, and for 24 hours after it lands, is "
               "cancelled or last moves",
               "each keep a worker slot while in flight, and for 24 hours after they land, are "
               "cancelled or last move"),
        (free, "held no worker slot at the driver's last pass",
               "held no worker slot at the driver's last pass"),
        (held, "is past its 24 hours and held a worker slot at the driver's last pass: it keeps "
               "the slot while the driver still reads it as working or blocked",
               "are past their 24 hours and held a worker slot each at the driver's last pass: "
               "they keep the slots while the driver still reads them as working or blocked"),
        (watched, "was last seen working or blocked and is past its 24 hours: it holds no "
                  "worker slot, and the next pass reads it again",
                  "were last seen working or blocked and are past their 24 hours: they hold no "
                  "worker slot, and the next pass reads them again"),
    ):  # fmt: skip
        if group:
            parts.append(f"{', '.join(group)} {one_ if len(group) == 1 else many}.")
    check = (
        f"check that runner {_runners(runners)} can be reached from this host"
        if runners
        else "look at the session where it runs, or check that its runner can be reached from "
        "this host"
    )
    parts.append(
        f"What to do: {check}. Leave the "
        f"{'batch as it is' if len(batches) == 1 else 'batches as they are'}: a session may "
        "still work."
    )
    return Note(SESSIONS, "warning", " ".join(parts), details)


def _read_active(batches: Iterable[str], limits: Record | None) -> list[str]:
    """Those of *batches* that the driver's last pass read as working or blocked, so counted a
    slot for: the other words count a batch without a read."""
    counted = limits.workers if limits is not None else {}
    return [b for b in batches if counted.get(b) in (WORKING, WAITS, BLOCKED)]


def _information(
    told: list[str],
    cold: Sequence[Unread],
    warned: Collection[str],
    waves: Mapping[str, int | None],
    above: Sequence[Note],
    limits: Record | None,
) -> Note:
    """The line for the batches the driver no longer looks at, and the archived ones past their
    24 hours (R9). A cause a note *above* gives is not repeated; a runner the warning names
    too was *warned* of."""
    runners = {u.runner for u in cold}
    also = bool(runners & set(warned))
    one = len(told) == 1
    count = f"{len(told)} {'batch' if one else 'batches'} out of flight for over 24 hours"
    verb = "also could not be read for" if also else "could not be read, only for"
    slot = f"{'It holds' if one else 'They hold'} no worker slot."
    if held := _read_active(told, limits):
        slot = f"The driver's last pass read {', '.join(held)} itself and counted a worker slot."
    text = (
        f"Runner {_runners(runners)} {verb} {count}. {slot} No action is "
        f"needed{(' for it' if one else ' for them') if also else ''}."
    )
    given = [d for n in above for d in n.details]
    fresh = [u for u in cold if not any((u.said or _cause_line(u)) in d for d in given)]
    causes = _causes(fresh, ())
    if len(fresh) < len(cold):
        causes = (*causes, f"For runner {_runners(u.runner for u in cold if u not in fresh)}, "
                  f"{_GIVEN}.")  # fmt: skip
    return Note(FINISHED, "info", text, (f"Batches: {_named(told, waves)}.", *causes))


def limits_notes(
    record: Record | None,
    unusable: str | None,
    above: Sequence[Note] = (),
    unread: Sequence[Unread] = (),
) -> list[Note]:
    """What a page says of the limits (R7): the last driver's counts on this host, or that
    there is none, as information; a record that is there and cannot be read, as a warning. A
    cause that a note *above* gives, in the driver's words or as a runner of *unread* said it,
    is not repeated in the details (R10)."""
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
    end = "No action is needed."
    if full:
        which = "both limits are full" if len(full) == 2 else f"the {full[0]} limit is full"
        counts += f"; {which}"
        end = "No action is needed: the driver starts the next batch when a slot frees."
    given = [line for n in above for line in (n.text, *n.details)]
    quoted = [u.said for u in unread if u.said and any(u.said in line for line in given)]

    def said(words: str) -> str:
        why = words.removeprefix(f"{UNKNOWN}: ")
        if why == words:
            return words
        there = any(why in line for line in given) or any(q in why for q in quoted)
        return unknown_words(_GIVEN) if there else words

    workers = {b: said(words) for b, words in record.workers.items()}
    lines = record_lines(record.model_copy(update={"workers": workers}))
    return [Note(LIMITS, "info", f"Limits as the driver ran at {_when(record.at)}: {counts}. {end}",
                 tuple(x.strip() for x in lines))]  # fmt: skip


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
