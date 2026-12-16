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


@pytest.mark.parametrize("flag", [[], ["--discard-drafts"], ["--discard-omp-draft"]])
def test_the_draft_acknowledgement_reaches_the_runner(env, flag):
    """R18, herdr-core R7: the runner refuses a source whose draft it cannot see unless
    `--discard-drafts` (alias `--discard-omp-draft`) is given; either fills `discard_draft`."""
    result = invoke(env, "--harness", "omp", "--model", "anthropic/x", "--reason", "omp", *flag)
    assert result.exit_code == 0, result.output
    assert env[2].request.discard_draft is bool(flag)


def test_the_request_has_no_omp_only_field():
    """herdr-core R7: `discard_omp_draft` became `discard_draft`, for every harness."""
    from dataclasses import fields

    from fr_dispatch.protocols import ReplacementRequest

    names = {f.name for f in fields(ReplacementRequest)}
    assert "discard_draft" in names and "discard_omp_draft" not in names
