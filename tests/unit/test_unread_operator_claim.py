"""Where fr cannot read the session, an operator claim that closes or loosens
something is refused (spec 2026-12-batch-session-evidence R3, R3a; super-fr#1908;
operator decision se-unread-choice).

Closing or loosening: a resolution of a finding in any state, a decision that
narrows an issue, a lowered exit. Each is refused with exit 2, changes nothing, says
why the session cannot be read and names a way forward that needs none. Any other
decision claimed as the operator's is still recorded, with a note in its body that
fr could not verify it. A brainstorm gate's claim stays as it was.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.session_store import claude_projects
from tests.unit.transcript_sessions import asked_at

pytestmark = pytest.mark.own_artifacts

runner = CliRunner()

UNREAD: dict[str, dict[str, str | None]] = {
    "hermes": {"FR_HARNESS": "hermes"},
    "no harness": {"FR_HARNESS": None, "CLAUDECODE": None, "CLAUDE_PLUGIN_ROOT": None},
    "claude-code": {"FR_HARNESS": "claude-code", "CLAUDE_CODE_SESSION_ID": "no-such-session"},
    "opencode": {"FR_HARNESS": "opencode", "OPENCODE_SESSION_ID": "ses_nowhere"},
    "omp": {"FR_HARNESS": "omp", "PI_SESSION_ID": "no-such-omp-session", "PI_SESSION_FILE": None},
}
"""A session fr cannot read, on every harness and with none."""

NOTE = "fr could not read the session to verify it"


def _refused_unread(out, *needles: str) -> str:  # noqa: ANN001
    assert out.exit_code == 2, out.output
    flat = " ".join(out.output.split())
    assert "cannot read the operator's answer" in flat, flat
    assert "Nothing was written" in flat and "Instead," in flat, flat
    for needle in needles:
        assert needle in flat, flat
    return flat


@pytest.fixture
def _no_orphan_check(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.commands import journal_cmd

    monkeypatch.setattr(journal_cmd, "_orphan_refusal", lambda *a, **k: None)


def _plan_journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from tests.unit.test_run_leftovers_gate import _at, _repo_with

    return _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))


def _resolve(env: dict[str, str | None], state: str):  # noqa: ANN202
    argv = [
        *("journal", "resolve", "--scope", "plan", "--slug", "S", "--id", "f1"),
        *("--state", state, "--note", "the operator said so", "--answered-by", "operator"),
    ]
    if state == "deferred":
        argv += ["--tracked-by", "#7"]
    return runner.invoke(app, argv, env=env)


# --- a resolution, by the verbs ------------------------------------------------------


@pytest.mark.usefixtures("_no_orphan_check")
@pytest.mark.parametrize("harness", sorted(UNREAD))
@pytest.mark.parametrize("state", ["fixed", "refuted", "deferred", "out-of-scope"])
def test_a_resolution_as_the_operator_is_refused_where_the_session_is_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str, state: str
) -> None:
    path = _plan_journal(tmp_path, monkeypatch)
    before = path.read_text()

    way = (
        "fix the finding" if state == "out-of-scope" else "resolve it without the operator's claim"
    )
    _refused_unread(_resolve(UNREAD[harness], state), way)

    assert path.read_text() == before


@pytest.mark.usefixtures("_no_orphan_check")
def test_a_refused_fix_of_an_out_of_scope_finding_names_its_own_way_forward(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the claim that fix is an unauthorized one, so the text must not offer it."""
    _plan_journal(tmp_path, monkeypatch)
    moved = [
        *("journal", "resolve", "--scope", "plan", "--slug", "S", "--id", "f1"),
        *("--state", "out-of-scope", "--note", "another change's"),
    ]
    out = runner.invoke(app, moved, env=UNREAD["hermes"])
    assert out.exit_code == 0, out.output

    flat = _refused_unread(_resolve(UNREAD["hermes"], "fixed"), "file the fix as its own finding")

    assert "without the operator's claim" not in flat


def test_the_reason_on_hermes_fits_a_plain_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_journal_decision_tokens import _add_decision, _repo

    _repo(tmp_path, monkeypatch)
    out = _add_decision(UNREAD["hermes"], "--answered-by", "operator")
    flat = " ".join(out.output.split())
    assert (
        "recorded unverified on hermes: fr has no transcript reader for hermes's questions" in flat
    )
    assert "resolution" not in flat


@pytest.mark.usefixtures("_no_orphan_check")
@pytest.mark.parametrize("harness", sorted(UNREAD))
def test_add_resolves_as_the_operator_is_refused_where_the_session_is_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    path = _plan_journal(tmp_path, monkeypatch)
    before = path.read_text()

    out = runner.invoke(
        app,
        [
            *("journal", "add", "--scope", "plan", "--slug", "S", "--kind", "finding"),
            *("--phase", "1", "--resolves", "f1", "--state", "fixed", "--title", "fixed it"),
            *("--answered-by", "operator"),
        ],
        env=UNREAD[harness],
    )

    _refused_unread(out)
    assert path.read_text() == before


@pytest.mark.usefixtures("_no_orphan_check")
def test_a_resolution_with_a_readable_answer_is_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _plan_journal(tmp_path, monkeypatch)
    asked_at(claude_projects(), "2030-01-01T00:00:00.000Z", session_id="s-q")

    out = _resolve({"FR_HARNESS": "claude-code", "CLAUDE_CODE_SESSION_ID": "s-q"}, "fixed")

    assert out.exit_code == 0, out.output
    assert "answered_by=operator" in path.read_text()


# --- decisions, by the verb -----------------------------------------------------------


@pytest.mark.parametrize("harness", sorted(UNREAD))
def test_a_narrowing_decision_as_the_operator_is_refused_where_the_session_is_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    from tests.unit.test_journal_decision_tokens import _add_decision, _repo

    root = _repo(tmp_path, monkeypatch)

    out = _add_decision(UNREAD[harness], "--narrows", "#1", "--answered-by", "operator")

    _refused_unread(out, "without `--narrows`")
    assert not (root / f"{ARTIFACT_ROOT}/journals/specs/s.md").exists()


@pytest.mark.parametrize("harness", sorted(UNREAD))
def test_a_plain_decision_as_the_operator_is_recorded_with_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    from fr.journal.model import parse_journal

    from tests.unit.test_journal_decision_tokens import _add_decision, _journal, _repo

    root = _repo(tmp_path, monkeypatch)

    out = _add_decision(UNREAD[harness], "--answered-by", "operator")

    assert out.exit_code == 0, out.output
    assert "recorded unverified" in " ".join(out.output.split())
    (entry,) = parse_journal(_journal(root))
    assert entry.decided_by == "operator"
    assert NOTE in entry.body


# --- the same claims in a step record ------------------------------------------------


def _apply(root: Path, *items):  # noqa: ANN001, ANN202
    from fr.record import apply as engine
    from fr.record.model import StepRecord

    return engine.apply_record(
        root,
        None,
        StepRecord(journal=items),
        target=engine.RecordTarget(
            journal_scope="spec",
            journal_slug="s",
            journal_file=root / f"{ARTIFACT_ROOT}/journals/specs/s.md",
            message="m",
        ),
    )


@pytest.mark.parametrize("harness", sorted(UNREAD))
def test_a_record_that_closes_or_narrows_as_the_operator_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    from fr.record import apply as engine
    from fr.record.model import JournalItem

    from tests.unit.test_journal_decision_tokens import _journal, _repo

    root = _repo(tmp_path, monkeypatch)
    _apply(root, JournalItem(kind="finding", id="f1", title="a gap", body="b"))
    before = _journal(root)
    for key, value in UNREAD[harness].items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)

    for item in (
        JournalItem(
            kind="finding", id="f1-fixed", title="fixed", body="b", resolves="f1",
            state="fixed", answered_by="operator",
        ),
        JournalItem(
            kind="decision", id="d1", title="narrows #1", body="b", narrows=("#1",),
            answered_by="operator",
        ),
    ):  # fmt: skip
        with pytest.raises(engine.RecordRefusedError, match="cannot read the operator's answer"):
            _apply(root, item)
        assert _journal(root) == before


def test_a_retried_record_with_an_unverified_decision_is_a_no_op(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The note goes into the body, and a retry of the same record (an apply that died
    before its commit) still finds the entry already written."""
    from fr.record.model import JournalItem

    from tests.unit.test_journal_decision_tokens import _journal, _repo

    root = _repo(tmp_path, monkeypatch)
    monkeypatch.setenv("FR_HARNESS", "hermes")
    item = JournalItem(kind="decision", id="d1", title="chose x", body="b", answered_by="operator")

    _apply(root, item)
    once = _journal(root)
    _apply(root, item)

    assert _journal(root) == once and once.count(NOTE) == 1


# --- a lowered exit ------------------------------------------------------------------


@pytest.mark.parametrize("entry_id", ["exit-change-1", "exit-baseline"])
def test_a_hand_written_exit_record_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entry_id: str
) -> None:
    """`deliver` reads these ids as a checked change of the exit (review p1-r9)."""
    from fr.record import apply as engine
    from fr.record.model import JournalItem

    from tests.unit.test_journal_decision_tokens import _repo

    root = _repo(tmp_path, monkeypatch)
    body = "```yaml\nanswered_by: operator\nlowered: [run:kind]\n```"
    with pytest.raises(engine.RecordRefusedError, match="reserved"):
        _apply(root, JournalItem(kind="decision", id=entry_id, title="t", body=body))


@pytest.mark.parametrize("harness", sorted(UNREAD))
def test_lowering_the_exit_as_the_operator_is_refused_where_the_session_is_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    from fr.verification import labels as labels_mod
    from fr.verification.labels import SyncOutcome

    from tests.unit.record_support import head
    from tests.unit.test_verification_set import SPEC, _at, _no_journal, _set

    monkeypatch.setattr(labels_mod, "sync_exit_labels", lambda *a, **k: SyncOutcome(synced=True))
    root = _at(tmp_path, past_review=True)
    for key, value in UNREAD[harness].items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    before, tip = (root / SPEC).read_text(), head(root)

    out = _set(root, "--strategy", "candidate", "--answered-by", "operator")

    _refused_unread(out, "keep the exit as it is")
    assert (root / SPEC).read_text() == before and head(root) == tip and _no_journal(root)


# --- the brainstorm gate keeps its claim ------------------------------------------------


def test_a_brainstorm_gate_on_hermes_is_still_cleared_as_claimed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.model import load_run_state

    from tests.unit.record_support import RUN
    from tests.unit.test_run_question_rounds import _blocked, _resolve_brainstorm

    root, _at = _blocked(tmp_path, monkeypatch)
    monkeypatch.setenv("FR_HARNESS", "hermes")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")

    out = _resolve_brainstorm(root, "flags", None, claim="operator")()

    assert out.exit_code == 0, out.output
    assert load_run_state(root, RUN).steps["brainstorm"].answered_by == "operator"
