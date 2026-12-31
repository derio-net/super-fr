"""The notes Batches and Overview show under their title, as a pure module (spec
2026-12-batch-archived-worker-slots R7-R12): a warning for what needs action, information for
what does not, each cause once in details the reader opens."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from fr.triage import page_notes
from fr.triage.drive_limits import (
    CANNOT_TELL,
    JUST_STARTED,
    NO_LEDGER,
    NO_REPO,
    WORKING,
    Record,
    elsewhere_words,
    unknown_words,
)
from fr.triage.page_notes import LIMITS as LIMITS_KEY
from fr.triage.page_notes import (
    Note,
    Unread,
    fallback_note,
    limits_notes,
    notes_html,
    session_notes,
)

AT = datetime(2026, 12, 30, 11, 59, tzinfo=UTC)
WAVES = {"b1": 40, "b2": 40, "b3": 39, "b4": 38, "a1": 20, "a2": 28, "b5": 40, "b6": None}
HERDR = "herdr's server is not running: start herdr, or switch to the hc runner"


def _record(**kw: Any) -> Record:
    kw.setdefault("at", AT)
    kw.setdefault("max_inflight", 4)
    kw.setdefault("max_workers", 4)
    kw.setdefault("outstanding", {})
    kw.setdefault("workers", {})
    return Record(**kw)


def _all_text(note: Note) -> str:
    return " ".join((note.text, *note.details))


def _no_runner_advice(text: str) -> None:
    """R8: fr's own words never tell the reader to change runner or to start again."""
    fr_words = text.replace(HERDR, "")
    for words in ("switch", "another runner", "dispatch", "re-run", "start it again"):
        assert words not in fr_words.lower(), words


# ------------------------------------------------------------ sessions (R8-R10)


def test_a_live_unread_session_is_one_warning_with_batches_waves_cost_and_what_to_do() -> None:
    unread = [Unread("hc", "could not report sessions", ("b1", "b2"), said="socket closed")]
    looked = {"b1": "in flight", "b2": "recent"}
    (note,) = session_notes(unread, looked, WAVES, None)
    assert (note.kind, note.key) == ("warning", page_notes.SESSIONS)
    assert "b1 (wave 40)" in note.text and "b2 (wave 40)" in note.text
    assert "unknown" in note.text and "worker slot" in note.text  # the cost
    assert "What to do" in note.text and "`hc`" in note.text
    _no_runner_advice(_all_text(note))
    assert _all_text(note).count("socket closed") == 1
    assert "socket closed" not in note.text, "the cause is in the details"


def test_batches_the_driver_no_longer_looks_at_are_one_line_of_information() -> None:
    unread = [Unread("herdr", "could not report sessions", ("a1", "a2"), said=HERDR)]
    (note,) = session_notes(unread, {}, WAVES, None)
    assert (note.kind, note.key) == ("info", page_notes.FINISHED)
    assert "`herdr`" in note.text and "over 24 hours" in note.text
    assert "No action is needed" in note.text
    assert "a1" not in note.text, "the batches are in the details"
    details = " ".join(note.details)
    assert "a1 (wave 20)" in details and "a2 (wave 28)" in details
    assert details.count(HERDR) == 1


def test_the_runners_own_text_is_quoted_as_its_own_with_the_remark_on_its_advice() -> None:
    unread = [Unread("herdr", "could not report sessions", ("a1",), said=HERDR)]
    (note,) = session_notes(unread, {}, WAVES, None)
    (quoted,) = [d for d in note.details if HERDR in d]
    assert f"said: “{HERDR}”" in quoted
    assert any("does not move a running session" in d for d in note.details)


def test_a_warning_and_a_line_of_information_together_never_name_a_batch_twice() -> None:
    unread = [
        Unread("herdr", "could not report sessions", ("a1", "b1"), said=HERDR),
        Unread("hc", "could not read the session", ("b1",), said="timeout"),
    ]
    warning, info = session_notes(unread, {"b1": "in flight"}, WAVES, None)
    assert (warning.kind, info.kind) == ("warning", "info")
    assert "b1" in _all_text(warning) and "a1" not in _all_text(warning)
    assert "a1" in _all_text(info) and "b1" not in _all_text(info)


def test_one_cause_on_many_batches_is_given_once_and_two_causes_twice() -> None:
    many = tuple(f"b{n}" for n in range(1, 7))
    looked = dict.fromkeys(many, "in flight")
    (one,) = session_notes([Unread("hc", "could not report sessions", many, "boom")], looked,
                           WAVES, None)  # fmt: skip
    assert _all_text(one).count("boom") == 1
    two = [
        Unread("hc", "could not report sessions", many[:3], "boom"),
        Unread("hc", "could not report sessions", many[3:], "bang"),
    ]
    (note,) = session_notes(two, looked, WAVES, None)
    assert _all_text(note).count("boom") == 1 and _all_text(note).count("bang") == 1


def test_a_batch_the_record_left_unknown_and_still_looked_at_joins_the_one_warning() -> None:
    """Also when this page read it; a record written before the change may list an archived
    batch the driver no longer looks at: that one gives nothing."""
    words = unknown_words("runner `hc` could not be read (hc timed out)")
    record = _record(workers={"b3": words, "a1": words, "b1": WORKING})
    unread = [Unread("hc", "could not report sessions", ("b1",), "boom")]
    looked = {"b1": "in flight", "b3": "in flight", "a1": "watched"}
    (note,) = session_notes(unread, looked, WAVES, record, archived=frozenset({"a1"}))
    assert note.kind == "warning"
    assert "b3 (wave 39)" in note.text and "b1 (wave 40)" in note.text
    assert "a1" not in _all_text(note)
    assert any("hc timed out" in d for d in note.details)
    assert session_notes([], {"b3": "in flight"}, WAVES, record)[0].key == page_notes.SESSIONS


def test_an_archived_batch_past_its_24_hours_is_information_even_while_watched() -> None:
    unread = [Unread("herdr", "could not report sessions", ("a1",), said=HERDR)]
    (note,) = session_notes(unread, {"a1": "watched"}, WAVES, None, archived=frozenset({"a1"}))
    assert note.kind == "info"


def test_a_batch_past_24_hours_last_seen_working_holds_no_slot_and_is_read_again() -> None:
    unread = [Unread("hc", "could not report sessions", ("b4",), "boom")]
    (note,) = session_notes(unread, {"b4": "watched"}, WAVES, None)
    assert note.kind == "warning" and "b4 (wave 38)" in note.text
    assert "holds no worker slot" in note.text and "next pass" in note.text


def test_a_batch_past_24_hours_the_driver_read_as_working_is_said_to_hold_its_slot() -> None:
    """l-docs-accuracy-r9: only the page's read failed, so the warning must not deny the slot
    that the limits line counts."""
    unread = [Unread("hc", "could not report sessions", ("b4", "b3"), "boom")]
    record = _record(workers={"b4": WORKING})
    looked = {"b4": "watched", "b3": "watched"}
    (note,) = session_notes(unread, looked, WAVES, record)
    assert "b4 is past its 24 hours and held a worker slot at the driver's last pass" in note.text
    assert "b3 was last seen working or blocked and is past its 24 hours: it holds no" in note.text
    archived = [Unread("hc", "could not report sessions", ("a1", "a2"), "boom")]
    (info,) = session_notes(archived, {"a1": "watched"}, WAVES,
                            _record(workers={"a1": WORKING}), archived={"a1", "a2"})  # fmt: skip
    assert info.kind == "info" and "no worker slot" not in info.text
    assert "The driver's last pass read a1 itself and counted a worker slot." in info.text
    for words in (JUST_STARTED, elsewhere_words("hc")):  # l-docs-accuracy-r11: counted, not read
        (old,) = session_notes(archived, {}, WAVES, _record(workers={"a1": words}))
        assert "They hold no worker slot." in old.text and "itself" not in old.text, words


def test_a_repo_not_in_the_facts_and_an_unread_ledger_are_warnings_of_their_own() -> None:
    record = _record(workers={"b5": unknown_words(NO_REPO), "b6": unknown_words(NO_LEDGER)})
    looked = {"b5": "in flight", "b6": "in flight"}
    notes = session_notes([], looked, WAVES, record)
    assert [(n.kind, n.key) for n in notes] == [
        ("warning", page_notes.NO_REPO_KEY), ("warning", page_notes.NO_LEDGER_KEY)
    ]  # fmt: skip
    repo, ledger = notes
    assert "b5 (wave 40)" in repo.text and NO_REPO in repo.text and "slot" in repo.text
    assert "b6 (no wave)" in ledger.text and NO_LEDGER in ledger.text
    assert "What to do" not in repo.text + ledger.text


def test_a_session_only_the_driver_missed_says_so_and_nothing_of_its_card() -> None:
    """p1-r1: this page read b3, so its card is not unknown; the driver's last pass did not."""
    words = unknown_words("runner `hc` could not be read (hc timed out)")
    record = _record(workers={"b3": words})
    (note,) = session_notes([], {"b3": "in flight"}, WAVES, record, shown={"b3"})
    assert "The driver could not read the session of b3 (wave 39) at its last pass" in note.text
    assert "2026-12-30 11:59 UTC" in note.text
    assert "card" not in note.text and "This page" not in note.text
    assert "b3 keeps a worker slot" in note.text


def test_a_batch_whose_own_session_was_read_says_nothing_of_its_card() -> None:
    """p1-r1: dispatched again; only its old close-out's session is unread."""
    unread = [Unread("herdr", "refused to report sessions", ("b1", "b2"), HERDR)]
    looked = {"b1": "in flight", "b2": "in flight"}
    (one,) = session_notes(unread, looked, WAVES, None, shown={"b1"})
    assert "The card of b2 shows unknown." in one.text
    (none,) = session_notes(unread, looked, WAVES, None, shown={"b1", "b2"})
    assert "card" not in none.text


def test_a_batch_the_drivers_record_does_not_count_is_not_said_to_keep_a_slot() -> None:
    """p1-r1: the page was refused; the driver read the session as idle."""
    unread = [Unread("hc", "refused to report sessions", ("b1", "b2"), "no terminal")]
    record = _record(workers={"b2": WORKING})
    looked = {"b1": "in flight", "b2": "in flight"}
    (note,) = session_notes(unread, looked, WAVES, record)
    assert "b1 held no worker slot at the driver's last pass." in note.text
    assert "b2 keeps a worker slot" in note.text


def test_an_error_is_on_the_page_once_whatever_notes_it_is_behind() -> None:
    """p1-r2 (R10): one runner with live and finished batches, and the driver's own reading of
    it, which quotes the same error."""
    why = f"runner `herdr` could not be read ({HERDR})"
    record = _record(workers={"b1": unknown_words(why), "b2": unknown_words(why)})
    unread = [Unread("herdr", "failed to report sessions", ("a1", "b1"), said=HERDR)]
    looked = {"b1": "in flight", "b2": "in flight"}
    notes = session_notes(unread, looked, WAVES, record, archived={"a1"})
    notes += limits_notes(record, None, notes)
    assert [n.key for n in notes] == [page_notes.SESSIONS, page_notes.FINISHED, LIMITS_KEY]
    assert " ".join(map(_all_text, notes)).count(HERDR) == 1
    assert HERDR in _all_text(notes[0]) and "does not move a running session" in _all_text(notes[0])
    assert "in a note above" in _all_text(notes[1])
    (counted,) = [d for d in notes[2].details if d.startswith("workers")]
    assert counted == (
        "workers 2 of 4: b1, b2 (state unknown: the cause is in a note above)"
    )  # fmt: skip


def test_a_finished_batch_the_old_record_left_unknown_repeats_no_error() -> None:
    """p1-r11 (R10): the information note quotes the runner; the record wraps the same error."""
    why = f"runner `herdr` could not be read (herdr tab list failed: {HERDR})"
    record = _record(workers={"a1": unknown_words(why), "b1": WORKING})
    unread = [Unread("herdr", "failed to report sessions", ("a1",), said=HERDR)]
    notes = session_notes(unread, {"b1": "in flight"}, WAVES, record)
    assert [n.kind for n in notes] == ["info"]
    notes += limits_notes(record, None, notes, unread)
    assert " ".join(map(_all_text, notes)).count(HERDR) == 1
    (own,) = limits_notes(record, None)
    assert HERDR in _all_text(own), "with no note above, the details keep the cause"


def test_a_runner_that_cannot_tell_is_not_said_to_be_out_of_reach_or_named() -> None:
    """p1-r12: both the page and the driver got `unknown`: the card shows it, and the details
    name no runner."""
    record = _record(workers={"b1": unknown_words(CANNOT_TELL)})
    (note,) = session_notes([], {"b1": "in flight"}, WAVES, record)
    assert "The card shows unknown." in note.text
    assert "named in the details" not in note.text
    assert "look at the session where it runs" in note.text


def test_a_runner_the_warning_names_is_also_unread_for_the_finished_batches() -> None:
    """p1-r3: "only for" would deny the warning above it; one batch is `it`."""
    unread = [Unread("herdr", "refused to report sessions", ("a1", "b1"), HERDR)]
    _, info = session_notes(unread, {"b1": "in flight"}, WAVES, None)
    assert info.text == (
        "Runner `herdr` also could not be read for 1 batch out of flight for over 24 hours. "
        "It holds no worker slot. No action is needed for it."
    )
    (alone,) = session_notes([Unread("herdr", "x", ("a1", "a2"), HERDR)], {}, WAVES, None)
    assert alone.text == (
        "Runner `herdr` could not be read, only for 2 batches out of flight for over 24 hours. "
        "They hold no worker slot. No action is needed."
    )


def test_an_unread_ledger_blames_no_session_and_names_no_batch_of_the_warning() -> None:
    """p1-r6: b1 is unread here too, so the one warning has it, with both causes."""
    record = _record(workers=dict.fromkeys(("b1", "b2"), unknown_words(NO_LEDGER)))
    looked = {"b1": "in flight", "b2": "in flight"}
    unread = [Unread("hc", "could not read the session", ("b1",), "timeout")]
    warning, ledger = session_notes(unread, looked, WAVES, record)
    assert "b1" in warning.text and any(NO_LEDGER in d for d in warning.details)
    assert "b1" not in ledger.text and "b2 (wave 40) keeps a worker slot" in ledger.text
    assert "session" not in ledger.text


def test_nothing_unread_is_no_note() -> None:
    assert session_notes([], {"b1": "in flight"}, WAVES, _record(workers={"b1": WORKING})) == []


# ------------------------------------------------------------ the limits (R7)


def test_the_limits_with_room_are_information() -> None:
    (note,) = limits_notes(_record(outstanding={"b1": "its PR is open"}), None)
    assert (note.kind, note.key) == ("info", page_notes.LIMITS)
    assert "outstanding 1 of 4, workers 0 of 4" in note.text
    assert note.text.endswith("No action is needed."), "no wait is told while slots are free"
    assert "full" not in note.text and "frees" not in note.text
    assert any("--max-inflight 4, --max-workers 4" in d for d in note.details)


def test_a_full_limit_and_both_full_are_still_information() -> None:
    four = dict.fromkeys(("b1", "b2", "b3", "b4"), WORKING)
    (one,) = limits_notes(_record(workers=four), None)
    assert one.kind == "info" and "the worker limit is full" in one.text
    assert "No action is needed: the driver starts the next batch when a slot frees" in one.text
    (both,) = limits_notes(_record(workers=four, outstanding=four), None)
    assert both.kind == "info" and "both limits are full" in both.text
    assert any("b1 (working)" in d for d in both.details)


def test_no_record_is_information_and_an_unusable_one_a_warning() -> None:
    (none,) = limits_notes(None, None)
    assert none.kind == "info" and "no driver has run on this host" in none.text
    assert "No action is needed" in none.text
    (bad,) = limits_notes(None, "drive-limits.json: cannot be read (x)")
    assert bad.kind == "warning" and "drive-limits.json: cannot be read (x)" in bad.text


def test_the_fallback_note_is_information() -> None:
    note = fallback_note("3m")
    assert note.kind == "info" and "3m ago" in note.text


# ------------------------------------------------------------ the HTML (R7)


def test_warnings_come_first_say_so_in_words_and_a_text_is_a_warning() -> None:
    info = Note("limits", "info", "Limits: fine. No action is needed.")
    page = notes_html([info, "plain text", Note("w", "warning", "act now")])
    items = re.findall(r'<li class="(warn|info)">(.*?)(?=<li class="|</ul>$)', page, re.S)
    assert [kind for kind, _ in items] == ["warn", "warn", "info"]
    assert all(body.startswith("<b>Warning:</b> ") for kind, body in items if kind == "warn")
    assert "Warning" not in items[2][1]


def test_details_are_a_closed_remembered_block_whose_id_is_the_key_alone() -> None:
    one = notes_html([Note(page_notes.SESSIONS, "warning", "b1 unread", ("cause one",))])
    other = notes_html([Note(page_notes.SESSIONS, "warning", "b2 unread", ("cause two",))])
    block = f'<details id="note-{page_notes.SESSIONS}" data-remember><summary>Details</summary>'
    assert block in one and block in other
    assert "<details open" not in one


def test_every_text_is_escaped() -> None:
    hostile = '<b x="1">&</b>'
    unread = [Unread("hc", "could not report sessions", (hostile,), said=hostile)]
    notes = session_notes(unread, {hostile: "in flight"}, {}, None)
    page = notes_html([*notes, hostile])
    assert hostile not in page and "&lt;b x=&quot;1&quot;&gt;&amp;&lt;/b&gt;" in page


def test_no_notes_is_no_list() -> None:
    assert notes_html([]) == ""


def test_the_module_is_pure() -> None:
    from pathlib import Path

    from tests.unit.triage_fixtures import forbidden_imports

    path = Path(page_notes.__file__)
    assert forbidden_imports(path, "fr.triage", ("fr.commands", "fr_dispatch", "typer")) == []
