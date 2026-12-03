# ruff: noqa: F811 - the `sleeps` fixture imported from the sibling test module
"""State a newer fr wrote (spec 2026-11-30-batch-driver-resilience R4-R6)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import typer
import yaml
from fr.commands import triage_batch_cmd
from fr.commands.triage_drive_loop import LoopEnd
from fr.triage.code_identity import CodeIdentity
from fr.triage.drive_errors import (
    DriverRefusal,
    TransientPassFailure,
    classify,
    fail_exit,
    newer_schema,
)
from fr.triage.errors import NewerStateSchema, TriageError
from fr.triage.model import (
    FACTS_READS,
    JUDGEMENTS_READS,
    JUDGEMENTS_SCHEMA,
    load_facts,
    load_judgements,
)
from fr.triage.wave_driver_ports import RestartCause
from fr.triage.wave_driver_reach import ForgeReadError

from tests.unit.test_triage_drive_pass_boundary import StubDriver, _script, sleeps  # noqa: F401


def _newer(tmp_path: Path) -> NewerStateSchema:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({"schema": JUDGEMENTS_SCHEMA + 1}))
    with pytest.raises(NewerStateSchema) as caught:
        load_judgements(path)
    return caught.value


def test_a_newer_integer_schema_raises_newer_state_schema(tmp_path: Path) -> None:
    exc = _newer(tmp_path)
    assert isinstance(exc, TriageError)
    assert exc.path == tmp_path / "judgements.yaml"
    assert exc.found == JUDGEMENTS_SCHEMA + 1
    assert exc.reads_max == max(JUDGEMENTS_READS)
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps({"schema": max(FACTS_READS) + 1}))
    with pytest.raises(NewerStateSchema) as caught:
        load_facts(facts)
    assert caught.value.found == max(FACTS_READS) + 1
    assert caught.value.reads_max == max(FACTS_READS)


@pytest.mark.parametrize("value", [0, "15", True])
def test_an_older_or_non_integer_schema_keeps_the_old_error(tmp_path: Path, value: object) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({"schema": value}))
    with pytest.raises(TriageError) as caught:
        load_judgements(path)
    assert not isinstance(caught.value, NewerStateSchema)


def test_classify_finds_it_through_a_forge_read_wrap(tmp_path: Path) -> None:
    found = _newer(tmp_path)
    try:
        raise ForgeReadError(str(found), code=2) from found
    except ForgeReadError as wrapped:
        failure = classify(TransientPassFailure("forge-read", str(wrapped), original=wrapped))
    assert isinstance(failure, DriverRefusal)
    assert failure.cause == "state:newer-schema"
    assert failure.original is found
    assert str(found.found) in failure.resume


def test_classify_finds_it_behind_a_fail_exit(tmp_path: Path) -> None:
    found = _newer(tmp_path)
    try:
        try:
            raise found
        except NewerStateSchema as exc:
            raise fail_exit(str(exc)) from None
    except typer.Exit as out:
        assert out.__context__ is found
        failure = classify(out)
    assert isinstance(failure, DriverRefusal)
    assert failure.cause == "state:newer-schema"
    assert failure.original is found


def test_newer_schema_walk_survives_a_cycle(tmp_path: Path) -> None:
    a, b = RuntimeError("a"), RuntimeError("b")
    a.__cause__, b.__cause__ = b, a
    assert newer_schema(a) is None
    found = _newer(tmp_path)
    a.__context__ = found
    assert newer_schema(a) is found


# ---------------------------------------------------------- the loop (R5)


class _Loop(StubDriver):
    def __init__(self, target: Path, installed: CodeIdentity | None) -> None:
        super().__init__(target)
        self.start_code = CodeIdentity("1.0.0", "/x", "a")
        self.ports = SimpleNamespace(installed_code=lambda: installed)


def _hits_newer_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[int]:
    found = _newer(tmp_path)
    try:
        raise ForgeReadError(str(found), code=2) from found
    except ForgeReadError as wrapped:
        return _script(monkeypatch, wrapped)


def test_a_looping_pass_whose_collect_hits_newer_state_restarts_when_new_code_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleeps: list[float]
) -> None:
    calls = _hits_newer_state(monkeypatch, tmp_path)
    driver = _Loop(tmp_path, CodeIdentity("2.0.0", "/x", "b"))
    assert triage_batch_cmd._host_loop(driver, once=False, interval=60) == LoopEnd(
        0, RestartCause("newer-state", "fr 2.0.0")
    )
    assert len(calls) == 1
    assert sleeps == []


def test_without_new_code_it_stops_as_a_refusal_naming_the_upgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleeps: list[float],
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    calls = _hits_newer_state(monkeypatch, tmp_path)
    driver = _Loop(tmp_path, CodeIdentity("1.0.0", "/x", "a"))
    assert triage_batch_cmd._host_loop(driver, once=False, interval=60) == LoopEnd(2)
    assert len(calls) == 1
    err = capsys.readouterr().err
    assert "judgements.yaml" in err
    assert f"schema {JUDGEMENTS_SCHEMA + 1}" in err
    assert f"install an fr that reads schema {JUDGEMENTS_SCHEMA + 1}" in err


def test_a_single_pass_returns_the_refusal_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleeps: list[float]
) -> None:
    _hits_newer_state(monkeypatch, tmp_path)
    driver = _Loop(tmp_path, CodeIdentity("2.0.0", "/x", "b"))
    assert triage_batch_cmd._host_loop(driver, once=True, interval=60) == LoopEnd(2)


# ------------------------------------------------------------ review fixes (phase 1)


def test_the_walk_skips_an_original_that_is_no_exception(tmp_path: Path) -> None:
    """p1-r3: an `original` attribute holding something else is never walked."""
    exc = RuntimeError("x")
    exc.original = "not an exception"  # type: ignore[attr-defined]
    assert newer_schema(exc) is None
    exc.__context__ = _newer(tmp_path)
    assert newer_schema(exc) is exc.__context__
    assert classify(exc).cause == "state:newer-schema"


def test_a_fail_exit_wrapping_it_is_already_said(tmp_path: Path) -> None:
    """p1-r4: a `fail` already printed its text, so the refusal is `said`."""
    found = _newer(tmp_path)
    try:
        try:
            raise found
        except NewerStateSchema as exc:
            raise fail_exit(str(exc)) from None
    except typer.Exit as out:
        failure = classify(out)
    assert isinstance(failure, DriverRefusal) and failure.said
    try:
        raise ForgeReadError(str(found), code=2) from found
    except ForgeReadError as wrapped:
        assert not classify(wrapped).said


def test_a_newer_state_forge_read_is_no_rate_limit_even_with_the_budget_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleeps: list[float]
) -> None:
    """p1-r5: a paced loop whose budget reads exhausted still stops (or restarts) on the
    first newer-state pass, never waiting out a rate limit and passing again."""
    calls = _hits_newer_state(monkeypatch, tmp_path)
    driver = _Loop(tmp_path, CodeIdentity("1.0.0", "/x", "a"))
    driver.yes = True
    waited: list[object] = []

    class Exhausted:
        def before_pass(self) -> object:
            return SimpleNamespace(kind="pass", essential=False, until=None)

        def limited(self, text: str = "") -> bool:
            return True

        def rate_limited(self) -> object:
            waited.append(1)
            return SimpleNamespace(kind="wait", until=None)

        def line(self, pace: object) -> str:
            return "budget"

        def clean(self) -> None: ...

    assert triage_batch_cmd._host_loop(
        driver,
        once=False,
        interval=60,
        pacer=Exhausted(),  # type: ignore[arg-type]
    ) == LoopEnd(2)
    assert len(calls) == 1
    assert waited == []


def test_the_ledger_records_the_newer_schema_class(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r7: a refusal's `original` names the exception class the ledger records."""
    from fr.commands import triage_drive_loop

    seen: list[str] = []
    monkeypatch.setattr(triage_drive_loop, "_ledger", lambda d, k, c, m, exc: seen.append(exc))
    failure = classify(_newer(tmp_path))
    triage_drive_loop._ledger_failure(SimpleNamespace(), failure)  # type: ignore[arg-type]
    assert seen == ["NewerStateSchema"]


def test_an_unread_installed_identity_is_named_in_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sleeps: list[float],
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    """lens l-errors-r1: 'install an fr' may be wrong advice when the read failed: say why."""
    from fr.triage.code_identity import IdentityUnread

    _hits_newer_state(monkeypatch, tmp_path)
    driver = _Loop(tmp_path, IdentityUnread("`fr --identity` did not answer within 30 s"))
    assert triage_batch_cmd._host_loop(driver, once=False, interval=60) == LoopEnd(2)
    err = " ".join(capsys.readouterr().err.split())
    assert "identity could not be read" in err
    assert "did not answer within 30 s" in err
