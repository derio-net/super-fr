"""The repos manifest home is resolved when asked, never when fr.repos is imported (R15, #1701)."""

from __future__ import annotations

from pathlib import Path

import fr.repos
from fr.commands import repos_cmd


def test_default_manifest_follows_home_at_call_time(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("FR_REPOS_MANIFEST", raising=False)
    assert fr.repos.default_manifest() == tmp_path / ".config" / "fr" / "repos.yaml"
    assert repos_cmd._manifest_path(None) == tmp_path / ".config" / "fr" / "repos.yaml"


def test_the_env_override_wins(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("FR_REPOS_MANIFEST", str(tmp_path / "m.yaml"))
    assert repos_cmd._manifest_path(None) == tmp_path / "m.yaml"
