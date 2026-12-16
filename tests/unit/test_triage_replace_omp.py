"""`fr triage batch replace` and `--recover` accept omp and reach the runner (spec
2026-12-15-omp-harness R18). The runner is faked; `test_herdr_omp.py` covers fr_herdr."""

import pytest

from tests.unit.test_triage_batch_replace import env as replacement_env
from tests.unit.test_triage_batch_replace import invoke


@pytest.fixture
def env(tmp_path, monkeypatch):
    return replacement_env.__wrapped__(tmp_path, monkeypatch)


def test_replace_onto_omp_reaches_the_runner(env):
    result = invoke(env, "--harness", "omp", "--model", "anthropic/x", "--reason", "omp")
    assert result.exit_code == 0, result.output
    request = env[2].request
    assert (request.harness, request.model, request.recover) == ("omp", "anthropic/x", False)


def test_recover_on_omp_reaches_the_runner(env):
    result = invoke(
        env, "--recover", "--harness", "omp", "--model", "anthropic/x", "--reason", "closed"
    )
    assert result.exit_code == 0, result.output
    assert env[2].request.recover and env[2].request.harness == "omp"


def test_an_unqualified_omp_model_is_refused(env):
    result = invoke(env, "--harness", "omp", "--model", "haiku", "--reason", "omp", "--yes")
    assert result.exit_code == 2, result.output
    assert "execute" not in env[3].calls


@pytest.mark.parametrize("ack", [False, True])
def test_the_draft_acknowledgement_reaches_the_runner(env, ack):
    """R18: the runner refuses an omp source unless `--discard-omp-draft` is given."""
    flag = ["--discard-omp-draft"] if ack else []
    result = invoke(env, "--harness", "omp", "--model", "anthropic/x", "--reason", "omp", *flag)
    assert result.exit_code == 0, result.output
    assert env[2].request.discard_omp_draft is ack
