"""The wave report (spec 2026-11-19-wave-merge-queue R28, §L) over real records: a PR's last
state wins. The close-out PR body it once fed is gone with the collected close-out
(gates-and-queue R30, review p5-r5)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fr.triage.model import load_judgements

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
