"""`archive_twin` covers journals, not just specs (2026-09-28-closeout-always
spec §F). ``ARCHIVE_TWIN_DIRS`` becomes a tuple of ``(live, done)`` pairs:
specs (today's), plus journals/{specs,plans,debug} against their
``implemented/journals/…`` twins — so a matrix ref to a journal resolves
before and after the archive sweep moves it, exactly as a spec ref already
does.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.acceptance.model import archive_twin
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import make_repo, row

runner = CliRunner()


def run_check(root: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    return runner.invoke(app, ["acceptance", "check"])


# ── archive_twin: every journal scope, both directions ──────────────────────


@pytest.mark.parametrize("scope_dir", ["specs", "plans", "debug"])
def test_archive_twin_journal_live_to_done(scope_dir: str) -> None:
    live = f"{ARTIFACT_ROOT}/journals/{scope_dir}/x.md"
    done = f"{ARTIFACT_ROOT}/implemented/journals/{scope_dir}/x.md"
    assert archive_twin(live) == done


@pytest.mark.parametrize("scope_dir", ["specs", "plans", "debug"])
def test_archive_twin_journal_done_to_live(scope_dir: str) -> None:
    live = f"{ARTIFACT_ROOT}/journals/{scope_dir}/x.md"
    done = f"{ARTIFACT_ROOT}/implemented/journals/{scope_dir}/x.md"
    assert archive_twin(done) == live


def test_archive_twin_specs_still_work_alongside_journals() -> None:
    """The existing spec pair is unaffected by adding the journal pairs."""
    assert archive_twin(f"{ARTIFACT_ROOT}/specs/x.md") == f"{ARTIFACT_ROOT}/implemented/specs/x.md"
    assert archive_twin(f"{ARTIFACT_ROOT}/implemented/specs/x.md") == f"{ARTIFACT_ROOT}/specs/x.md"


def test_archive_twin_unrelated_path_still_none() -> None:
    assert archive_twin("scripts/x.sh") is None


def test_archive_twin_no_cross_scope_match() -> None:
    """A plans-journal path is never mistaken for a debug or specs one."""
    assert archive_twin(f"{ARTIFACT_ROOT}/journals/plans/x.md") != (
        f"{ARTIFACT_ROOT}/implemented/journals/debug/x.md"
    )


# ── end-to-end: `fr acceptance check` survives a debug-journal archive ──────


def test_check_survives_debug_journal_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A matrix row citing a debug journal resolves both before and after the
    journal moves to implemented/journals/debug/ (mirroring the spec-archive
    guarantee `test_archived_ref_downgrades_to_warning` already pins)."""
    root = make_repo(
        tmp_path,
        row() + row(id="r2", origin=f'"own:{ARTIFACT_ROOT}/journals/debug/x.md"'),
    )
    journal = root / ARTIFACT_ROOT / "journals" / "debug" / "x.md"
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text("# debug journal\n")

    result = run_check(root, monkeypatch)
    assert result.exit_code == 0, result.output

    dest = root / ARTIFACT_ROOT / "implemented" / "journals" / "debug" / "x.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    journal.rename(dest)

    result = run_check(root, monkeypatch)
    assert result.exit_code == 0, result.output
    assert "names an archived path" in " ".join(result.output.split())


# ── R7: the reworded warning, and plan-dir refs stay errors ─────────────────


def test_twin_warning_names_no_removed_fix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review p2-r5: refs are resolved through the archive at read time, so the
    warning says where the ref resolved and asks for no retarget (that step is gone)."""
    root = make_repo(tmp_path, row(origin=f'"own:{ARTIFACT_ROOT}/specs/s.md"'))
    (root / f"{ARTIFACT_ROOT}/specs/s.md").rename(root / f"{ARTIFACT_ROOT}/implemented/specs/s.md")
    result = run_check(root, monkeypatch)
    assert result.exit_code == 0, result.output
    flat = " ".join(result.output.split())
    assert "names an archived path" in flat
    assert f"{ARTIFACT_ROOT}/implemented/specs/s.md" in flat
    assert "retarget" not in flat
    assert "did not perform" not in flat


def test_a_plan_dir_ref_resolves_at_its_archived_counterpart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p2-r5: `fr archive` moves a plan dir to implemented/plans/ and no
    longer retargets rows, so a ref to the live plan path resolves there."""
    root = make_repo(
        tmp_path, row() + row(id="r2", origin=f'"own:{ARTIFACT_ROOT}/plans/p1/_meta.yaml"')
    )
    done = root / f"{ARTIFACT_ROOT}/implemented/plans/p1"
    done.mkdir(parents=True)
    (done / "_meta.yaml").write_text("x: 1\n")
    result = run_check(root, monkeypatch)
    assert result.exit_code == 0, result.output
    assert f"{ARTIFACT_ROOT}/implemented/plans/p1/_meta.yaml" in " ".join(result.output.split())


def test_a_plan_dir_ref_with_no_counterpart_is_still_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path, row(origin=f'"own:{ARTIFACT_ROOT}/plans/p1/_meta.yaml"'))
    result = run_check(root, monkeypatch)
    assert result.exit_code == 1, result.output
    assert "ref does not resolve" in result.output


# ── R48: a level ref below the old root resolves below the new one ──────────


def test_a_ref_below_the_old_root_resolves_below_the_new_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 2026-12-09-quiet-cutover R48: rows keep naming `docs/superpowers/...` after the
    rename moved the files, and `fr acceptance check` still passes."""
    from fr.artifacts.paths import OLD_ARTIFACT_ROOT

    root = make_repo(
        tmp_path,
        row()
        + row(id="r2", origin=f'"own:{OLD_ARTIFACT_ROOT}/specs/s.md"')
        + row(id="r3", origin=f'"own:{OLD_ARTIFACT_ROOT}/plans/p1/_meta.yaml"'),
    )
    done = root / f"{ARTIFACT_ROOT}/implemented/plans/p1"
    done.mkdir(parents=True)
    (done / "_meta.yaml").write_text("x: 1\n")
    result = run_check(root, monkeypatch)
    assert result.exit_code == 0, result.output
    assert "ref does not resolve" not in result.output


def test_a_ref_below_the_old_root_naming_nothing_is_still_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.paths import OLD_ARTIFACT_ROOT

    root = make_repo(tmp_path, row(origin=f'"own:{OLD_ARTIFACT_ROOT}/specs/gone.md"'))
    result = run_check(root, monkeypatch)
    assert result.exit_code == 1, result.output
    assert "ref does not resolve" in result.output
