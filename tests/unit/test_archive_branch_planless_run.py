"""`fr archive --branch` archives a planless, delivered run of that branch
(spec 2026-11-29-closeout-across-release R4, gh#1753)."""

from __future__ import annotations

from pathlib import Path

from tests.unit.test_archive_branch import (
    BRANCH,
    IMPL,
    SP,
    _base,
    _invoke,
    _merged,
    _write,
)

RUN = "2026-11-29-fix-bug"


def _planless(repo: Path, *, branch: str = BRANCH, deliver: str = "done") -> None:
    _write(
        repo,
        SP / "runs" / f"{RUN}.yaml",
        f"run: {RUN}\n"
        "workflow: fr-debugging@1\n"
        f"branch: {branch}\n"
        "started: '2026-11-29T09:00:00Z'\n"
        "cursor: deliver\n"
        "steps:\n"
        "  isolate: {state: done}\n"
        f"  deliver: {{state: {deliver}}}\n",
    )
    _write(repo, SP / "usage" / f"{RUN}.yaml", "schema_version: 1\n")


def test_a_planless_delivered_run_of_the_branch_is_archived(tmp_path, monkeypatch):
    repo = _base(tmp_path)
    _merged(repo, _planless)
    result = _invoke(monkeypatch, repo, ["archive", "--branch", BRANCH])
    assert result.exit_code == 0, result.output
    assert "held:" not in result.output
    assert (repo / IMPL / "runs" / f"{RUN}.yaml").is_file()
    assert (repo / IMPL / "usage" / f"{RUN}.yaml").is_file()
    assert not (repo / SP / "runs" / f"{RUN}.yaml").exists()
    assert f"archived: docs/superpowers/runs/{RUN}.yaml" in result.output


def test_a_planless_run_of_another_branch_stays_held(tmp_path, monkeypatch):
    repo = _base(tmp_path)
    _merged(repo, lambda r: _planless(r, branch="feat/other"))
    result = _invoke(monkeypatch, repo, ["archive", "--branch", BRANCH])
    assert result.exit_code == 0, result.output
    assert "names no plan and belongs to branch feat/other" in result.output
    assert (repo / SP / "runs" / f"{RUN}.yaml").is_file()


def test_a_planless_run_that_did_not_deliver_stays_held(tmp_path, monkeypatch):
    repo = _base(tmp_path)
    _merged(repo, lambda r: _planless(r, deliver="pending"))
    result = _invoke(monkeypatch, repo, ["archive", "--branch", BRANCH])
    assert result.exit_code == 0, result.output
    assert "names no plan and its deliver is not done" in result.output
    assert (repo / SP / "runs" / f"{RUN}.yaml").is_file()
