"""The herdr-core scenario fixture commits only in a repository it created.

`tests/scenarios/fixtures/herdr-core.py::_checkout` used to run `git commit --allow-empty`
in the current directory, so a scenario started inside a real checkout left `fixture`
commits on that checkout's branch. It now makes its own repository and refuses any other.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
from pathlib import Path

import pytest

FIXTURE = Path(__file__).resolve().parents[1] / "scenarios" / "fixtures" / "herdr-core.py"


def _load():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("herdr_core_fixture", FIXTURE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(repo: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout.strip()


def test_a_run_inside_a_checkout_leaves_its_head_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outer = tmp_path / "outer"
    outer.mkdir()
    _git(outer, "init", "-q")
    _git(outer, "commit", "-q", "--allow-empty", "-m", "base")
    head = _git(outer, "rev-parse", "HEAD")
    inner = outer / "sub"
    inner.mkdir()
    state = tmp_path / "state" / "hc.json"
    state.parent.mkdir()
    monkeypatch.setenv("HC_STUB_STATE", str(state))
    monkeypatch.chdir(inner)

    made = Path(_load()._checkout())

    assert _git(outer, "rev-parse", "HEAD") == head
    assert _git(outer, "rev-list", "--count", "HEAD") == "1"
    assert made != outer and outer not in made.parents
    assert Path(_git(made, "rev-parse", "--show-toplevel")).resolve() == made
    assert _git(made, "log", "--format=%s") == "fixture"
    assert Path.cwd().resolve() == made


def test_a_toplevel_other_than_its_own_directory_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load()
    outer = tmp_path / "outer"
    outer.mkdir()
    _git(outer, "init", "-q")
    _git(outer, "commit", "-q", "--allow-empty", "-m", "base")
    head = _git(outer, "rev-parse", "HEAD")
    monkeypatch.setenv("HC_STUB_STATE", str(outer / "state.json"))
    monkeypatch.chdir(outer)  # never the repository the suite runs in, whatever the code does
    # mkdtemp lands inside `outer`; an init that silently fails would leave `outer` the toplevel
    real = subprocess.run

    def no_init(argv, *a, **k):  # type: ignore[no-untyped-def]
        if "init" in argv:
            return real(["true"], *a, **k)
        return real(argv, *a, **k)

    monkeypatch.setattr(subprocess, "run", no_init)
    with pytest.raises(SystemExit, match="refusing to commit"):
        module._checkout()
    assert _git(outer, "rev-parse", "HEAD") == head
