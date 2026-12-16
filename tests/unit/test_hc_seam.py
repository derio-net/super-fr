"""The hc subprocess seam and the host rule (spec 2026-12-herdr-core-runner R2, Test Plan 1)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr_herdr import _hc
from fr_herdr.host import host_from_env

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "hc"


def _done(stdout: str = "", stderr: str = "", code: int = 0) -> Any:
    def run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        run.argv = argv  # type: ignore[attr-defined]
        if code:
            raise subprocess.CalledProcessError(code, argv, output=stdout, stderr=stderr)
        return subprocess.CompletedProcess(argv, 0, stdout, stderr)

    return run


def test_run_hc_parses_json_and_appends_json_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    run = _done((FIXTURES / "claude-ready.json").read_text())
    monkeypatch.setattr(_hc.subprocess, "run", run)
    got = _hc._run_hc(["get", "t2f"])
    assert got["status"]["state"] == "idle"
    assert run.argv == ["hc", "get", "t2f", "--json"]


def test_run_hc_puts_json_before_the_key_separator(monkeypatch: pytest.MonkeyPatch) -> None:
    """After `--` hc reads `--json` as a key to press (measured, hc 0.1.23)."""
    run = _done("{}")
    monkeypatch.setattr(_hc.subprocess, "run", run)
    _hc._run_hc(["keys", "t2f", "--", "a", "b"])
    assert run.argv == ["hc", "keys", "t2f", "--json", "--", "a", "b"]


def test_run_hc_raises_the_envelope_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    run = _done(stderr=(FIXTURES / "error-not-found.json").read_text(), code=3)
    monkeypatch.setattr(_hc.subprocess, "run", run)
    with pytest.raises(_hc.HcError) as caught:
        _hc._run_hc(["get", "nope"])
    assert caught.value.kind == "not_found"
    assert 'no terminal "frhc-nope"' in str(caught.value)


def test_run_hc_names_a_missing_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(*_a: Any, **_k: Any) -> Any:
        raise FileNotFoundError

    monkeypatch.setattr(_hc.subprocess, "run", run)
    with pytest.raises(_hc.HcError, match="hc is not on PATH"):
        _hc._run_hc(["ls"])


def test_run_hc_without_an_envelope_has_no_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_hc.subprocess, "run", _done(stderr="boom", code=1))
    with pytest.raises(_hc.HcError) as caught:
        _hc._run_hc(["ls"])
    assert caught.value.kind is None
    assert "boom" in str(caught.value)


def test_run_hc_keeps_the_envelopes_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review l-errors-r6: hc's `hint` says what to do next; it is kept, not dropped."""
    run = _done(stderr=(FIXTURES / "error-not-found.json").read_text(), code=3)
    monkeypatch.setattr(_hc.subprocess, "run", run)
    with pytest.raises(_hc.HcError) as caught:
        _hc._run_hc(["get", "nope"])
    assert caught.value.hint == "see `hc ls --all`"
    assert str(caught.value).endswith("(hint: see `hc ls --all`)")


def test_run_hc_an_envelope_without_a_hint_has_none(monkeypatch: pytest.MonkeyPatch) -> None:
    envelope = json.dumps({"error": {"kind": "finished", "message": "gone"}})
    monkeypatch.setattr(_hc.subprocess, "run", _done(stderr=envelope, code=11))
    with pytest.raises(_hc.HcError) as caught:
        _hc._run_hc(["send", "t1", "x"])
    assert caught.value.hint is None and "hint" not in str(caught.value)


def test_run_hc_a_timeout_says_inspect_before_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review l-tests-r6: a timed-out call may have acted, so it has no kind and says so."""

    def run(argv: list[str], **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(_hc.subprocess, "run", run)
    with pytest.raises(_hc.HcError) as caught:
        _hc._run_hc(["run", "--bg", "--name", "x"], timeout=5)
    assert caught.value.kind is None
    assert "hc run --bg timed out; inspect before retry" in str(caught.value)


@pytest.mark.parametrize("out", ["not json", "[1, 2]", "Warning: something\n{...}"])
def test_run_hc_output_that_is_not_a_json_object_is_an_error(
    monkeypatch: pytest.MonkeyPatch, out: str
) -> None:
    """Review t8-r2: an answer fr cannot read is an error with its own kind, never an empty
    answer a caller could read as "no terminal"."""
    monkeypatch.setattr(_hc.subprocess, "run", _done(out + "\n"))
    with pytest.raises(_hc.HcError) as caught:
        _hc._run_hc(["ls"])
    assert caught.value.kind == "unreadable"
    assert out.splitlines()[0] in str(caught.value)


def test_run_hc_empty_output_is_an_empty_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_hc.subprocess, "run", _done("  \n"))
    assert _hc._run_hc(["kill", "t1"]) == {}


@pytest.mark.parametrize(
    ("env", "host"),
    [
        ({"HERDR_ENV": "1"}, "herdr"),
        ({"HERDR_ENV": "1", "HC_TERMINAL_ID": "t9"}, "herdr"),
        ({"HC_TERMINAL_ID": "t9"}, "hc"),
        ({}, None),
        ({"HERDR_ENV": "0"}, None),
    ],
)
def test_host_from_env(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], host: str | None
) -> None:
    for key in ("HERDR_ENV", "HC_TERMINAL_ID"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert host_from_env() == host
    json.dumps(host)
