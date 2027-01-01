"""Tests for `fr.triage.queue_handback` (spec 2026-11-24-wave-queue-gaps R1-R6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fr.triage import queue_handback
from fr.triage.handback_rules import conflict_decision, handbacks_since, spends_handback
from fr.triage.model import ConflictEvent, DispatchEvent
from fr.triage.queue_handback import brief_mode, reissue_due, stack_target
from fr.triage.wave_queue import Combo, QueueConfig, Replay


def test_the_module_names_its_spec() -> None:
    assert "2026-11-24-wave-queue-gaps" in (queue_handback.__doc__ or "")
    assert "R1-R6" in (queue_handback.__doc__ or "")


# ------------------------------------------------- the stack target and the mode (R1)


AT = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
BASE = "b" * 40
S1 = "1" * 40
S2 = "2" * 40
H = "h" * 40


def _rep(*combos: Combo, base: str = BASE, ejected: dict[str, str] | None = None) -> Replay:
    return Replay(base, {c.slot: c for c in combos}, (), frozenset(), ejected or {}, {}, {})


def _combo(slot: int, sha: str, parent: str, chain: tuple[str, ...], base: str = BASE) -> Combo:
    return Combo(slot, sha, parent, chain, tuple("x" * 40 for _ in chain), base)


def test_the_stack_target_is_the_last_standing_combination() -> None:
    rep = _rep(_combo(1, S1, BASE, ("a",)), _combo(2, S2, S1, ("a", "b")))

    assert stack_target(rep) == (S2, 2)


def test_the_stack_target_is_the_base_when_no_combination_stands() -> None:
    assert stack_target(_rep()) == (BASE, None)


def test_a_combination_holding_an_ejected_entry_or_on_another_base_does_not_stand() -> None:
    rep = _rep(
        _combo(1, S1, BASE, ("a",)),
        _combo(2, S2, S1, ("a", "b")),
        ejected={"b": H},
    )
    assert stack_target(rep) == (S1, 1)
    stale = _rep(_combo(1, S1, "o" * 40, ("a",), base="o" * 40))
    assert stack_target(stale) == (BASE, None)


@pytest.mark.parametrize(
    ("land", "method", "mode"),
    [
        ("push", "merge", "slot"),
        ("push", "squash", "slot"),
        ("push", "rebase", "main"),
        ("merge", "merge", "main"),
        ("merge", "squash", "main"),
        ("push", "", "main"),
    ],
)
def test_the_brief_names_the_slot_only_under_push_with_merge_or_squash(
    land: str, method: str, mode: str
) -> None:
    assert brief_mode(QueueConfig(land=land), method) == mode  # type: ignore[arg-type]


# ------------------------------------------------- the lineage-aware skip (R2, R3)


def _conflict(head: str, *, onto: str | None = None, reissue: bool = False,
              at: datetime = AT, delivered: str = "session") -> ConflictEvent:  # fmt: skip
    return ConflictEvent(
        kind="conflict",
        at=at,
        head=head,
        paths=["a.py"],
        delivered=delivered,
        onto=onto,
        reissue=reissue,
    )  # type: ignore[arg-type]


def _dispatch() -> DispatchEvent:
    return DispatchEvent(kind="dispatch", at=AT - timedelta(hours=1), runner="fake", handle="h",
                         branch="feat/batch-b1")  # fmt: skip


def test_a_head_whose_onto_still_leads_is_skipped() -> None:
    events = [_dispatch(), _conflict(H, onto=S1)]

    assert not reissue_due(events, H, True)
    assert conflict_decision(events, H, ["a.py"], [], leads=True).kind == "skip"


def test_a_head_whose_onto_no_longer_leads_is_reissued() -> None:
    events = [_dispatch(), _conflict(H, onto=S1)]

    assert reissue_due(events, H, False)
    assert conflict_decision(events, H, ["a.py"], [], leads=False).kind == "reissue"


@pytest.mark.parametrize("leads", [True, False, None])
def test_a_head_whose_event_names_no_onto_is_skipped_as_today(leads: bool | None) -> None:
    events = [_dispatch(), _conflict(H)]

    assert not reissue_due(events, H, leads)
    assert conflict_decision(events, H, ["a.py"], [], leads=leads).kind == "skip"


def test_an_unreadable_lead_reissues_nothing() -> None:
    events = [_dispatch(), _conflict(H, onto=S1)]

    assert not reissue_due(events, H, None)
    assert conflict_decision(events, H, ["a.py"], [], leads=None).kind == "skip"


def test_the_latest_event_at_the_head_decides() -> None:  # l-tests-r2: the two disagree
    later = AT + timedelta(minutes=1)
    named_then_none = [_dispatch(), _conflict(H, onto=S1), _conflict(H, at=later)]
    assert not reissue_due(named_then_none, H, False)  # the first alone would be due
    held_then_session = [
        _dispatch(),
        _conflict(H, onto=S1, delivered="held"),
        _conflict(H, onto=S2, reissue=True, at=later),
    ]
    assert reissue_due(held_then_session, H, False)  # the first alone would not be
    assert not reissue_due(held_then_session, "o" * 40, False)


def test_reissues_spend_no_handback() -> None:
    later = AT + timedelta(minutes=1)
    events = [
        _dispatch(),
        _conflict(H, onto=S1),
        _conflict(H, onto=S2, reissue=True, at=later),
        _conflict(H, onto=BASE, reissue=True, at=later + timedelta(minutes=1)),
    ]

    assert handbacks_since(events, spends_handback) == 1
    assert conflict_decision(events, "n" * 40, ["a.py"], []).kind == "handback"


# ------------------------------------------------- the conflict brief (R1)


def _batch() -> object:
    from fr.triage.model import Batch

    return Batch.model_validate({"id": "b1", "title": "Fix it", "ids": ["super-fr#1"]})


def _brief(**over: object) -> str:
    from fr.triage.queue_handback import conflict_brief

    kw: dict[str, object] = {
        "pr": 101, "head": "sha-101", "paths": ("src/a.py",), "branch": "feat/batch-b1",
        "base": "origin/main", "mirrors": (), **over,
    }  # fmt: skip
    return conflict_brief(_batch(), tests=None, **kw)  # type: ignore[arg-type]


def test_the_slot_brief_fetches_the_slot_and_merges_its_sha() -> None:
    text = _brief(onto=S2, onto_ref="fr-queue/derio-net/slot-2")

    assert "git fetch origin fr-queue/derio-net/slot-2" in text
    assert f"git merge {S2}" in text
    assert "git merge origin/main" not in text
    assert "what `main` becomes when the entries ahead" in text
    assert "stop and wait for a re-issued brief" in text
    assert text.startswith("Merge conflict on batch b1: ")
    assert "head sha-101, conflicts with" in text  # fr-herdr reads the head from this


def test_the_main_brief_reads_as_today() -> None:
    today = _brief()

    assert _brief(onto=BASE, onto_ref="origin/main") == today
    assert "git fetch origin && git merge origin/main" in today
    assert "re-issued" not in today


def test_only_a_debug_batch_is_told_to_renew_its_review() -> None:
    """gh#2174: the resolution voids a planless fix's delivery."""
    from fr.triage.batch_dispatch import red_brief
    from fr.triage.queue_handback import conflict_brief

    for skill, told in (("debug", True), ("goal", False)):
        batch = _batch().model_copy(update={"skill": skill})
        conflict = conflict_brief(
            batch,
            tests=None,
            pr=1,
            head="h",
            paths=["a"],
            branch="b",
            base="origin/main",
            mirrors=[],
        )
        red = red_brief(batch, tests=None, pr_url="u", head="h", checks=["c"])
        for text in (conflict, red):
            assert ("fr run reshape <run-id> --reopen-debug" in text) == told, text


def test_conflict_brief_is_still_importable_from_batch_dispatch() -> None:
    from fr.triage import batch_dispatch, queue_handback

    assert batch_dispatch.conflict_brief is queue_handback.conflict_brief


# ------------------------------------------------- review findings of phase 1


def test_a_held_handback_is_never_reissued_free(  # p1-r2
) -> None:
    events = [_dispatch(), _conflict(H, onto=S1, delivered="held")]

    assert not reissue_due(events, H, False)
    assert conflict_decision(events, H, ["a.py"], [], leads=False).kind != "reissue"


def _carry(**over: object) -> str:
    from fr.triage.queue_handback import carry_brief

    kw: dict[str, object] = {
        "pr": 101, "head": H, "reset": "r" * 40, "carried": (S1,), "onto": BASE,
        "onto_ref": "origin/main", "branch": "feat/batch-b1", **over,
    }  # fmt: skip
    return carry_brief(_batch(), tests=None, **kw)  # type: ignore[arg-type]


def test_the_carry_brief_with_no_slot_fetches_the_bare_default_branch() -> None:  # p1-r3
    text = _carry()

    assert "git fetch origin feat/batch-b1 main`" in text
    assert "origin/main`" not in text.split("then list")[0]


def test_the_carry_brief_lists_first_parent_commits_only() -> None:  # p1-r1
    text = _carry(onto=S2, onto_ref="fr-queue/derio-net/slot-2")

    assert "git fetch origin feat/batch-b1 fr-queue/derio-net/slot-2`" in text
    assert (
        f"git rev-list --first-parent --no-merges --reverse {'r' * 40}..origin/feat/batch-b1"
        in text
    )


def test_the_merge_clause_with_no_slot_fetches_the_bare_default_branch() -> None:  # p1-r3
    from fr.triage.queue_handback import merge_clause

    from tests.unit.test_wave_queue_planner import _abc

    qs = _abc(default="main")
    assert (
        merge_clause(qs, (BASE, ())) == f"merge `{BASE}` (`git fetch origin main`) into its branch"
    )
    assert "fetch origin fr-queue/" in merge_clause(qs, (S1, (1,)))


# ------------------------------------------------- lens review (security, tests)


def test_the_carry_brief_leases_against_the_head_the_driver_checked() -> None:  # l-security-r1
    text = _carry()

    assert f"git push --force-with-lease=feat/batch-b1:{H} origin feat/batch-b1" in text
    assert "--force-with-lease origin" not in text
    assert "If the push is refused, the branch moved" in text
    assert "wait for a re-issued brief" in text.split("6. ")[1]


def test_the_slot_name_is_the_executors_slot_ref_without_refs_heads() -> None:  # l-tests-r5
    from fr.triage.queue_exec import slot_ref
    from fr.triage.queue_handback import slot_name

    for scope, slot in (("derio-net", 1), ("s-f7ea4061", 2), ("a/b", 9)):
        assert slot_name(scope, slot) == slot_ref(scope, slot).removeprefix("refs/heads/")
