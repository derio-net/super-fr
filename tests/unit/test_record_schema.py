"""The `record` kind and the `emits:` vocabulary behind it (spec
`2026-09-25-lean-cost-aware-process-design.md` §5.C.1, §5.C.2.1)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.record.model import RECORD_SCHEMA_VERSION

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SHIPPED = REPO / "plugins" / "super-fr" / "defaults" / "workflows" / "fr-goal.yaml"
PACKAGED = REPO / "packages" / "fr" / "src" / "fr" / "defaults" / "workflows" / "fr-goal.yaml"

# The spec's own §5.C.1 example, ellipses filled in.
SPEC_EXAMPLE = textwrap.dedent(
    """\
    schema_version: 1
    run: 2026-09-25-feat-x
    step: implement-phase
    item: phase/2
    outcome: done                  # done | failed | blocked
    ticks: [P2.T1.S1, P2.T1.S2]
    refactor: {P2.T2: "none: two tuple entries, nothing to extract"}
    journal:
      - {kind: decision, id: d-p2-guard, title: "guard", body: "why"}
      - {kind: finding, id: p2-f1, title: "f", body: "b", review_scope: in}
    resolves:
      - {id: p2-f1, state: fixed, body: "fixed it"}
    acceptance:                    # brainstorm only
      - {id: row-a, capability: c, acceptance: a, origin: ["o:d/x.md"], status: not-implemented}
    evidence: {review: r-p2, reviewer: agent-1}
    """
).replace("schema_version: 1", f"schema_version: {RECORD_SCHEMA_VERSION}", 1)


def test_the_spec_example_parses() -> None:
    from fr.record.model import parse_record

    record = parse_record(SPEC_EXAMPLE)
    assert record.step == "implement-phase"
    assert record.item == "phase/2"
    assert [t.id for t in record.tick_items()] == ["P2.T1.S1", "P2.T1.S2"]
    assert record.refactor == {"P2.T2": "none: two tuple entries, nothing to extract"}
    assert [j.id for j in record.journal] == ["d-p2-guard", "p2-f1"]
    assert record.resolves[0].state == "fixed"
    assert record.acceptance[0].status == "not-implemented"
    assert record.evidence == {"review": "r-p2", "reviewer": "agent-1"}


@pytest.mark.parametrize(
    "text, needle",
    [
        ("bogus: 1\n", "bogus"),
        ("ticks: [P2.T1]\n", "P<n>.T<m>.S<k>"),
        ("refactor: {T2: x}\n", "task id"),
        ("journal: [{kind: nope, title: t}]\n", "journal"),
        ("resolves: [{id: f, state: deferred, body: b}]\n", "tracked_by"),
        (f"schema_version: {RECORD_SCHEMA_VERSION + 1}\n", "schema_version"),
        ("- a list\n", "mapping"),
    ],
)
def test_a_malformed_record_is_refused_with_its_problem_named(text: str, needle: str) -> None:
    from fr.record.model import RecordError, parse_record

    with pytest.raises(RecordError, match=needle):
        parse_record(text)


def _step(emits: tuple[str, ...]):
    from fr.workflow.model import Step

    return Step(id="s", kind="agent", emits=emits)


@pytest.mark.parametrize(
    "emits, expected",
    [
        ((), {"outcome", "evidence"}),
        (("journal:plan",), {"outcome", "evidence", "journal", "resolves"}),
        (("plan:ticks",), {"outcome", "evidence", "ticks", "refactor"}),
        (("acceptance",), {"outcome", "evidence", "acceptance"}),
        (("spec", "pr"), {"outcome", "evidence"}),
        (
            ("journal:plan", "plan:ticks"),
            {"outcome", "evidence", "journal", "resolves", "ticks", "refactor"},
        ),
    ],
)
def test_allowed_sections_follow_the_emits_table(emits, expected) -> None:
    from fr.record.model import allowed_sections

    assert allowed_sections(_step(emits)) == expected


def test_a_member_with_no_emits_falls_back_to_its_group() -> None:
    from fr.record.model import allowed_sections

    assert "ticks" in allowed_sections(_step(()), _step(("plan:ticks",)))


def test_the_record_path_is_step_and_item() -> None:
    from fr.record.model import record_path

    p = record_path(Path("/r"), "run-1", "implement-phase", "phase/2")
    assert p == Path(f"/r/{ARTIFACT_ROOT}/runs/run-1.records/implement-phase__phase-2.yaml")
    assert record_path(Path("/r"), "run-1", "deliver").name == "deliver.yaml"


def test_both_fr_goal_manifests_are_identical_and_carry_the_new_tokens() -> None:
    assert SHIPPED.read_text() == PACKAGED.read_text()
    steps = {s["id"]: s for s in yaml.safe_load(SHIPPED.read_text())["steps"]}
    members = {m["id"]: m for m in steps["implement"]["steps"]}
    assert "plan:ticks" in members["implement-phase"]["emits"]
    assert "acceptance" in steps["brainstorm"]["emits"]
    assert "acceptance" in steps["deliver"]["emits"]


def test_workflow_check_accepts_the_new_tokens() -> None:
    from fr.workflow.artifacts import RECORD_EMIT_TOKENS
    from fr.workflow.check import check_workflow
    from fr.workflow.model import parse_manifest

    assert {"plan:ticks", "acceptance"} <= RECORD_EMIT_TOKENS
    assert check_workflow(parse_manifest(SHIPPED.read_text()), None) == []


def test_questions_parses_into_a_frozen_question_rounds() -> None:
    """Spec 2026-09-26-dynamic-brainstorm-question-rounds §3.B."""
    from fr.record.model import parse_record

    text = "outcome: done\nquestions: {rounds: 2, trigger: design-risk, reason: x}\n"
    record = parse_record(text)
    assert record.questions is not None
    assert record.questions.rounds == 2
    assert record.questions.trigger == "design-risk"
    assert record.questions.reason == "x"
    assert type(record.questions).model_config.get("frozen") is True


def test_questions_counts_toward_the_outcome_section() -> None:
    from fr.record.model import parse_record, present_sections

    text = "questions: {rounds: 2, trigger: design-risk, reason: x}\n"
    record = parse_record(text)
    assert "outcome" in present_sections(record)


@pytest.mark.parametrize(
    "text, needle",
    [
        ("outcome: done\nquestions: {rounds: 3}\n", "rounds"),
        ("outcome: done\nquestions: {rounds: 2, reason: x}\n", "trigger"),
        ("outcome: done\nquestions: {rounds: 2, trigger: design-risk}\n", "reason"),
        ("outcome: done\nquestions: {rounds: 2, trigger: design-risk, reason: '  '}\n", "reason"),
        (
            "outcome: done\nquestions: {rounds: 1, trigger: design-risk, reason: x}\n",
            "trigger",
        ),
        ("outcome: done\nquestions: {rounds: 1, reason: x}\n", "reason"),
        (
            "outcome: done\nno_questions: true\n"
            "questions: {rounds: 2, trigger: design-risk, reason: x}\n",
            "mutually exclusive",
        ),
        (
            "outcome: done\nquestions: {rounds: 2, trigger: nope, reason: x}\n",
            "trigger",
        ),
    ],
)
def test_a_malformed_questions_section_is_refused(text: str, needle: str) -> None:
    from fr.record.model import RecordError, parse_record

    with pytest.raises(RecordError, match=needle):
        parse_record(text)


def test_the_record_kind_is_registered_and_validated(tmp_path: Path) -> None:
    from fr.artifacts.registry import artifact_kind, iter_artifact_paths

    kind = artifact_kind("record")
    assert kind.current_version == RECORD_SCHEMA_VERSION
    good = tmp_path / f"{ARTIFACT_ROOT}/runs/r.records/implement-phase__phase-2.yaml"
    good.parent.mkdir(parents=True)
    good.write_text(SPEC_EXAMPLE)
    assert list(iter_artifact_paths(tmp_path, "record")) == [good]
    assert kind.validate(good) == []
    bad = good.with_name("deliver.yaml")
    bad.write_text("bogus: 1\n")
    assert kind.validate(bad)
    # The records dir never reaches the run kind's own locator.
    assert list(iter_artifact_paths(tmp_path, "run")) == []


# --- record 2 -> 3 (spec 2026-09-28 §H) ---------------------------------------


def test_a_record_carrying_input_and_verify_parses() -> None:
    from fr.record.model import parse_record

    record = parse_record(
        textwrap.dedent(
            f"""\
            schema_version: {RECORD_SCHEMA_VERSION}
            journal:
              - {{kind: discovery, id: input-1, title: input, body: build X, input: true}}
            acceptance:
              - {{id: row-1, capability: c, acceptance: a, status: not-implemented,
                 verify: live}}
            """
        )
    )
    assert record.journal[0].input is True
    assert record.acceptance[0].verify == "live"


def test_delegated_and_unconfirmed_are_refused_by_the_live_record() -> None:
    """Removed in record 7 (spec 2026-09-29 §C); `fr.record.legacy` reads them."""
    from fr.record.model import RecordError, parse_record

    with pytest.raises(RecordError, match="delegated"):
        parse_record("journal:\n  - {kind: decision, id: d1, title: t, body: b, delegated: true}\n")
    with pytest.raises(RecordError, match="state"):
        parse_record("resolves:\n  - {id: f1, state: unconfirmed, body: b}\n")


def test_verify_refuses_only_the_v3_spelling() -> None:
    """Record 8 (spec 2026-10-06 §B): `verify` names a strategy; whether it
    resolves is `apply_record`'s check, where the repo is known."""
    from fr.record.model import RecordError, parse_record

    assert parse_record("acceptance: [{id: r, status: ci, verify: other}]\n").acceptance[0].verify
    with pytest.raises(RecordError, match="post-merge"):
        parse_record("acceptance: [{id: r, status: ci, notes: n, verify: post-merge}]\n")
