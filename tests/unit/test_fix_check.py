"""The checked commit of a review ticket (spec 2026-12-batch-review-convergence R1, R2, R18):
the commit the last ANSWERED fix check ended at, else the one the review was issued over, and
every reader that asks which code was reviewed."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.run.model import Ticket, Transition

HEAD0, TREE0 = "a" * 40, "0" * 64
HEAD1, TREE1 = "b" * 40, "1" * 64
HEAD2, TREE2 = "c" * 40, "2" * 64


def _ticket(*transitions: Transition) -> Ticket:
    return Ticket(
        id="t",
        number=1,
        contract="c",
        space="repo",
        repo="r",
        feature="f",
        station="reviewer",
        terms={"step": "review", "evidence": ["review", "reviewer", "findings"]},
        references={},
        effect="agent",
        inputs={},
        product_head=HEAD0,
        code_tree=TREE0,
        changes=(),
        predecessor="p",
        revision="r",
        transitions=transitions,
    )


def _opened(n: int, start: str, head: str, tree: str) -> Transition:
    return Transition(
        event="fix-check",
        predecessor="x",
        results={
            "round": str(n),
            "from": start,
            "to": head,
            "tree": tree,
            "findings": "d-r1",
            "opened": "2026-12-26T00:00:00+00:00",
            "session": "s",
        },
    )


def _answered(n: int) -> Transition:
    return Transition(
        event="fix-checked",
        predecessor="y",
        results={"round": str(n), "checker": "c1", "answers": "d-r1=fixed"},
    )


def test_without_rounds_the_checked_commit_is_the_issued_one() -> None:
    ticket = _ticket()
    assert (ticket.checked_head, ticket.checked_tree) == (HEAD0, TREE0)
    assert ticket.product_changed(TREE1) and not ticket.product_changed(TREE0)


def test_a_pending_round_moves_nothing() -> None:
    ticket = _ticket(_opened(1, HEAD0, HEAD1, TREE1))
    assert (ticket.checked_head, ticket.checked_tree) == (HEAD0, TREE0)
    assert ticket.product_changed(TREE1)


def test_an_answered_round_moves_the_checked_commit() -> None:
    ticket = _ticket(_opened(1, HEAD0, HEAD1, TREE1), _answered(1))
    assert (ticket.checked_head, ticket.checked_tree) == (HEAD1, TREE1)
    assert not ticket.product_changed(TREE1) and ticket.product_changed(TREE0)
    assert (ticket.product_head, ticket.code_tree) == (HEAD0, TREE0)  # the issue is kept


def test_a_replaced_round_is_the_later_one_and_a_second_pending_round_moves_nothing() -> None:
    replaced = _ticket(_opened(1, HEAD0, HEAD1, TREE1), _opened(1, HEAD0, HEAD2, TREE2))
    assert replaced.checked_tree == TREE0
    answered = _ticket(*replaced.transitions, _answered(1))
    assert (answered.checked_head, answered.checked_tree) == (HEAD2, TREE2)
    pending = _ticket(
        _opened(1, HEAD0, HEAD1, TREE1), _answered(1), _opened(2, HEAD1, HEAD2, TREE2)
    )
    assert pending.checked_tree == TREE1
    assert pending.pending_round is not None and pending.pending_round.results["round"] == "2"


def test_fix_check_transitions_are_no_input_changes() -> None:
    ticket = _ticket(_opened(1, HEAD0, HEAD1, TREE1), _answered(1))
    assert ticket.expected_inputs == ticket.inputs


# --- the debug review's readers ----------------------------------------------------


def _with_review_rounds(state, *transitions: Transition):
    from fr.run import units
    from fr.run.tickets import replace

    attempt = units.attempts(state.steps["review"], "step/review")[-1]
    ticket = attempt.ticket.model_copy(
        update={"transitions": (*attempt.ticket.transitions, *transitions)}
    )
    on_review = state.model_copy(update={"cursor": "review"})
    moved = replace(on_review, "step/review", attempt.model_copy(update={"ticket": ticket}))
    return moved.model_copy(update={"cursor": state.cursor}), ticket


def test_reviewed_product_and_pinned_follow_the_checked_commit(tmp_path, monkeypatch) -> None:
    from fr.artifacts.layout import layout_for
    from fr.run.followup import declaration_path, pinned, reviewed_product
    from fr.run.model import load_run_state

    from tests.unit.test_solo_debug import _delivering

    root, _cli = _delivering(tmp_path, monkeypatch)
    state = load_run_state(root, "r")
    issued_head, issued_tree = reviewed_product(state)
    checked, ticket = _with_review_rounds(
        state, _opened(1, issued_head, HEAD1, TREE1), _answered(1)
    )
    assert reviewed_product(checked) == (HEAD1, TREE1)
    text = declaration_path(layout_for(root), "r").read_text()
    pinned(checked, text, reviewed=True, tree=TREE1)
    with pytest.raises(ValueError, match="stale independent review"):
        pinned(checked, text, reviewed=True, tree=issued_tree)
    pending, _ = _with_review_rounds(state, _opened(1, issued_head, HEAD1, TREE1))
    assert reviewed_product(pending) == (issued_head, issued_tree)


# --- run 14 -> 15 -----------------------------------------------------------------

V14 = (
    "schema_version: 14\nrun: r1\nworkflow: fr-goal@1\nbranch: b\n"
    "started: '2026-12-15T00:00:00Z'\ncursor: implement\n"
    "steps:\n"
    "  implement:\n"
    "    state: running\n"
    "    units:\n"
    "      phase/1/implement-phase:\n"
    "        state: done\n"
    "        attempts:\n"
    "        - dispatched: '2026-12-15T00:01:00Z'\n"
    "          agent: a1\n"
    "          agent_type: fr-phase-executor\n"
    "          harness: omp\n"
    "          returned: '2026-12-15T00:30:00Z'\n"
    "          outcome: done\n"
    "fr_version: 11.8.0\n"
)


def _seed(root: Path, text: str) -> Path:
    from fr.artifacts.paths import ARTIFACT_ROOT

    path = root / ARTIFACT_ROOT / "runs" / "r1.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_the_run_kind_is_fifteen_and_its_hop_from_fourteen_is_stamp_only() -> None:
    from fr.artifacts import MIGRATIONS
    from fr.artifacts.registry import ARTIFACT_KINDS

    assert ARTIFACT_KINDS["run"].current_version == 15
    (hop,) = MIGRATIONS.chain("run", 14)
    assert (hop.from_version, hop.to_version) == (14, 15)
    assert "stamp only" in hop.description


def test_a_v14_cursor_is_stamped_fifteen_and_its_body_is_untouched(tmp_path: Path) -> None:
    from fr.artifacts import run_migrations
    from fr.artifacts.registry import read_version

    cursor = _seed(tmp_path, V14)
    report = run_migrations(tmp_path, dry_run=False)
    assert report.failed == (), report.failed
    assert read_version("run", cursor) == 15
    assert cursor.read_text() == V14.replace("schema_version: 14", "schema_version: 15")


def test_a_cursor_that_is_no_v14_cursor_is_refused_byte_identical(tmp_path: Path) -> None:
    from fr.artifacts import run_migrations

    broken = V14 + "nonsense_key: 1\n"
    cursor = _seed(tmp_path, broken)
    report = run_migrations(tmp_path, dry_run=False)
    assert [f.path for f in report.failed] == [cursor]
    assert "version-14" in report.failed[0].error
    assert cursor.read_bytes() == broken.encode()


def test_the_frozen_v14_reader_holds_a_live_v14_cursor_and_not_a_fix_check() -> None:
    from fr.run.legacy_v14 import RunStateV14
    from fr.run.model import parse_run_state

    assert RunStateV14.model_validate(yaml.safe_load(V14)).schema_version == 14
    assert parse_run_state(V14).schema_version == 14
    held = yaml.safe_load(V14)
    attempt = held["steps"]["implement"]["units"]["phase/1/implement-phase"]["attempts"][0]
    attempt["ticket"] = {
        **_ticket(_opened(1, HEAD0, HEAD1, TREE1)).model_dump(mode="json", exclude_none=True),
    }
    with pytest.raises(ValueError):
        RunStateV14.model_validate(held)
    attempt["ticket"]["transitions"] = []
    RunStateV14.model_validate(held)


def test_the_frozen_v13_reader_still_parses_its_shape() -> None:
    from fr.run.legacy_v13 import RunStateV13

    v13 = V14.replace("schema_version: 14", "schema_version: 13")
    assert RunStateV13.model_validate(yaml.safe_load(v13)).schema_version == 13


def test_the_seal_does_not_cover_the_stamp() -> None:
    """A stamp-only hop moves `schema_version`: a ticket sealed under 14 still verifies."""
    from fr.run.model import parse_run_state
    from fr.run.tickets import cursor_digest

    state = parse_run_state(V14)
    assert cursor_digest(state) == cursor_digest(state.model_copy(update={"schema_version": 15}))
