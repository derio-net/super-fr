"""omp's model bindings: `fr models` takes `provider/id` and `OmpProber` (spec
2026-12-15-omp-harness R16; Test Plan 11).

The `live` and the two local-refusal outcomes are pinned against omp 19.6.1 CAPTURES
(`tests/fixtures/omp/probe/`). The `dead` outcome could not be captured: omp refuses an
unknown model locally, before any provider call, and a provider that retired a model
was not reproducible (plan journal omp-h8). Its test therefore feeds `classify_omp` the
provider-side error phrasings the rule names and says so; a live walk owes the capture.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import fr.bindings
import pytest
from fr.bindings.probe import OmpProber, classify_omp
from fr.cli import app
from typer.testing import CliRunner

PROBES = Path(__file__).resolve().parents[1] / "fixtures" / "omp" / "probe"


def _capture(name: str) -> dict:
    return json.loads((PROBES / name).read_text())


def _classify(name: str, model: str = "anthropic/claude-haiku-4-5"):
    c = _capture(name)
    return classify_omp(c["stdout"], c["stderr"], c["exit"], model)


def test_an_answer_with_exit_zero_is_live() -> None:
    assert _classify("served-model.json").verdict == "live"


def test_omps_local_refusal_of_an_unknown_model_is_unknown_never_dead() -> None:
    got = _classify("unknown-model.json", "anthropic/claude-nonexistent-9")

    assert got.verdict == "unknown"
    assert "omp models" in got.detail


def test_omps_local_refusal_of_an_unknown_provider_is_unknown_never_dead() -> None:
    assert _classify("unknown-provider.json", "nonexistentprov/model-x").verdict == "unknown"


@pytest.mark.parametrize(
    "stderr",
    [
        'Error: 404 {"type":"error","error":{"type":"not_found_error","message":"model: p/m-1"}}',
        "Error: 404 The model `m-1` does not exist or you do not have access to it.",
        'Error: {"error":{"type":"model_not_found","message":"m-1 is no longer available"}}',
    ],
)
def test_a_provider_error_naming_the_model_unavailable_is_dead(stderr: str) -> None:
    got = classify_omp("", stderr, 1, "p/m-1")

    assert got.verdict == "dead"
    assert got.detail


def test_a_provider_error_that_does_not_name_the_model_is_unknown() -> None:
    assert classify_omp("", "Error: model other does not exist", 1, "p/m-1").verdict == "unknown"


def test_a_server_or_auth_error_is_unknown() -> None:
    assert (
        classify_omp("", "Error: 401 invalid x-api-key for p/m-1", 1, "p/m-1").verdict == "unknown"
    )
    assert classify_omp("", "Error: 529 overloaded", 1, "p/m-1").verdict == "unknown"


def test_a_listed_model_whose_probe_errors_is_not_live() -> None:
    """`omp models` lists it (the catalogue), but the call exits 1 with no answer."""
    assert classify_omp("", "Error: upstream connect error", 1, "p/m-1").verdict != "live"
    assert classify_omp("   \n", "", 0, "p/m-1").verdict != "live"


class _Run:
    def __init__(self, capture: dict | Exception) -> None:
        self.capture, self.argv, self.cwd = capture, None, None

    def __call__(self, argv: list[str], *, cwd: Path, timeout: float):
        self.argv, self.cwd = argv, cwd
        if isinstance(self.capture, Exception):
            raise self.capture
        return subprocess.CompletedProcess(
            argv, self.capture["exit"], self.capture["stdout"], self.capture["stderr"]
        )


def test_the_prober_makes_one_omp_call_with_no_session_and_no_tools() -> None:
    run = _Run(_capture("served-model.json"))

    got = OmpProber(run, clock=lambda: 5.0).probe("anthropic/claude-haiku-4-5")

    assert got.verdict == "live" and got.at == 5.0
    assert run.argv == [
        "omp", "-p", "--no-session", "--no-tools", "--model", "anthropic/claude-haiku-4-5",
        "--max-time", "60", "reply ok",
    ]  # fmt: skip
    assert run.cwd is not None


def test_a_prober_that_cannot_run_omp_says_unknown() -> None:
    assert OmpProber(_Run(FileNotFoundError())).probe("p/m").verdict == "unknown"
    timeout = subprocess.TimeoutExpired("omp", 75)
    assert OmpProber(_Run(timeout)).probe("p/m").verdict == "unknown"


def test_a_non_provider_id_is_never_spawned() -> None:
    run = _Run(_capture("served-model.json"))

    assert OmpProber(run).probe("opus").verdict == "unknown"
    assert OmpProber(run).probe("--model=x/y").verdict == "unknown"
    assert run.argv is None


def test_an_omp_catalogue_is_not_guessed() -> None:
    assert OmpProber(_Run(_capture("served-model.json"))).catalogue("anthropic") == []


def test_the_factory_returns_the_omp_prober_for_omp_only() -> None:
    assert isinstance(fr.bindings.default_prober_for("omp"), OmpProber)
    assert fr.bindings.default_prober_for("claude-code") is None


# --- fr models, fr_dispatch ---------------------------------------------------------


@pytest.fixture
def models_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FR_MODELS_CONFIG", str(tmp_path / "models.yaml"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("FR_MODELS_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _set(model: str, *extra: str):
    return CliRunner().invoke(
        app, ["models", "set", "--harness", "omp", "--tier", "hard", "--model", model, *extra]
    )


def test_fr_models_accepts_an_omp_provider_id_binding(models_home: Path) -> None:
    res = _set("anthropic/x", "--no-probe")

    assert res.exit_code == 0, res.output
    assert "anthropic/x" in res.output


def test_fr_models_refuses_an_omp_binding_that_is_not_provider_id_by_name(
    models_home: Path,
) -> None:
    res = _set("opus", "--no-probe")

    assert res.exit_code == 2
    assert "'opus'" in res.output and "provider/model" in res.output


def test_fr_models_probes_an_omp_binding_and_refuses_a_dead_one(
    models_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.bindings.probe import ProbeResult

    class Dead:
        def probe(self, model: str) -> ProbeResult:
            return ProbeResult("dead", "model: x is no longer available", None, 0.0)

        def catalogue(self, provider: str) -> list:
            return []

    monkeypatch.setattr(fr.bindings, "prober_for", lambda harness: Dead())

    res = _set("anthropic/x")

    assert res.exit_code == 2
    assert "does not serve anthropic/x" in res.output


def test_fr_dispatch_accepts_an_omp_provider_id_and_refuses_another() -> None:
    from fr_dispatch.launch import validate_model

    validate_model("omp", "anthropic/x")
    with pytest.raises(ValueError, match="provider/model"):
        validate_model("omp", "opus")


def test_p4_r5_a_local_setting_complaint_naming_the_model_is_unknown() -> None:
    line = "Error: reasoning effort is not supported for model m-1"
    assert classify_omp("", line, 1, "p/m-1").verdict == "unknown"
    assert classify_omp("", "Warning: m-1 is deprecated", 1, "p/m-1").verdict == "unknown"


def test_p4_r5_a_longer_model_name_is_not_this_model() -> None:
    line = 'Error: 404 {"error":{"type":"not_found_error","message":"model: p/claude-3-5"}}'
    assert classify_omp("", line, 1, "p/claude-3").verdict == "unknown"
    assert classify_omp("", line, 1, "p/claude-3-5").verdict == "dead"


def test_p4_r5_a_404_not_found_line_naming_the_model_is_dead() -> None:
    line = 'Error: 404 {"type":"not_found_error","message":"model: p/m-1"}'
    assert classify_omp("", line, 1, "p/m-1").verdict == "dead"


def test_p4_r5_stdout_is_never_provider_evidence() -> None:
    line = "Error: 404 not_found_error model m-1"
    assert classify_omp(line, "", 1, "p/m-1").verdict == "unknown"


def test_p4_r5_omps_local_refusal_naming_the_model_is_unknown() -> None:
    err = 'Model "p/m-1" not found (404)\n\nRun `omp models find <pattern>` to search'
    assert classify_omp("", err, 1, "p/m-1").verdict == "unknown"
