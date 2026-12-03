"""The operator-typed `fr triage batch closeout --yes` passes its push and PR creation
through the remote-write gate (spec 2026-11-30-push-settings-gate R5, Design §C). The
close-out verb's fakes; settings and terminal faked. The driver never runs the verb's
executor itself; it holds a repo that asks (phase 3's tests)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.git_policy.writer import RemoteWriteGate, RemoteWriteRefused
from fr.settings.model import Settings
from fr.triage import batch_closeout as collected

from tests.unit.test_placement_move_push_gate import FakePrompt
from tests.unit.test_triage_batch_closeout import PLAIN, FakeForge, FakeTree
from tests.unit.test_triage_batch_closeout_cmd import (  # noqa: F401 - fixtures, by name
    BRANCH,
    _closeout,
    _closeouts,
    _landed,
    _reads,
    _sandbox,
    checkout_fixture,
    tree_fixture,
    world_fixture,
)
from tests.unit.test_triage_batch_drive_cmd import DriveCheckout, World


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _git(monkeypatch: pytest.MonkeyPatch, prompt: FakePrompt, **git: Any) -> list[Path]:
    """Fake the settings and the terminal; returns every root the settings were read for
    (l-tests-r2: the gate reads the clone it pushes from)."""
    import fr.ops.apply as apply_mod
    import fr.settings as settings_mod

    value = Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})
    roots: list[Path] = []

    def load(root: Path) -> _Eff:
        roots.append(Path(root))
        return _Eff(value)

    monkeypatch.setattr(settings_mod, "load_settings", load)
    monkeypatch.setattr(apply_mod, "TtyPrompt", lambda: prompt)
    return roots


def _prs(world: World) -> list[str]:
    return [c for c in world.calls if c.startswith("pr_create")]


def test_ask_with_no_terminal_neither_pushes_nor_opens_a_pr(
    tmp_path: Any, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt, push="ask")
    code, out = _closeout(tmp_path, "--yes")
    assert code == 2, out
    assert "git.push: ask" in " ".join(out.split())
    assert tree.pushed == [] and _prs(world) == []
    assert _closeouts(tmp_path) == {"b1": []}


def test_ask_with_a_terminal_asks_once_then_pushes_and_opens(
    tmp_path: Any, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    prompt = FakePrompt(terminal=True, answer=True)
    roots = _git(monkeypatch, prompt, push="ask", pr="ask")
    code, out = _closeout(tmp_path, "--yes")
    assert code == 0, out
    assert roots and set(roots) == {Path(checkout.path)}
    (question,) = prompt.asked
    assert f"push branch {BRANCH}" in question and f"open a PR from {BRANCH}" in question
    assert tree.pushed == [BRANCH] and len(_prs(world)) == 1


def test_auto_asks_nothing_and_closes_out_as_before(
    tmp_path: Any, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt)
    code, out = _closeout(tmp_path, "--yes")
    assert code == 0, out
    assert prompt.asked == [] and tree.pushed == [BRANCH] and len(_prs(world)) == 1


def test_an_unreadable_settings_file_refuses_before_any_write(
    tmp_path: Any, world: World, checkout: DriveCheckout, tree: FakeTree,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-tests-r3: the loader's SettingsError refuses (exit 2), nothing pushed or opened."""
    import fr.ops.apply as apply_mod
    import fr.settings as settings_mod
    from fr.settings import SettingsError

    _reads(monkeypatch, {})
    _landed(world, tmp_path, "b1")
    prompt = FakePrompt()

    def broken(_root: Path) -> Any:
        raise SettingsError(".fr/settings.yaml: unreadable")

    monkeypatch.setattr(settings_mod, "load_settings", broken)
    monkeypatch.setattr(apply_mod, "TtyPrompt", lambda: prompt)
    code, out = _closeout(tmp_path, "--yes")
    assert code == 2, out
    assert "unreadable" in out
    assert tree.pushed == [] and _prs(world) == [] and prompt.asked == []
    assert _closeouts(tmp_path) == {"b1": []}


def test_execute_with_an_asking_gate_and_no_terminal_pushes_nothing() -> None:
    tree, forge = FakeTree(), FakeForge()
    gate = RemoteWriteGate("ask", "auto", FakePrompt(terminal=False))
    with pytest.raises(RemoteWriteRefused):
        collected.execute(
            [PLAIN], tree=tree, forge=forge, repo="o/r", default="main", branch=BRANCH,
            record=lambda b, br: None, hold=lambda b, w: None, say=lambda s: None, gate=gate,
        )  # fmt: skip
    assert tree.pushed == [] and forge.created == []


def test_execute_without_a_gate_writes_unasked() -> None:
    """No production caller passes none (the tripwire's CONDITIONAL_APPROVAL checks it)."""
    tree, forge = FakeTree(), FakeForge()
    result = collected.execute(
        [PLAIN], tree=tree, forge=forge, repo="o/r", default="main", branch=BRANCH,
        record=lambda b, br: None, hold=lambda b, w: None, say=lambda s: None,
    )  # fmt: skip
    assert tree.pushed == [BRANCH] and [c["head"] for c in forge.created] == [BRANCH]
    assert result.pr == 900
