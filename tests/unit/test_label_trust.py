"""Who added a trust label, and may they (spec 2026-11-29-release-app-hardening-2 R1-R3)."""

from __future__ import annotations

from fr.triage.label_trust import label_adder

LABEL = "approved-fr"


def _ev(event: str, label: str, actor: str, at: str) -> dict[str, str]:
    return {"event": event, "label": label, "actor": actor, "created_at": at}


def test_label_adder_is_the_actor_of_the_newest_labeled_event() -> None:
    events = [
        _ev("labeled", LABEL, "alice", "2026-11-29T01:00:00Z"),
        _ev("unlabeled", LABEL, "alice", "2026-11-29T02:00:00Z"),
        _ev("labeled", LABEL, "bob", "2026-11-29T03:00:00Z"),
        _ev("labeled", "other", "eve", "2026-11-29T04:00:00Z"),
    ]
    assert label_adder(events, LABEL) == "bob"
    assert label_adder(events, "fr-queue:release") is None
