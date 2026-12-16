"""The close-out PR body's wave report (spec 2026-11-19-wave-merge-queue R28, §L): which queue
records it reads, and that it lists the close-out itself. Real records, no literal body."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fr.commands.triage_batch_cmd import _wave_report_text
from fr.commands.triage_cmd import _scope
from fr.triage.model import Judgements, load_judgements
from fr.triage.scope_config import scope_id

from tests.unit.test_triage_batch_leave_wave import REPO, _state

AT = "2026-11-20T10:00:00Z"


def _queue(wave: int | None, *landed: str, scope: str | None = None) -> dict[str, Any]:
    events: list[dict[str, Any]] = [{"kind": "queue_open", "at": AT}]
    for bid in landed:
        events.append({"kind": "queue_land", "at": AT, "main": "c" * 40,
                       "entries": [{"batch": bid}]})  # fmt: skip
    rec: dict[str, Any] = {"repo": REPO, "wave": wave, "base": "b" * 40, "events": events}
    if scope is not None:
        rec["scope"] = scope
    return rec


def _judgements(tmp_path: Path, queues: list[dict[str, Any]]) -> Any:
    _state(tmp_path, queues)
    return load_judgements(tmp_path / "judgements.yaml")


def _text(j: Judgements, *ids: str) -> str:
    return _wave_report_text(j, REPO, [SimpleNamespace(batch=i) for i in ids],
                             scope=scope_id(_scope(REPO, None)))  # fmt: skip


def test_the_report_reads_the_records_that_name_a_member_whatever_their_wave(
    tmp_path: Path,
) -> None:  # fmt: skip
    """gates-and-queue R28: one continuous queue, so a member's wave picks no record."""
    j = _judgements(tmp_path, [_queue(3, "a"), _queue(1, "m")])
    text = _text(j, "a")
    assert "wave 3" in text and "| a | landed" in text and "| m |" not in text


def test_the_report_reads_this_scopes_records_only(tmp_path: Path) -> None:
    j = _judgements(tmp_path, [_queue(1, "a")])
    foreign = j.queues[0].model_copy(update={"scope": "s-99999999"})
    j = j.model_copy(update={"queues": [foreign, *j.queues]})
    assert _text(j, "a").count("| a | landed") == 1


def test_only_the_records_that_name_the_member_are_read(tmp_path: Path) -> None:
    j = _judgements(tmp_path, [_queue(None, "m"), _queue(None, "a")])
    text = _text(j, "a")
    assert "| a | landed" in text and "| m |" not in text
    assert _text(_judgements(tmp_path, [_queue(None, "m")]), "a") == ""  # none names it


def test_the_report_lists_the_close_out_itself_as_queued(tmp_path: Path) -> None:
    j = _judgements(tmp_path, [_queue(1, "a")])
    text = _wave_report_text(
        j, REPO, [SimpleNamespace(batch="a")], scope=scope_id(_scope(REPO, None))
    )
    assert "| a | landed" in text and "| closeout | queued" in text


def test_a_pr_ejected_then_deferred_is_listed_once_as_deferred(tmp_path: Path) -> None:
    from fr.triage.model import DeferredEvent
    from fr.triage.wave_report import wave_report

    queue = _queue(1)
    queue["events"] += [
        {"kind": "queue_eject", "at": "2026-11-20T10:30:00Z", "entry": {"batch": "a"},
         "reason": "red", "head": "h"},
    ]  # fmt: skip
    j = _judgements(tmp_path, [queue])
    late = DeferredEvent(kind="deferred", at="2026-11-20T11:00:00Z", wave=1)  # type: ignore[arg-type]
    early = DeferredEvent(kind="deferred", at="2026-11-20T10:10:00Z", wave=1)  # type: ignore[arg-type]
    for event, outcome in ((late, "deferred"), (early, "ejected")):  # the last state wins
        batches = [
            b.model_copy(update={"events": [*b.events, event]}) if b.id == "a" else b
            for b in j.batches
        ]
        (report,) = wave_report(j.queues, batches)
        assert [(p.key, p.outcome) for p in report.prs] == [("a", outcome)]
