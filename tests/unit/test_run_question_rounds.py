"""The operator gate counts answered question ROUNDS and verifies the declared
count (spec `2026-09-26-dynamic-brainstorm-question-rounds-design.md` §3.B's
"Threading the declaration to the gate", §3.C, Test Plan 3, 4 and 7).

Every case runs through BOTH ways a declaration reaches `gate_provenance`:
`fr run resolve --record` (the path fr-goal uses — a record's `questions:`
section) and the flag form (`--question-rounds/--round-two-trigger/
--round-two-reason`). A test of the flags alone would pass while the record
path never saw the value (Test Plan 7). Every refusal leaves the workspace —
cursor, record, journals — byte-identical and HEAD unmoved.

Transcripts are built from the CAPTURED records in `tests/fixtures/transcripts/`
via `tests.unit.transcript_sessions`, only re-keyed and re-timed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.journal.model import journal_path, parse_journal
from fr.run.model import load_run_state
from fr.run.telemetry import parse_timestamp

from tests.unit import fixture_templates
from tests.unit.record_support import (
    RUN,
    commit_all,
    fr,
    head,
    implement_record,
    snapshot,
    started_run,
    write_record,
)
from tests.unit.requirements_support import seed_requirements
from tests.unit.transcript_sessions import (
    bash_rows,
    conversation_at,
    question_rows,
    text_row,
)

pytestmark = pytest.mark.own_artifacts

SPEC = f"{ARTIFACT_ROOT}/specs/2026-09-26-x-design.md"
SPEC_SLUG = "2026-09-26-x"
SESSION = "s-rounds"
PATHS = ["record", "flags"]
ANNOUNCED = "(Round 1 · questions 1–1 of 1 · a 2nd round may follow) Which store owns the cursor?"
ROUND_TWO = {"rounds": 2, "trigger": "design-risk", "reason": "B vs C changes the store"}


def _build_blocked(tmp_path: Path, driver: str | None = None) -> str:
    """The template `_blocked` copies (spec 2026-11-19-local-suite-cost §3.B): the run,
    blocked on its brainstorm gate, with the spec on disk. Returns the transcript stamp."""
    from tests.integration.test_fr_goal_shape import _workspace

    root = _workspace(tmp_path, "feat/x")
    start = ["run", "start", "fr-goal", "--branch", "feat/x", "--run-id", RUN]
    assert fr(root, [*start, *(["--driver", driver] if driver else [])]).exit_code == 0
    if driver:
        assert load_run_state(root, RUN).driver == driver
    assert "blocked on operator gate" in fr(root, ["run", "advance", RUN]).output
    spec = root / SPEC
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("# x design\n")
    seed_requirements(root, SPEC)
    blocked_at = parse_timestamp(load_run_state(root, RUN).steps["brainstorm"].at)
    assert blocked_at is not None
    return blocked_at.strftime("%Y-%m-%dT%H:%M:%S.999Z")


def _copy_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, driver: str | None
) -> tuple[Path, str]:
    stamp = fixture_templates.current().copy(
        f"question_rounds:{driver}", lambda directory: _build_blocked(directory, driver), tmp_path
    )
    monkeypatch.setenv("FR_HARNESS", "claude-code")
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    return tmp_path / "workspace", stamp


def _blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str]:
    """An fr-goal run blocked on its brainstorm operator gate, in a Claude Code
    session whose transcript lives under `tmp_path/projects`. Returns the
    workspace and a transcript stamp at/after the moment the gate blocked."""
    return _copy_blocked(tmp_path, monkeypatch, None)


def _transcript(tmp_path: Path, at: str, rounds: list[str | None]) -> None:
    """A session with one answered round per entry, each closed by a `Bash`
    call; the entry is the first question's text (`None` keeps the captured)."""
    rows: list[dict[str, Any]] = []
    for n, first in enumerate(rounds):
        rows += question_rows(at, tool_use_id=f"toolu_q{n}a", first_question=first)
        rows.append(text_row(at))
        rows += question_rows(at, tool_use_id=f"toolu_q{n}b")
        rows += bash_rows(at, tool_use_id=f"toolu_b{n}")
    conversation_at(tmp_path / "projects", rows, session_id=SESSION)


def _flags(questions: dict[str, Any] | None) -> list[str]:
    if questions is None:
        return []
    argv = ["--question-rounds", str(questions["rounds"])]
    if "trigger" in questions:
        argv += ["--round-two-trigger", questions["trigger"]]
    if "reason" in questions:
        argv += ["--round-two-reason", questions["reason"]]
    return argv


def _resolve_step(
    root: Path,
    path: str,
    questions: dict[str, Any] | None,
    *,
    step: str = "brainstorm",
    outcome: str = "done",
    spec: str | None = SPEC,
    run_id: str = RUN,
    claim: str | None = None,
):
    """Resolve `step` as `outcome` declaring `questions` via `path`. The record
    is written first, so a snapshot taken after this call's record write is
    what "byte-identical" compares against."""
    if path == "record":
        data: dict[str, Any] = {"run": run_id, "step": step, "outcome": outcome}
        if spec is not None:
            data["emitted"] = {"spec": spec}
        if questions is not None:
            data["questions"] = questions
        if claim is not None:
            data["evidence"] = {"answered_by": claim}
        rec = root / ARTIFACT_ROOT / "runs" / f"{run_id}.records" / f"{step}.yaml"
        rec.parent.mkdir(parents=True, exist_ok=True)
        rec.write_text(yaml.safe_dump(data, sort_keys=False))
        return lambda: fr(root, ["run", "resolve", run_id, "--step", step, "--record", str(rec)])
    argv = ["run", "resolve", run_id, "--step", step, "--state", outcome]
    if claim is not None:
        argv += ["--answered-by", claim]
    if spec is not None:
        argv += ["--emitted", f"spec={spec}"]
    return lambda: fr(root, [*argv, *_flags(questions)])


def _resolve_brainstorm(
    root: Path, path: str, questions: dict[str, Any] | None, *, claim: str | None = None
):
    """Resolve the brainstorm gate `done`, emitting the spec."""
    return _resolve_step(root, path, questions, claim=claim)


def _unmoved(root: Path, run, *needles: str) -> str:
    """`run` exits 2 naming every needle, leaving every byte and HEAD as they
    were. Returns the flattened output."""
    files, before = snapshot(root), head(root)
    out = run()
    assert out.exit_code == 2, out.output
    flat = " ".join(out.output.split())
    for needle in needles:
        assert needle in flat, flat
    assert snapshot(root) == files and head(root) == before
    return flat


def _refused(root: Path, run, *needles: str, run_id: str = RUN) -> str:
    flat = _unmoved(root, run, *needles)
    assert load_run_state(root, run_id).steps["brainstorm"].state == "blocked"
    return flat


def _cleared(root: Path, run) -> Any:
    out = run()
    assert out.exit_code == 0, out.output
    step = load_run_state(root, RUN).steps["brainstorm"]
    assert step.state == "done"
    return step


def _decisions(root: Path) -> list[str]:
    target = journal_path(root, "spec", SPEC_SLUG)
    if not target.is_file():
        return []
    return [e.id for e in parse_journal(target.read_text()) if e.id.startswith("gate-")]


# --- §3.C, row by row --------------------------------------------------------


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("declared", [None, {"rounds": 1}])
def test_one_round_declared_one_is_the_operator(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str, declared: dict | None
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [None])

    step = _cleared(root, _resolve_brainstorm(root, path, declared))

    assert step.answered_by == "operator"
    assert _decisions(root) == []  # rounds: 1 is the default and writes nothing


@pytest.mark.parametrize("path", PATHS)
def test_an_announced_design_risk_second_round_is_the_operator_and_journalled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED, None])

    step = _cleared(root, _resolve_brainstorm(root, path, ROUND_TWO))

    assert step.answered_by == "operator"
    assert _decisions(root) == ["gate-question-rounds-brainstorm"]
    # By id: the spec journal also holds the brainstorm's `input` entry.
    (entry,) = [
        e
        for e in parse_journal(journal_path(root, "spec", SPEC_SLUG).read_text())
        if e.id == "gate-question-rounds-brainstorm"
    ]
    assert entry.kind == "decision"
    assert "design-risk" in entry.body and "B vs C changes the store" in entry.body


def _second_blocked_run(tmp_path: Path, root: Path) -> str:
    """After run r1 cleared its brainstorm gate (writing the spec journal's
    `gate-question-rounds-brainstorm`), drop r1 — the recovery `fr run start`
    itself names — and start `r2` on the same branch and spec, blocked on a
    FRESH brainstorm gate, with a two-round transcript after it. No refusal is
    reachable after `record_round_two` on the brainstorm step (it declares no
    evidence and emits no PR), so a second run is how a real retry meets the
    entry an earlier resolve wrote."""
    (root / ARTIFACT_ROOT / "runs" / f"{RUN}.yaml").unlink()
    commit_all(root, "drop r1")
    start = ["run", "start", "fr-goal", "--branch", "feat/x", "--run-id", "r2"]
    assert fr(root, start).exit_code == 0
    assert "blocked on operator gate" in fr(root, ["run", "advance", "r2"]).output
    blocked_at = parse_timestamp(load_run_state(root, "r2").steps["brainstorm"].at)
    assert blocked_at is not None
    _transcript(tmp_path, blocked_at.strftime("%Y-%m-%dT%H:%M:%S.999Z"), [ANNOUNCED, None])
    return "r2"


@pytest.mark.parametrize("path", PATHS)
def test_the_round_two_decision_is_logged_once_on_a_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED, None])
    _cleared(root, _resolve_brainstorm(root, path, ROUND_TWO))
    assert _decisions(root) == ["gate-question-rounds-brainstorm"]
    journal_before = journal_path(root, "spec", SPEC_SLUG).read_text()
    run_id = _second_blocked_run(tmp_path, root)

    out = _resolve_step(root, path, ROUND_TWO, run_id=run_id)()

    assert out.exit_code == 0, out.output
    assert load_run_state(root, run_id).steps["brainstorm"].state == "done"
    assert journal_path(root, "spec", SPEC_SLUG).read_text() == journal_before


@pytest.mark.parametrize("path", PATHS)
def test_a_retry_with_a_changed_reason_is_refused_naming_the_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Review p2-r6: an id-only idempotence check kept the stale body silently."""
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED, None])
    _cleared(root, _resolve_brainstorm(root, path, ROUND_TWO))
    run_id = _second_blocked_run(tmp_path, root)
    changed = {**ROUND_TWO, "reason": "A vs D changes the store"}

    _refused(
        root,
        _resolve_step(root, path, changed, run_id=run_id),
        "gate-question-rounds-brainstorm",
        f"{ARTIFACT_ROOT}/journals/specs/{SPEC_SLUG}.md",
        run_id=run_id,
    )


@pytest.mark.parametrize("path", PATHS)
def test_an_unannounced_design_risk_second_round_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [None, None])

    _refused(
        root,
        _resolve_brainstorm(root, path, ROUND_TWO),
        "not told a second round would follow",
        "a 2nd round may follow",
    )


@pytest.mark.parametrize("path", PATHS)
def test_an_operator_requested_second_round_needs_no_announcement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [None, None])
    declared = {"rounds": 2, "trigger": "operator-request", "reason": "asked to go deeper"}

    step = _cleared(root, _resolve_brainstorm(root, path, declared))

    assert step.answered_by == "operator"
    assert _decisions(root) == ["gate-question-rounds-brainstorm"]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("declared", [None, {"rounds": 1}])
def test_two_rounds_declared_one_is_refused_naming_both_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str, declared: dict | None
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED, None])

    _refused(
        root,
        _resolve_brainstorm(root, path, declared),
        "shows 2 answered question rounds",
        "declares 1",
        "rounds: 2",
    )


@pytest.mark.parametrize("path", PATHS)
def test_one_round_declared_two_is_refused_naming_both_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Test Plan 7: the declaration reaches the gate on BOTH paths."""
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED])

    _refused(
        root,
        _resolve_brainstorm(root, path, ROUND_TWO),
        "shows 1 answered question round",
        "declares 2",
    )


@pytest.mark.parametrize("path", PATHS)
def test_three_rounds_are_refused_whatever_is_declared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED, None, None])

    flat = _refused(root, _resolve_brainstorm(root, path, ROUND_TWO), "never a round 3")

    # Review p2-r1: the operator DID answer, so `--no-questions` (recorded as
    # "cleared without asking", answered_by: agent) would be a false record.
    assert "--no-questions" not in flat
    assert "--state failed" in flat and "re-run" in flat


@pytest.mark.parametrize("path", PATHS)
def test_zero_answered_rounds_keeps_the_existing_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, _ = _blocked(tmp_path, monkeypatch)
    conversation_at(tmp_path / "projects", [], session_id=SESSION)

    _refused(root, _resolve_brainstorm(root, path, ROUND_TWO), "no answered question")


@pytest.mark.parametrize("path", PATHS)
def test_an_unobservable_gate_records_the_declaration_as_claimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, _ = _blocked(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s-missing")
    run = _resolve_brainstorm(root, path, ROUND_TWO, claim="agent")

    out = run()

    assert out.exit_code == 0, out.output
    flat = " ".join(out.output.split())
    assert "could not verify" in flat
    assert "rounds: 2" in flat
    assert "recorded as claimed too" in flat
    assert _decisions(root) == ["gate-question-rounds-brainstorm"]


@pytest.mark.parametrize("path", PATHS)
def test_an_unobservable_one_round_declaration_is_accepted_not_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Review p2-r2: `rounds: 1` writes nothing, so it is not "recorded"."""
    root, _ = _blocked(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s-missing")

    out = _resolve_brainstorm(root, path, {"rounds": 1}, claim="agent")()

    assert out.exit_code == 0, out.output
    flat = " ".join(out.output.split())
    assert "could not verify" in flat
    assert "rounds: 1" in flat and "accepted, unverified" in flat
    assert "recorded as claimed too" not in flat
    assert _decisions(root) == []


# --- where a declaration may not appear --------------------------------------


@pytest.mark.parametrize("path", PATHS)
def test_questions_on_a_resolve_that_clears_no_gate_are_refused(tmp_path: Path, path: str) -> None:
    root = started_run(tmp_path)
    argv = ["run", "resolve", RUN, "--step", "implement-phase", "--item", "phase/1"]
    if path == "record":
        rec = write_record(root, implement_record(questions=ROUND_TWO))
        argv += ["--record", str(rec)]
    else:
        argv += ["--state", "done", *_flags(ROUND_TWO)]
    files, before = snapshot(root), head(root)

    out = fr(root, argv)

    assert out.exit_code == 2, out.output
    assert "clears none" in " ".join(out.output.split())
    assert snapshot(root) == files and head(root) == before


@pytest.mark.parametrize("path", PATHS)
def test_questions_on_a_declined_gate_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """`--state failed` declines the gate: it clears none, so a round count on
    it would be decoration."""
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED, None])

    _refused(root, _resolve_step(root, path, ROUND_TWO, outcome="failed", spec=None), "clears none")


@pytest.mark.parametrize("path", PATHS)
def test_questions_on_an_ungated_top_level_step_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """`spec-review` is the shipped shape's first top-level step with no gate."""
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [None])
    _cleared(root, _resolve_brainstorm(root, "flags", None))
    assert fr(root, ["run", "advance", RUN]).exit_code == 0
    assert load_run_state(root, RUN).steps["spec-review"].state == "running"
    commit_all(root, "cursor")

    _unmoved(
        root,
        _resolve_step(root, path, ROUND_TWO, step="spec-review", spec=None),
        "clears none",
    )
    assert load_run_state(root, RUN).steps["spec-review"].state == "running"


@pytest.mark.parametrize("path", PATHS)
def test_a_second_round_with_no_spec_anywhere_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [ANNOUNCED, None])

    _refused(
        root,
        _resolve_step(root, path, ROUND_TWO, spec=None),
        "a second question round has nowhere to record its reason",
    )


@pytest.mark.parametrize("path", PATHS)
def test_no_questions_on_a_grouped_member_is_refused(tmp_path: Path, path: str) -> None:
    """A grouped member carries no gate, and `_resolve_member` has no gate
    path: the flags used to be dropped silently there."""
    root = started_run(tmp_path)
    argv = ["run", "resolve", RUN, "--step", "implement-phase", "--item", "phase/1"]
    if path == "record":
        rec = write_record(root, implement_record(no_questions=True, reason="nothing to ask"))
        argv += ["--record", str(rec)]
    else:
        argv += ["--state", "done", "--no-questions", "--reason", "nothing to ask"]

    _unmoved(root, lambda: fr(root, argv), "clears none")


@pytest.mark.parametrize(
    "flags",
    [
        ["--question-rounds", "1"],
        ["--round-two-trigger", "design-risk"],
        ["--round-two-reason", "why"],
    ],
)
def test_the_round_flags_are_refused_beside_a_record(tmp_path: Path, flags: list[str]) -> None:
    root = started_run(tmp_path)
    rec = write_record(root, implement_record())
    files = snapshot(root)
    argv = ["run", "resolve", RUN, "--step", "implement-phase", "--item", "phase/1"]

    out = fr(root, [*argv, "--record", str(rec), *flags])

    assert out.exit_code == 2, out.output
    assert flags[0] in out.output
    assert snapshot(root) == files


@pytest.mark.parametrize(
    ("flags", "needle"),
    [
        (["--question-rounds", "2"], "trigger"),
        (["--question-rounds", "2", "--round-two-trigger", "design-risk"], "reason"),
        (["--question-rounds", "1", "--round-two-trigger", "design-risk"], "only for rounds: 2"),
        (["--question-rounds", "3"], "question-rounds"),
        (["--round-two-trigger", "design-risk"], "--question-rounds"),
        (["--no-questions", "--reason", "x", "--question-rounds", "1"], "--no-questions"),
    ],
)
def test_an_invalid_flag_declaration_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str], needle: str
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [None])
    argv = [
        "run",
        "resolve",
        RUN,
        "--step",
        "brainstorm",
        "--state",
        "done",
        "--answered-by",
        "agent",
    ]
    argv += ["--emitted", f"spec={SPEC}", *flags]

    _refused(root, lambda: fr(root, argv), needle)


# --- the verdict table itself, pure ------------------------------------------


def _round(*texts: str) -> Any:
    from fr.run.telemetry import Round

    return Round(question_texts=texts)


@pytest.mark.parametrize(
    ("observed", "declared", "refusal"),
    [
        ([("q",)], None, None),
        ([("q",)], {"rounds": 1}, None),
        # The pre-gh#766 token, still accepted: a session that asked round 1
        # under the old prose is not refused by the fr it upgraded to.
        ([("Round 1 of 2: q",), ("q",)], ROUND_TWO, None),
        ([("ROUND 1 OF 2 — q",), ("q",)], ROUND_TWO, None),
        # gh#766: a round split across dialogs names each dialog's part; the
        # forecast is its own phrase, found wherever it sits in the label.
        (
            [
                (
                    "(Round 1 · questions 1–4 of 8 · a 2nd round may follow) q",
                    "(Round 1 · questions 5–8 of 8 · a 2nd round may follow) q",
                ),
                ("(Round 2 · questions 1–3 of 3) q",),
            ],
            ROUND_TWO,
            None,
        ),
        # gh#783: every question carries its own position in the round; the
        # forecast is still found on any of them.
        (
            [
                (
                    "(Round 1 · question 1 of 5 · a 2nd round may follow) q",
                    "(Round 1 · question 2 of 5 · a 2nd round may follow) q",
                    "(Round 1 · question 3 of 5 · a 2nd round may follow) q",
                    "(Round 1 · question 4 of 5 · a 2nd round may follow) q",
                    "(Round 1 · question 5 of 5 · a 2nd round may follow) q",
                ),
                ("(Round 2 · question 1 of 2) q", "(Round 2 · question 2 of 2) q"),
            ],
            ROUND_TWO,
            None,
        ),
        (
            [("(Round 1 · question 1 of 2) q", "(Round 1 · question 2 of 2) q"), ("q",)],
            ROUND_TWO,
            "not told",
        ),
        ([("(Round 1 · A 2ND ROUND MAY FOLLOW) q",), ("q",)], ROUND_TWO, None),
        # A label without the forecast never announced a design-risk round 2.
        (
            [("(Round 1 · questions 1–4 of 8) q", "(Round 1 · questions 5–8 of 8) q"), ("q",)],
            ROUND_TWO,
            "not told",
        ),
        ([("q",), ("Round 1 of 2",)], ROUND_TWO, "not told"),
        ([("q",), ("q",)], {**ROUND_TWO, "trigger": "operator-request"}, None),
        ([("q",), ("q",)], None, "declares 1"),
        ([("q",)], ROUND_TWO, "declares 2"),
        ([("Round 1 of 2",), ("q",), ("q",)], ROUND_TWO, "never a round 3"),
    ],
)
def test_the_verdict_table(
    observed: list[tuple[str, ...]], declared: dict | None, refusal: str | None
) -> None:
    from fr.record.model import QuestionRounds
    from fr.run.provenance import question_rounds_refusal

    questions = None if declared is None else QuestionRounds(**declared)
    got = question_rounds_refusal([_round(*t) for t in observed], questions)
    if refusal is None:
        assert got is None
    else:
        assert got is not None and refusal in got
        # Review p2-r1: every round-count refusal is about a gate the operator
        # answered, so none may suggest clearing it "without asking".
        assert "--no-questions" not in got


# --- answer-reopened-scope (spec 2026-11-29-batch-ci-evidence-truth R15, R16) ---

_OFFERED = (("Which store?", ("A", "B", "C")), ("How wide?", ("Narrow", "Wide")))


def _answered(
    pairs: tuple[tuple[str, str], ...] | None,
    labels: tuple[tuple[str, tuple[str, ...]], ...] | None = _OFFERED,
) -> list[Any]:
    from fr.run.telemetry import Round

    first = Round(question_texts=("Which store?", "How wide?"), answer_pairs=pairs,
                  option_labels=labels)  # fmt: skip
    return [first, _round("q")]


def _reopened(reason: str) -> Any:
    from fr.record.model import QuestionRounds

    return QuestionRounds(rounds=2, trigger="answer-reopened-scope", reason=reason)


@pytest.mark.parametrize(
    ("pairs", "reason", "refusal"),
    [
        # A free-text answer to question 2, and the reason names it.
        ((("Which store?", "A"), ("How wide?", "wide, and for every repo")), "question 2", None),
        ((("Which store?", "A"), ("How wide?", "Wide")), "question 2", "design-risk"),
        # A Claude Code multi-select is the offered labels joined by `, `.
        ((("Which store?", "A, B"), ("How wide?", "Wide")), "question 1", "no round-1 answer"),
        # OpenCode stores a several-option answer as its JSON list text.
        ((("Which store?", '["A", "B"]'), ("How wide?", "Wide")), "question 1", "free text"),
        ((("Which store?", '["A", "Z"]'), ("How wide?", "Wide")), "Question 1 reopened", None),
        # The reason names no free-text question.
        ((("Which store?", "A"), ("How wide?", "something else")), "question 1", "question 2"),
        ((("Which store?", "A"), ("How wide?", "something else")), "question 21", "question 2"),
    ],
)
def test_answer_reopened_scope_needs_a_free_text_answer_its_reason_names(
    pairs: tuple[tuple[str, str], ...], reason: str, refusal: str | None
) -> None:
    from fr.run.provenance import question_rounds_refusal

    got = question_rounds_refusal(_answered(pairs), _reopened(reason))
    if refusal is None:
        assert got is None
    else:
        assert got is not None and refusal in got


@pytest.mark.parametrize(
    ("answer", "offered"),
    [
        ("Yes, ship it, No", True),
        ("No, Yes, ship it", True),
        ("Yes, ship it", True),
        ("Yes, No", False),
        ("Yes, ship it, Maybe", False),
        ("Yes, ship it, ", False),
    ],
)
def test_a_multi_select_of_labels_holding_commas_reads_as_offered(
    answer: str, offered: bool
) -> None:
    """Review p3-r3 (a): a Claude Code multi-select is the chosen labels joined by `, `,
    and a label may itself hold `, `: the answer is covered by labels, not naively split."""
    from fr.run.provenance import _offered

    assert _offered(answer, ("Yes, ship it", "No")) is offered


@pytest.mark.parametrize("blank", ["", "   ", "\n\t"])
def test_an_empty_answer_is_not_free_text(blank: str) -> None:
    """Review p3-r3 (b): a blank answer reopened nothing."""
    from fr.run.provenance import question_rounds_refusal

    got = question_rounds_refusal(
        _answered((("Which store?", "A"), ("How wide?", blank))), _reopened("question 2")
    )
    assert got is not None and "no round-1 answer was free text" in got


def _second_call(rows: list[dict[str, Any]], free: str) -> list[dict[str, Any]]:
    """The captured question call re-asked as a SECOND call of the same round: every
    question text prefixed `Then: ` (in the call and in its answers map), and the
    first question answered with the free text `free`."""
    call, result = rows
    for q in call["message"]["content"][0]["input"]["questions"]:
        q["question"] = "Then: " + q["question"]
    answers = result["toolUseResult"]["answers"]
    renamed = {"Then: " + k: v for k, v in answers.items()}
    renamed[next(iter(renamed))] = free
    result["toolUseResult"]["answers"] = renamed
    return [call, result]


def test_the_second_calls_questions_number_on_from_the_first_call(tmp_path: Path) -> None:
    """Review p3-r4: two question calls in ONE round number their questions across the
    round, in `option_labels` order, so the second call's first question is
    `question len(first call) + 1`, and a reason naming it is accepted."""
    from fr.run.provenance import question_rounds_refusal
    from fr.run.telemetry import answered_rounds_in

    at = "2026-11-29T10:00:00.000Z"
    first = question_rows(at, tool_use_id="toolu_r1a")
    second = _second_call(question_rows(at, tool_use_id="toolu_r1b"), "neither, a new store")
    n_first = len(first[0]["message"]["content"][0]["input"]["questions"])
    session = conversation_at(
        tmp_path / "projects", [*first, text_row(at), *second, *bash_rows(at, tool_use_id="b")],
        session_id=SESSION,
    )  # fmt: skip
    start = parse_timestamp(at)
    assert start is not None

    rounds = answered_rounds_in(session, start)

    assert rounds is not None and len(rounds) == 1
    labels = rounds[0].option_labels
    assert labels is not None and len(labels) == 2 * n_first
    position = n_first + 1
    assert labels[position - 1][0].startswith("Then: ")
    pairs = dict(rounds[0].answer_pairs or ())
    assert pairs[labels[position - 1][0]] == "neither, a new store"
    two = [rounds[0], _round("q")]
    assert question_rounds_refusal(two, _reopened(f"question {position} reopened it")) is None
    refused = question_rounds_refusal(two, _reopened("question 1 reopened it"))
    assert refused is not None and f"question {position}" in refused


def test_offered_answers_only_name_the_two_other_triggers() -> None:
    from fr.run.provenance import question_rounds_refusal

    got = question_rounds_refusal(
        _answered((("Which store?", "A"), ("How wide?", "Wide"))), _reopened("question 1")
    )
    assert got is not None and "design-risk" in got and "operator-request" in got


@pytest.mark.parametrize(
    ("pairs", "labels"),
    [(None, _OFFERED), ((("Which store?", "A"),), None), (None, None)],
)
def test_unreadable_options_leave_the_trigger_claimed(
    pairs: tuple[tuple[str, str], ...] | None,
    labels: tuple[tuple[str, tuple[str, ...]], ...] | None,
) -> None:
    from fr.run.provenance import question_rounds_claimed, question_rounds_refusal

    rounds = _answered(pairs, labels)
    assert question_rounds_refusal(rounds, _reopened("no position named")) is None
    assert question_rounds_claimed(rounds, _reopened("x")) is True


def test_a_readable_reopened_scope_or_another_trigger_is_not_claimed() -> None:
    from fr.record.model import QuestionRounds
    from fr.run.provenance import question_rounds_claimed

    readable = _answered((("Which store?", "A"), ("How wide?", "free")))
    assert question_rounds_claimed(readable, _reopened("question 2")) is False
    other = QuestionRounds(**ROUND_TWO)
    assert question_rounds_claimed(_answered(None, None), other) is False


def test_the_count_mismatch_fix_names_all_three_triggers() -> None:
    from fr.run.provenance import question_rounds_refusal

    got = question_rounds_refusal([_round("q"), _round("q")], None)
    assert got is not None
    assert "design-risk|operator-request|answer-reopened-scope" in got


def test_a_claimed_round_two_says_so_in_the_spec_journal(tmp_path: Path) -> None:
    from fr.run import provenance

    queued: list[tuple[str, str]] = []
    token = provenance.GATE_DECISIONS.set([])
    try:
        provenance.record_round_two(
            tmp_path, "brainstorm", _reopened("q2 changed it"), SPEC, claimed=True
        )
        queued = [(e.id, e.body) for _p, _s, e in provenance.GATE_DECISIONS.get() or []]
    finally:
        provenance.GATE_DECISIONS.reset(token)
    assert queued == [
        (
            "gate-question-rounds-brainstorm",
            "Trigger: answer-reopened-scope — claimed (fr cannot read the offered options). "
            "q2 changed it",
        )
    ]


# --- lens l-tests-r1: answer-reopened-scope, end to end through resolve ---------

REOPENED_REASON = "question 2 reopened the review boundary"


def _reopened_transcript(tmp_path: Path, at: str, *, readable: bool) -> None:
    """Two answered rounds; round 1's second question answered with free text. With
    `readable=False` round 1's call carries no `options`, so fr cannot read them."""
    first = question_rows(at, tool_use_id="toolu_r1")
    call, result = first
    questions = call["message"]["content"][0]["input"]["questions"]
    answers = result["toolUseResult"]["answers"]
    answers[questions[1]["question"]] = "neither: review it in CI, and for every repo"
    if not readable:
        for q in questions:
            del q["options"]
    rows = [*first, *bash_rows(at, tool_use_id="toolu_b1")]
    rows += [*question_rows(at, tool_use_id="toolu_r2"), *bash_rows(at, tool_use_id="toolu_b2")]
    conversation_at(tmp_path / "projects", rows, session_id=SESSION)


def _round_two_entry(root: Path) -> Any:
    (entry,) = [
        e
        for e in parse_journal(journal_path(root, "spec", SPEC_SLUG).read_text())
        if e.id == "gate-question-rounds-brainstorm"
    ]
    return entry


def test_a_reopened_scope_round_two_resolves_by_flags_and_records_the_trigger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _reopened_transcript(tmp_path, at, readable=True)
    declared = {"rounds": 2, "trigger": "answer-reopened-scope", "reason": REOPENED_REASON}

    step = _cleared(root, _resolve_brainstorm(root, "flags", declared))

    assert step.answered_by == "operator"
    entry = _round_two_entry(root)
    assert entry.kind == "decision"
    assert "answer-reopened-scope" in entry.body and REOPENED_REASON in entry.body
    assert "claimed" not in entry.body


def test_a_reopened_scope_round_two_with_unreadable_options_resolves_as_claimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, at = _blocked(tmp_path, monkeypatch)
    _reopened_transcript(tmp_path, at, readable=False)
    declared = {"rounds": 2, "trigger": "answer-reopened-scope", "reason": REOPENED_REASON}

    _cleared(root, _resolve_brainstorm(root, "record", declared))

    entry = _round_two_entry(root)
    assert "answer-reopened-scope" in entry.body and "claimed" in entry.body
    assert REOPENED_REASON in entry.body


# --- gh#761: a STANDALONE brainstorm is interactive, one question per turn ---


def _blocked_standalone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str]:
    """`_blocked`, but the run was started by standalone fr-brainstorming
    (`--driver standalone`), which advances before its first question."""
    return _copy_blocked(tmp_path, monkeypatch, "standalone")


@pytest.mark.parametrize("path", PATHS)
def test_a_standalone_brainstorm_is_not_held_to_the_round_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    """Five questions asked one per turn, exploration between them, are five
    rounds to the transcript. fr-goal's cap would refuse them; a standalone
    run needs only that the operator answered."""
    root, at = _blocked_standalone(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [None] * 5)

    out = _resolve_brainstorm(root, path, None)()

    assert out.exit_code == 0, out.output
    record = load_run_state(root, RUN).steps["brainstorm"]
    assert record.answered_by == "operator"


@pytest.mark.parametrize("path", PATHS)
def test_a_standalone_brainstorm_still_needs_an_answered_question(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    root, at = _blocked_standalone(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [])

    _unmoved(root, _resolve_brainstorm(root, path, None), "no answered question")


def test_an_unknown_driver_is_refused(tmp_path: Path) -> None:
    from tests.integration.test_fr_goal_shape import _workspace

    root = _workspace(tmp_path, "feat/x")
    start = ["run", "start", "fr-goal", "--branch", "feat/x", "--run-id", RUN]
    out = fr(root, [*start, "--driver", "nobody"])

    assert out.exit_code == 2, out.output
    assert "standalone" in " ".join(out.output.split())
