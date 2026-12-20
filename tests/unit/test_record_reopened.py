"""Record kind 13: a round-2 declaration may name the trigger `answer-reopened-scope`
(spec 2026-11-29-batch-ci-evidence-truth R14, Design E).

The 12 -> 13 hop is stamp only: every v12 record already means one of the two older
triggers. A v12 record that carries the new trigger is refused, because no fr at record
version 12 could have written it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts import MIGRATIONS, artifact_kind, run_migrations
from fr.artifacts.registry import PRE_FRAMEWORK_VERSION
from fr.record.model import RECORD_SCHEMA_VERSION, QuestionRounds, parse_record

from tests.unit.record_helpers import write_record

_V12 = """\
schema_version: 12
run: r1
step: brainstorm
outcome: done
questions: {rounds: 2, trigger: design-risk, reason: B vs C changes the store}
"""


def test_the_record_chain_from_one_reaches_current_hop_by_hop() -> None:
    chain = MIGRATIONS.chain("record", PRE_FRAMEWORK_VERSION)
    assert [s.to_version for s in chain] == list(range(2, RECORD_SCHEMA_VERSION + 1))
    assert [s.from_version for s in chain] == list(range(1, RECORD_SCHEMA_VERSION))
    hop = MIGRATIONS.chain("record", 12)[0]
    assert (hop.from_version, hop.to_version) == (12, 13)
    assert hop.fn.__module__ == "fr.artifacts.record_reopened"


@pytest.mark.parametrize("forbidden", ["ticket: forged", "edits: {}"])
def test_a_pre_ticket_record_cannot_arrive_already_bound(tmp_path: Path, forbidden: str) -> None:
    text = _V12.replace("schema_version: 12", "schema_version: 13") + forbidden + "\n"
    path = write_record(tmp_path, text, stem="brainstorm")
    report = run_migrations(tmp_path, dry_run=False)
    assert not report.ok and path.read_text() == text


def test_the_trigger_validates() -> None:
    q = QuestionRounds(rounds=2, trigger="answer-reopened-scope", reason="x")
    assert q.trigger == "answer-reopened-scope"


def test_a_v12_record_is_stamped_with_no_body_rewrite(tmp_path: Path) -> None:
    path = write_record(tmp_path, _V12, stem="brainstorm")

    report = run_migrations(tmp_path, dry_run=False)

    assert report.ok, report.failed
    assert path.read_text() == _V12.replace(
        "schema_version: 12\n", f"schema_version: {RECORD_SCHEMA_VERSION}\n"
    )
    assert parse_record(path.read_text()).ticket is None


def test_a_v12_record_carrying_the_new_trigger_is_refused_and_left_alone(
    tmp_path: Path,
) -> None:
    text = _V12.replace("trigger: design-risk", "trigger: answer-reopened-scope")
    path = write_record(tmp_path, text, stem="brainstorm")

    report = run_migrations(tmp_path, dry_run=False)

    assert not report.ok
    assert path.read_text() == text


def test_the_guard_chains_to_the_readability_guard(tmp_path: Path) -> None:
    """A v12 record is a v11 record plus the lens item, so the readability guard's
    refusals hold one hop on: an unreadable body is refused here too."""
    from fr.artifacts.record_questions import UnreadableRecordError
    from fr.artifacts.record_reopened import guard_v12_record

    bad = write_record(tmp_path, _V12 + "not_a_field: 1\n", stem="brainstorm")
    with pytest.raises(UnreadableRecordError):
        guard_v12_record(bad)


def test_a_v12_record_carrying_a_lens_item_is_stamped(tmp_path: Path) -> None:
    """The lens item is what the 11 -> 12 hop added, so a v12 record may carry one: the
    12 -> 13 guard must not inherit the v11 guard's lens refusal (review p3-r1)."""
    text = _V12 + (
        "journal:\n- {kind: lens, lens: security, title: the retry path builds a shell command}\n"
    )
    path = write_record(tmp_path, text, stem="brainstorm")

    report = run_migrations(tmp_path, dry_run=False)

    assert report.ok, report.failed
    assert path.read_text() == text.replace(
        "schema_version: 12\n", f"schema_version: {RECORD_SCHEMA_VERSION}\n"
    )


def test_the_validator_accepts_the_new_trigger(tmp_path: Path) -> None:
    data = yaml.safe_load(_V12)
    data["schema_version"] = RECORD_SCHEMA_VERSION
    data["questions"]["trigger"] = "answer-reopened-scope"
    path = write_record(tmp_path, yaml.safe_dump(data), stem="brainstorm")
    assert artifact_kind("record").validate(path) == []


def test_the_template_lists_the_three_triggers() -> None:
    from fr.record.template import render_template

    text = render_template(
        run="r", step="s", item=None, allowed=frozenset(), tick_ids=[],
        refactor_tasks=[], evidence=[], emitted=[], resolve="fr run resolve r --step s",
        gated=True,
    )  # fmt: skip

    assert "design-risk|operator-request|answer-reopened-scope" in text
