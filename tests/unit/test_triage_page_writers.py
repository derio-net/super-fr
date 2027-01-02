"""The page writers the commands and the driver share (spec 2026-11-18-triage-pages-ux §C,
R5, R6). Every state directory is under tmp_path; nothing reaches a forge or the repo."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import (
    triage_architecture_cmd,
    triage_cmd,
    triage_history_cmd,
    triage_kanban_cmd,
    triage_origins_cmd,
)
from fr.triage.architecture import Measure, Measured, Measurement, Residual, Subsystems
from fr.triage.definitions import canonical
from fr.triage.gitseam import Checkout
from typer.testing import CliRunner

from tests.unit.triage_board_fixtures import busy

REPO = "example-org/widgets"
AT = datetime(2026, 11, 18, 9, 30, tzinfo=UTC)
STAMP = re.compile(r'rendered <time datetime="[^"]*">\d{4}-\d\d-\d\d \d\d:\d\d UTC</time>')
RENDERED_AT = 'rendered <time datetime="2026-11-18T09:30:00Z">2026-11-18 09:30 UTC</time>'


def _state(tmp_path: Path) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    f, jd = busy()
    (state / "facts.json").write_text(json.dumps(f.to_json()), encoding="utf-8")
    (state / "judgements.yaml").write_text(
        yaml.safe_dump(jd.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    return state


def _scope() -> Any:
    return triage_cmd._scope(REPO, None)


REPLAY_BLOCK = re.compile(r'(id="replay-data">).*?(</script>)', re.S)


def _normal(text: str) -> str:
    """The render time is the only clock: the stamp, and the replay's data, which runs to it."""
    return REPLAY_BLOCK.sub(r"\1<replay>\2", STAMP.sub("rendered <stamp>", text))


def _command(state: Path, *argv: str) -> None:
    result = CliRunner().invoke(app, ["triage", *argv, "--repo", REPO, "--dir", str(state)])
    assert result.exit_code == 0, result.output


def _copy(state: Path, name: str) -> Path:
    other = state.parent / name
    other.mkdir()
    for p in state.iterdir():
        if p.is_file():
            (other / p.name).write_bytes(p.read_bytes())
    return other


def test_write_overview_writes_both_pages_with_the_moment_passed_in(tmp_path: Path) -> None:
    state = _state(tmp_path)
    cmd = _copy(state, "cmd")
    warned: list[str] = []
    out = triage_cmd.write_overview(
        _scope(), state, now=AT, warn=warned.append, loader=None, prefix="fr", ci_none=frozenset()
    ).path
    _command(cmd, "overview")
    assert out == state / "overview.html"
    assert RENDERED_AT in out.read_text(encoding="utf-8")
    for name in ("overview.html", "issues.html"):
        assert _normal((state / name).read_text("utf-8")) == _normal(
            (cmd / name).read_text("utf-8")
        )


def test_write_overview_hands_its_loader_and_ci_none_to_the_session_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    seen: dict[str, Any] = {}
    real = triage_kanban_cmd.read_sessions

    def spy(*a: Any, **kw: Any) -> Any:
        seen.update(kw)
        return real(*a, **kw)

    monkeypatch.setattr(triage_kanban_cmd, "read_sessions", spy)
    loader = lambda name: None  # noqa: E731
    triage_cmd.write_overview(
        _scope(), state, now=AT, warn=lambda m: None, loader=loader, prefix="pfx",
        ci_none=frozenset({REPO}),
    )  # fmt: skip
    assert seen["loader"] is loader and seen["prefix"] == "pfx"


def test_write_history_matches_the_command(tmp_path: Path) -> None:
    state = _state(tmp_path)
    cmd = _copy(state, "cmd")
    out = triage_history_cmd.write_history(_scope(), state, now=AT, warn=lambda m: None).path
    _command(cmd, "history", "render")
    assert RENDERED_AT in out.read_text(encoding="utf-8")
    assert _normal(out.read_text("utf-8")) == _normal((cmd / "history.html").read_text("utf-8"))


def _origins_files(state: Path) -> None:
    from fr.triage.origins import OriginsFacts, write_facts

    write_facts(
        state / "origins-facts.json",
        OriginsFacts(scope=REPO, since="2026-09-01", collected_at=AT.isoformat(), issues=[]),
    )


def test_write_origins_matches_the_command(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _origins_files(state)
    cmd = _copy(state, "cmd")
    args = ["--repo", REPO, "--dir", str(cmd.resolve())]  # the command's own, as it gives them
    out = triage_origins_cmd.write_origins(
        _scope(), state, now=AT, scope_args=args, warn=lambda m: None
    ).path
    _command(cmd, "origins", "render")
    assert RENDERED_AT in out.read_text(encoding="utf-8")
    assert _normal(out.read_text("utf-8")) == _normal((cmd / "origins.html").read_text("utf-8"))


SUBSYSTEMS = {
    "subsystems": [
        {"name": "src", "path": ["src/**"], "then_ref": "HEAD", "themes": ["code"]},
    ]
}


class _CountingMeasure:
    """`architecture.measure` without git: a measurement under the definitions it is given."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(
        self, checkout: Any, subsystems: Subsystems, *, now_ref: str, at: datetime
    ) -> Measurement:
        self.calls += 1
        return Measurement(
            taken_at=at,
            definitions=canonical(subsystems.subsystems),
            subsystems={s.name: Measured(then=None, now=None) for s in subsystems.subsystems},
            residual=Residual(then=None, now=None, folders=()),
            total=Measure(ref="HEAD", commit="abc1234", files=0, lines=0),
            counts={},
        )


LATER = datetime(2026, 11, 18, 11, 45, tzinfo=UTC)
MEASURED_AT = 'code measured <time datetime="2026-11-18T09:30:00Z">2026-11-18 09:30 UTC</time>'


def test_write_architecture_returns_its_measurement_and_reuses_one_without_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    (state / "subsystems.yaml").write_text(yaml.safe_dump(SUBSYSTEMS), encoding="utf-8")
    spy = _CountingMeasure()
    monkeypatch.setattr(triage_architecture_cmd, "measure", spy)
    nowhere = Checkout(tmp_path / "no-such-clone")  # any git call through it would fail
    written = triage_architecture_cmd.write_architecture(
        _scope(), state, now=AT, warn=lambda m: None, checkout=nowhere
    )
    assert spy.calls == 1 and written.measured is not None and written.measured.taken_at == AT
    again = triage_architecture_cmd.write_architecture(
        _scope(), state, now=LATER, warn=lambda m: None, checkout=nowhere,
        measurement=written.measured,
    )  # fmt: skip
    assert spy.calls == 1 and again.measured is written.measured
    page = again.path.read_text(encoding="utf-8")
    assert MEASURED_AT in page  # a reused measurement keeps its own time (R14)
    assert 'rendered <time datetime="2026-11-18T11:45:00Z">' in page


def test_a_measurement_under_other_definitions_is_taken_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    (state / "subsystems.yaml").write_text(yaml.safe_dump(SUBSYSTEMS), encoding="utf-8")
    spy = _CountingMeasure()
    monkeypatch.setattr(triage_architecture_cmd, "measure", spy)
    nowhere = Checkout(tmp_path / "no-such-clone")
    written = triage_architecture_cmd.write_architecture(
        _scope(), state, now=AT, warn=lambda m: None, checkout=nowhere
    )
    changed = {"subsystems": [{**SUBSYSTEMS["subsystems"][0], "path": ["src/**", "lib/**"]}]}
    (state / "subsystems.yaml").write_text(yaml.safe_dump(changed), encoding="utf-8")
    again = triage_architecture_cmd.write_architecture(
        _scope(), state, now=LATER, warn=lambda m: None, checkout=nowhere,
        measurement=written.measured,
    )  # fmt: skip
    assert spy.calls == 2 and again.measured is not None
    assert again.measured.taken_at == LATER and again.measured is not written.measured


def test_write_architecture_told_to_measure_nothing_reads_no_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R15: a render given no clone on purpose never measures the directory it runs in, nor
    shows a measurement it was handed."""
    state = _state(tmp_path)
    (state / "subsystems.yaml").write_text(yaml.safe_dump(SUBSYSTEMS), encoding="utf-8")
    spy = _CountingMeasure()
    monkeypatch.setattr(triage_architecture_cmd, "measure", spy)

    def no_clone(path: Any) -> Any:
        raise AssertionError(f"read a clone at {path}")

    monkeypatch.setattr(triage_architecture_cmd.Checkout, "at", no_clone)
    kept = spy(None, triage_architecture_cmd.load_subsystems(state / "subsystems.yaml"),
               now_ref="HEAD", at=AT)  # fmt: skip
    written = triage_architecture_cmd.write_architecture(
        _scope(), state, now=LATER, warn=lambda m: None, measurement=kept, measure_code=False
    )
    assert written.measured is None and spy.calls == 1
    assert "code measured never" in written.path.read_text(encoding="utf-8")


def test_write_architecture_with_no_clone_renders_with_no_measurement(tmp_path: Path) -> None:
    state = _state(tmp_path)
    (state / "subsystems.yaml").write_text(yaml.safe_dump(SUBSYSTEMS), encoding="utf-8")
    warned: list[str] = []
    written = triage_architecture_cmd.write_architecture(
        _scope(), state, now=AT, warn=warned.append, checkout=tmp_path / "missing"
    )
    assert written.measured is None and (state / "architecture.html").is_file()
    assert any("not measured" in w for w in warned)


def test_write_board_takes_the_moment(tmp_path: Path) -> None:
    state = _state(tmp_path)
    out, _, _ = triage_kanban_cmd.write_board(_scope(), state, scope_args=["--repo", REPO], now=AT)
    assert RENDERED_AT in out.read_text(encoding="utf-8")


def test_a_broken_manifest_raises_for_the_caller_and_the_command_exits_2(tmp_path: Path) -> None:
    from fr.triage.errors import TriageError

    state = _state(tmp_path)
    (state / "history").mkdir()
    (state / "history" / "manifest.yaml").write_text("sections: [[\n", encoding="utf-8")
    with pytest.raises(TriageError):
        triage_history_cmd.write_history(_scope(), state, now=AT, warn=lambda m: None)
    result = CliRunner().invoke(
        app, ["triage", "history", "render", "--repo", REPO, "--dir", str(state)]
    )
    assert result.exit_code == 2


def test_a_legacy_file_that_cannot_be_removed_is_a_warning_not_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(target: Path, key: str) -> None:
        raise OSError("read-only file system")

    state = _state(tmp_path)
    for module in (triage_cmd, triage_kanban_cmd):
        monkeypatch.setattr(module, "remove_legacy", refuse)
    for verb in ("overview", "operations"):
        result = CliRunner().invoke(app, ["triage", verb, "--repo", REPO, "--dir", str(state)])
        assert result.exit_code == 0, result.output
        assert "old file was not removed" in result.output and "read-only" in result.output
    assert (state / "overview.html").is_file() and (state / "issues.html").is_file()
    assert (state / "operations.html").is_file()


@pytest.mark.parametrize("command", ["overview", "operations"])
def test_a_command_says_never_for_an_empty_collect_time(tmp_path: Path, command: str) -> None:
    state = _state(tmp_path)
    facts = json.loads((state / "facts.json").read_text(encoding="utf-8"))
    facts["collected_at"] = ""
    (state / "facts.json").write_text(json.dumps(facts), encoding="utf-8")
    _command(state, command)
    page = (state / f"{command}.html").read_text(encoding="utf-8")
    assert '<span class="source">forge facts never</span>' in page


@pytest.mark.parametrize("command", ["overview", "operations"])
def test_a_command_writes_its_page_from_facts_with_an_unreadable_collect_time(
    tmp_path: Path, command: str
) -> None:
    """Spec 2026-12-batch-triage-shell R5 (review p1-r5): through the whole command, the
    activity record's reads of the board included, not the render alone."""
    state = _state(tmp_path)
    facts = json.loads((state / "facts.json").read_text(encoding="utf-8"))
    facts["collected_at"] = "2026-10-02 around noon"
    (state / "facts.json").write_text(json.dumps(facts), encoding="utf-8")
    _command(state, command)
    page = (state / f"{command}.html").read_text(encoding="utf-8")
    assert '<span class="source">forge facts 2026-10-02 around noon</span>' in page
