"""`fr run ready`: the listing as text and JSON, its fetch, its exit codes, and that it
leaves nothing behind (spec 2026-12-batch-ready-tickets R1, R5, R8-R10)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, git
from tests.unit.shipped_env import defaults_root
from tests.unit.test_run_ready import CLI_ONLY
from tests.unit.test_solo_publication import stealth_home, workspace
from tests.unit.test_solo_tickets import SHAPE
from tests.unit.test_unconverted_read import repo as old_layout

__all__ = ["old_layout", "stealth_home"]


def _ready(cwd: Path, *argv: str) -> tuple[int, str, str]:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd)}
    back = Path.cwd()
    os.chdir(cwd)
    try:
        result = CliRunner().invoke(app, ["run", "ready", *argv], env=env)
    finally:
        os.chdir(back)
    return result.exit_code, result.stdout, result.stderr


def _quiet(tmp_path: Path, monkeypatch, shape: str = SHAPE):
    wt, run = workspace(tmp_path, "quiet", shape=shape)
    shipped = defaults_root(tmp_path / "shipped", "workflows")
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(shipped))
    return tmp_path / "work", wt, run


def _state(*checkouts: Path) -> list[str]:
    """Every ref, worktree and status of *checkouts*."""
    return [
        git(c, *args)
        for c in checkouts
        for args in (["for-each-ref"], ["worktree", "list", "--porcelain"], ["status", "-s"])
    ]


def test_the_text_names_each_run_its_answers_and_what_is_withheld(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    code, out, _ = _ready(work)
    assert code == 0, out
    rid = feature_id_of("book")
    assert out.splitlines() == [
        rid,
        "  next             edit",
        "  station          editor",
        "  here, elsewhere  yes",
        "  not offered      solo staffing",
    ]


def test_the_text_names_the_phase_of_the_next_ticket(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.test_run_cli import _repo, _walk_grouped_with_plan, _write_shape
    from tests.unit.test_run_ready import _env
    from tests.unit.test_ticket_source import GROUPED

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", GROUPED)
    _walk_grouped_with_plan(root, shipped)
    _env(monkeypatch, tmp_path)
    _, out, _ = _ready(root)
    assert out.splitlines()[:2] == ["r1", "  next             edit phase/1"]


def test_delivered_runs_close_the_text_and_json_has_them_in_full(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run = _quiet(tmp_path, monkeypatch, CLI_ONLY)
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    code, out, _ = _ready(work)
    rid = feature_id_of("book")
    assert code == 0 and out.strip().splitlines()[-1] == (
        f"1 delivered, waiting for their merge: {rid}"
    )
    code, out, _ = _ready(work, "--json")
    data = json.loads(out)
    assert code == 0 and data["version"] == 1 and data["fetched"] is True
    assert data["runs"] == [] and data["unreadable"] == []
    assert (
        data["delivered"][0]["run"] == rid and data["delivered"][0]["unit"]["action"] == "complete"
    )


def test_no_live_runs_says_so(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.settings_repo import make_repo

    repo = make_repo(tmp_path)
    assert _ready(repo)[:2] == (0, "no live runs\n")


def test_an_unreadable_run_is_named_under_its_heading_and_exits_one(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run = _quiet(tmp_path, monkeypatch)
    git(work, "worktree", "remove", "--force", str(wt))
    code, out, _ = _ready(work)
    assert code == 1
    assert "Unreadable:\n  workspace feat/book: its directory is gone" in out


def test_a_placement_branch_in_the_old_layout_exits_two(old_layout: Path) -> None:
    code, out, err = _ready(old_layout, "--no-fetch")
    assert (code, out) == (2, "") and "old layout" in err


def test_under_repo_an_origin_with_no_default_ref_exits_two(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.test_run_ready import _env

    workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    git(work, "symbolic-ref", "-d", "refs/remotes/origin/HEAD")
    git(work, "update-ref", "-d", "refs/remotes/origin/main")
    code, out, err = _ready(work, "--no-fetch")
    assert (code, out) == (2, "") and "default" in err


def test_a_failed_fetch_and_an_unreadable_placement_exit_two(tmp_path: Path, monkeypatch) -> None:
    work, *_ = _quiet(tmp_path, monkeypatch)
    origin = git(work, "remote", "get-url", "origin").strip()
    git(work, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    code, _, err = _ready(work)
    assert code == 2 and "--no-fetch" in err
    code, out, err = _ready(work, "--no-fetch")
    assert code == 0 and "reading the last fetch" in err, (out, err)
    git(work, "remote", "set-url", "origin", origin)
    git(work, "update-ref", "-d", "refs/remotes/origin/fr")
    assert _ready(work, "--no-fetch")[0] == 2


def test_the_fetch_moves_tracking_refs_only_and_no_fetch_starts_no_network(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    origin = tmp_path / "origin.git"
    git(origin, "branch", "-q", "gone", "main")
    git(work, "fetch", "-q", "origin")
    git(origin, "branch", "-q", "-D", "gone")
    git(origin, "tag", "v1", "main")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(other))
    git(other, "commit", "-q", "--allow-empty", "-m", "moved")
    git(other, "push", "-q", "origin", "main")
    before = git(work, "for-each-ref", "refs/heads", "refs/tags")
    (work / ".git" / "FETCH_HEAD").unlink()
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp))
    assert _ready(work)[0] == 0
    assert git(work, "for-each-ref", "refs/heads", "refs/tags") == before
    assert git(work, "rev-parse", "origin/main") == git(other, "rev-parse", "HEAD")
    assert git(work, "rev-parse", "--verify", "-q", "refs/remotes/origin/gone")  # kept
    assert not (work / ".git" / "FETCH_HEAD").exists()
    assert not list(tmp.iterdir())
    snapshot = _state(work, wt)
    started: list[Any] = []
    real = subprocess.run

    def run_git(argv: Any, *a: Any, **k: Any) -> Any:
        if isinstance(argv, list) and {"fetch", "ls-remote", "push"} & set(argv):
            started.append(argv)
        return real(argv, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", run_git)
        code, out, _ = _ready(work, "--no-fetch", "--json")
    assert code == 0 and not started
    assert json.loads(out)["fetched"] is False
    assert _state(work, wt) == snapshot and not list(tmp.iterdir())


def test_a_branch_gone_from_the_origin_is_not_published(tmp_path: Path, monkeypatch) -> None:
    work, wt, run = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(tmp_path / "origin.git", "branch", "-q", "-D", "feat/book")
    code, out, _ = _ready(work, "--json")
    (row,) = json.loads(out)["runs"]
    assert code == 0 and row["elsewhere"] == {
        "ready": False,
        "reason": "product branch not on the origin",
    }
    assert git(work, "rev-parse", "--verify", "-q", "refs/remotes/origin/feat/book")


def test_a_repo_with_no_origin_lists_its_workspaces(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.test_run_cli import _repo, _write_shape

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "solo", SHAPE)
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))
    from tests.unit.test_run_cli import _invoke

    assert (
        _invoke(root, shipped, ["run", "start", "solo", "--branch", "b", "--run-id", "r"]).exit_code
        == 0
    )
    code, out, _ = _ready(root, "--json")
    (row,) = json.loads(out)["runs"]
    assert code == 0 and row["run"] == "r" and row["here"]["ready"]
    assert not row["elsewhere"]["ready"]


def test_no_fetch_reads_a_repos_own_workflow_without_a_fetch(tmp_path: Path, monkeypatch) -> None:
    """A workflow of the configuration branch is read at its reviewed tip, which a read of its
    own fetches: from the workspace, whose tip the command fetched in the main checkout."""
    from fr.config import protection
    from fr.config.space import quiet_checkout

    work, wt, _ = _quiet(tmp_path, monkeypatch)
    config = quiet_checkout(work)
    if not (config / ".git").exists():
        git(work, "worktree", "add", "-q", "-B", "fr-config", str(config), "origin/fr-config")
    own = config / ".fr" / "workflows" / "solo.yaml"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text(SHAPE.replace("[read, correct]", "[own]"))
    git(config, "add", "-A")
    git(config, "commit", "-qm", "own workflow")
    git(config, "push", "-q", "origin", "HEAD:fr-config")
    git(work, "fetch", "-q", "origin")
    enforced = protection.Enforced("acme/widgets", "fr-config")
    monkeypatch.setattr(protection, "protection_of", lambda *_a, **_k: enforced)
    monkeypatch.setattr(protection, "_origin_slug", lambda _root: "acme/widgets")
    heads = [Path(git(c, "rev-parse", "--absolute-git-dir").strip()) / "FETCH_HEAD"
             for c in (work, wt)]  # fmt: skip
    for head in heads:
        head.unlink(missing_ok=True)
    for argv in (["--no-fetch", "--json"], ["--json"]):
        code, out, err = _ready(work, *argv)
        assert code == 0, (out, err)
        assert json.loads(out)["runs"][0]["unit"]["skills"] == ["own"]
        assert not [head for head in heads if head.exists()]


def test_a_git_that_does_not_answer_exits_two(tmp_path: Path, monkeypatch) -> None:
    from fr.git import GitUnavailableError
    from fr.run import ready
    from fr.run.ready import refresh

    work, *_ = _quiet(tmp_path, monkeypatch)
    git(tmp_path / "origin.git", "branch", "-q", "new", "main")
    real = refresh.git_answer

    def hang(root: Path, *args: str, **kw: Any) -> Any:
        if args[0] == "fetch":
            raise GitUnavailableError("`git fetch` did not finish within 300s")
        return real(root, *args, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(refresh, "git_answer", hang)
        code, _, err = _ready(work)
    assert code == 2 and "did not finish" in err and "--no-fetch" in err

    def stall(*_a: Any, **_k: Any) -> None:
        raise GitUnavailableError("`git rev-parse` did not finish within 30s")

    monkeypatch.setattr(ready, "listing", stall)
    code, _, err = _ready(work, "--no-fetch")
    assert code == 2 and "did not finish" in err and "retry with --no-fetch" not in err


def test_a_blocked_branch_is_named_with_its_remedy_and_exits_one(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    origin = tmp_path / "origin.git"
    git(origin, "branch", "-q", "topic", "main")
    git(work, "fetch", "-q", "origin")
    git(origin, "branch", "-q", "-D", "topic")
    git(origin, "branch", "-q", "topic/x", "main")
    code, out, _ = _ready(work)
    assert code == 1 and f"{feature_id_of('book')}\n  next " in out
    assert "  branch topic/x: " in out
    assert "`git update-ref -d refs/remotes/origin/topic`" in out


def test_two_answers_with_two_reasons_have_a_line_each(tmp_path: Path, monkeypatch) -> None:
    work, *_ = _quiet(tmp_path, monkeypatch)
    code, out, _ = _ready(work)
    assert code == 0 and out.splitlines()[3:5] == [
        "  here             yes",
        "  elsewhere        no: cursor not published",
    ]


@pytest.fixture
def stale(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """A base clone and a workspace with a committed journal of an older schema, and the gate
    on."""
    from fr.artifacts.layout import repo_rel

    wt, _ = workspace(tmp_path, "repo", shape=SHAPE)
    shipped = defaults_root(tmp_path / "shipped", "workflows")
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(shipped))
    monkeypatch.delenv("FR_SKIP_MIGRATION")
    journal = wt / repo_rel("journal-plans", "book")
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text("<!-- fr:journal-schema=5 -->\n")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "a journal of an older fr")
    return tmp_path / "work", wt


def test_stale_artifacts_are_listed_and_never_migrated(stale: tuple[Path, Path]) -> None:
    work, wt = stale
    before = _state(work, wt)
    for root in (wt, work):
        code, out, err = _ready(root, "--no-fetch")
        assert code == 0 and "book\n  next             edit" in out, (out, err)
        assert "migrat" not in err and _state(work, wt) == before


def test_every_other_run_verb_still_meets_the_gate(stale: tuple[Path, Path], monkeypatch) -> None:
    from fr.artifacts import trigger

    _, wt = stale
    monkeypatch.setenv("FR_REPO_ROOT", str(wt))
    monkeypatch.setenv("FR_NON_INTERACTIVE", "1")
    monkeypatch.chdir(wt)
    for argv in (["status", "ready"], ["check"], ["gates", "ready"]):
        result = CliRunner().invoke(app, ["run", *argv])
        assert result.exit_code == 2 and trigger.STALE_REFUSAL in result.output, result.output


def test_a_checkout_below_only_the_old_root_is_refused(stale: tuple[Path, Path]) -> None:
    from fr.artifacts import paths

    _, wt = stale
    git(wt, "mv", paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT)
    code, out, err = _ready(wt, "--no-fetch")
    assert code == 2 and not out
    assert "fr run ready: " in err and "fr migrate artifacts --yes" in err


@pytest.fixture(autouse=True)
def _sandbox_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
