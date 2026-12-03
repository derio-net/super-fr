"""`fr triage state export` guards the repo it writes into (spec 2026-11-30-forge-text-redaction
R6): the destination checkout's `origin`, never the scope's state repo.

Real temporary git repos; the forge is `FakeGhClient`. Names are fictional (`acme/...`).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.cli import app
from fr.commands import triage_cmd
from fr.triage.model import Scope
from fr.triage.scope_config import ScopeDurable, write_durable
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient

PUBLIC = "acme/public-repo"
PRIVATE = "acme/private-repo"
SECRET = "acme/secret"
GROUP = f"{PUBLIC},{SECRET}"
SCOPE = Scope.group([PUBLIC, SECRET])
JUDGEMENTS = 'schema: 6\ntiers: [{n: 1, title: Now}]\nissues:\n  "secret#7": {tier: 1}\n'
NO_ORIGIN = "has no origin remote: its visibility was not checked"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def gh(monkeypatch: pytest.MonkeyPatch) -> FakeGhClient:
    client = FakeGhClient()
    client.visibility = {PUBLIC: "public", PRIVATE: "private", SECRET: "private"}
    reads: list[str] = []
    real = client.repo_visibility

    def spy(repo: str) -> str:
        reads.append(repo)
        return real(repo)

    client.repo_visibility = spy  # type: ignore[method-assign]
    client.reads = reads  # type: ignore[attr-defined]
    monkeypatch.setattr(triage_cmd, "make_visibility_client", lambda: client)
    return client


def _state(root: Path, state_repo: str | None = PRIVATE) -> Path:
    root.mkdir(parents=True)
    (root / "judgements.yaml").write_text(JUDGEMENTS, encoding="utf-8")
    if state_repo:
        write_durable(root, ScopeDurable(state_repo=state_repo))
    return root


def _checkout(root: Path, origin: str | None) -> Path:
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    if origin:
        _git(root, "remote", "add", "origin", origin)
    return root


def _export(state: Path, to: Path) -> tuple[int, str]:
    r = CliRunner().invoke(
        app, ["triage", "state", "export", "--to", str(to), "--repo", GROUP, "--dir", str(state)]
    )
    return r.exit_code, " ".join(r.output.split())


def test_a_public_destination_is_refused_naming_it(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", f"https://github.com/{PUBLIC}.git")
    code, out = _export(state, dest / "triage")
    assert code == 2 and f"export destination {PUBLIC}" in out
    assert not (dest / "triage").exists()


def test_a_private_destination_exports(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", f"https://github.com/{PRIVATE}.git")
    code, out = _export(state, dest)
    assert code == 0, out


def test_an_unreadable_destination_visibility_is_refused(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", "https://github.com/acme/unknown-repo.git")
    code, out = _export(state, dest)
    assert code == 2 and "cannot read the visibility of the export destination" in out


def test_an_origin_on_another_host_is_refused_naming_the_host(
    tmp_path: Path, gh: FakeGhClient
) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", "https://gitlab.example.com/acme/public-repo.git")
    code, out = _export(state, dest)
    assert code == 2 and "gitlab.example.com" in out and "cannot read the visibility" in out
    assert not (dest / SCOPE.name).exists()


def test_a_directory_in_no_checkout_exports_and_says_so(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s")
    code, out = _export(state, tmp_path / "plain" / "triage")
    assert code == 0, out
    assert NO_ORIGIN in out


def test_a_checkout_with_no_origin_exports_and_says_so(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", None)
    code, out = _export(state, dest)
    assert code == 0, out
    assert NO_ORIGIN in out


def test_the_scopes_state_repo_is_never_read(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s", state_repo=PUBLIC)  # public: it would refuse if it were read
    dest = _checkout(tmp_path / "d", f"https://github.com/{PRIVATE}.git")
    code, out = _export(state, dest)
    assert code == 0, out
    assert PUBLIC not in gh.reads  # type: ignore[attr-defined]


def test_the_default_refusal_texts_name_the_state_repo() -> None:
    from fr.triage.privacy import refusal, unreadable

    assert "this scope's state repo acme/x is public" in refusal("k#1", "acme/y", "acme/x")
    assert unreadable("acme/x").startswith("cannot read the visibility of the state repo acme/x")
    assert "this export destination acme/x is public" in refusal(
        "k#1", "acme/y", "acme/x", "export destination"
    )


# ---- fail-closed review fixes (p3-sec-export-guard)


def test_a_checkout_with_remotes_but_no_origin_checks_every_remote(
    tmp_path: Path, gh: FakeGhClient
) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", None)
    _git(dest, "remote", "add", "upstream", f"https://github.com/{PUBLIC}.git")
    code, out = _export(state, dest)
    assert code == 2 and f"export destination {PUBLIC}" in out
    assert NO_ORIGIN not in out


def test_a_push_url_on_a_public_repo_is_refused_though_the_fetch_url_is_private(
    tmp_path: Path, gh: FakeGhClient
) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", f"https://github.com/{PRIVATE}.git")
    _git(dest, "remote", "set-url", "--push", "origin", f"https://github.com/{PUBLIC}.git")
    code, out = _export(state, dest)
    assert code == 2 and f"export destination {PUBLIC}" in out
    assert not (dest / SCOPE.name).exists()


def test_a_push_url_on_another_host_is_refused(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", f"https://github.com/{PRIVATE}.git")
    _git(dest, "remote", "set-url", "--push", "origin", "https://gitlab.example.com/acme/x.git")
    code, out = _export(state, dest)
    assert code == 2 and "gitlab.example.com" in out


def test_a_nested_checkout_under_to_is_the_one_judged(tmp_path: Path, gh: FakeGhClient) -> None:
    state = _state(tmp_path / "s")
    outer = _checkout(tmp_path / "d", f"https://github.com/{PRIVATE}.git")
    _checkout(outer / SCOPE.name, f"https://github.com/{PUBLIC}.git")
    code, out = _export(state, outer)
    assert code == 2 and f"export destination {PUBLIC}" in out


def test_a_git_failure_other_than_not_a_repository_refuses(
    tmp_path: Path, gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import triage_state_cmd

    state = _state(tmp_path / "s")
    real = triage_state_cmd._git

    def broken(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if args[:1] == ("rev-parse",):
            return subprocess.CompletedProcess(args, 128, "", "fatal: detected dubious ownership")
        return real(cwd, *args)

    monkeypatch.setattr(triage_state_cmd, "_git", broken)
    code, out = _export(state, tmp_path / "d")
    assert code == 2 and "refusing to export" in out
    assert NO_ORIGIN not in out


@pytest.mark.parametrize(
    "origin",
    [
        f"git@github.com:{PUBLIC}.git",
        f"ssh://git@github.com/{PUBLIC}.git",
        f"https://github.com/{PUBLIC}",
        "https://github.com/Acme/Public-Repo.git",
    ],
)
def test_every_url_shape_of_a_public_destination_is_refused(
    tmp_path: Path, gh: FakeGhClient, origin: str
) -> None:
    """p3-r1: scp, ssh://, no `.git` and mixed case all reach the guard; an unknown spelling
    reads as unreadable, so it refuses too."""
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", origin)
    code, out = _export(state, dest / "triage")
    assert code == 2, out
    assert not (dest / "triage").exists()


def test_a_destination_path_that_does_not_exist_yet_is_judged_by_its_checkout(
    tmp_path: Path, gh: FakeGhClient
) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", f"https://github.com/{PUBLIC}.git")
    code, out = _export(state, dest / "a" / "b" / "c")
    assert code == 2 and f"export destination {PUBLIC}" in out
    assert not (dest / "a").exists()


def test_a_symlinked_destination_is_judged_by_the_checkout_it_points_into(
    tmp_path: Path, gh: FakeGhClient
) -> None:
    state = _state(tmp_path / "s")
    dest = _checkout(tmp_path / "d", f"https://github.com/{PUBLIC}.git")
    link = tmp_path / "link"
    link.symlink_to(dest, target_is_directory=True)
    code, out = _export(state, link)
    assert code == 2 and f"export destination {PUBLIC}" in out


def test_git_missing_refuses(
    tmp_path: Path, gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.commands.triage_state_cmd as state_cmd

    def no_git(*args: object, **kw: object) -> object:
        raise FileNotFoundError("git")

    state = _state(tmp_path / "s")
    dest = tmp_path / "d"
    dest.mkdir()
    monkeypatch.setattr(state_cmd.subprocess, "run", no_git)
    code, out = _export(state, dest)
    assert code == 2 and "cannot run git" in out


def test_git_runs_in_the_c_locale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """p3-r2: "not a git repository" is matched in English, so git must speak English."""
    import fr.commands.triage_state_cmd as state_cmd

    seen: dict[str, str] = {}
    real = state_cmd.subprocess.run

    def spy(*args: object, **kw: object) -> object:
        seen.update(kw.get("env") or {})  # type: ignore[arg-type]
        return real(*args, **kw)  # type: ignore[arg-type]

    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    monkeypatch.setattr(state_cmd.subprocess, "run", spy)
    assert state_cmd._destination_toplevel(tmp_path) is None
    assert seen.get("LC_ALL") == "C"
