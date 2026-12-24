"""No test writes the operator's own fr config or cache (review p3-r6).

`tests/conftest.py`'s autouse `_home_off_the_operators_machine` points `HOME` (and so
every fr config and cache root: `~/.config/fr/forge.yaml`, `~/.config/fr/host-id`,
`~/.cache/fr/triage/`) at a per-test tmp dir. Before it existed, a test that restored a
state ref (`apply_durable` -> `forgeapi.write_default`) wrote the operator's real
`~/.config/fr/forge.yaml`. These tests fail if any of those paths resolves under, or
writes to, the home the suite started with.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fr import forgeapi
from fr.triage.model import Scope, legacy_state_dir
from fr.triage.scope_config import host_id_path

from tests.conftest import OPERATOR_HOME


def _snapshot(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def test_fr_config_and_cache_roots_are_not_the_operators() -> None:
    for path in (
        forgeapi.config_path(),
        host_id_path(),
        legacy_state_dir(Scope(kind="repo", target="o/r")),
        Path.home(),
    ):
        assert not path.is_relative_to(OPERATOR_HOME), path


def test_writing_the_forge_default_never_touches_the_operators_file() -> None:
    real = OPERATOR_HOME / ".config" / "fr" / "forge.yaml"
    before = _snapshot(real)

    assert forgeapi.write_default("rest") is True

    assert _snapshot(real) == before
    assert forgeapi.config_path().read_text() == "api: rest\n"


def test_each_test_gets_a_fresh_home() -> None:
    """Run twice in one session (here and above), the write above must not leak here."""
    assert not forgeapi.config_path().exists()


def test_a_global_git_config_write_never_reaches_the_operators_file() -> None:
    """p4-o1: the sandboxed home's own `.gitconfig` is git's global config, holding only
    the operator's identity read once at session start and what keeps git's background
    maintenance off; the real file is never lent, so
    a test's `git config --global` leaves it byte-identical."""
    import os
    import subprocess

    from tests.conftest import OPERATOR_GIT_IDENTITY, OPERATOR_GITCONFIG

    before = _snapshot(OPERATOR_GITCONFIG)
    own = Path.home() / ".gitconfig"
    assert os.environ["GIT_CONFIG_GLOBAL"] == str(own)

    subprocess.run(["git", "config", "--global", "sandbox.probe", "written"], check=True)

    assert _snapshot(OPERATOR_GITCONFIG) == before
    assert "sandbox.probe" not in (before or b"").decode(errors="replace")
    assert "written" in own.read_text()
    for key, value in OPERATOR_GIT_IDENTITY.items():
        got = subprocess.run(
            ["git", "config", "--global", "--get", key], capture_output=True, text=True
        )
        assert got.stdout.strip() == value


def test_no_git_of_a_test_starts_maintenance_in_the_background(tmp_path: Path) -> None:
    """A fetch, a commit and a push each start `git maintenance run --auto` (or `gc --auto`),
    which goes on after they return. It rewrote a test origin's `objects/info/packs` while the
    test cloned it: `fatal: hardlink different from source` (CI run 51193593234)."""
    trace = tmp_path / "trace"
    env = {**os.environ, "GIT_TRACE": str(trace)}

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, env=env, check=True, capture_output=True)

    git("init", "-q", "--bare", "-b", "main", "origin.git")
    git("clone", "-q", "origin.git", "work")
    git("-C", "work", "-c", "user.name=t", "-c", "user.email=t@t",
        "commit", "-q", "--allow-empty", "-m", "one")  # fmt: skip
    git("-C", "work", "push", "-q", "origin", "HEAD:main")
    git("-C", "work", "fetch", "-q", "origin")

    said = trace.read_text()
    assert "fetch" in said
    started = [x for x in said.splitlines() if "maintenance run" in x or "gc --auto" in x]
    assert started == []


def test_undoing_a_tests_patches_never_restores_the_operators_home(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The session sandbox (review p6-r10): `HOME` under the per-test one is a sandbox too,
    so `monkeypatch.undo()` and an `fr` child started outside a test's patch never see the
    operator's home."""
    from tests.conftest import _real_home

    monkeypatch.undo()
    home = Path(os.environ["HOME"])
    assert home != OPERATOR_HOME and home != _real_home()
    assert not home.is_relative_to(_real_home() / ".cache")
    child = subprocess.run(
        [sys.executable, "-c", "import os; print(os.environ['HOME'])"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert Path(child.stdout.strip()) == home


def test_the_session_check_names_what_the_suite_added_to_the_real_triage_cache() -> None:
    from tests.conftest import REAL_TRIAGE_CACHE, _real_home, new_cache_entries

    assert REAL_TRIAGE_CACHE == _real_home() / ".cache" / "fr" / "triage"
    assert new_cache_entries(frozenset({"a"}), frozenset({"a", "o--r", ".x"})) == [".x", "o--r"]
    assert new_cache_entries(frozenset({"a", "b"}), frozenset({"a"})) == []
