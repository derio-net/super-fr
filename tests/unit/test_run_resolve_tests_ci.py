"""`tests: ci` in `fr run resolve` — spec 2026-10-07-cloud-triage R22, §I.

The token is recognised BEFORE the phase-log branch (which would read `ci` as
a log path). `fr.run.ci_evidence.verify_ci` is replaced here — its own rules
are `test_run_ci_evidence.py`'s — so these tests pin only the routing: a `done`
resolve records the witness, a pending gate exits 75 with the cursor
byte-identical, a refusal exits 2, a `failed` resolve records the bare claim
without asking the forge, and `tests: reuse` accepts a ci witness afterwards.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.record.model import RECORD_SCHEMA_VERSION
from fr.run import ci_evidence
from fr.run.ci_evidence import CI_PENDING_EXIT, CiEvidenceRefused, CiPending
from fr.run.code_tree import code_tree

from tests.unit.test_run_cli import _invoke, _squash
from tests.unit.test_run_evidence_separate_context import _deliver, _review
from tests.unit.test_run_suite_reuse import (
    _CODE,
    _FAILED_CODE,
    _at_code,
    _at_deliver_after,
    _code_evidence,
    _commit_all,
    _deliver_evidence,
)

CI_SHA = "a" * 40
BASE_SHA = "b" * 40


def _witness(repo: Path) -> str:
    return f"ci:{CI_SHA}+{BASE_SHA};tree={code_tree(repo)}"


@pytest.fixture
def green(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """`verify_ci` answering a green witness for HEAD's tree; records its calls."""
    calls: list[Path] = []

    def fake(repo_root: Path, client: object = None) -> str:
        calls.append(repo_root)
        return _witness(repo_root)

    monkeypatch.setattr(ci_evidence, "verify_ci", fake)
    return calls


def _raising(monkeypatch: pytest.MonkeyPatch, exc: Exception) -> None:
    def fake(repo_root: Path, client: object = None) -> str:
        raise exc

    monkeypatch.setattr(ci_evidence, "verify_ci", fake)


def _cursor(repo: Path) -> bytes:
    return (repo / ARTIFACT_ROOT / "runs" / "r1.yaml").read_bytes()


def test_a_done_phase_records_the_ci_witness(tmp_path: Path, green: list[Path]) -> None:
    repo, shipped, _ = _at_code(tmp_path)

    result = _invoke(repo, shipped, [*_CODE, "--agent", "impl-1", "--evidence", "tests=ci"])

    assert result.exit_code == 0, result.output
    assert _code_evidence(repo)["tests"] == _witness(repo)
    assert len(green) == 1


def test_a_phase_record_may_say_tests_ci(tmp_path: Path, green: list[Path]) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    record = repo / ARTIFACT_ROOT / "runs" / "r1.records" / "code__phase-1.yaml"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(
        json.dumps(
            {
                "schema_version": RECORD_SCHEMA_VERSION,
                "run": "r1",
                "step": "code",
                "item": "phase/1",
                "outcome": "done",
                "evidence": {"tests": "ci"},
            }
        )
    )
    argv = ["run", "resolve", "r1", "--step", "code", "--item", "phase/1"]

    result = _invoke(repo, shipped, [*argv, "--record", str(record), "--no-advance"])

    assert result.exit_code == 0, result.output
    assert _code_evidence(repo)["tests"] == _witness(repo)


def _to_deliver(repo: Path, shipped: Path) -> None:
    assert _invoke(repo, shipped, ["run", "advance", "r1"]).exit_code == 0
    review = _review(repo, shipped, None, "s-c", "review=rev-p1", "reviewer=r-9")
    assert review.exit_code == 0, review.output
    assert _invoke(repo, shipped, ["run", "advance", "r1"]).exit_code == 0


def test_deliver_may_say_tests_ci(tmp_path: Path, green: list[Path]) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    assert _invoke(repo, shipped, [*_CODE, "--agent", "impl-1"]).exit_code == 0
    _to_deliver(repo, shipped)

    result = _deliver(repo, shipped, None, "s-c", "tests=ci")

    assert result.exit_code == 0, result.output
    assert _deliver_evidence(repo)["tests"] == _witness(repo)


def test_reuse_accepts_a_ci_witness_on_an_unchanged_tree(tmp_path: Path, green: list[Path]) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    code = [*_CODE, "--agent", "impl-1", "--evidence", "tests=ci"]
    assert _invoke(repo, shipped, code).exit_code == 0
    witness = _code_evidence(repo)["tests"]
    _to_deliver(repo, shipped)

    result = _deliver(repo, shipped, None, "s-c", "tests=reuse")

    assert result.exit_code == 0, result.output
    assert _deliver_evidence(repo)["tests"] == f"reused:phase/1/code:{witness}"


def test_a_pending_gate_exits_75_and_leaves_the_cursor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    _raising(monkeypatch, CiPending(CI_SHA))
    before = _cursor(repo)

    result = _invoke(repo, shipped, [*_CODE, "--agent", "impl-1", "--evidence", "tests=ci"])

    assert result.exit_code == CI_PENDING_EXIT == 75, result.output
    assert "resolve again when CI finishes" in _squash(result.output)
    assert _cursor(repo) == before


def test_a_pending_gate_through_a_record_restores_every_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    _raising(monkeypatch, CiPending(CI_SHA))
    record = repo / ARTIFACT_ROOT / "runs" / "r1.records" / "code__phase-1.yaml"
    record.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "schema_version": RECORD_SCHEMA_VERSION,
        "run": "r1",
        "step": "code",
        "item": "phase/1",
        "outcome": "done",
        "ticks": [],
        "evidence": {"tests": "ci"},
    }
    record.write_text(json.dumps(body))
    before = _cursor(repo)
    argv = ["run", "resolve", "r1", "--step", "code", "--item", "phase/1"]

    result = _invoke(repo, shipped, [*argv, "--record", str(record), "--no-advance"])

    assert result.exit_code == 75, result.output
    assert _cursor(repo) == before
    assert json.loads(record.read_text()) == body


def test_a_refused_ci_claim_exits_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    _raising(monkeypatch, CiEvidenceRefused("tests: ci — gate check ci-ok failure (u)"))
    before = _cursor(repo)

    result = _invoke(repo, shipped, [*_CODE, "--agent", "impl-1", "--evidence", "tests=ci"])

    assert result.exit_code == 2, result.output
    assert "ci-ok failure" in _squash(result.output)
    assert _cursor(repo) == before


def test_a_failed_resolve_records_the_bare_claim_without_the_forge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    _raising(monkeypatch, AssertionError("a failed resolve must not read CI"))

    result = _invoke(repo, shipped, [*_FAILED_CODE, "--agent", "impl-1", "--evidence", "tests=ci"])

    assert result.exit_code == 0, result.output
    assert _code_evidence(repo)["tests"] == "ci"


def test_a_local_log_is_still_accepted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo, shipped, _ = _at_code(tmp_path)
    _raising(monkeypatch, AssertionError("a log never reads CI"))
    log = tmp_path / "suite.log"
    log.write_text("4051 passed in 1.00s\n")

    result = _invoke(
        repo, shipped, [*_FAILED_CODE, "--agent", "impl-1", "--evidence", f"tests={log}"]
    )

    assert result.exit_code == 0, result.output
    assert _code_evidence(repo)["tests"].startswith("suite.log@")


# --- p2-r8: the PR body and the missing-evidence hint -------------------------


def _with_deliver_tests(repo: Path, witness: str):
    from fr.run import units as _units
    from fr.run.model import load_run_state

    state = load_run_state(repo, "r1")
    return state.model_copy(
        update={
            "steps": {
                **state.steps,
                "deliver": _units.with_evidence(
                    state.steps["deliver"], "step/deliver", {"tests": witness}
                ),
            }
        }
    )


def _declare_gates(repo: Path) -> None:
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "ci.yaml").write_text("gate_checks: [ci-ok]\n")
    _commit_all(repo, "gates")


def test_the_pr_body_renders_a_ci_witness_as_ci_not_a_local_run(tmp_path: Path) -> None:
    from fr.record.pr_body import render_pr_body

    repo, _ = _at_deliver_after(tmp_path)
    _declare_gates(repo)

    body = render_pr_body(repo, _with_deliver_tests(repo, _witness(repo)))

    assert f"CI (`ci-ok`) green on `{CI_SHA}` merged with `{BASE_SHA}`" in body
    assert "Full suite run at delivery" not in body


@pytest.mark.parametrize("proof", ["", ";proof=" + "a" * 64])
def test_the_pr_body_renders_a_reused_ci_witness_as_ci(tmp_path: Path, proof: str) -> None:
    from fr.record.pr_body import render_pr_body

    repo, _ = _at_deliver_after(tmp_path)
    _declare_gates(repo)
    witness = f"reused:phase/1/code:ci:{CI_SHA}+unknown{proof};tree={code_tree(repo)}"

    body = render_pr_body(repo, _with_deliver_tests(repo, witness))

    assert f"CI (`ci-ok`) green on `{CI_SHA}` merged with `unknown`" in body
    assert ";proof=" not in body
    assert "reused from `phase/1/code`" in body
    assert "Full suite" not in body


def test_the_missing_tests_hint_offers_ci_where_a_ci_is_configured(tmp_path: Path) -> None:
    # CI belongs to the reviewed product before the delivery ticket is issued.
    repo, shipped, _ = _at_code(tmp_path)
    (repo / ".github" / "workflows").mkdir(parents=True)
    (repo / ".github" / "workflows" / "ci.yml").write_text("on: pull_request\n")
    _commit_all(repo, "ci")
    assert _invoke(repo, shipped, [*_CODE, "--agent", "impl-1"]).exit_code == 0
    _to_deliver(repo, shipped)

    result = _deliver(repo, shipped, None, "s-c")

    assert result.exit_code == 2, result.output
    out = _squash(result.output)
    assert "--evidence tests=<path-to-log>" in out and "tests=ci" in out


def test_the_missing_tests_hint_offers_no_ci_without_one(tmp_path: Path) -> None:
    repo, shipped = _at_deliver_after(tmp_path)
    assert not (repo / ".github" / "workflows").exists()

    result = _deliver(repo, shipped, None, "s-c")

    assert result.exit_code == 2, result.output
    assert "tests=ci" not in _squash(result.output)


# --- gh#1395: a failed forge read is retryable, never a traceback ----------------


@pytest.mark.parametrize(
    "stderr", ["read: operation timed out", "unexpected EOF", "HTTP 502: Bad Gateway"]
)
def test_a_failed_forge_read_exits_75_naming_it_and_applies_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stderr: str
) -> None:
    from fr.gh import GhError

    repo, shipped, _ = _at_code(tmp_path)
    _raising(monkeypatch, GhError(f"gh api failed: {stderr}", stderr=stderr, returncode=1))
    before = _cursor(repo)

    result = _invoke(repo, shipped, [*_CODE, "--agent", "impl-1", "--evidence", "tests=ci"])

    out = _squash(result.output)
    assert result.exit_code == CI_PENDING_EXIT, result.output
    assert result.exception is None or isinstance(result.exception, SystemExit), result.exception
    assert "Traceback" not in result.output
    assert stderr in out
    assert "Nothing was recorded" in out
    assert _cursor(repo) == before


def test_a_host_trust_refusal_is_no_retry_and_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A refused host never starts answering on a retry, so it is a refusal."""
    from fr.gh import GhHostRefusedError

    repo, shipped, _ = _at_code(tmp_path)
    _raising(monkeypatch, GhHostRefusedError("host git.example.invalid is not trusted"))
    before = _cursor(repo)

    result = _invoke(repo, shipped, [*_CODE, "--agent", "impl-1", "--evidence", "tests=ci"])

    assert result.exit_code == 2, result.output
    assert "not trusted" in _squash(result.output)
    assert _cursor(repo) == before
