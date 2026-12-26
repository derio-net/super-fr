"""A git that is there but does not answer is no answer: the settings are refused, never the
defaults (super-fr#2253). A missing git, and no repository, keep the defaults."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.git_policy.writer import refuse_unattended_under_ask
from fr.placement import quiet
from fr.settings import SettingsError, load_settings
from fr.settings import load as settings_load
from fr.settings.load import default_commit, read_at_default

from tests.unit.settings_repo import land_on_main, make_repo
from tests.unit.test_placement_quiet import push_quiet_switch

ASK = "git:\n  push: ask\n"


@pytest.fixture(params=["repo", "quiet"])
def asking(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    root = make_repo(tmp_path)
    if request.param == "quiet":
        push_quiet_switch(root, f"placement: quiet\n{ASK}")
    else:
        land_on_main(root, ASK)
    return root


def _break_call(monkeypatch: pytest.MonkeyPatch, nth: int | None, error: Exception) -> list[int]:
    """Git call number *nth* (every one for None) raises *error*; the calls are counted."""
    real, calls = subprocess.run, [0]

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        calls[0] += 1
        if nth is None or calls[0] == nth:
            raise error
        return real(argv, *args, **kwargs)

    monkeypatch.setattr("fr.git.subprocess.run", run)
    quiet._CACHE.clear()
    settings_load._CACHE.clear()
    return calls


def test_no_single_slow_git_call_lifts_the_ask_hold(
    asking: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whichever call times out, the driver still holds the repo, and a later read is right."""
    for nth in range(1, 60):
        with monkeypatch.context() as patch:
            calls = _break_call(patch, nth, subprocess.TimeoutExpired(["git"], 30))
            assert refuse_unattended_under_ask(asking) is not None, f"call {nth}"
        assert load_settings(asking).settings.git.push == "ask", f"after call {nth}"
        if calls[0] < nth:
            break
    else:
        pytest.fail("the read never ran to its end")
    assert nth > 2


@pytest.mark.parametrize(
    "error", [subprocess.TimeoutExpired(["git"], 30), PermissionError("denied")]
)
@pytest.mark.parametrize(
    "read", [load_settings, default_commit, lambda root: read_at_default(root, "README.md")]
)
def test_a_git_that_does_not_answer_is_refused_by_every_reader(
    asking: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, read: Any
) -> None:
    _break_call(monkeypatch, None, error)
    with pytest.raises(SettingsError, match=r"did not finish|could not run git"):
        read(asking)


def test_a_repository_git_cannot_read_is_not_no_repository(asking: Path) -> None:
    (asking / ".git" / "config").write_text("[broken\n")
    with pytest.raises(SettingsError, match="config"):
        load_settings(asking)
    assert refuse_unattended_under_ask(asking) is not None


def test_a_missing_git_and_no_repository_keep_the_defaults(
    asking: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    assert load_settings(plain).settings.git.push == "auto"
    _break_call(monkeypatch, None, FileNotFoundError("git"))
    assert load_settings(asking).settings.git.push == "auto"
    assert default_commit(asking) is None and read_at_default(asking, "README.md") is None
