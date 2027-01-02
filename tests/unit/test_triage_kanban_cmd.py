"""`fr triage board` and the board's session statuses (spec 2026-10-05 §E; R1, R7, R10).

The runner is a fake; nothing here reaches herdr, a forge or a browser.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_kanban_cmd
from fr.commands.triage_kanban_cmd import read_sessions, scope_args, write_board
from fr.triage import scope_config
from fr.triage.components import forward_page
from fr.triage.drive_lock import LOCK_GRACE
from fr.triage.errors import ForgeError
from fr.triage.model import Scope, load_facts, load_judgements
from fr.triage.page_notes import Unread
from fr.triage.scope_config import ScopeConfig, publish_board
from fr.triage.wave_driver import WaveDriver
from fr_dispatch.protocols import SessionObservation
from typer.testing import CliRunner

from tests.unit.test_triage_batch_drive_cmd import (
    DISPATCHED,
    REPO,
    World,
    _batch,
    _dispatch_event,
    _state,
)

CLOSEOUT = f"      - {{kind: closeout, at: {DISPATCHED}, runner: fake, handle: c}}\n"
HAND = f"      - {{kind: closeout, at: {DISPATCHED}, runner: hand, handle: c}}\n"
SCOPE = Scope(kind="repo", target=REPO)


class _Inspector:
    def __init__(self, statuses: dict[str, str] | None = None, refusal: str | None = None) -> None:
        self.statuses = statuses or {}
        self.refusal = refusal
        self.asked: list[Any] = []

    def preflight(self, items: Any) -> str | None:
        return self.refusal

    def session_statuses(self, items: Any) -> dict[str, str]:
        self.asked = list(items)
        return {i.id: self.statuses.get(i.id, "absent") for i in items}


class _NoInspect:
    def preflight(self, items: Any) -> str | None:
        return None


class _Raises(_Inspector):
    def session_statuses(self, items: Any) -> dict[str, str]:
        raise RuntimeError("herdr tab list failed:\nboom")


def _setup(tmp_path: Path, *events: str, **kw: Any) -> Path:
    world = World()
    world.issues[1] = "open"
    return _state(tmp_path, world, _batch("b1", 1, events="".join(events), **kw))


def _use(monkeypatch: pytest.MonkeyPatch, runner: Any) -> None:
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: runner)


def _loaded(tmp_path: Path) -> tuple[Any, Any]:
    return load_facts(tmp_path / "facts.json"), load_judgements(tmp_path / "judgements.yaml")


def _board(tmp_path: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", "operations", "--repo", REPO, "--dir", str(tmp_path), *args]
    )
    return result.exit_code, result.output


# ----------------------------------------------------------------- scope args


def test_scope_args_name_the_repo_or_org_and_dir_only_when_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.chdir(outside)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert scope_args("o/r", None, None) == ["--repo", "o/r"]
    assert scope_args(None, "acme", None) == ["--org", "acme"]
    assert scope_args("o/r", None, Path("/x y")) == ["--repo", "o/r", "--dir", "/x y"]


def test_scope_args_name_the_workspace_when_no_dir_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The default state dir follows the working directory's clone (cloud-triage R4), and a
    copied command is pasted in another pane: the workspace travels as an absolute path."""
    ws = tmp_path / "ws"
    subprocess.run(["git", "init", "--quiet", str(ws)], check=True)
    (ws / "sub").mkdir()
    monkeypatch.chdir(ws / "sub")
    root = str(ws.resolve())
    assert scope_args("o/r", None, None) == ["--repo", "o/r", "--workspace", root]
    assert scope_args("o/r", None, None, ws / "sub") == ["--repo", "o/r", "--workspace", root]
    assert scope_args("o/r", None, Path("/d"), ws) == ["--repo", "o/r", "--dir", "/d"]


# ------------------------------------------------------------- read_sessions


def test_a_runners_statuses_reach_the_result_by_item_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    runner = _Inspector({f"{REPO}/run/batch-b1": "blocked"})
    _use(monkeypatch, runner)
    reads = read_sessions(*reversed(_loaded(tmp_path)))
    assert reads.statuses == {f"{REPO}/run/batch-b1": "blocked"}
    assert (reads.unread, reads.notes) == ((), ())


def test_probe_items_carry_the_wave_group(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(tmp_path, _dispatch_event("b1"), wave=2)
    runner = _Inspector()
    _use(monkeypatch, runner)
    facts, judgements = _loaded(tmp_path)
    read_sessions(judgements, facts, prefix="mine")
    (item,) = runner.asked
    assert item.payload["group"] == "mine-wave-2" and item.unit == "run"


def test_a_hand_closeout_is_never_probed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(tmp_path, _dispatch_event("b1"), HAND)
    runner = _Inspector()
    _use(monkeypatch, runner)
    facts, judgements = _loaded(tmp_path)
    read_sessions(judgements, facts)
    assert [i.id for i in runner.asked] == [f"{REPO}/run/batch-b1"]


def test_a_runner_closeout_is_probed_with_its_own_item(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"), CLOSEOUT)
    runner = _Inspector()
    _use(monkeypatch, runner)
    facts, judgements = _loaded(tmp_path)
    read_sessions(judgements, facts)
    assert [i.id for i in runner.asked] == [f"{REPO}/run/batch-b1", f"{REPO}/run/closeout-b1"]


def test_a_batch_never_dispatched_is_not_probed_and_loads_no_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)

    def never(name: str) -> Any:
        raise AssertionError("no runner should load")

    monkeypatch.setattr(triage_kanban_cmd, "load_runner", never)
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert (reads.statuses, reads.unread, reads.notes) == ({}, (), ())


@pytest.mark.parametrize(
    ("runner", "cause", "said"),
    [
        (_Inspector(refusal="not inside herdr"), "refused to report sessions", "not inside herdr"),
        (_NoInspect(), "cannot report session status", None),
        (_Raises(), "failed to report sessions", "herdr tab list failed: boom"),
    ],
)
def test_a_failing_runner_is_one_unread_with_its_batches_and_nothing_printed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    runner: Any,
    cause: str,
    said: str | None,
) -> None:
    """super-fr#2383: what could not be read is data, not a sentence: the runner, its cause in
    fr's words, the runner's own text on one line, and the batch it is about, once."""
    _setup(tmp_path, _dispatch_event("b1"), CLOSEOUT)
    _use(monkeypatch, runner)
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert reads.statuses == {} and reads.notes == ()
    assert reads.unread == (Unread("fake", cause, ("b1",), said),)
    captured = capsys.readouterr()
    assert "error:" not in captured.out + captured.err


class _OneUnread(_Inspector):
    """b1's session is read as working, its close-out's is not; its notes read raises."""

    def observe_sessions(self, items: Any) -> dict[str, SessionObservation | str]:
        works = SessionObservation(status="working")
        return {f"{REPO}/run/batch-b1": works, f"{REPO}/run/closeout-b1": "no answer in time"}

    def session_notes(self, items: Any) -> dict[str, str]:
        raise RuntimeError("the notes broke")


def test_one_unread_session_and_a_failed_notes_read_keep_the_statuses_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2, r10: the page says what could not be read, and shows the rest."""
    _setup(tmp_path, _dispatch_event("b1"), CLOSEOUT)
    _use(monkeypatch, _OneUnread())
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert reads.statuses == {f"{REPO}/run/batch-b1": "working"}
    assert set(reads.observed) == {f"{REPO}/run/batch-b1"}
    assert reads.unread == (Unread("fake", "could not read the session", ("b1",),
                                   "no answer in time"),)  # fmt: skip
    (notes,) = reads.notes
    assert "the notes broke" in notes and "show unknown" not in notes


def test_one_collected_closeout_item_is_asked_once_and_names_each_of_its_batches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """super-fr#2383: `_probes` keeps the batches of each item, so an unread collected
    close-out names every batch it closed out."""
    world = World()
    world.issues.update({1: "closed", 2: "closed"})
    event = (f"      - {{kind: closeout, at: {DISPATCHED}, runner: fake, handle: c, "
             "archive: chore/closeout-2026-10-01-1}\n")  # fmt: skip
    _state(tmp_path, world, *(_batch(b, n, events=event) for n, b in ((1, "b1"), (2, "b2"))))
    runner = _Raises()
    _use(monkeypatch, runner)
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    (unread,) = reads.unread
    assert unread.batches == ("b1", "b2")


def test_an_unloadable_runner_is_one_note_and_no_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _setup(tmp_path, _dispatch_event("b1").replace("runner: fake", "runner: no-such-runner"))
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert reads.statuses == {}
    ((runner, cause, batches),) = [(u.runner, u.cause, u.batches) for u in reads.unread]
    assert (runner, cause, batches) == ("no-such-runner", "could not be loaded", ("b1",))
    captured = capsys.readouterr()
    assert "error:" not in captured.out + captured.err


def test_an_unknown_status_value_reads_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    _use(monkeypatch, _Inspector({f"{REPO}/run/batch-b1": "sleeping"}))
    facts, judgements = _loaded(tmp_path)
    assert read_sessions(judgements, facts).statuses == {f"{REPO}/run/batch-b1": "unknown"}


def test_a_missing_fr_dispatch_is_a_note_not_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    monkeypatch.setattr(triage_kanban_cmd.importlib.util, "find_spec", lambda name: None)
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert reads.statuses == {}
    assert reads.unread == (Unread("fake", "could not be loaded", ("b1",),
                                   "fr-dispatch is not installed"),)  # fmt: skip


# ------------------------------------------------------------- the pages' notes (#2383)

HERDR_SAYS = "herdr's server is not running: start herdr, or switch to the hc runner"


class _Refuses(_Inspector):
    def __init__(self) -> None:
        super().__init__(refusal=HERDR_SAYS)


def _mixed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, live: bool) -> None:
    """a1, archived weeks ago on `herdr`, which refuses every read; and, when *live*, b2 in
    flight on `fake`, which raises."""
    from tests.unit.test_triage_batch_drive_cmd import NOW

    world = World()
    world.issues.update({1: "closed", 2: "open"})
    world.pr(101, "feat/batch-a1", [1], state="MERGED",
             merged_at=(NOW - timedelta(days=20)).isoformat())  # fmt: skip
    old = ("      - {kind: dispatch, at: 2026-09-10T10:00:00Z, runner: herdr, handle: h, "
           "branch: feat/batch-a1}\n"
           "      - {kind: closeout, at: 2026-10-02T11:59:00Z, runner: herdr, handle: h2, "
           "archive: chore/closeout-2026-09-12-1, archived: 0}\n")  # fmt: skip
    batches = [_batch("a1", 1, wave=20, events=old)]
    if live:
        batches.append(_batch("b2", 2, wave=40, events=_dispatch_event("b2")))
    _state(tmp_path, world, *batches)
    runners = {"herdr": _Refuses(), "fake": _Raises()}
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: runners[name])


def _notes(page: str) -> list[tuple[str, str]]:
    """Each masthead note as (its class, its text with the details)."""
    import html as html_mod

    block = re.search(r'<ul class="notes">(.*)</ul>\s*</header>', page, re.S)
    assert block is not None
    items = re.findall(r'<li class="(warn|info)">(.*?)(?=<li class="(?:warn|info)">|$)',
                       block[1], re.S)  # fmt: skip
    return [(kind, html_mod.unescape(re.sub(r"<[^>]+>", " ", body))) for kind, body in items]


def _both_pages(tmp_path: Path) -> dict[str, str]:
    from fr.commands.triage_cmd import write_overview

    from tests.unit.test_triage_batch_drive_cmd import NOW

    board, _, _ = write_board(SCOPE, tmp_path, scope_args=[], now=NOW, writer=False)
    overview = write_overview(SCOPE, tmp_path, now=NOW, warn=lambda m: None, ci_none=())
    return {"batches": board.read_text("utf-8"), "overview": overview.path.read_text("utf-8")}


def test_both_pages_warn_of_a_live_unread_session_and_inform_of_a_finished_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R6-R10: the same notes on both pages: one warning naming b2 with its wave, one line of
    information for the archived a1, herdr's own words once, quoted as its own."""
    _mixed(tmp_path, monkeypatch, live=True)
    for name, page in _both_pages(tmp_path).items():
        notes = _notes(page)
        (warning,) = [t for k, t in notes if k == "warn" and "session" in t]
        assert "b2 (wave 40)" in warning and "a1" not in warning, name
        assert "worker slot" in warning and "What to do" in warning, name
        (told,) = [t for k, t in notes if k == "info" and "`herdr`" in t]
        assert "No action is needed" in told and "a1 (wave 20)" in told, name
        assert page.count("start herdr") == 1, name
        assert [k for k, _ in notes] == sorted(k for k, _ in notes)[::-1], "warnings first"


def test_the_session_warning_comes_before_the_routine_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r7: on both pages, however many routine warnings there are."""
    _mixed(tmp_path, monkeypatch, live=True)
    monkeypatch.setattr(triage_kanban_cmd, "local_ci_none", lambda f: (frozenset(), ["routine"]))
    for name, page in _both_pages(tmp_path).items():
        warned = [t for k, t in _notes(page) if k == "warn"]
        assert "b2 (wave 40)" in warned[0], name
    assert len([t for k, t in _notes(_both_pages(tmp_path)["batches"]) if k == "warn"]) > 1


def test_a_batch_dispatched_again_after_its_archive_keeps_its_warning_while_watched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r4: its second landing was never archived, so an unread session of it, last seen
    working, is a warning; with the archive after the last dispatch it is information."""
    from fr.triage.drive_limits import WORKING, Record, save_record

    from tests.unit.test_triage_batch_drive_cmd import NOW

    def started(at: str) -> str:
        return (f"      - {{kind: dispatch, at: {at}, runner: fake, handle: h, "
                "branch: feat/batch-b1}\n")  # fmt: skip

    archive = ("      - {kind: closeout, at: 2026-09-12T10:00:00Z, runner: hand, handle: archived, "
               "archived: 0}\n")  # fmt: skip
    before, after = started("2026-09-10T10:00:00Z"), started("2026-09-20T10:00:00Z")
    save_record(tmp_path, Record(at=NOW, max_inflight=4, max_workers=4, outstanding={},
                                 workers={"b1": WORKING}))  # fmt: skip
    monkeypatch.setattr(triage_kanban_cmd, "load_runner", lambda name: _Raises())
    for events, kind in ((before + archive + after, "warn"), (before + archive, "info")):
        world = World()
        world.issues[1] = "closed"
        world.pr(101, "feat/batch-b1", [1], state="MERGED",
                 merged_at=(NOW - timedelta(days=3)).isoformat())  # fmt: skip
        _state(tmp_path, world, _batch("b1", 1, wave=40, events=events))
        page = _both_pages(tmp_path)["batches"]
        about = [k for k, t in _notes(page) if "`fake`" in t]
        assert about == [kind], events


def test_only_finished_batches_on_an_unread_runner_give_no_warning_and_no_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R9, R11: the driver no longer looks at a1, so its unread runner is information only,
    and the page does not say it shows the driver's record."""
    from fr.triage import activity

    from tests.unit.test_triage_batch_drive_cmd import NOW

    _mixed(tmp_path, monkeypatch, live=False)
    activity.save(tmp_path, activity.Record(read_at=NOW - timedelta(minutes=5)))
    for name, page in _both_pages(tmp_path).items():
        notes = _notes(page)
        assert not [t for k, t in notes if k == "warn" and "session" in t], name
        assert "driver's record" not in " ".join(t for _, t in notes), name
        assert any(k == "info" and "`herdr`" in t for k, t in notes), name


def test_a_live_unread_session_shows_the_drivers_record_as_information(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import activity

    from tests.unit.test_triage_batch_drive_cmd import NOW

    _mixed(tmp_path, monkeypatch, live=True)
    activity.save(tmp_path, activity.Record(read_at=NOW - timedelta(minutes=5)))
    for name, page in _both_pages(tmp_path).items():
        (fallback,) = [(k, t) for k, t in _notes(page) if "driver's record" in t]
        assert fallback[0] == "info" and "5m ago" in fallback[1], name


# ------------------------------------------------------------------ the command


def test_board_writes_board_html_and_prints_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    _use(monkeypatch, _Inspector({f"{REPO}/run/batch-b1": "working"}))
    code, out = _board(tmp_path)
    assert code == 0, out
    page = (tmp_path / "operations.html").read_text(encoding="utf-8")
    assert str(tmp_path / "operations.html") in out.replace("\n", "")
    assert 'id="card-b1"' in page and "working" in page
    assert "(1 batch)" in out.replace("\n", "")


def test_board_with_no_batches_still_writes_a_page_that_says_so(tmp_path: Path) -> None:
    world = World()
    world.issues[1] = "open"
    _state(tmp_path, world)
    code, out = _board(tmp_path)
    assert code == 0, out
    assert "No batches" in (tmp_path / "operations.html").read_text(encoding="utf-8")


def _column(page: str, key: str) -> str:
    """The markup of one rendered column section."""
    m = re.search(rf'<section class="col[^"]*" data-column="{key}">', page)
    assert m
    return page[m.start() : page.index("</section>", m.start())]


def test_a_relative_dir_is_copied_as_an_absolute_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A copied command is pasted in another pane: a relative --dir would resolve there."""
    monkeypatch.chdir(tmp_path)
    assert scope_args(REPO, None, Path("state")) == [
        "--repo",
        REPO,
        "--dir",
        str((tmp_path / "state").resolve()),
    ]


def test_refresh_zero_turns_the_reload_off_and_default_is_thirty(tmp_path: Path) -> None:
    _setup(tmp_path)
    _board(tmp_path, "--refresh", "0")
    assert 'data-refresh="0"' in (tmp_path / "operations.html").read_text(encoding="utf-8")
    _board(tmp_path)
    assert 'data-refresh="30"' in (tmp_path / "operations.html").read_text(encoding="utf-8")


def test_a_negative_refresh_is_refused(tmp_path: Path) -> None:
    _setup(tmp_path)
    code, _ = _board(tmp_path, "--refresh", "-1")
    assert code == 2


def test_an_unloadable_runner_never_fails_the_board_and_shows_a_page_note(tmp_path: Path) -> None:
    _setup(tmp_path, _dispatch_event("b1").replace("runner: fake", "runner: no-such-runner"))
    code, out = _board(tmp_path)
    assert code == 0 and "error:" not in out
    page = (tmp_path / "operations.html").read_text(encoding="utf-8")
    assert "no-such-runner" in page
    assert '<span class="pill status-unknown">' in _column(page, "running")


def test_the_copied_command_carries_dir_only_when_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    _use(monkeypatch, _Inspector({f"{REPO}/run/batch-b1": "idle"}))
    _board(tmp_path)  # this test passes --dir
    page = (tmp_path / "operations.html").read_text(encoding="utf-8")
    assert re.search(r'data-command="fr triage batch focus b1 --repo [^"]*--dir ', page)
    facts, judgements = _loaded(tmp_path)
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=30)
    assert " --dir" not in path.read_text(encoding="utf-8").split("data-command=")[1].split(">")[0]


def test_write_board_is_atomic_and_reloads_judgements_from_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    path, cards, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    assert path == tmp_path / "operations.html" and cards == 1
    assert 'id="card-b1"' in _column(path.read_text(encoding="utf-8"), "proposed")
    _setup(tmp_path, _dispatch_event("b1"))  # judgements change on disk
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    page = path.read_text(encoding="utf-8")
    assert 'id="card-b1"' in _column(page, "running")
    assert 'id="card-b1"' not in _column(page, "proposed")
    assert [p.name for p in tmp_path.iterdir() if p.suffix == ".tmp" or ".tmp" in p.name] == []


def test_write_board_judges_idleness_by_the_wall_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """driver-sessions R8: the dispatch in the fixture is days old by the real clock, and the
    runner reports the session idle with no PR, so the card is flagged and says why."""
    _setup(tmp_path, _dispatch_event("b1"))
    _use(monkeypatch, _Inspector({f"{REPO}/run/batch-b1": "idle"}))
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    card = _column(path.read_text(encoding="utf-8"), "running")
    assert re.search(
        r"idle, dispatched \d+ min ago, no PR as of \d{4}-\d\d-\d\d \d\d:\d\d UTC", card
    )
    assert 'class="card needs-you"' in card


# ------------------------------------------- the dwell ledger's one writer (R5)

T_DWELL = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)


def _dwell(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "dwell.json").read_text(encoding="utf-8"))


def test_write_board_stores_the_ledger_when_no_live_driver_holds_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    entry = _dwell(tmp_path)["batches"]["b1"]
    assert entry["column"] == "proposed" and entry["column_first_seen"] is True
    _setup(tmp_path, _dispatch_event("b1"))
    later = T_DWELL + timedelta(minutes=45)
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=later)
    entry = _dwell(tmp_path)["batches"]["b1"]
    assert entry["column"] == "running" and len(entry["intervals"]) == 1
    assert 'class="dwell"' in _column(path.read_text(encoding="utf-8"), "running")


def test_write_board_beside_a_live_driver_observes_in_memory_and_stores_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    monkeypatch.setattr(triage_kanban_cmd, "live_driver", lambda target: "pid 1, started x")
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    assert not (tmp_path / "dwell.json").exists()
    card = _column(path.read_text(encoding="utf-8"), "proposed")
    assert '<span class="dwell">in Proposed ≥0m · waits for queue ≥0m</span>' in card


def test_write_board_as_the_driver_always_stores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    monkeypatch.setattr(triage_kanban_cmd, "live_driver", lambda target: "pid 1, started x")
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL, writer=True)
    assert set(_dwell(tmp_path)["batches"]) == {"b1"}


def test_write_board_with_writer_false_never_stores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL, writer=False)
    assert not (tmp_path / "dwell.json").exists()


def _lease(tmp_path: Path, expires: datetime) -> None:
    """A lease another host's (or a cloud session's) driver holds, as the state ref carries
    it: no local `drive.lock` names that driver."""
    body = {
        "holder": "s:cloud:other-host",
        "started": (expires - timedelta(hours=1)).isoformat(),
        "expires": expires.isoformat(),
    }
    (tmp_path / "lease.yaml").write_text(yaml.safe_dump(body), encoding="utf-8")


def test_write_board_beside_an_unexpired_lease_stores_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r1: a driver on another host or in the cloud holds no local lock, only the lease;
    a render here must not store (and so push) the ledger it does not own."""
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    _lease(tmp_path, T_DWELL + timedelta(minutes=30))
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    assert not (tmp_path / "dwell.json").exists()
    assert 'class="dwell"' in _column(path.read_text(encoding="utf-8"), "proposed")


def test_write_board_beside_an_expired_lease_stores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    _lease(tmp_path, T_DWELL - timedelta(minutes=1))
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    assert set(_dwell(tmp_path)["batches"]) == {"b1"}


def test_write_board_with_no_lease_and_no_lock_stores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    assert not (tmp_path / "lease.yaml").exists()
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    assert set(_dwell(tmp_path)["batches"]) == {"b1"}


def test_a_non_writer_render_leaves_the_ledger_bytes_and_so_the_ref_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r1: `_push_if_changed` pushes only when a `REF_FILES` entry changed, and
    `dwell.json` is the one a render writes; a render beside a live lease changes no byte
    of it, even though the board moved and the in-memory ledger closed an interval."""
    from fr.triage.state_ref import REF_FILES

    assert "dwell.json" in REF_FILES
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    before = (tmp_path / "dwell.json").read_bytes()
    _lease(tmp_path, T_DWELL + timedelta(hours=2))
    _setup(tmp_path, _dispatch_event("b1"))
    later = T_DWELL + timedelta(minutes=45)
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=later)
    assert (tmp_path / "dwell.json").read_bytes() == before
    assert 'class="dwell"' in _column(path.read_text(encoding="utf-8"), "running")
    assert not any(p.name.startswith("dwell.json.") for p in tmp_path.iterdir())


def test_an_unreadable_ledger_is_one_page_note_and_starts_over(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    (tmp_path / "dwell.json").write_text("{garbage", encoding="utf-8")
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    page = path.read_text(encoding="utf-8")
    assert page.count("dwell.json: not usable") == 1
    assert set(_dwell(tmp_path)["batches"]) == {"b1"}  # rewritten, not a crash


def test_a_writer_keeps_the_unusable_ledger_as_dwell_json_bad_and_names_the_path_and_loc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    bad = b'{"schema": 1, "batches": {"b1": {"column": "nowhere"}}}'
    (tmp_path / "dwell.json").write_bytes(bad)
    (tmp_path / "dwell.json.bad").write_bytes(b"older")
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    page = path.read_text(encoding="utf-8")
    assert (tmp_path / "dwell.json.bad").read_bytes() == bad
    assert f"{tmp_path / 'dwell.json'}: not usable" in page and "batches.b1.column" in page
    assert "was moved to" in page and "dwell.json.bad" in page
    assert set(_dwell(tmp_path)["batches"]) == {"b1"}


def test_a_reader_leaves_the_unusable_ledger_where_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    (tmp_path / "dwell.json").write_text("{garbage", encoding="utf-8")
    write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL, writer=False)
    assert (tmp_path / "dwell.json").read_text(encoding="utf-8") == "{garbage"
    assert not (tmp_path / "dwell.json.bad").exists()


def test_dwell_json_bad_never_rides_on_the_state_ref() -> None:
    from fr.triage import state_ref

    assert state_ref._allowed("dwell.json") and not state_ref._allowed("dwell.json.bad")


def test_a_ledger_that_cannot_be_stored_is_a_note_and_the_page_still_renders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import dwell

    _setup(tmp_path)
    _use(monkeypatch, _Inspector())

    def refuse(*_a: Any, **_k: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(dwell, "store", refuse)
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, now=T_DWELL)
    page = path.read_text(encoding="utf-8")
    assert f"dwell times are not stored: {tmp_path / 'dwell.json'}: disk full" in page


# ---------------------------------------------------------------- --watch (R12)


class _Watch:
    """The loop's seams: collect, write and sleep recorded in order; a stop after *stop* sleeps."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop: int = 3) -> None:
        self.calls: list[str] = []
        self.sleeps: list[float] = []
        self.tmp_path, self.stop = tmp_path, stop
        self.on_sleep: Any = None
        monkeypatch.setattr(
            triage_kanban_cmd, "recollect", lambda s, t, **kw: self.calls.append("collect")
        )
        real = triage_kanban_cmd.write_board

        def _write(*a: Any, **kw: Any) -> Any:
            self.calls.append("write")
            return real(*a, **kw)

        monkeypatch.setattr(triage_kanban_cmd, "write_board", _write)
        monkeypatch.setattr(triage_kanban_cmd, "_sleep", self._sleep)
        _use(monkeypatch, _Inspector())

    def _sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        if self.on_sleep:
            self.on_sleep(len(self.sleeps))
        if len(self.sleeps) >= self.stop:
            raise KeyboardInterrupt


def _lock(tmp_path: Path, pid: int) -> None:
    (tmp_path / "drive.lock").write_text(json.dumps({"pid": pid, "started": "x"}))


def test_watch_collects_then_writes_every_interval_until_interrupted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch)
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert w.calls == ["collect", "write"] * 3
    assert w.sleeps == [60, 60, 60]  # the default interval
    assert (tmp_path / "operations.html").exists()


def test_watch_takes_the_interval_and_refuses_less_than_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=1)
    assert _board(tmp_path, "--watch", "--interval", "7")[0] == 0
    assert w.sleeps == [7]
    assert _board(tmp_path, "--watch", "--interval", "0")[0] == 2


def test_watch_refuses_while_a_live_drive_holds_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch)
    _lock(tmp_path, os.getpid())
    code, out = _board(tmp_path, "--watch")
    assert code == 2 and "drive" in out and str(os.getpid()) in out
    assert w.calls == [] and w.sleeps == []


def test_watch_ignores_a_stale_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=1)
    _lock(tmp_path, 999_999_999)
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert w.calls == ["collect", "write"]


def test_an_iteration_that_finds_the_lock_held_skips_and_says_so_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=4)
    w.on_sleep = lambda n: _lock(tmp_path, os.getpid()) if n == 1 else None
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert w.calls == ["collect", "write"]  # the drive owns the board from the second iteration
    assert out.count("skipping") == 1


def test_a_collect_that_fails_warns_once_and_the_loop_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=3)

    def _boom(scope: Any, target: Path, **_: Any) -> None:
        raise ForgeError("forge said no")

    monkeypatch.setattr(triage_kanban_cmd, "recollect", _boom)
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert out.count("forge said no") == 1 and w.calls == ["write"] * 3


def test_watch_refuses_a_young_unreadable_lock_like_the_drive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lock not yet whole is a driver starting up for LOCK_GRACE (review p3-r1)."""
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch)
    (tmp_path / "drive.lock").write_text("")
    code, out = _board(tmp_path, "--watch")
    assert code == 2 and "starting up" in out and w.calls == []


def test_watch_ignores_an_old_unreadable_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=1)
    lock = tmp_path / "drive.lock"
    lock.write_text("")
    old = time.time() - LOCK_GRACE - 5
    os.utime(lock, (old, old))
    assert _board(tmp_path, "--watch")[0] == 0 and w.calls == ["collect", "write"]


def test_any_collect_failure_warns_once_and_the_loop_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=3)

    def _boom(scope: Any, target: Path, **_: Any) -> None:
        raise OSError("disk\nfull")

    monkeypatch.setattr(triage_kanban_cmd, "recollect", _boom)
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert out.count("disk full") == 1 and w.calls == ["write"] * 3


def test_a_render_that_fails_or_refuses_never_ends_the_watch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=3)
    seen: list[int] = []

    def _write(*a: Any, **kw: Any) -> Any:
        seen.append(1)
        if len(seen) == 1:
            raise OSError("read-only")
        triage_kanban_cmd._fail("no facts.json")

    monkeypatch.setattr(triage_kanban_cmd, "write_board", _write)
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert len(seen) == 3 and w.calls == ["collect"] * 3
    assert out.count("read-only") == 1 and out.count("no facts.json") == 1


def test_watch_resumes_when_the_drive_lock_goes_and_re_arms_the_skip_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=6)
    lock = tmp_path / "drive.lock"

    def _flip(n: int) -> None:
        if n in (1, 4):
            _lock(tmp_path, os.getpid())
        if n in (2, 5):
            lock.unlink()

    w.on_sleep = _flip
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert (
        w.calls == ["collect", "write"] * 4
    )  # iterations 1, 3, 4 and 6; 2 and 5 find the lock held
    assert out.count("skipping") == 2


def test_a_count_of_batches_is_spelled_batches(tmp_path: Path) -> None:
    from fr.triage.components import plural

    assert plural(2, "batch") == "2 batches" and plural(1, "batch") == "1 batch"
    assert plural(2, "repo") == "2 repos"


def test_write_board_shows_what_another_scope_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    monkeypatch.setenv("FR_HOST_ID", "host-x")
    _use(monkeypatch, _Inspector())
    facts_path = tmp_path / "facts.json"
    data = json.loads(facts_path.read_text(encoding="utf-8"))
    data["issues"][0]["claims"] = [
        {
            "signer": "s-bbbbbbbb", "batch": "theirs", "claimed": "2026-10-05T12:00:00Z",
            "heartbeat": "2026-10-05T12:00:00Z", "expires": "2999-01-01T00:00:00Z",
            "comment_id": 1, "created_at": "2026-10-05T12:00:00Z",
        }
    ]  # fmt: skip
    facts_path.write_text(json.dumps(data), encoding="utf-8")
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    assert "Held elsewhere" in path.read_text(encoding="utf-8")


def test_fr_triage_operations_writes_operations_html_and_removes_board_html(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """triage-pages-ux R1, R3; spec 2027-01-batch-wave-operations R1: one name, and no stale
    copy under the old one."""
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    (tmp_path / "board.html").write_text("stale", encoding="utf-8")
    result = CliRunner().invoke(
        app, ["triage", "operations", "--repo", REPO, "--dir", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "operations.html").is_file() and not (tmp_path / "board.html").exists()
    assert "is now" not in result.output


@pytest.mark.parametrize("old", ["board", "batches"])
def test_the_old_commands_say_the_new_name_then_do_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: str
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    args = ["--repo", REPO, "--dir", str(tmp_path), "--refresh", "0"]
    result = CliRunner().invoke(app, ["triage", old, *args])
    assert result.exit_code == 0, result.output
    assert f"fr triage {old} is now fr triage operations" in result.output
    assert f"wrote {tmp_path / 'operations.html'}" in result.output.replace("\n", "")
    assert "<h1>Operations</h1>" in (tmp_path / "operations.html").read_text(encoding="utf-8")
    assert (tmp_path / "batches.html").read_text(encoding="utf-8") == forward_page("operations")


# ------------------------------------------------------------ publishing (R14)


def _recorder(tmp_path: Path) -> tuple[list[str], Path]:
    """A publish argv that records its own arguments, one per line, into a file."""
    out = tmp_path / "argv.txt"
    code = "import sys, pathlib; pathlib.Path(sys.argv[1]).write_text('\\n'.join(sys.argv[2:]))"
    return [sys.executable, "-c", code, str(out)], out


def test_publish_board_substitutes_board_name_and_scope_id_and_runs_no_shell(
    tmp_path: Path,
) -> None:
    argv, out = _recorder(tmp_path)
    config = ScopeConfig(publish=[*argv, "{board}", "{name}", "{scope_id}", "a;b $HOME `x`"])
    board = tmp_path / "batches.html"
    assert publish_board(SCOPE, config, board) is None
    got = out.read_text(encoding="utf-8").split("\n")
    assert got == [str(board), "super-fr batches", scope_config.scope_id(SCOPE), "a;b $HOME `x`"]


def test_publish_board_uses_the_configured_board_name(tmp_path: Path) -> None:
    argv, out = _recorder(tmp_path)
    config = ScopeConfig(board_name="my board", publish=[*argv, "{name}"])
    assert publish_board(SCOPE, config, tmp_path / "b.html") is None
    assert out.read_text(encoding="utf-8") == "my board"


def test_publish_board_with_no_command_does_nothing(tmp_path: Path) -> None:
    assert publish_board(SCOPE, ScopeConfig(), tmp_path / "b.html") is None


def test_publish_board_returns_the_cause_of_each_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = publish_board(SCOPE, ScopeConfig(publish=["/no/such/program"]), tmp_path / "b")
    assert missing and "/no/such/program" in missing
    failing = ScopeConfig(
        publish=[sys.executable, "-c", "import sys; sys.stderr.write('denied\\n'); sys.exit(3)"]
    )
    cause = publish_board(SCOPE, failing, tmp_path / "b")
    assert cause and "denied" in cause
    monkeypatch.setattr(scope_config, "PUBLISH_TIMEOUT", 0.3)
    slow = ScopeConfig(publish=[sys.executable, "-c", "import time; time.sleep(30)"])
    cause = publish_board(SCOPE, slow, tmp_path / "b")
    assert cause and "timed out" in cause


def _publishing(tmp_path: Path) -> Path:
    """scope.yaml in *tmp_path* publishing by appending the board name to a file."""
    out = tmp_path / "published.txt"
    code = "import sys; open(sys.argv[1], 'a').write(sys.argv[2] + '|' + sys.argv[3] + '\\n')"
    cfg = {"publish": [sys.executable, "-c", code, str(out), "{name}", "{board}"]}
    (tmp_path / "scope.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return out


def test_board_publish_publishes_after_the_render_with_the_default_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    out = _publishing(tmp_path)
    code, said = _board(tmp_path, "--publish")
    assert code == 0, said
    name, board = out.read_text(encoding="utf-8").rstrip("\n").split("|")
    assert name == "super-fr batches" and Path(board).name == "batches.html"


def test_board_without_publish_never_runs_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    out = _publishing(tmp_path)
    assert _board(tmp_path)[0] == 0 and not out.exists()


def test_a_failing_publish_warns_and_keeps_the_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    _use(monkeypatch, _Inspector())
    (tmp_path / "scope.yaml").write_text(yaml.safe_dump({"publish": ["/no/such"]}))
    code, said = _board(tmp_path, "--publish")
    assert code == 0 and "could not publish the board" in said and "/no/such" in said


def test_a_watch_publishes_each_iteration_and_warns_once_per_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch = _Watch(tmp_path, monkeypatch, stop=3)
    _setup(tmp_path)
    out = _publishing(tmp_path)
    code, said = _board(tmp_path, "--watch", "--publish", "--interval", "7")
    assert code == 0, said
    assert out.read_text(encoding="utf-8").count("super-fr batches") == 3
    (tmp_path / "scope.yaml").write_text(yaml.safe_dump({"publish": ["/no/such"]}))
    watch.sleeps.clear()
    code, said = _board(tmp_path, "--watch", "--publish", "--interval", "7")
    assert said.count("could not publish the board") == 1 and len(watch.sleeps) == 3


def test_publish_board_substitutes_in_a_single_pass(tmp_path: Path) -> None:
    argv, out = _recorder(tmp_path)
    config = ScopeConfig(
        board_name="x{scope_id}", publish=[*argv, "{name}", "{unknown}", "a {name} b"]
    )
    assert publish_board(SCOPE, config, tmp_path / "b.html") is None
    got = out.read_text(encoding="utf-8").split("\n")
    assert got == ["x{scope_id}", "{unknown}", "a x{scope_id} b"]


def test_publish_board_keeps_a_name_with_spaces_one_argument(tmp_path: Path) -> None:
    argv, out = _recorder(tmp_path)
    config = ScopeConfig(board_name="my  big board", publish=[*argv, "{name}"])
    assert publish_board(SCOPE, config, tmp_path / "b.html") is None
    assert out.read_text(encoding="utf-8") == "my  big board"


def test_publish_runs_in_the_state_dir_with_the_operators_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = tmp_path / "state"
    state.mkdir()
    out = tmp_path / "seen.txt"
    code = (
        "import os, pathlib, sys;"
        "pathlib.Path(sys.argv[1]).write_text(os.getcwd() + '\\n' + os.environ['FR_P3_PROBE'])"
    )
    monkeypatch.setenv("FR_P3_PROBE", "from-parent")
    config = ScopeConfig(publish=[sys.executable, "-c", code, str(out)])
    assert publish_board(SCOPE, config, state / "batches.html") is None
    cwd, probe = out.read_text(encoding="utf-8").split("\n")
    assert Path(cwd).resolve() == state.resolve()
    assert probe == "from-parent"


def test_write_board_reads_the_budget_from_pacing_json_for_the_footer(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    from fr.triage import pacing_state
    from fr.triage.pacing_state import PacingState
    from fr.triage.quota import Budget

    _setup(tmp_path)
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    assert "forge quota" not in path.read_text()  # no pacing.json: as today
    budget = Budget("graphql", 812, 5000, datetime(2026, 10, 12, 16, 43, tzinfo=UTC))
    pacing_state.save(tmp_path, PacingState(budget=budget.to_json()))
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    assert "forge quota: graphql 812/5000, resets 16:43Z · facts collected " in path.read_text()
    (tmp_path / "pacing.json").write_text("{not json")  # unusable: the board still renders
    path, _, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    assert "forge quota" not in path.read_text()


# ------------------------------------------- post-merge truth R4, R15: the closed-set note


def _with_closed_hit(tmp_path: Path, state: str) -> None:
    path = tmp_path / "facts.json"
    data = json.loads(path.read_text("utf-8"))
    data["stale_in_progress"] = [
        {
            "key": "super-fr#9",
            "title": "done",
            "url": f"https://github.com/{REPO}/issues/9",
            "closed_at": "2026-10-01T00:00:00Z",
            "state": state,
        }
    ]
    path.write_text(json.dumps(data), "utf-8")


def test_rendered_board_html_carries_the_closed_set_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    _with_closed_hit(tmp_path, "release-pending")
    _use(monkeypatch, _Inspector({f"{REPO}/run/batch-b1": "working"}))
    code, out = _board(tmp_path)
    assert code == 0, out
    page = (tmp_path / "operations.html").read_text(encoding="utf-8")
    assert "closed issue still labelled" in page
    assert "fr triage claim sync" in page and "fr triage batch drive" in page
    assert "fr triage clean-labels" in page and "--yes" in page


def test_rendered_board_html_has_no_closed_set_note_when_only_held_entries_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    _with_closed_hit(tmp_path, "held")
    _use(monkeypatch, _Inspector({f"{REPO}/run/batch-b1": "working"}))
    code, out = _board(tmp_path)
    assert code == 0, out
    page = (tmp_path / "operations.html").read_text(encoding="utf-8")
    assert "closed issue still labelled" not in page


# ------------------------------------------------------ plan overlap (spec 2026-11-25 R7, R9)


def _two_dispatched(tmp_path: Path) -> None:
    world = World()
    world.issues.update({1: "open", 2: "open", 3: "open"})
    _state(
        tmp_path,
        world,
        _batch("b1", 1, wave=1, events=_dispatch_event("b1")),
        _batch("b2", 2, wave=2, events=_dispatch_event("b2")),
        _batch("b3", 3, wave=2, events=_dispatch_event("b3")),
    )


def test_write_board_shows_overlaps_on_both_cards_and_a_note_per_unread_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_triage_plan_overlap import both_plans

    _two_dispatched(tmp_path)
    _use(monkeypatch, _Inspector())
    source = both_plans(["pkg/a.py", "shared.py"], ["shared.py"])
    seen: list[Any] = []

    def source_for_clones(cwd: Path, checkouts: Any) -> Any:
        seen.append(checkouts)
        return lambda repo: source

    monkeypatch.setattr(triage_kanban_cmd, "source_for_clones", source_for_clones)
    clones = {REPO.lower(): tmp_path}

    path, _, _ = write_board(
        SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0, checkouts=clones
    )

    page = path.read_text(encoding="utf-8")
    assert seen == [clones]
    for bid, other in (("b1", "b2"), ("b2", "b1")):
        card = re.search(rf'<details class="card[^"]*" id="card-{bid}".*?</details>', page, re.S)
        assert card and f"Plans overlap with {other} on shared.py" in card.group(0)
        assert card.group(0).count('<p class="overlap">') == 1
    assert 'id="card-b3"' in page
    assert (
        "plan overlap not checked for b3: no ref origin/feat/batch-b3 "
        "(not fetched in this clone? git fetch origin)" in page
    )


def test_write_board_survives_a_plan_overlap_failure_with_one_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _two_dispatched(tmp_path)
    _use(monkeypatch, _Inspector())

    def boom(cwd: Path, checkouts: Any) -> Any:
        raise RuntimeError("clone exploded")

    monkeypatch.setattr(triage_kanban_cmd, "source_for_clones", boom)
    path, cards, _ = write_board(SCOPE, tmp_path, scope_args=["--repo", REPO], refresh=0)
    page = path.read_text(encoding="utf-8")
    assert cards == 3 and 'id="card-b1"' in page
    assert page.count("plan overlap not checked: clone exploded") == 1


def test_the_drivers_board_reads_through_the_drivers_own_clones(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The driver's `_write_board` passes its --checkout map (R9; l-tests-r2): without it the
    # board would fall back to the cwd clone with no sign.
    from types import SimpleNamespace

    from fr.commands import triage_batch_cmd, triage_kanban_cmd

    seen: dict[str, object] = {}

    def fake_write_board(scope: object, target: object, **kw: object) -> triage_kanban_cmd.Written:
        seen.update(kw)
        return triage_kanban_cmd.Written(tmp_path / "operations.html", 0, lambda: "")

    monkeypatch.setattr(triage_kanban_cmd, "write_board", fake_write_board)
    monkeypatch.setattr(triage_kanban_cmd, "publish", lambda *a, **k: None)
    checkouts, memo, told = {"o/r": tmp_path / "clone"}, object(), object()
    driver = SimpleNamespace(
        scope=None, target=tmp_path, scope_args=[], workspace_prefix="p",
        adapter=SimpleNamespace(kind="host"), runner=None, _ci={},
        checkout_paths=checkouts, board_failures=set(), publish_failures=set(),
        ports=triage_batch_cmd.command_ports(), _rerun_memo=memo, _told=told,
    )  # fmt: skip
    WaveDriver._write_board(driver)  # type: ignore[arg-type]
    assert seen["checkouts"] is checkouts and seen["rerun_memo"] is memo
    assert seen["told"] is told


# ------------------------------------- a driver that starts mid-iteration (triage-board-fixes R10)


def _driver_appears(tmp_path: Path, w: _Watch) -> None:
    """The lock a live driver holds, and gone again at the second sleep."""
    _lock(tmp_path, os.getpid())
    w.on_sleep = lambda n: (tmp_path / "drive.lock").unlink() if n == 2 else None


def _yielded_once(out: str, w: _Watch, first: list[str]) -> None:
    assert out.count("now holds the lock") == 1, out
    assert "failed" not in out, out  # an abandoned iteration is no warning
    assert w.calls == [*first, "collect", "write"]  # waits once, then collects again


def test_a_driver_that_starts_during_the_probes_gets_no_collect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=3)
    real = triage_kanban_cmd.plan_paced_pass
    probed: list[int] = []

    def probes(*a: Any, **kw: Any) -> Any:
        plan = real(*a, **kw)
        probed.append(1)
        if len(probed) == 1:
            _driver_appears(tmp_path, w)
        return plan

    monkeypatch.setattr(triage_kanban_cmd, "plan_paced_pass", probes)
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    _yielded_once(out, w, [])


def test_a_driver_that_starts_while_the_collect_reads_gets_the_facts_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.pacing import Pacer

    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=3)
    before = (tmp_path / "facts.json").read_bytes()
    stored: list[int] = []
    real_after = Pacer.after_collect
    monkeypatch.setattr(
        Pacer, "after_collect", lambda self, *a: (stored.append(1), real_after(self, *a))[1]
    )

    def collect(scope: Any, target: Path, **kw: Any) -> None:
        w.calls.append("collect")
        if w.calls.count("collect") == 1:
            _lock(tmp_path, os.getpid())
        kw["before_write"]()  # the forge is read; the watch looks once more before writing
        (target / "facts.json").write_bytes(before)
        kw["after_write"](load_facts(target / "facts.json"), frozenset())

    monkeypatch.setattr(triage_kanban_cmd, "recollect", collect)
    pages: list[bool] = []
    w.on_sleep = lambda n: (
        pages.append((tmp_path / "operations.html").exists()),
        (tmp_path / "drive.lock").unlink() if n == 2 else None,
    )
    (tmp_path / "facts.json").write_bytes(before)
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert pages[0] is False  # no render in the abandoned iteration
    assert stored == [1]  # the pacing state is stored for the second collect only
    _yielded_once(out, w, ["collect"])


def test_a_driver_that_starts_between_the_collect_and_the_render_gets_no_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=3)

    def collect(scope: Any, target: Path, **kw: Any) -> None:
        w.calls.append("collect")
        if w.calls.count("collect") == 1:
            _lock(tmp_path, os.getpid())

    monkeypatch.setattr(triage_kanban_cmd, "recollect", collect)
    pages: list[bool] = []
    w.on_sleep = lambda n: (
        pages.append((tmp_path / "operations.html").exists()),
        (tmp_path / "drive.lock").unlink() if n == 2 else None,
    )
    code, out = _board(tmp_path, "--watch")
    assert code == 0, out
    assert pages[:2] == [False, False]
    _yielded_once(out, w, ["collect"])


def test_a_driver_that_starts_between_the_render_and_the_publish_gets_nothing_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path)
    w = _Watch(tmp_path, monkeypatch, stop=3)
    published: list[Path] = []
    monkeypatch.setattr(
        triage_kanban_cmd, "publish", lambda scope, target, out, failures: published.append(out)
    )
    real_write = triage_kanban_cmd.write_board

    def write(*a: Any, **kw: Any) -> Any:
        result = real_write(*a, **kw)  # the helper's, which records the write
        if w.calls.count("write") == 1:
            _driver_appears(tmp_path, w)
        return result

    monkeypatch.setattr(triage_kanban_cmd, "write_board", write)
    code, out = _board(tmp_path, "--watch", "--publish")
    assert code == 0, out
    assert len(published) == 1  # the third iteration's, after the driver is gone
    _yielded_once(out, w, ["collect", "write"])
