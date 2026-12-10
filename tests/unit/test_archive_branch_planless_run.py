"""`fr archive --branch` archives a planless, delivered run of that branch
(spec 2026-11-29-closeout-across-release R4, gh#1753)."""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT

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
    assert f"archived: {ARTIFACT_ROOT}/runs/{RUN}.yaml" in result.output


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


def test_a_planless_runs_pr_body_and_shape_files_move_with_its_cursor(tmp_path, monkeypatch):
    """l-tests-r6: the cursor's durable PR body render and its shape file follow it."""
    from fr.record.pr_body import durable_pr_body_path
    from fr.run.model import archived_run_path
    from fr.shape import shape_path

    def build(r: Path) -> None:
        _planless(r)
        body, shape = durable_pr_body_path(r, RUN), shape_path(r, RUN)
        _write(r, body.relative_to(r), "## Summary\n\nthe body\n")
        _write(r, shape.relative_to(r), "# Shape\n")

    repo = _base(tmp_path)
    _merged(repo, build)
    result = _invoke(monkeypatch, repo, ["archive", "--branch", BRANCH])
    assert result.exit_code == 0, result.output
    archived = archived_run_path(repo, RUN).parent
    for live in (durable_pr_body_path(repo, RUN), shape_path(repo, RUN)):
        assert not live.exists(), live
        assert (archived / live.name).is_file(), live.name


def test_a_planless_cursor_whose_branch_cannot_be_read_stays_held(tmp_path, monkeypatch):
    def build(r: Path) -> None:
        _planless(r)
        _write(r, SP / "runs" / f"{RUN}.yaml", "not: a cursor\n")

    repo = _base(tmp_path)
    _merged(repo, build)
    result = _invoke(monkeypatch, repo, ["archive", "--branch", BRANCH])
    assert result.exit_code == 0, result.output
    assert "names no plan and fr cannot read its branch" in result.output
    assert (repo / SP / "runs" / f"{RUN}.yaml").is_file()


def test_a_planless_cursor_whose_destination_exists_stays_held(tmp_path, monkeypatch):
    def build(r: Path) -> None:
        _planless(r)
        live = (r / SP / "runs" / f"{RUN}.yaml").read_text()
        _write(r, IMPL / "runs" / f"{RUN}.yaml", live)

    repo = _base(tmp_path)
    _merged(repo, build)
    result = _invoke(monkeypatch, repo, ["archive", "--branch", BRANCH])
    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert f"names no plan, and {ARTIFACT_ROOT}/implemented/runs/{RUN}.yaml already exists" in out
    assert (repo / SP / "runs" / f"{RUN}.yaml").is_file()
