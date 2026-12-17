"""The driver's in-process close-out of a quiet or stealth repo (spec
2026-12-03-metadata-off-product-branch R8, R9): one write to the placement branch, no session,
branch or PR. Moved here from the collected close-out's test module when the `repo`
placement's collected close-out was removed (gates-and-queue R30, review p5-r5); the tests
are unchanged but for the collected close-out's migration wait, which is gone.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.triage.batch_drive import closeout_event
from fr.triage.model import load_judgements
from fr.triage.wave_driver import WaveDriver

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive import NOW, REPO
from tests.unit.test_triage_batch_drive_cmd import (
    DriveCheckout,
    World,
    _drive,
    _lines,
    _sandbox,  # noqa: F401 - the drive tests' autouse sandbox
    checkout_fixture,  # noqa: F401 - registered as `checkout`
    runner_fixture,  # noqa: F401 - registered as `runner`
    world_fixture,  # noqa: F401 - registered as `world`
)


class QuietCloseOuts:
    """The two close-out ports of a quiet repo (`close_out_here`, `close_out_inputs_changed`),
    with every call recorded; `fr.closeout`'s own behaviour is tested in test_closeout_quiet.
    The placement is read through the driver's one reader, `_placement_of` (p8-r4)."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.reads: list[str] = []
        self.holds: tuple[str, ...] = ()  # what a close-out is held for now
        self.closed: set[str] = set()
        self.changed: datetime | None = None  # when the feature's files on fr last changed
        self.commands: tuple[str, ...] = ()  # what each hold names to record it
        self.notices: tuple[str, ...] = ()
        self.refuse: str | None = None  # a CloseOutRefused this text
        self.unreadable: str | None = None  # close_out_inputs_changed raises this text

    def close_out_here(self, root: Path, *, feature: str) -> Any:
        from fr.closeout import CloseOut, CloseOutRefused, Hold

        self.calls.append(feature)
        fid = feature.replace("/", "__")
        if self.refuse is not None:
            raise CloseOutRefused(self.refuse)
        if self.holds:
            holds = tuple(Hold(r, self.commands) for r in self.holds)
            return CloseOut("held", fid, feature, "m101", holds=holds, notices=self.notices)
        state = "already" if fid in self.closed else "closed"
        self.closed.add(fid)
        return CloseOut(state, fid, feature, "m101", commit="c" * 40,  # type: ignore[arg-type]
                        notices=self.notices)  # fmt: skip

    def close_out_inputs_changed(self, root: Path, *, feature: str) -> datetime | None:
        from fr.settings import SettingsError

        self.reads.append(feature)
        if self.unreadable is not None:
            raise SettingsError(self.unreadable)
        return self.changed


@pytest.fixture
def quiet_closeouts(monkeypatch: pytest.MonkeyPatch, checkout: DriveCheckout) -> QuietCloseOuts:
    """REPO keeps fr's artifacts on `fr` (quiet): the driver reads its placement from the
    clone, and the close-out record through the view."""
    import fr.closeout
    from fr.commands import triage_batch_cmd

    fake = QuietCloseOuts()
    monkeypatch.setattr(triage_batch_cmd, "close_out_here", fake.close_out_here)
    monkeypatch.setattr(triage_batch_cmd, "close_out_inputs_changed", fake.close_out_inputs_changed)
    monkeypatch.setattr(WaveDriver, "_placement_of", lambda self, repo: "quiet")
    monkeypatch.setattr(
        fr.closeout, "closed_out_at", lambda view, branch: branch.replace("/", "__") in fake.closed
    )
    return fake


def _quiet_merged(world: World, tmp_path: Path, checkout: DriveCheckout) -> None:
    from tests.unit.test_triage_batch_drive_cmd import _merged

    _merged(world, tmp_path)
    world.prs[101]["merge_commit"] = "m101"
    checkout.released = True


def test_quiet_a_landed_batch_is_closed_out_in_process_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    _quiet_merged(world, tmp_path, checkout)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert quiet_closeouts.calls == ["feat/batch-b1"]
    (line,) = _lines(out, "closeout-fr")
    assert "closed out feat__batch-b1 on the placement branch" in line, out
    # no session, no collected close-out marker, no branch and no PR on the product
    assert runner.dispatched == [] and not _lines(out, "closeout")
    assert load_judgements(tmp_path / "judgements.yaml").closeouts == []
    assert not [c for c in world.calls if "pr_create" in c or "chore/" in c]
    batch = load_judgements(tmp_path / "judgements.yaml").batches[0]
    event = closeout_event(batch)
    assert event is not None and event.archived == 0 and event.runner == "hand"

    code, out = _drive(tmp_path, "--once", "--yes")  # finished: nothing again
    assert code == 0, out
    assert quiet_closeouts.calls == ["feat/batch-b1"] and not _lines(out, "closeout-fr")


def test_quiet_a_close_out_recorded_on_fr_by_hand_is_adopted(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.closed.add("feat__batch-b1")  # `fr closeout feature` ran by hand

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert quiet_closeouts.calls == [] and _lines(out, "adopt")
    event = closeout_event(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert event is not None and event.archived == 0


def test_quiet_a_held_close_out_is_recorded_and_retried_only_when_its_inputs_change(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    from fr.triage.batch_drive import closeout_hold

    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.holds = ("a.md: Test Plan step 2 has no recorded outcome: Read the log.",)

    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    (line,) = _lines(out, "closeout-fr")
    assert "held" in line and "step 2" in line
    hold = closeout_hold(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert hold is not None and hold.item == "feat__batch-b1"
    assert hold.reason == quiet_closeouts.holds[0]

    quiet_closeouts.changed = hold.at - timedelta(minutes=5)  # nothing on fr moved since
    code, out = _drive(tmp_path, "--once", "--yes")  # a Need, no attempt
    assert code == 3, out  # blocked: the Need is the operator's
    assert quiet_closeouts.calls == ["feat/batch-b1"]
    (need,) = _lines(out, "closeout-held")
    assert "step 2" in need and "fr closeout feature --feature feat/batch-b1" in need
    events = load_judgements(tmp_path / "judgements.yaml").batches[0].events
    assert [e.kind for e in events].count("closeout_hold") == 1

    quiet_closeouts.holds = ()  # the outcome was recorded on fr: its inputs moved
    quiet_closeouts.changed = hold.at + timedelta(minutes=5)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert quiet_closeouts.calls == ["feat/batch-b1", "feat/batch-b1"]
    assert "closed out feat__batch-b1" in _lines(out, "closeout-fr")[0]


def test_quiet_a_hold_no_read_can_see_is_a_need_and_never_retried_each_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """Review p8-r5: a filing that failed inside the lock holds the close-out; no read-only
    probe finds that reason, so a probe that compared reasons retried it every pass with no
    Need. The hold is recorded from `close_out`'s own result and stands while nothing the
    close-out reads changed."""
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.holds = ("could not file q#f1: the forge refused",)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    quiet_closeouts.holds = ()  # the forge is back, but the driver cannot know
    for _ in range(2):
        code, out = _drive(tmp_path, "--once", "--yes")
        assert code == 3, out
        (need,) = _lines(out, "closeout-held")
        assert "could not file q#f1" in need
    assert quiet_closeouts.calls == ["feat/batch-b1"]  # no attempt after the first


def test_an_unreadable_placement_is_read_as_unread_never_repo(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Review p8-r4: the driver's one placement reader maps a clone it cannot read to
    `unread: <why>`, and both of the pass's decisions (`_placements`, `_quiet`) read it."""
    from fr.commands import triage_batch_cmd
    from fr.triage.gitseam import GitError

    _quiet_merged(world, tmp_path, checkout)
    driver = triage_batch_cmd.build_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, batch_ids=None, checkout=None,
        max_inflight=1, yes=True,
    )  # fmt: skip

    import fr.settings

    def bad_settings(root: Path) -> Any:
        raise fr.settings.SettingsError("settings.yaml does not parse")

    monkeypatch.setattr(fr.settings, "load_settings", bad_settings)
    assert driver._placements({"b1": REPO}, ()) == {REPO: "unread: settings.yaml does not parse"}
    assert driver._quiet(REPO)  # the same reading: no archive PR read

    def unreadable(self: Any, repo: str) -> Any:
        raise GitError("fetch failed: the remote hung up")

    monkeypatch.setattr(WaveDriver, "_fetched_reader", unreadable)
    found = driver._placements({"b1": REPO}, ())  # a new pass reads afresh
    assert found == {REPO: "unread clone: fetch failed: the remote hung up"}
    assert driver._quiet(REPO)


def test_quiet_an_unreadable_placement_starts_nothing_and_says_why(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Review p8-r4: no collected close-out, session, branch or PR is started for a repo
    whose placement cannot be read; a Need names the read failure."""
    monkeypatch.setattr(WaveDriver, "_placement_of",
                        lambda self, repo: "unread: settings.yaml does not parse")  # fmt: skip
    _quiet_merged(world, tmp_path, checkout)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 3, out
    assert _lines(out, "closeout-held"), out
    (need,) = _lines(out, "closeout-held")
    assert "settings.yaml does not parse" in need and "placement" in need
    assert runner.dispatched == [] and quiet_closeouts.calls == []
    assert not _lines(out, "closeout") and not _lines(out, "closeout-fr")
    assert load_judgements(tmp_path / "judgements.yaml").closeouts == []
    assert not [c for c in world.calls if "pr_create" in c or "chore/" in c]


def test_quiet_no_archive_pr_and_no_migration_wait_is_read(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    from fr.commands import triage_batch_cmd
    from fr.triage.model import CloseoutEvent

    _quiet_merged(world, tmp_path, checkout)
    driver = triage_batch_cmd.build_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, batch_ids=None, checkout=None,
        max_inflight=1, yes=True,
    )  # fmt: skip
    (batch,) = load_judgements(tmp_path / "judgements.yaml").batches
    event = CloseoutEvent(kind="closeout", at=NOW, runner="fake", handle="h",
                          archive="chore/archive-p")  # fmt: skip
    assert driver._archive_prs(world.facts(), REPO, batch, event) == []
    assert checkout.trials == 0 and checkout.removed == []


# --- lens review: a refusal, a notice, a hold's command and an unread input are loud ---


def test_quiet_a_refused_close_out_is_a_need_recorded_once_and_tried_each_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """l-errors-r7: a refusal was a log line each pass and never a Need. It is recorded as a
    hold (once while its reason stands) and shown as a Need; nothing was written, so it is
    tried again each pass."""
    from fr.triage.batch_drive import closeout_hold

    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.refuse = "cannot close out feat__batch-b1: the forge cannot be read"
    code, out = _drive(tmp_path, "--once", "--yes")
    hold = closeout_hold(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert hold is not None and hold.reason.startswith("refused: "), out
    assert "the forge cannot be read" in hold.reason
    code, out = _drive(tmp_path, "--once", "--yes")
    (need,) = _lines(out, "closeout-held")
    assert "refused" in need and "the forge cannot be read" in need
    assert quiet_closeouts.calls == ["feat/batch-b1", "feat/batch-b1"]  # tried each pass
    events = load_judgements(tmp_path / "judgements.yaml").batches[0].events
    assert [e.kind for e in events].count("closeout_hold") == 1  # the same reason: once

    quiet_closeouts.refuse = None
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert "closed out feat__batch-b1" in _lines(out, "closeout-fr")[0]


def test_quiet_a_holds_command_and_the_close_outs_notices_reach_the_operator(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """l-errors-r14, r7: the hold kept only its reason, so the Need lacked the exact
    `fr closeout outcome` command; and the close-out's notices were dropped."""
    from fr.triage.batch_drive import closeout_hold

    _quiet_merged(world, tmp_path, checkout)
    command = "fr closeout outcome --run ra --step 2 --ran --evidence '<what you saw>'"
    quiet_closeouts.holds = ("a.md: Test Plan step 2 has no recorded outcome",)
    quiet_closeouts.commands = (command,)
    quiet_closeouts.notices = ("merged.yaml: a notice the close-out raised",)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert "a notice the close-out raised" in out
    hold = closeout_hold(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert hold is not None and command in hold.reason
    quiet_closeouts.changed = hold.at - timedelta(minutes=5)
    code, out = _drive(tmp_path, "--once", "--yes")
    (need,) = _lines(out, "closeout-held")
    assert command in need


def test_quiet_inputs_that_cannot_be_read_are_reported_not_read_as_unchanged(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """l-errors-r8: a failed read of the close-out's inputs returned "unchanged" unreported,
    so the hold stood forever while its Need promised a retry."""
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.holds = ("a.md: Test Plan step 2 has no recorded outcome",)
    _drive(tmp_path, "--once", "--yes")
    quiet_closeouts.unreadable = "the fr branch cannot be read"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert "the fr branch cannot be read" in out, out
    assert "cannot tell whether" in out


def test_quiet_an_unparseable_close_out_record_is_a_need_not_a_crash(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-errors-r6: `closed_out_at` refuses an unparseable merged.yaml; the driver plans the
    close-out, which refuses on the same record, and that refusal is a Need."""
    import fr.closeout
    from fr.closeout import CloseOutRefused

    def broken(view: Any, branch: str) -> bool:
        raise CloseOutRefused(f"cannot tell whether {branch} was closed out: unreadable")

    monkeypatch.setattr(fr.closeout, "closed_out_at", broken)
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.refuse = "cannot tell whether feat__batch-b1 was closed out: unreadable"
    _drive(tmp_path, "--once", "--yes")
    code, out = _drive(tmp_path, "--once", "--yes")
    (need,) = _lines(out, "closeout-held")
    assert "cannot tell whether" in need, out
