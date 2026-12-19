"""`fr placement move` gates its product pushes (spec 2026-11-30-push-settings-gate R3).

The copy-back and removal branches pass the remote-write gate; quiet's own `fr` and
`fr-config` pushes never consult it. A move touching stealth asks whatever the settings
say. Local sandboxes only: nothing reaches a network or a forge.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.git_policy import product, writer
from fr.placement import move
from fr.settings.model import Settings

from tests.unit.settings_repo import land_on_main
from tests.unit.test_placement_move import _home, _run, repo_with_artifacts  # noqa: F401


class FakePrompt:
    def __init__(self, *, terminal: bool = True, answer: bool = True) -> None:
        self.terminal = terminal
        self.answer = answer
        self.asked: list[str] = []

    def has_terminal(self) -> bool:
        return self.terminal

    def confirm(self, text: str) -> bool:
        self.asked.append(text)
        return self.answer


class _Eff:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings


def _settings(monkeypatch: pytest.MonkeyPatch, **git: Any) -> list[int]:
    """Patch the settings loader; returns a call counter."""
    import fr.settings as settings_mod

    calls = [0]
    value = Settings.model_validate({"schema": 3, "git": git} if git else {"schema": 3})

    def load(_root: Path) -> _Eff:
        calls[0] += 1
        return _Eff(value)

    monkeypatch.setattr(settings_mod, "load_settings", load)
    return calls


def _prompt(monkeypatch: pytest.MonkeyPatch, prompt: FakePrompt) -> FakePrompt:
    monkeypatch.setattr(move, "_prompt", lambda: prompt)
    return prompt


def _pushes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    pushed: list[str] = []
    monkeypatch.setattr(
        product, "push_product_branch", lambda _r, _remote, branch, **_kw: pushed.append(branch)
    )
    return pushed


def _ctx(tmp_path: Path, *, source: str = "repo", to: str = "quiet") -> move.Ctx:
    return move.Ctx(tmp_path, to, source, {}, lambda _line: None)


def test_ask_with_no_terminal_refuses_before_the_push(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, push="ask")
    prompt = _prompt(monkeypatch, FakePrompt(terminal=False))
    pushed = _pushes(monkeypatch)
    with pytest.raises(move.MoveError) as info:
        move._push_branch(tmp_path, "chore/fr-placement-move-to-quiet", _ctx(tmp_path))
    message = str(info.value)
    assert "stopped before pushing chore/fr-placement-move-to-quiet" in message
    assert "git.push: ask" in message
    assert "re-run `fr placement move --to quiet` at a terminal" in message
    assert pushed == [] and prompt.asked == []


@pytest.mark.parametrize("branch", ["fr", "fr-config"])
def test_quiet_branches_never_consult_the_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, branch: str
) -> None:
    seen: list[str] = []
    monkeypatch.setattr(move, "_push_fr_branch", lambda _r, b: seen.append(b))

    def boom(_ctx: Any) -> Any:
        raise AssertionError("the gate was consulted")

    monkeypatch.setattr(move, "_move_gate", boom)
    move._push_branch(tmp_path, branch)
    move._push_branch(tmp_path, branch, _ctx(tmp_path))
    assert seen == [branch, branch]


def test_auto_pushes_with_no_question(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _settings(monkeypatch)
    prompt = _prompt(monkeypatch, FakePrompt(terminal=False))
    pushed = _pushes(monkeypatch)
    move._push_branch(tmp_path, "chore/x", _ctx(tmp_path))
    assert pushed == ["chore/x"] and prompt.asked == []


@pytest.mark.parametrize(("source", "to"), [("repo", "stealth"), ("stealth", "repo")])
def test_stealth_at_either_end_asks_under_auto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, to: str
) -> None:
    _settings(monkeypatch)
    prompt = _prompt(monkeypatch, FakePrompt())
    pushed = _pushes(monkeypatch)
    move._push_branch(tmp_path, "chore/x", _ctx(tmp_path, source=source, to=to))
    assert pushed == ["chore/x"] and len(prompt.asked) == 1
    assert "git.push: ask" in prompt.asked[0]


def test_one_yes_covers_every_product_push_of_one_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _settings(monkeypatch, push="ask")
    prompt = _prompt(monkeypatch, FakePrompt())
    pushed = _pushes(monkeypatch)
    ctx = _ctx(tmp_path, source="quiet", to="repo")
    move._push_branch(tmp_path, move.COPY_BRANCH, ctx)
    move._push_branch(tmp_path, "chore/fr-placement-move-to-repo-2", ctx)
    assert len(pushed) == 2 and len(prompt.asked) == 1 and calls == [1]


def test_a_move_reads_the_settings_once_and_resumes_after_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    land_on_main(root, "schema: 3\ngit:\n  push: ask\n")
    built: list[int] = []
    real = writer.gate_for

    def counted(*a: Any, **kw: Any) -> Any:
        built.append(1)
        return real(*a, **kw)

    monkeypatch.setattr(writer, "gate_for", counted)
    _prompt(monkeypatch, FakePrompt(terminal=False))
    with pytest.raises(move.MoveError, match="at a terminal"):
        _run(root, "quiet")
    assert built == [1]
    assert move.state_path(root).is_file()  # resumable

    # The refusal came at the removal, after the switch: quiet's settings now say auto.
    # The re-run keeps the modes the move started with (review p1-r1), the stricter of them
    # and the post-switch settings (l-security-r1): with no terminal it is refused again,
    # and no second gate is built from the post-switch settings alone.
    with pytest.raises(move.MoveError, match="at a terminal"):
        _run(root, "quiet")
    assert built == [1]

    # At a terminal the re-run asks, and a yes finishes the move.
    prompt = _prompt(monkeypatch, FakePrompt())
    out = "\n".join(_run(root, "quiet"))
    assert "resuming the move to quiet" in out
    assert "moved to placement quiet" in out
    assert len(prompt.asked) == 1 and "git.push: ask" in prompt.asked[0]
    assert built == [1]


def test_adoption_memory_fast_forward_never_overwrites_a_dirty_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import quiet
    from fr.settings import SettingsError

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)
    land_on_main(root, "placement: repo\n")
    _run(root, "quiet")
    monkeypatch.chdir(root)
    worktree = quiet.worktree_path(root)
    start = git(root, "rev-parse", "fr").strip()
    committed = git(root, "commit-tree", f"{start}^{{tree}}", "-p", start, "-m", "append").strip()
    git(root, "push", "-q", "origin", f"{committed}:refs/heads/fr")
    note = worktree / "private"
    note.write_text("local")
    with pytest.raises(SettingsError, match="not clean"):
        quiet.sync_adoption_copy()
    assert git(worktree, "rev-parse", "HEAD").strip() == start and note.read_text() == "local"
    note.unlink()
    quiet.sync_adoption_copy()
    assert git(worktree, "rev-parse", "HEAD").strip() == committed


def test_auto_draft_only_from_the_verified_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import hostclient

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)
    land_on_main(root, "placement: repo\n")
    _run(root, "quiet")
    branch = "chore/fr-placement-move-to-quiet"
    sha = git(root, "rev-parse", branch).strip()
    name = "example-one/a"
    calls = []

    class Client:
        def open_pr_in_repo(self, repo, head):
            return None

        def create_pr(self, repo, **kw):
            calls.append((repo, kw))
            return {"url": "draft"}

    monkeypatch.setattr(move, "_origin_slug", lambda _: name)
    monkeypatch.setattr(hostclient, "client_for_url", lambda _: Client())
    _prompt(monkeypatch, FakePrompt(terminal=False))
    with pytest.raises(move.MoveError, match="removal-pr-target"):
        move.open_removal_pr(root, f"example-two/b@{sha}")
    with pytest.raises(move.MoveError, match="remote removal branch"):
        move.open_removal_pr(root, f"{name}@{'0' * 40}")
    git(root, "update-ref", f"refs/heads/{branch}", "HEAD")
    with pytest.raises(move.MoveError, match="local removal branch"):
        move.open_removal_pr(root, f"{name}@{sha}")
    git(root, "update-ref", f"refs/heads/{branch}", sha)
    (root / "dirty").touch()
    with pytest.raises(move.MoveError, match="dirty"):
        move.open_removal_pr(root, f"{name}@{sha}")
    (root / "dirty").unlink()
    assert not calls
    assert move.open_removal_pr(root, f"{name}@{sha}") == "draft"
    assert len(calls) == 1 and calls[0][1]["draft"]
    base = git(root, "rev-parse", "origin/main").strip()
    other = move._commit_tree(root, base, [".fr/settings.yaml", "README.md"], {}, "other", None)
    git(root, "update-ref", f"refs/heads/{branch}", other, sha)
    git(root, "push", "-q", "origin", f"{other}:refs/heads/{branch}-other")
    git(tmp_path / "origin.git", "update-ref", f"refs/heads/{branch}", other, sha)
    with pytest.raises(move.MoveError, match="unexpected removal delta"):
        move.open_removal_pr(root, f"{name}@{other}")
    assert len(calls) == 1


@pytest.mark.parametrize("problem", ["base", "head", "forge"])
def test_removal_draft_rejects_another_open_target_or_sanitises_a_forge_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, problem: str
) -> None:
    from fr import hostclient
    from fr.gh import GhError

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)
    land_on_main(root, "placement: repo\n")
    _run(root, "quiet")
    sha = git(root, "rev-parse", "chore/fr-placement-move-to-quiet").strip()
    name = "example-one/a"

    class Client:
        def open_pr_in_repo(self, repo, head):
            if problem == "forge":
                raise GhError("access denied at /private/example-one token=private-value")
            return {"number": 2, "url": "existing"}

        def pr_view(self, repo, number):
            return {
                "base_ref": "another" if problem == "base" else "main",
                "head_oid": "f" * 40 if problem == "head" else sha,
            }

        def create_pr(self, repo, **kw):
            pytest.fail("never open a second or unverified draft")

    monkeypatch.setattr(move, "_origin_slug", lambda _: name)
    monkeypatch.setattr(hostclient, "client_for_url", lambda _: Client())
    with pytest.raises(move.MoveError) as err:
        move.open_removal_pr(root, f"{name}@{sha}")
    if problem == "forge":
        assert "removal-pr-refused" in str(err.value) and "access denied" in str(err.value)
        assert "/private" not in str(err.value) and "private-value" not in str(err.value)
    else:
        assert "another removal PR is already open" in str(err.value)


@pytest.mark.parametrize("during", ["none", "main", "config", "head", "pr"])
def test_adoption_draft_checks_the_remote_after_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, during: str
) -> None:
    from fr import hostclient

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)
    land_on_main(root, "placement: repo\ngit:\n  pr: ask\n")
    _run(root, "quiet")
    branch = "chore/fr-placement-move-to-quiet"
    sha = git(root, "rev-parse", branch).strip()
    name = "example-one/a"
    calls = []

    class Client:
        found = False

        def open_pr_in_repo(self, repo, head):
            assert (repo, head) == (name, branch)
            return {"number": 1, "url": "draft"} if self.found else None

        def pr_view(self, repo, number):
            return {"base_ref": "main", "head_oid": sha}

        def create_pr(self, repo, **kw):
            calls.append((repo, kw))
            self.found = True
            return {"url": "draft"}

    client = Client()
    monkeypatch.setattr(move, "_origin_slug", lambda _: name)
    monkeypatch.setattr(hostclient, "client_for_url", lambda _: client)

    def open_draft():
        move.open_removal_pr(root, f"{name}@{sha}")

    _prompt(monkeypatch, FakePrompt(terminal=False))
    with pytest.raises(move.MoveError, match="removal-pr-approval"):
        open_draft()
    assert not calls

    class Approve(FakePrompt):
        def confirm(self, text):
            assert "git.pr: ask" in text and branch in text
            if during == "pr":
                client.found = True
            elif during != "none":
                ref = {"main": "main", "config": "fr-config", "head": branch}[during]
                tip = git(root, "rev-parse", f"origin/{ref}").strip()
                next_tip = git(
                    root, "commit-tree", f"{tip}^{{tree}}", "-p", tip, "-m", "new"
                ).strip()
                git(root, "push", "-q", "origin", f"{next_tip}:refs/heads/{ref}")
            return super().confirm(text)

    prompt = _prompt(monkeypatch, Approve())
    if during != "none":
        with pytest.raises(move.MoveError, match="removal-pr-changed"):
            open_draft()
        assert not calls
        return
    open_draft()
    open_draft()
    assert len(prompt.asked) == len(calls) == 1
    repo, fields = calls[0]
    assert (
        repo == name and fields["draft"] and fields["head"] == branch and fields["base"] == "main"
    )


def test_a_state_file_without_kept_modes_reads_the_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A move an older fr started kept no modes: the gate reads the settings now and keeps
    them; a resume reads them again only to take the stricter (l-security-r1)."""
    calls = _settings(monkeypatch, push="ask")
    _prompt(monkeypatch, FakePrompt())
    monkeypatch.setattr(move, "_current", lambda _root: "repo")
    ctx = _ctx(tmp_path)
    assert move._move_gate(ctx).modes == {"push": "ask", "pr": "auto"} and calls == [1]
    assert ctx.state["git"] == {"push": "ask", "pr": "auto"}
    assert move._move_gate(ctx).modes == {"push": "ask", "pr": "auto"} and calls == [2]


def test_the_one_question_names_every_product_push_of_the_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r3: a stealth-to-repo move pushes the copy branch and the removal branch;
    the first question names both."""
    _settings(monkeypatch)
    prompt = _prompt(monkeypatch, FakePrompt())
    _pushes(monkeypatch)
    ctx = _ctx(tmp_path, source="stealth", to="repo")
    move._push_branch(tmp_path, move.COPY_BRANCH, ctx)
    assert len(prompt.asked) == 1
    assert move.COPY_BRANCH in prompt.asked[0]
    assert "chore/fr-placement-move-to-repo" in prompt.asked[0]


# ---------------------------------------------------------------- l-security-r1: the saved
# modes and `from` live in an untracked state file; a resume never trusts them alone.


def _resumed(tmp_path: Path, *, push: str, pr: str, source: str = "repo") -> move.Ctx:
    state = {"from": source, "git": {"push": push, "pr": pr}}
    return move.Ctx(tmp_path, "quiet", source, state, lambda _line: None)


def _placement_now(monkeypatch: pytest.MonkeyPatch, placement: str) -> None:
    monkeypatch.setattr(move, "_current", lambda _root: placement)


def test_a_resume_with_saved_auto_asks_when_the_settings_now_ask(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Saved `auto` (perhaps edited in) and current `ask`: ask wins."""
    _settings(monkeypatch, push="ask", pr="ask")
    _placement_now(monkeypatch, "quiet")
    _prompt(monkeypatch, FakePrompt())
    gate = move._move_gate(_resumed(tmp_path, push="auto", pr="auto"))
    assert gate.modes == {"push": "ask", "pr": "ask"}


def test_a_resume_with_saved_ask_asks_when_the_settings_now_say_auto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r1: the switch moved the repo to quiet, whose settings say auto."""
    _settings(monkeypatch)
    _placement_now(monkeypatch, "quiet")
    _prompt(monkeypatch, FakePrompt())
    gate = move._move_gate(_resumed(tmp_path, push="ask", pr="auto"))
    assert gate.modes == {"push": "ask", "pr": "auto"}


def test_a_resume_asks_when_the_placement_is_stealth_whatever_the_saved_from_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A saved `from` rewritten away from stealth: the current placement still forces ask."""
    _settings(monkeypatch)
    _placement_now(monkeypatch, "stealth")
    prompt = _prompt(monkeypatch, FakePrompt())
    pushed = _pushes(monkeypatch)
    ctx = _resumed(tmp_path, push="auto", pr="auto", source="repo")
    assert move._move_gate(ctx).modes == {"push": "ask", "pr": "ask"}
    move._push_branch(tmp_path, "chore/x", ctx)
    assert pushed == ["chore/x"] and len(prompt.asked) == 1


def test_a_resume_that_cannot_read_the_settings_keeps_the_saved_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.settings as settings_mod
    from fr.settings import SettingsError

    def broken(_root: Path) -> Any:
        raise SettingsError("unreadable")

    monkeypatch.setattr(settings_mod, "load_settings", broken)
    _placement_now(monkeypatch, "quiet")
    _prompt(monkeypatch, FakePrompt())
    assert move._move_gate(_resumed(tmp_path, push="ask", pr="auto")).modes == {
        "push": "ask",
        "pr": "auto",
    }
    assert move._move_gate(_resumed(tmp_path, push="auto", pr="auto")).modes == {
        "push": "auto",
        "pr": "auto",
    }


def test_an_unreadable_settings_file_refuses_the_move_with_exit_2_and_pushes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: the loader's SettingsError refuses `fr placement move` (exit 2) before
    any push, quiet's own branches included."""
    import os

    import fr.settings as settings_mod
    from fr.cli import app
    from fr.settings import SettingsError
    from typer.testing import CliRunner

    root = repo_with_artifacts(tmp_path)

    def broken(_root: Path) -> Any:
        raise SettingsError(".fr/settings.yaml: unreadable")

    monkeypatch.setattr(settings_mod, "load_settings", broken)
    prompt = _prompt(monkeypatch, FakePrompt())
    pushed = _pushes(monkeypatch)
    quiet: list[str] = []
    monkeypatch.setattr(move, "_push_fr_branch", lambda _r, b: quiet.append(b))
    result = CliRunner().invoke(
        app, ["placement", "move", "--to", "quiet"], env={**os.environ, "FR_REPO_ROOT": str(root)}
    )
    assert result.exit_code == 2, result.output
    assert "unreadable" in result.output
    assert pushed == [] and quiet == [] and prompt.asked == []


# ---------------------------------------------------------------- p4-r15: the PR the move
# leaves. `fr pr create` records a `git.pr: ask` approval in a run's journal, and the move's
# branches have no run, so under ask the hint names a command that is accepted there.


def test_under_pr_ask_the_removal_to_quiet_names_the_native_draft_opener(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import hostclient

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)
    land_on_main(root, "placement: repo\ngit:\n  pr: ask\n")
    name = "example-one/a"
    monkeypatch.setattr(move, "_origin_slug", lambda _: name)
    monkeypatch.setattr(move, "_forge_open_heads", lambda _root, _slug: [])
    out = "\n".join(_run(root, "quiet"))
    sha = git(root, "rev-parse", move._REMOVAL).strip()
    command = f"fr placement move --to quiet --open-removal-pr {name}@{sha}"
    assert command in out
    assert "fr pr create" not in out

    # The printed command is accepted in that state: at a terminal it opens the draft.
    made: list[dict[str, Any]] = []

    class Client:
        def open_pr_in_repo(self, repo: str, head: str) -> None:
            return None

        def create_pr(self, repo: str, **kw: Any) -> dict[str, str]:
            made.append(kw)
            return {"url": "draft"}

    monkeypatch.setattr(hostclient, "client_for_url", lambda _: Client())
    prompt = _prompt(monkeypatch, FakePrompt())
    assert move.open_removal_pr(root, command.rsplit(" ", 1)[-1]) == "draft"
    assert len(prompt.asked) == 1 and made[0]["draft"] and made[0]["head"] == move._REMOVAL


def _left(root: Path, *, kept: str, now: str, source: str, to: str) -> tuple[move.Ctx, list[str]]:
    lines: list[str] = []
    ctx = move.Ctx(root, to, source, {}, lines.append)
    ctx.gate = writer.RemoteWriteGate("auto", kept, FakePrompt())
    return ctx, lines


@pytest.mark.parametrize(("kept", "now"), [("ask", "auto"), ("auto", "ask")])
@pytest.mark.parametrize(
    ("source", "to", "branch"),
    [
        ("quiet", "repo", move.COPY_BRANCH),
        ("repo", "stealth", "chore/fr-placement-move-to-stealth"),
    ],
)
def test_under_pr_ask_a_pr_with_no_native_opener_is_left_to_the_operator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kept: str,
    now: str,
    source: str,
    to: str,
    branch: str,
) -> None:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    _settings(monkeypatch, pr=now)
    ctx, lines = _left(root, kept=kept, now=now, source=source, to=to)
    move._pr_command(ctx, branch, "the title", "the body\n")
    out = "\n".join(lines)
    assert "fr pr create" not in out.replace("`fr pr create` would refuse", "")
    assert f"as a draft from {branch} into main" in out
    assert str(move.state_path(root).parent / move.BODY_NAME) in out


def test_under_pr_auto_the_move_still_prints_fr_pr_create(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    _settings(monkeypatch)
    ctx, lines = _left(root, kept="auto", now="auto", source="quiet", to="repo")
    move._pr_command(ctx, move.COPY_BRANCH, "the title", "the body\n")
    assert lines and f"git switch {move.COPY_BRANCH} && fr pr create" in lines[0]


@pytest.mark.parametrize(("push", "pr"), [("ask", "auto"), ("auto", "ask")])
def test_under_ask_the_carry_branch_says_to_add_its_debug_journal_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, push: str, pr: str
) -> None:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    _settings(monkeypatch, push=push, pr=pr)
    lines: list[str] = []
    ctx = move.Ctx(root, "quiet", "repo", {}, lines.append)
    ctx.gate = writer.RemoteWriteGate(push, pr, FakePrompt())
    move._tell_late(ctx, move._Late((f"{ARTIFACT_ROOT}/specs/late.md",), (), ()))
    out = "\n".join(lines)
    assert "fr journal add --scope debug" in out
    assert "(`fr push`, `fr pr create`)" not in out
