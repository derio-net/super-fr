# ruff: noqa: F811 - the archive-pr tests' `world` fixture is imported by name
"""`fr debt archive-pr --yes` passes its push and, when no PR exists yet, its PR creation
through the remote-write gate, skipping with exit 0 when there is no terminal (spec
2026-11-30-push-settings-gate R6, Design §D). The archive-pr tests' real git fixture and
fake forge; the settings loader and the terminal are faked."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.debt import sweep
from fr.settings.model import Settings

from tests.unit.test_debt_archive_pr import _calls, _git, runner, world  # noqa: F401
from tests.unit.test_placement_move_push_gate import FakePrompt


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _settings(monkeypatch: pytest.MonkeyPatch, prompt: FakePrompt, **git: Any) -> list[Path]:
    """Fake the settings and the terminal; returns every root the settings were read for
    (l-tests-r2: the gate reads the checkout the sweep pushes from)."""
    import fr.ops.apply as apply_mod
    import fr.settings as settings_mod

    value = Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})
    roots: list[Path] = []

    def load(root: Path) -> _Eff:
        roots.append(Path(root).resolve())
        return _Eff(value)

    monkeypatch.setattr(settings_mod, "load_settings", load)
    monkeypatch.setattr(apply_mod, "TtyPrompt", lambda: prompt)
    return roots


def _pushed(world: dict) -> bool:
    return _git(world["bare"], "branch", "--list", sweep.BRANCH) != ""


@pytest.mark.parametrize("git", [{"push": "ask"}, {"pr": "ask"}])
def test_ask_with_no_terminal_pushes_nothing_opens_nothing_and_exits_zero(
    world: dict, monkeypatch: pytest.MonkeyPatch, git: dict[str, str]
) -> None:
    prompt = FakePrompt(terminal=False)
    _settings(monkeypatch, prompt, **git)
    r = runner.invoke(app, ["debt", "archive-pr", "--yes"])
    assert r.exit_code == 0, r.output
    text = " ".join(r.output.split())
    setting = "git.push: ask" if "push" in git else "git.pr: ask"
    assert setting in text and "fr debt archive-pr --yes" in text and "at a terminal" in text
    assert not _pushed(world) and _calls(world["gh"], "create_pr") == []
    assert prompt.asked == []
    assert _git(world["work"], "rev-parse", "--abbrev-ref", "HEAD") == "main"


def test_ask_with_a_terminal_asks_once_then_pushes_and_opens(
    world: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    prompt = FakePrompt(terminal=True, answer=True)
    roots = _settings(monkeypatch, prompt, push="ask", pr="ask")
    r = runner.invoke(app, ["debt", "archive-pr", "--yes"])
    assert r.exit_code == 0, r.output
    assert roots and set(roots) == {Path(world["work"]).resolve()}
    (question,) = prompt.asked
    assert (
        f"push branch {sweep.BRANCH}" in question and f"open a PR from {sweep.BRANCH}" in question
    )
    assert _pushed(world) and len(_calls(world["gh"], "create_pr")) == 1


def test_an_existing_pr_is_refreshed_and_only_the_push_asks(
    world: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, FakePrompt(terminal=False))
    assert runner.invoke(app, ["debt", "archive-pr", "--yes"]).exit_code == 0  # opens it
    prompt = FakePrompt(terminal=True, answer=True)
    _settings(monkeypatch, prompt, push="ask", pr="ask")
    r = runner.invoke(app, ["debt", "archive-pr", "--yes"])
    assert r.exit_code == 0, r.output
    (question,) = prompt.asked
    assert "push branch" in question and "open a PR" not in question
    assert len(_calls(world["gh"], "create_pr")) == 1 and len(_calls(world["gh"], "edit_pr")) == 1


def test_an_existing_pr_under_pr_ask_alone_asks_nothing(
    world: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, FakePrompt(terminal=False))
    assert runner.invoke(app, ["debt", "archive-pr", "--yes"]).exit_code == 0
    prompt = FakePrompt(terminal=False)
    _settings(monkeypatch, prompt, pr="ask")  # a refresh is no PR creation (R6)
    r = runner.invoke(app, ["debt", "archive-pr", "--yes"])
    assert r.exit_code == 0, r.output
    assert prompt.asked == [] and len(_calls(world["gh"], "edit_pr")) == 1


def test_a_declined_question_pushes_nothing(world: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    prompt = FakePrompt(terminal=True, answer=False)
    _settings(monkeypatch, prompt, push="ask")
    r = runner.invoke(app, ["debt", "archive-pr", "--yes"])
    assert r.exit_code == 2, r.output
    assert "declined" in r.output
    assert not _pushed(world) and _calls(world["gh"], "create_pr") == []


def test_auto_asks_nothing_and_sweeps_as_before(
    world: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    prompt = FakePrompt(terminal=False)
    _settings(monkeypatch, prompt)
    r = runner.invoke(app, ["debt", "archive-pr", "--yes"])
    assert r.exit_code == 0, r.output
    assert prompt.asked == [] and _pushed(world) and len(_calls(world["gh"], "create_pr")) == 1


def test_an_unreadable_settings_file_refuses_with_exit_2_and_writes_nothing(
    world: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: the loader's SettingsError is a refusal (exit 2), never a skip."""
    import fr.ops.apply as apply_mod
    import fr.settings as settings_mod
    from fr.settings import SettingsError

    prompt = FakePrompt()

    def broken(_root: Path) -> Any:
        raise SettingsError(".fr/settings.yaml: unreadable")

    monkeypatch.setattr(settings_mod, "load_settings", broken)
    monkeypatch.setattr(apply_mod, "TtyPrompt", lambda: prompt)
    r = runner.invoke(app, ["debt", "archive-pr", "--yes"])
    assert r.exit_code == 2, r.output
    assert "unreadable" in r.output
    assert not _pushed(world) and _calls(world["gh"], "create_pr") == []
    assert prompt.asked == []
