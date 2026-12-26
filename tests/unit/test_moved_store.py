"""An operator's answer is never read from a moved session store (spec
2026-12-batch-session-evidence R1, R2; super-fr#1768, super-fr#2040).

`FR_TRANSCRIPT_ROOT`, `FR_OPENCODE_DB` and `FR_OMP_SESSIONS_DIR` move a harness's
session store, and any process can set them. Each caller below is given a session
that DOES hold the right answer, so only the variable refuses: with it unset, the
same command goes through. Usage, dispatches and test logs still follow the
variables (R2).
"""

from __future__ import annotations

import datetime as _dt
import os
from pathlib import Path
from typing import Any

import pytest
from fr.run import omp_store as omp
from fr.run.telemetry import (
    MOVED_STORE_ENVS,
    MovedStoreError,
    OpenCodeReader,
    Round,
    answered_rounds_since,
    operator_answered_since,
    transcript_root,
)

from tests.unit.omp_fixture import MAIN_ID, lay_out
from tests.unit.session_store import claude_projects
from tests.unit.transcript_sessions import asked_at

pytestmark = pytest.mark.own_artifacts

SINCE = "2098-01-01T00:00:00+00:00"
ANSWERED = "2099-01-01T00:00:00.000Z"

HARNESS_ENV: dict[str, dict[str, str]] = {
    "claude-code": {"FR_HARNESS": "claude-code", "CLAUDE_CODE_SESSION_ID": "s-q"},
    "opencode": {"FR_HARNESS": "opencode", "OPENCODE_SESSION_ID": "ses_run"},
    "omp": {"FR_HARNESS": "omp", "PI_SESSION_ID": MAIN_ID},
    "hermes": {"FR_HARNESS": "hermes"},
}


# --- the reader ------------------------------------------------------------------


@pytest.mark.parametrize("harness", sorted(HARNESS_ENV))
@pytest.mark.parametrize("var", MOVED_STORE_ENVS)
def test_a_set_variable_refuses_the_read_whichever_harness_runs(
    tmp_path: Path, var: str, harness: str
) -> None:
    asked_at(claude_projects(), ANSWERED, session_id="s-q")
    env = {**HARNESS_ENV[harness], var: str(tmp_path / "moved")}

    for read in (answered_rounds_since, operator_answered_since):
        with pytest.raises(MovedStoreError) as refused:
            read(env, SINCE)
        assert refused.value.variables == (var,)
        assert f"write `env -u {var} fr …`" in str(refused.value)


def test_every_set_variable_is_named(tmp_path: Path) -> None:
    env = {**HARNESS_ENV["claude-code"], **{v: str(tmp_path / v) for v in MOVED_STORE_ENVS}}
    with pytest.raises(MovedStoreError) as refused:
        answered_rounds_since(env, SINCE)
    assert refused.value.variables == MOVED_STORE_ENVS


@pytest.mark.parametrize("var", MOVED_STORE_ENVS)
def test_an_empty_variable_moves_nothing(var: str) -> None:
    asked_at(claude_projects(), ANSWERED, session_id="s-q")
    env = {**HARNESS_ENV["claude-code"], var: ""}
    assert operator_answered_since(env, SINCE) is True


def test_a_session_id_is_no_path_and_no_pattern() -> None:
    asked_at(claude_projects(), ANSWERED, session_id="s-q")
    outside = asked_at(Path.home().parent / "evil", ANSWERED, session_id="s-q")
    climbing = os.path.relpath(outside.with_suffix(""), claude_projects() / "any")
    for session in (climbing, "s-*"):
        env = {"FR_HARNESS": "claude-code", "CLAUDE_CODE_SESSION_ID": session}
        assert operator_answered_since(env, SINCE) is None, session


def _all_moved(tmp_path: Path) -> dict[str, str]:
    return {v: str(tmp_path / "moved" / v) for v in MOVED_STORE_ENVS}


def test_a_store_argument_is_read_on_claude_code_with_every_variable_set(tmp_path: Path) -> None:
    store = tmp_path / "elsewhere"
    asked_at(store, ANSWERED, session_id="s-q")
    env = {**HARNESS_ENV["claude-code"], **_all_moved(tmp_path)}
    assert answered_rounds_since(env, SINCE, store=store)
    assert operator_answered_since(env, SINCE, store=store) is True


def test_a_store_argument_is_read_on_omp_with_every_variable_set(tmp_path: Path) -> None:
    from tests.unit.test_run_observed_omp_ask import GATE, _captured, _with

    layout = lay_out(tmp_path, edit_main=_with(_captured()))
    env = {**layout.env(), **_all_moved(tmp_path)}
    assert answered_rounds_since(env, GATE, store=layout.root)


def test_a_store_argument_is_read_from_an_omp_subagent_up_to_the_main_session(
    tmp_path: Path,
) -> None:
    from tests.unit.omp_fixture import SUB_ID
    from tests.unit.test_run_observed_omp_ask import GATE, _captured, _with

    layout = lay_out(tmp_path, edit_main=_with(_captured()))
    env = {**layout.env(SUB_ID, PI_SESSION_FILE=str(layout.sub)), **_all_moved(tmp_path)}
    assert answered_rounds_since(env, GATE, store=layout.root)


def test_a_store_argument_is_read_on_opencode_with_every_variable_set(tmp_path: Path) -> None:
    from tests.unit.opencode_fixture import opencode_env, shifted

    db = shifted(tmp_path, _dt.datetime(2099, 1, 1, tzinfo=_dt.UTC))
    env = {
        **{k: v for k, v in opencode_env(db).items() if v is not None},
        **_all_moved(tmp_path),
    }
    assert answered_rounds_since(env, SINCE, store=db)


def test_with_home_sandboxed_every_default_store_lies_under_it(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """No test reads the operator's real stores: the suite sets none of the variables,
    and the harnesses' own places lie under the test's sandboxed `HOME`."""
    home = Path.home()
    assert home.is_relative_to(tmp_path_factory.getbasetemp())
    assert not any(os.environ.get(v) for v in (*MOVED_STORE_ENVS, "XDG_DATA_HOME"))
    for store in (
        transcript_root(os.environ),
        OpenCodeReader().database(os.environ),
        omp.sessions_dir(os.environ),
    ):
        assert store.is_relative_to(home), store


def test_usage_dispatches_and_logs_still_follow_the_variables(tmp_path: Path) -> None:
    """R2: only the answer check refuses; every other read follows the variables."""
    from fr.run.observed import observed_session

    store = tmp_path / "moved-projects"
    asked_at(store, ANSWERED, session_id="s-q")
    env = {**HARNESS_ENV["claude-code"], "FR_TRANSCRIPT_ROOT": str(store)}
    assert transcript_root(env) == store
    assert observed_session(env) is not None
    db = tmp_path / "moved.db"
    assert OpenCodeReader().database({"FR_OPENCODE_DB": str(db)}) == db
    assert omp.sessions_dir({"FR_OMP_SESSIONS_DIR": str(tmp_path)}) == tmp_path


# --- a stub view: a session that holds exactly the answer a caller needs ----------


class _View:
    def __init__(self, rounds: list[Round]) -> None:
        self._rounds = rounds

    def answered_rounds(self, start: object) -> list[Round]:
        return self._rounds


def _answering(monkeypatch: pytest.MonkeyPatch, question: str, answer: str) -> None:
    """Every session read holds one answered round: `answer` to `question`."""
    rounds = [
        Round(
            question_texts=(question,),
            answer_texts=(answer,),
            answer_pairs=((question, answer),),
        )
    ]
    monkeypatch.setattr(
        "fr.run.observed.observed_session", lambda env, session=None, store=None: _View(rounds)
    )


# --- the brainstorm gate ------------------------------------------------------


@pytest.mark.parametrize("var", MOVED_STORE_ENVS)
@pytest.mark.parametrize("path", ["record", "flags"])
def test_the_brainstorm_gate_refuses_a_moved_store_and_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str, var: str
) -> None:
    from tests.unit.test_run_question_rounds import _blocked as blocked
    from tests.unit.test_run_question_rounds import (
        _cleared,
        _refused,
        _resolve_brainstorm,
        _transcript,
    )

    root, at = blocked(tmp_path, monkeypatch)
    _transcript(tmp_path, at, [None])
    monkeypatch.setenv(var, str(tmp_path / "moved"))

    _refused(root, _resolve_brainstorm(root, path, None), var, f"env -u {var} fr")

    monkeypatch.delenv(var)
    assert _cleared(root, _resolve_brainstorm(root, path, None)).answered_by == "operator"


@pytest.mark.parametrize("path", ["record", "flags"])
def test_no_questions_clears_the_gate_with_every_variable_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    import yaml
    from fr.artifacts.paths import ARTIFACT_ROOT

    from tests.unit.record_support import RUN, fr
    from tests.unit.test_run_question_rounds import SPEC
    from tests.unit.test_run_question_rounds import _blocked as blocked

    root, _at = blocked(tmp_path, monkeypatch)
    for key, value in _all_moved(tmp_path).items():
        monkeypatch.setenv(key, value)
    reason = "every decision was in the brief"
    if path == "record":
        rec = root / ARTIFACT_ROOT / "runs" / f"{RUN}.records" / "brainstorm.yaml"
        rec.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "run": RUN,
            "step": "brainstorm",
            "outcome": "done",
            "emitted": {"spec": SPEC},
            "no_questions": True,
            "reason": reason,
        }
        rec.write_text(yaml.safe_dump(data, sort_keys=False))
        argv = ["run", "resolve", RUN, "--step", "brainstorm", "--record", str(rec)]
    else:
        argv = ["run", "resolve", RUN, "--step", "brainstorm", "--state", "done"]
        argv += ["--emitted", f"spec={SPEC}", "--no-questions", "--reason", reason]

    out = fr(root, argv)

    assert out.exit_code == 0, out.output
    from fr.run.model import load_run_state

    assert load_run_state(root, RUN).steps["brainstorm"].answered_by == "agent"


def test_the_degradation_notice_says_the_resolve_will_refuse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.run.provenance import gate_degradation_notice

    monkeypatch.setenv("FR_HARNESS", "claude-code")
    monkeypatch.setenv("FR_OMP_SESSIONS_DIR", str(tmp_path))
    notice = gate_degradation_notice()
    assert notice is not None
    flat = " ".join(notice.split())
    assert "FR_OMP_SESSIONS_DIR moves" in flat and "will refuse" in flat
    assert "--no-questions" in flat
    monkeypatch.setenv("FR_OPENCODE_DB", str(tmp_path / "db"))
    notice = gate_degradation_notice() or ""
    assert "FR_OPENCODE_DB and FR_OMP_SESSIONS_DIR move " in notice
    assert "`env -u FR_OPENCODE_DB -u FR_OMP_SESSIONS_DIR fr …`" in notice


# --- journal claims ----------------------------------------------------------


@pytest.mark.parametrize("var", MOVED_STORE_ENVS)
def test_a_journal_resolve_as_the_operator_refuses_a_moved_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, var: str
) -> None:
    from fr.commands import journal_cmd

    from tests.unit.test_run_leftovers_gate import _at, _out_with_operator, _repo_with

    monkeypatch.setattr(journal_cmd, "_orphan_refusal", lambda *a, **k: None)
    path = _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))
    asked_at(claude_projects(), "2030-01-01T00:00:00.000Z", session_id="s-q")
    env = {**HARNESS_ENV["claude-code"], var: str(tmp_path / "moved")}
    before = path.read_text()

    res = _out_with_operator(env)

    assert res.exit_code == 2, res.output
    flat = " ".join(res.output.split())
    assert var in flat and f"env -u {var} fr" in flat
    assert path.read_text() == before
    assert _out_with_operator(HARNESS_ENV["claude-code"]).exit_code == 0


@pytest.mark.parametrize("var", MOVED_STORE_ENVS)
def test_a_journal_decision_as_the_operator_refuses_a_moved_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, var: str
) -> None:
    from tests.unit.test_journal_decision_tokens import _add_decision, _journal, _repo

    root = _repo(tmp_path, monkeypatch)
    asked_at(claude_projects(), ANSWERED, session_id="s-q")
    env = {**HARNESS_ENV["claude-code"], var: str(tmp_path / "moved")}

    res = _add_decision(env, "--answered-by", "operator")

    assert res.exit_code == 2, res.output
    assert var in " ".join(res.output.split())
    assert not (root / _journal_rel()).exists()
    assert _add_decision(HARNESS_ENV["claude-code"], "--answered-by", "operator").exit_code == 0
    assert "decided_by=operator" in _journal(root)


def _journal_rel() -> str:
    from fr.artifacts.paths import ARTIFACT_ROOT

    return f"{ARTIFACT_ROOT}/journals/specs/s.md"


# --- a push or PR approval ------------------------------------------------------


@pytest.mark.parametrize("var", MOVED_STORE_ENVS)
def test_a_push_approval_refuses_a_moved_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, var: str
) -> None:
    from fr.git_policy import ask

    git_dir = tmp_path / "git"
    kwargs: dict[str, Any] = {
        "kind": "push",
        "branch": "feat/x",
        "head": "a" * 40,
        "journal": ask.ApprovalJournal(scope="run", slug="r1"),
        "git_dir": git_dir,
        "still_current": True,
        "binding": "payload-1",
        "targets": ("origin feat/x",),
    }
    with pytest.raises(ask.AskRefusedError):
        ask.require_approval(tmp_path, env={}, **kwargs)  # prints the request
    request = ask.stored(git_dir, "push", "feat/x")
    assert request is not None
    _answering(monkeypatch, f"May fr push? {request.id}", ask.approval_label(request.id))

    with pytest.raises(ask.AskRefusedError) as refused:
        ask.require_approval(tmp_path, env={var: str(tmp_path / "moved")}, **kwargs)
    assert var in str(refused.value) and f"env -u {var} fr" in str(refused.value)
    assert not list((git_dir / "fr" / "decisions").rglob("*.json"))

    assert ask.require_approval(tmp_path, env={}, **kwargs).id == request.id


# --- the grow-or-hand-off choice ---------------------------------------------------


@pytest.mark.parametrize("title", ["Grow", "Hand off"])
def test_a_recorded_choice_refuses_a_moved_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, title: str
) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now, journal_path
    from fr.run.leftovers import Ask, decide
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import snapshot
    from tests.unit.test_run_leftovers_phase import (
        SPEC_SLUG,
        _big_change,
        _commit,
        _leftovers_run,
        _state,
    )

    root = _leftovers_run(tmp_path, estimate=1)
    _big_change(root)
    asked = decide(root, _state(root), kind="phase")
    assert isinstance(asked, Ask)
    rid = asked.request_id
    append_journal_entry(
        journal_path(root, "spec", SPEC_SLUG),
        SPEC_SLUG,
        JournalEntry(
            kind="decision", scope="spec", id=rid, created=journal_now(), title=title,
            decided_by="operator",
        ),
    )  # fmt: skip
    _commit(root, "decision")
    _answering(monkeypatch, asked.question, f"{title} {rid}")
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "moved"))
    before = snapshot(root)

    with pytest.raises(RunRefusal) as refused:
        decide(root, _state(root), kind="phase")

    text = " ".join(" ".join(s.text for s in refused.value.lines).split())
    assert "FR_TRANSCRIPT_ROOT" in text and "env -u FR_TRANSCRIPT_ROOT fr" in text
    assert snapshot(root) == before
    monkeypatch.delenv("FR_TRANSCRIPT_ROOT")
    assert not isinstance(decide(root, _state(root), kind="phase"), Ask)


# --- a lowered exit ---------------------------------------------------------------


@pytest.mark.parametrize("var", MOVED_STORE_ENVS)
def test_lowering_the_exit_refuses_a_moved_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, var: str
) -> None:
    from fr.verification import labels as labels_mod
    from fr.verification.labels import SyncOutcome

    from tests.unit.record_support import head
    from tests.unit.test_verification_set import SPEC, _at, _decisions, _no_journal, _set

    monkeypatch.setattr(labels_mod, "sync_exit_labels", lambda *a, **k: SyncOutcome(synced=True))
    root = _at(tmp_path, past_review=True)
    _answering(monkeypatch, "Lower the exit to candidate?", "yes")
    monkeypatch.setenv(var, str(tmp_path / "moved"))
    before, tip = (root / SPEC).read_text(), head(root)

    out = _set(root, "--strategy", "candidate", "--answered-by", "operator")

    assert out.exit_code == 2, out.output
    flat = " ".join(out.output.split())
    assert var in flat and f"env -u {var} fr" in flat
    assert (root / SPEC).read_text() == before and head(root) == tip and _no_journal(root)
    monkeypatch.delenv(var)
    assert _set(root, "--strategy", "candidate", "--answered-by", "operator").exit_code == 0
    assert len(_decisions(root)) == 1
