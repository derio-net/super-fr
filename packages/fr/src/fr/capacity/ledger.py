"""The `HostCapacity` port and its one adapter, the ledger file under the verified lock (R1-R3).

Runners are asked outside the lock, since one can take a minute to answer, so an answer may be
out of date when it is applied. It is applied only to the holder it was asked about: the same
token and the same `launched_at` as when the asking began. An `absent` ends a slot once the
caller said its launch attempt is over, or when the asking began 15 minutes or more after the
reservation.
"""

from __future__ import annotations

import json
import os
import shlex
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from fr.artifacts.atomic import write_text_atomic
from fr.capacity.admission import decide, label, queue
from fr.capacity.model import (
    LEDGER_VERSION,
    Admission,
    CapacityError,
    Holder,
    Ledger,
    NoSlot,
    Request,
    Sample,
    Slots,
    Waiter,
)
from fr.capacity.sessions import Answer
from fr.file_lock import FileLockError, FileLockHeld, FileLockUnconfirmed, exclusive_file_lock

LOCK_WAIT = 10.0
LOCK_RETRY = 0.2
MOVE_ASIDE = "nothing is reserved until it is repaired, or moved aside once its sessions have ended"
MOVE_CACHE = (
    "point FR_HOST_CACHE_DIR at a local directory you own, not shared with other users, for "
    "every fr you run on this host"
)
LAUNCH_WINDOW = timedelta(minutes=15)
"""An `absent` asked this long after the reservation ends it without `launch_over`."""
SILENT_HOUR = timedelta(hours=1)
"""A runner silent this long gets its slot proposed for release."""

Answers = Callable[[Sequence[Holder]], Mapping[str, Answer]]


def ledger_dir() -> Path:
    """`$FR_HOST_CACHE_DIR`, else `~/.cache/fr/host`."""
    moved = os.environ.get("FR_HOST_CACHE_DIR")
    return Path(moved) if moved else Path.home() / ".cache" / "fr" / "host"


@dataclass(frozen=True)
class LaunchOver:
    """The slot after `launch_over`, and a note when it is not the one the caller held."""

    holder: Holder
    note: str | None = None


@dataclass(frozen=True)
class Snapshot:
    """What is left after the runners were asked and the absent freed. From `look` the ledger
    itself is unchanged, and `freed` is what the next caller would free."""

    taken_at: datetime
    slots: Slots
    sample: Sample
    holders: tuple[Holder, ...]
    queue: tuple[tuple[Waiter, str], ...]
    answers: Mapping[str, Answer] = field(default_factory=dict)
    """By holder token. A holder that changed while its runner was asked has none."""
    freed: tuple[Holder, ...] = ()

    def proposes_release(self, holder: Holder) -> bool:
        """At once when its terminal server is gone; after an hour of silence otherwise."""
        answer = self.answers.get(holder.token)
        if answer is None:
            return False
        if answer.state == "server-gone":
            return True
        return (
            answer.state == "silent"
            and holder.silent_since is not None
            and self.taken_at - holder.silent_since >= SILENT_HOUR
        )

    def release_command(self, holder: Holder) -> str:
        """The command that releases *holder*, with `--runner` when another runner holds its
        item."""
        item, runner = holder.session.item, holder.session.runner
        shared = any(h.session.item == item and h.session.runner != runner for h in self.holders)
        only = f" --runner {shlex.quote(runner)}" if shared else ""
        return f"fr hosts release {shlex.quote(item)}{only} --yes"

    def stuck_notes(self, blocking: Callable[[Holder], bool]) -> tuple[str, ...]:
        """Why the runner of each *blocking* slot cannot answer, and, once a release is
        proposed, the command."""
        notes = []
        for holder in self.holders:
            answer = self.answers.get(holder.token)
            if answer is None or not blocking(holder):
                continue
            if self.proposes_release(holder):
                notes.append(
                    f"the slot of {label(holder.session)} is stuck: {answer.detail}; "
                    f"if its session is gone, `{self.release_command(holder)}`"
                )
            elif answer.state in ("silent", "elsewhere"):
                notes.append(
                    f"the slot of {label(holder.session)} is kept, as its runner cannot say "
                    f"whether the session is gone: {answer.detail}"
                )
        return tuple(notes)


class HostCapacity(Protocol):
    def reserve(self, request: Request) -> Admission:
        """Reserve, hold or wait. Call before launching, and launch only on `reserved`."""
        ...

    def launch_over(self, holder: Holder) -> LaunchOver:
        """The launch attempt for *holder* ended, well or badly."""
        ...

    def settle(self) -> Snapshot:
        """Ask the runners, free the absent, and return what is left."""
        ...

    def look(self) -> Snapshot:
        """What `settle` would return, with the ledger left as it is."""
        ...

    def release(self, holder: Holder) -> Holder:
        """Drop *holder*'s reservation, the operator's release. `NoSlot` when it is gone or
        its launch ended since *holder* was read: ask the runner again first."""
        ...


def _unchanged(holder: Holder, then: Holder | None) -> bool:
    """Whether *holder* is still the reservation *then* was, at the same launch state: only
    then does an answer about *then* say anything about it."""
    return (
        then is not None and holder.token == then.token and holder.launched_at == then.launched_at
    )


def apply_answers(
    current: Ledger, asked: Ledger, answers: Mapping[str, Answer], asked_at: datetime
) -> tuple[Ledger, tuple[Holder, ...]]:
    """*current* after the answers about *asked*'s holders, and the holders it freed."""
    before = {h.token: h for h in asked.holders}
    kept: list[Holder] = []
    freed: list[Holder] = []
    for holder in current.holders:
        answer, then = answers.get(holder.token), before.get(holder.token)
        if answer is None or then is None or not _unchanged(holder, then):
            kept.append(holder)  # not asked, or launch_over ran while it was asked
        elif answer.state == "absent" and (
            then.launched_at is not None or asked_at - holder.reserved_at >= LAUNCH_WINDOW
        ):
            freed.append(holder)
        elif answer.state in ("absent", "present"):
            kept.append(holder.model_copy(update={"silent_since": None, "silent_reason": None}))
        elif answer.state == "silent":
            since = holder.silent_since or asked_at
            kept.append(
                holder.model_copy(update={"silent_since": since, "silent_reason": answer.detail})
            )
        else:
            kept.append(holder)
    return current.model_copy(update={"holders": tuple(kept)}), tuple(freed)


class FileHostCapacity:
    """`capacity.json` in *root*, changed only under `capacity.lock`."""

    def __init__(
        self,
        root: Path,
        slots: Callable[[], Slots],
        sample: Callable[[], Sample],
        answers: Answers,
        clock: Callable[[], datetime],
        sleep: Callable[[float], None],
    ) -> None:
        self._root = root
        self._file = root / "capacity.json"
        self._lock = root / "capacity.lock"
        self._slots = slots
        self._sample = sample
        self._answers = answers
        self._clock = clock
        self._sleep = sleep

    @contextmanager
    def _locked(self) -> Iterator[None]:
        tries = round(LOCK_WAIT / LOCK_RETRY)
        with ExitStack() as stack:
            for attempt in range(tries + 1):
                try:
                    stack.enter_context(exclusive_file_lock(self._lock))
                    break
                except FileLockHeld:
                    if attempt == tries:
                        raise CapacityError(
                            f"the host capacity ledger is locked by another fr ({self._lock}) "
                            f"for more than {LOCK_WAIT:g} s"
                        ) from None
                    self._sleep(LOCK_RETRY)
                except FileLockUnconfirmed as exc:
                    raise CapacityError(
                        f"the host capacity lock {self._lock} cannot be confirmed now: {exc}; "
                        "try again"
                    ) from exc
                except FileLockError as exc:
                    raise CapacityError(
                        f"the host capacity lock {self._lock} cannot be used: {exc}; {MOVE_CACHE}"
                    ) from exc
                except OSError as exc:  # its directory or file cannot be made or opened
                    raise CapacityError(
                        f"the host capacity lock {self._lock} cannot be opened: {exc}; {MOVE_CACHE}"
                    ) from exc
            yield

    def _read(self) -> Ledger:
        try:
            text = self._file.read_text(encoding="utf-8")
        except FileNotFoundError:
            return Ledger()
        except (OSError, UnicodeDecodeError) as exc:
            raise CapacityError(f"{self._file} cannot be read: {exc}; {MOVE_ASIDE}") from exc
        try:
            raw = json.loads(text)
        except ValueError as exc:
            raise CapacityError(f"{self._file} is not JSON ({exc}); {MOVE_ASIDE}") from exc
        version = raw.get("version") if isinstance(raw, dict) else None
        if isinstance(version, int) and version > LEDGER_VERSION:
            raise CapacityError(
                f"{self._file} was written by a newer fr (version {version}); upgrade fr"
            )
        missing = [k for k in Ledger.model_fields if isinstance(raw, dict) and k not in raw]
        if missing:  # fr writes every key: without one, sessions may be uncounted
            raise CapacityError(f"{self._file} has no `{missing[0]}`; {MOVE_ASIDE}")
        try:
            return Ledger.model_validate(raw)
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first["loc"]) or "the document"
            raise CapacityError(
                f"{self._file} is not a capacity ledger ({where}: {first['msg']}); {MOVE_ASIDE}"
            ) from exc

    def _write(self, ledger: Ledger) -> None:
        try:
            write_text_atomic(self._file, ledger.model_dump_json(indent=2) + "\n", mode=0o600)
        except OSError as exc:
            raise CapacityError(f"{self._file} cannot be written: {exc}") from exc

    def _decide(self, request: Request, slots: Slots, sample: Sample) -> Admission:
        with self._locked():
            ledger = self._read()
            admission, after = decide(ledger, request, slots, sample, self._clock())
            if after != ledger:
                self._write(after)
        return admission

    def reserve(self, request: Request) -> Admission:
        slots, sample = self._slots(), self._sample()
        admission = self._decide(request, slots, sample)
        if admission.state == "held" or admission.cause in ("slots", "container"):
            # an ended session's slot is found without another caller
            snap = self._settle(slots, sample)
            admission = self._decide(request, slots, sample)

            def blocks(holder: Holder) -> bool:
                if admission.state == "held":
                    return holder.session == request.session
                return holder.container if admission.cause == "container" else True

            if admission.state == "held" or admission.cause in ("slots", "container"):
                notes = (*admission.notes, *snap.stuck_notes(blocks))
                admission = replace(admission, notes=notes)
        return admission

    def settle(self) -> Snapshot:
        return self._settle(self._slots(), self._sample())

    def look(self) -> Snapshot:
        return self._settle(self._slots(), self._sample(), write=False)

    def _settle(self, slots: Slots, sample: Sample, *, write: bool = True) -> Snapshot:
        asked_at = self._clock()
        with self._locked():
            asked = self._read()
        answers = dict(self._answers(asked.holders)) if asked.holders else {}
        with self._locked():
            current = self._read()
            after, freed = apply_answers(current, asked, answers, asked_at)
            if write and after != current:
                self._write(after)
        now = self._clock()
        before = {h.token: h for h in asked.holders}
        return Snapshot(
            taken_at=now,
            slots=slots,
            sample=sample,
            holders=after.holders,
            queue=tuple(queue(after, slots, sample, now)),
            answers={
                h.token: answers[h.token]
                for h in after.holders
                if h.token in answers and _unchanged(h, before.get(h.token))
            },
            freed=freed,
        )

    def launch_over(self, holder: Holder) -> LaunchOver:
        try:
            slots: Slots | None = self._slots()
            unread = ""
        except CapacityError as exc:
            slots, unread = None, str(exc)
        with self._locked():
            ledger = self._read()
            now = self._clock()
            same = next((h for h in ledger.holders if h.token == holder.token), None)
            if same is not None:
                if same.launched_at is not None:
                    return LaunchOver(same)
                done = same.model_copy(update={"launched_at": now})
                self._write(_replace(ledger, same, done))
                return LaunchOver(done)
            other = next((h for h in ledger.holders if h.session == holder.session), None)
            if other is not None:
                return LaunchOver(
                    other,
                    f"{label(holder.session)} holds another slot, reserved "
                    f"{other.reserved_at.isoformat()}; it is left as it is",
                )
            again = holder.model_copy(
                update={"launched_at": now, "silent_since": None, "silent_reason": None}
            )
            after = Ledger(
                holders=(*ledger.holders, again),
                waiters=tuple(w for w in ledger.waiters if w.session != holder.session),
            )
            self._write(after)
        note = f"the slot of {label(holder.session)} had lapsed and is recorded again"
        count = len(after.holders)
        if slots is None:
            note += f" ({count} held; the host's limit cannot be read: {unread})"
        elif count > slots.count:
            note += f", above the host's limit: {count} of {slots.count}"
        return LaunchOver(again, note)

    def release(self, holder: Holder) -> Holder:
        with self._locked():
            ledger = self._read()
            found = next((h for h in ledger.holders if _unchanged(h, holder)), None)
            if found is None:
                raise NoSlot(f"the slot of {label(holder.session)} changed meanwhile: ask again")
            self._write(
                ledger.model_copy(
                    update={"holders": tuple(h for h in ledger.holders if h is not found)}
                )
            )
        return found


def _replace(ledger: Ledger, old: Holder, new: Holder) -> Ledger:
    return ledger.model_copy(
        update={"holders": tuple(new if h is old else h for h in ledger.holders)}
    )
