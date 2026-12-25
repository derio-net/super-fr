# ruff: noqa: F811 - the adopt tests' fixtures are imported by name and requested as arguments
"""`fr triage batch adopt` passes its publish and PR creation through the remote-write
gate (spec 2026-11-30-push-settings-gate R5, Design §C). The adopt tests' fakes; the
settings loader and the terminal are faked, so nothing reaches a real repo or tty."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.settings.model import Settings

from tests.unit.test_placement_move_push_gate import FakePrompt
from tests.unit.test_triage_batch_adopt import (  # noqa: F401 - fixtures, by name
    NEW,
    OLD,
    REPO,
    _adopt,
    _args,
    _isolate_models_config,
    checkout,
    gh,
    old_pr,
    rename,
    runner,
    world,
)


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _git(monkeypatch: pytest.MonkeyPatch, prompt: FakePrompt, **git: Any) -> list[Path]:
    """Fake the settings and the terminal; returns every root the settings were read for
    (l-tests-r2: the gate reads the checkout it writes to, not the cwd)."""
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


def _created(gh: Any) -> list[Any]:
    return [kw for n, kw in gh.calls if n == "create_pr"]


def test_ask_with_no_terminal_refuses_before_the_publish_and_the_pr(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, runner, checkout, rename = world
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt, push="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 2, out
    text = " ".join(out.split())
    assert "git.push: ask" in text and "at a terminal" in text
    assert checkout.published == [] and _created(gh) == []
    assert all(dry for _, _, dry in rename.calls)  # nothing written before the refusal
    assert runner.adopted == [] and prompt.asked == []


def test_ask_with_a_terminal_asks_once_naming_the_publish_and_the_pr(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=True, answer=True)
    roots = _git(monkeypatch, prompt, push="ask", pr="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert roots and set(roots) == {checkout.path}
    (question,) = prompt.asked
    assert f"push branch {NEW} to origin" in question and f"open a PR from {NEW}" in question
    assert "git.push: ask" in question and "git.pr: ask" in question
    assert checkout.published == [NEW] and len(_created(gh)) == 1


def test_a_declined_question_writes_nothing(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=True, answer=False)
    _git(monkeypatch, prompt, push="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 2, out
    assert "declined" in out
    assert checkout.published == [] and _created(gh) == []


def test_auto_asks_nothing_and_adopts_as_before(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert prompt.asked == [] and "asks first" not in out
    assert checkout.published == [NEW] and len(_created(gh)) == 1


def test_the_preview_says_which_writes_would_ask(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, _runner, checkout, _rename = world
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt, push="ask", pr="ask")
    code, out = _adopt(tmp_path, *_args())
    assert code == 0, out
    assert "asks first: git.push: ask" in out and "asks first: git.pr: ask" in out
    assert prompt.asked == [] and checkout.published == [] and _created(gh) == []


def test_the_preview_under_auto_names_no_ask(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, *_ = world
    _git(monkeypatch, FakePrompt(terminal=False))
    code, out = _adopt(tmp_path, *_args())
    assert code == 0, out
    assert "asks first" not in out


@pytest.mark.parametrize("answer", [None, False], ids=["no terminal", "declined"])
def test_pr_ask_alone_refuses_before_the_publish(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch, answer: bool | None
) -> None:
    """l-tests-r5: under git.pr: ask with git.push: auto, a fresh publish followed by a PR:
    the one question comes before the publish, so a refusal publishes and opens nothing."""
    tmp_path, gh, runner, checkout, rename = world
    prompt = FakePrompt(terminal=answer is not None, answer=bool(answer))
    roots = _git(monkeypatch, prompt, pr="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 2, out
    text = " ".join(out.split())
    assert "git.pr: ask" in text and "git.push: ask" not in text
    assert ("declined" in text) if answer is False else ("at a terminal" in text)
    assert checkout.published == [] and _created(gh) == []
    assert all(dry for _, _, dry in rename.calls)
    assert runner.adopted == []
    assert len(prompt.asked) == (1 if answer is False else 0)
    assert set(roots) == {checkout.path}


def test_an_unreadable_settings_file_refuses_before_any_write(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: the loader's SettingsError refuses (exit 2), nothing published or opened."""
    import fr.ops.apply as apply_mod
    import fr.settings as settings_mod
    from fr.settings import SettingsError

    tmp_path, gh, runner, checkout, rename = world
    prompt = FakePrompt()

    def broken(_root: Path) -> Any:
        raise SettingsError(".fr/settings.yaml: unreadable")

    monkeypatch.setattr(settings_mod, "load_settings", broken)
    monkeypatch.setattr(apply_mod, "TtyPrompt", lambda: prompt)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 2, out
    assert "unreadable" in out
    assert checkout.published == [] and _created(gh) == []
    assert all(dry for _, _, dry in rename.calls)
    assert runner.adopted == [] and prompt.asked == []


# ---- 2026-12-batch-forge-writes R5: the old branch's deletion and the old PR's close ask ----


def _forge_writes(calls: list[Any]) -> list[str]:
    return [n for n, _ in calls if n in ("close_pr", "delete_branch", "comment_issue")]


@pytest.mark.parametrize(
    ("git", "name"),
    [({"push": "ask"}, f"delete branch {OLD} on origin"), ({"pr": "ask"}, "close PR #90")],
)
def test_the_preview_and_the_question_name_the_close_and_the_delete(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
    git: dict[str, str], name: str,
) -> None:  # fmt: skip
    tmp_path, *_ = world
    _git(monkeypatch, FakePrompt(terminal=False), **git)
    code, out = _adopt(tmp_path, *_args())
    assert code == 0, out
    assert f"({name})" in " ".join(out.split()), out
    prompt = FakePrompt(terminal=True, answer=True)
    _git(monkeypatch, prompt, **git)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    (question,) = prompt.asked
    assert name in question


def _halfway(world: Any, monkeypatch: pytest.MonkeyPatch) -> int:
    """Run adopt under auto until its old PR's close fails: the new branch and PR exist, the
    supersede comment is posted, and only the close and the delete remain. The number of
    forge calls made so far."""
    tmp_path, gh, *_ = world
    _git(monkeypatch, FakePrompt(terminal=False))
    gh.fail_on_mutation = 2  # create_pr, the comment, then the close fails
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 1, out
    gh.fail_on_mutation = None
    assert gh.prs[(REPO, 90)]["state"] != "CLOSED"
    return len(gh.calls)


@pytest.mark.parametrize("git", [{"push": "ask"}, {"pr": "ask"}])
@pytest.mark.parametrize("answer", [None, False], ids=["no terminal", "declined"])
def test_only_the_close_and_the_delete_left_still_ask_and_a_refusal_writes_nothing(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
    git: dict[str, str], answer: bool | None,
) -> None:  # fmt: skip
    tmp_path, gh, *_ = world
    before = _halfway(world, monkeypatch)
    prompt = FakePrompt(terminal=answer is not None, answer=bool(answer))
    _git(monkeypatch, prompt, **git)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 2, out
    assert _forge_writes(gh.calls[before:]) == []
    assert gh.prs[(REPO, 90)]["state"] != "CLOSED" and (REPO, OLD) in gh.remote_branches
    assert len(prompt.asked) == (1 if answer is False else 0)


@pytest.mark.parametrize("answer", [None, False, True], ids=["no terminal", "declined", "yes"])
def test_a_deletion_left_over_with_no_old_pr_asks_before_it(
    world: Any, monkeypatch: pytest.MonkeyPatch, answer: bool | None
) -> None:
    """The old branch never had a PR; an earlier adopt published the new one, then failed to
    delete the old one."""
    tmp_path, gh, _runner, checkout, _rename = world
    _git(monkeypatch, FakePrompt(terminal=False))
    gh.fail_on_mutation = 0  # the publish is git; the delete is the first forge write
    assert _adopt(tmp_path, *_args("--yes"))[0] == 1
    gh.fail_on_mutation = None
    assert checkout.published == [NEW] and (REPO, OLD) in gh.remote_branches

    prompt = FakePrompt(terminal=answer is not None, answer=bool(answer))
    _git(monkeypatch, prompt, push="ask")
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == (0 if answer else 2), out
    assert ((REPO, OLD) in gh.remote_branches) is not bool(answer)
    assert len(prompt.asked) == (0 if answer is None else 1)
    assert all(f"delete branch {OLD} on origin" in question for question in prompt.asked)


@pytest.mark.parametrize("mode", ["ask", "auto"])
@pytest.mark.parametrize("yes", [False, True], ids=["preview", "yes"])
def test_a_session_already_on_the_batch_s_branch_asks_and_writes_nothing(
    world: Any, monkeypatch: pytest.MonkeyPatch, yes: bool, mode: str
) -> None:
    """The adoption real placements serve: nothing is pushed, opened, closed or deleted, the
    batch's own branch and its open PR least of all, so nothing is asked and no terminal is
    needed. Under `auto` no question would tell of such a write."""
    tmp_path, gh, _runner, checkout, _rename = world
    checkout.local = {"main", NEW}
    checkout.worktrees = {NEW: tmp_path / "wt"}
    gh.remote_branches.clear()
    gh.remote_branches.add((REPO, NEW))
    gh.add_pr(REPO, 91, title="t", body="b", draft=True, head_ref=NEW, base_ref="main")
    before = gh.prs[(REPO, 91)]["state"]
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt, push=mode, pr=mode)
    code, out = _adopt(tmp_path, *_args(*(["--yes"] if yes else []), branch=NEW))
    assert code == 0, out
    assert "asks first" not in out and prompt.asked == []
    assert checkout.published == [] and (REPO, NEW) in gh.remote_branches
    assert _created(gh) == [] and not {"close_pr", "delete_branch"} & set(_forge_writes(gh.calls))
    assert gh.prs[(REPO, 91)]["state"] == before


def test_only_the_close_and_the_delete_left_under_auto_ask_nothing(
    world: Any, old_pr: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path, gh, *_ = world
    _halfway(world, monkeypatch)
    prompt = FakePrompt(terminal=False)
    _git(monkeypatch, prompt)
    code, out = _adopt(tmp_path, *_args("--yes"))
    assert code == 0, out
    assert prompt.asked == [] and "asks first" not in out
    assert gh.prs[(REPO, 90)]["state"] == "CLOSED" and (REPO, OLD) not in gh.remote_branches
