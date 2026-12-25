"""Under quiet, `fr migrate artifacts`, `fr validate artifacts` and the CLI-entry trigger
see the artifacts in the fr worktree's `features/*/*/`, and a migration commits there, one
commit per feature path (spec 2026-11-04 R23; review p3-r4).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from fr.artifacts.commit import commit_migration
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import iter_artifact_paths
from fr.artifacts.runner import run_migrations
from fr.isolation.hostworktree import HostWorktreeTarget

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_clean_layout import make
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

STALE = "schema_version: 2\nplan: {slug}\ntarget_repo: derio-net/q\nfr_version: '>=3.0.0,<4.0.0'\n"


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    return state.worktree, fr_root


def _stale_plan(fr_root: Path, feature: str, slug: str) -> Path:
    directory = make(fr_root, "2026-11", feature, branch=f"feat/{feature}")
    meta = directory / "plans" / slug / "_meta.yaml"
    meta.parent.mkdir(parents=True)
    meta.write_text(STALE.format(slug=f"2026-11-{feature}--{slug}"))
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", f"chore(fr): plan {slug}")
    return meta


def test_iter_paths_finds_every_feature_roots_artifacts(ws: tuple[Path, Path]) -> None:
    wt, fr_root = ws
    mine = _stale_plan(fr_root, "q", "a")
    theirs = _stale_plan(fr_root, "other", "b")
    found = list(iter_artifact_paths(wt, "plan"))
    assert mine in found and theirs in found


def test_repo_output_is_unchanged(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    meta = repo / KIND_DIRS["plan"] / "p" / "_meta.yaml"
    meta.parent.mkdir(parents=True)
    meta.write_text(STALE.format(slug="p"))
    assert list(iter_artifact_paths(repo, "plan")) == [meta]


def test_a_migration_commits_only_the_callers_feature_and_reports_the_other(
    ws: tuple[Path, Path],
) -> None:
    """Another branch's feature root may be live in its own workspace: it is reported,
    never rewritten or committed from here (R23, security review of p3-r4)."""
    wt, fr_root = ws
    mine = _stale_plan(fr_root, "q", "a")
    theirs = _stale_plan(fr_root, "other", "b")
    theirs_before = theirs.read_text()
    before = git(fr_root, "rev-parse", "HEAD").strip()
    report = run_migrations(wt, dry_run=False)
    assert report.changed_paths == (mine,)
    assert report.elsewhere == (theirs,)
    assert theirs.read_text() == theirs_before
    outcome = commit_migration(wt, report, fr_version="9.9.9")
    assert outcome.committed, outcome.reason
    log = git(fr_root, "log", "--format=%x00%s", "--name-only", f"{before}..HEAD")
    commits = [[n for n in b.split("\n")[1:] if n.strip()] for b in log.split("\x00")[1:]]
    assert commits == [["features/2026-11/q/plans/a/_meta.yaml"]]
    assert not git(fr_root, "status", "--porcelain", "--untracked-files=no").strip()


def test_migrate_artifacts_reports_another_features_stale_artifact(
    ws: tuple[Path, Path],
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root = ws
    _stale_plan(fr_root, "other", "b")
    env = {**os.environ, "FR_REPO_ROOT": str(wt)}
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)
    flat = " ".join(result.output.split())
    assert "another feature's, not migrated here" in flat and "other/plans/b" in flat, flat


def test_validate_artifacts_sees_a_stale_plan_in_the_fr_worktree(ws: tuple[Path, Path]) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root = ws
    _stale_plan(fr_root, "other", "b")
    env = {**os.environ, "FR_REPO_ROOT": str(wt)}
    result = CliRunner().invoke(app, ["validate", "artifacts"], env=env)
    assert result.exit_code != 0, result.output
    assert "other/plans/b" in result.output


@pytest.mark.parametrize("allow", [False, True])
def test_validation_names_the_carried_journals_workspace_and_does_not_write(
    ws: tuple[Path, Path], allow: bool
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root = ws
    feature = make(fr_root, "2026-11", "carried", branch="fix/other")
    journal = feature / "debug/carried.md"
    journal.parent.mkdir()
    original = b"<!-- fr:journal-schema=5 -->\n# Journal: carried\n"
    journal.write_bytes(original)
    args = ["validate", "artifacts", "--kind", "journal"]
    if allow:
        args.append("--allow-migratable")
    result = CliRunner().invoke(app, args, env={"FR_REPO_ROOT": str(wt)})
    assert result.exit_code == (0 if allow else 1), result.output
    assert "fr isolation exec --branch fix/other -- fr migrate artifacts --yes" in result.output
    assert journal.read_bytes() == original


def test_a_merged_own_root_is_frozen_and_reported_never_rewritten(
    ws: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Once the caller's own feature has merged its root is frozen too (spec
    2026-12-09-quiet-cutover R27): the migration writes only an unmerged own root."""
    from fr.artifacts.validate import validate_repo
    from fr.placement import merged

    wt, fr_root = ws
    mine = _stale_plan(fr_root, "q", "a")
    before_text = mine.read_text()
    journal = mine.parent / "journal.md"
    original = b"<!-- fr:journal-schema=5 -->\n# Journal: a\n"
    journal.write_bytes(original)
    real = merged.merged_features

    def says_merged(space, product_root, **kw):  # type: ignore[no-untyped-def]
        view = real(space, product_root, **kw)
        found = merged.MergedFeature("2026-11-q", mine.parents[2], "feat/q", "0" * 40, (), 0, False)
        return merged.MergedView(view.ref, (found,), (), view.notices)

    monkeypatch.setattr(merged, "merged_features", says_merged)

    report = run_migrations(wt, dry_run=False)

    assert report.changed_paths == ()
    assert set(report.elsewhere) == {mine, journal}
    assert mine.read_text() == before_text

    (issue,) = validate_repo(wt, kind_name="journal").issues
    assert "frozen" in issue.message and "migrate artifacts --yes" not in issue.message
    assert journal.read_bytes() == original


# --- a link below a feature's directory (gh#2027) ------------------------------------------

STALE_JOURNAL = "<!-- fr:journal-schema=5 -->\n# Journal: a\n"


def _linked(fr_root: Path, tmp_path: Path, feature: str, link: str) -> tuple[Path, Path]:
    """(the link at *link* in *feature*'s directory, committed; the stale journal outside the
    checkout that it leads to)."""
    outside = tmp_path / f"outside-{feature}"
    journal = outside / "a/journal.md"
    journal.parent.mkdir(parents=True)
    journal.write_text(STALE_JOURNAL)
    at = make(fr_root, "2026-11", feature, branch=f"feat/{feature}") / link
    at.parent.mkdir(parents=True, exist_ok=True)
    at.symlink_to({"plans": outside, "plans/a": outside / "a"}.get(link, journal))
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "a link")
    return at, journal


@pytest.mark.parametrize("link", ["plans", "plans/a", "plans/a/journal.md"])
def test_a_migration_neither_writes_through_a_nested_link_nor_replaces_it(
    ws: tuple[Path, Path], tmp_path: Path, link: str
) -> None:
    wt, fr_root = ws
    at, outside = _linked(fr_root, tmp_path, "q", link)
    report = run_migrations(wt, dry_run=False)
    assert outside.read_text() == STALE_JOURNAL
    assert at.is_symlink()
    assert report.changed_paths == ()
    assert [(f.path, "is a link" in f.error) for f in report.failed] == [(at, True)]


@pytest.mark.parametrize("dangling", [False, True])
@pytest.mark.parametrize("link", ["acceptance.yaml", "plans", "debug/d.md"])
def test_the_gate_stops_at_a_link_in_the_own_feature_alone(
    ws: tuple[Path, Path], tmp_path: Path, link: str, dangling: bool
) -> None:
    """With nothing else stale: what the link stands for cannot be told, and a command that
    read on would miss it (review d-r19)."""
    from fr.artifacts.runner import inspection_failures, is_stale

    wt, fr_root = ws
    make(fr_root, "2026-11", "q", branch="feat/q")
    theirs, _ = _linked(fr_root, tmp_path, "other", link)
    assert not is_stale(wt) and inspection_failures(wt) == ()
    at = fr_root / "features/2026-11/q" / link
    at.parent.mkdir(parents=True, exist_ok=True)
    at.symlink_to(tmp_path / "none" if dangling else theirs.resolve())
    assert is_stale(wt)
    assert [f.path for f in inspection_failures(wt)] == [at]


def test_another_features_link_fails_no_migration_here(
    ws: tuple[Path, Path], tmp_path: Path
) -> None:
    """Anyone can push one: it must not stop the other branches' workspaces."""
    wt, fr_root = ws
    mine = _stale_plan(fr_root, "q", "a")
    _, outside = _linked(fr_root, tmp_path, "other", "plans")
    report = run_migrations(wt, dry_run=False)
    assert report.failed == () and report.changed_paths == (mine,)
    assert outside.read_text() == STALE_JOURNAL


@pytest.mark.parametrize("link", ["plans", "plans/a", "plans/a/journal.md"])
def test_validation_names_a_nested_link_and_judges_nothing_behind_it(
    ws: tuple[Path, Path], tmp_path: Path, link: str
) -> None:
    from fr.artifacts.validate import validate_repo

    wt, fr_root = ws
    at, _ = _linked(fr_root, tmp_path, "other", link)
    (issue,) = validate_repo(wt).issues
    assert issue.path == at and "is a link" in issue.message


@pytest.mark.parametrize("feature", ["q", "other"])
@pytest.mark.parametrize("kind", [None, "feature", "record", "journal", "plan"])
def test_validation_names_every_link_wherever_it_is(
    ws: tuple[Path, Path], tmp_path: Path, feature: str, kind: str | None
) -> None:
    """One link hides no other, nor stops the run (review d-r3, d-r4)."""
    from fr.artifacts.validate import validate_repo

    wt, fr_root = ws
    here = make(fr_root, "2026-11", feature, branch=f"feat/{feature}")
    (tmp_path / "outside").mkdir()
    links = [here / n for n in ("runs/r/records", "runs/s", "debug", "evidence", "spec.md", "x")]
    for link in links:
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(tmp_path / "outside")
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "links")
    git(fr_root, "push", "-q", "origin", "fr")
    issues = validate_repo(wt, kind_name=kind).issues
    assert sorted(i.path for i in issues) == sorted(links), issues
    assert all("is a link" in i.message for i in issues)


def test_validation_of_the_own_features_linked_runs_folder_goes_on(
    ws: tuple[Path, Path], tmp_path: Path
) -> None:
    from fr.artifacts.validate import validate_repo

    wt, fr_root = ws
    at, _ = _linked(fr_root, tmp_path, "q", "runs")
    (issue,) = validate_repo(wt).issues
    assert issue.path == at and "is a link" in issue.message


@pytest.mark.parametrize("feature", ["q", "other"])
@pytest.mark.parametrize("link", ["after-merge", "after-merge/merged.yaml"])
def test_a_linked_merge_record_is_refused_by_name_and_validation_goes_on(
    ws: tuple[Path, Path], tmp_path: Path, feature: str, link: str
) -> None:
    """It may say that its feature merged, so it never reads as "it has not": whichever feature
    it is, nothing is migrated or written until the link is gone (reviews d-r7, d-r10, d-r17)."""
    from fr.artifacts.runner import is_stale
    from fr.artifacts.validate import validate_repo
    from fr.placement.ledger import known_merged
    from fr.settings import SettingsError

    wt, fr_root = ws
    mine = _stale_plan(fr_root, "q", "a")
    before = mine.read_text()
    if feature == "q":
        (tmp_path / "outside").mkdir()
        at = mine.parents[2] / link
        at.parent.mkdir(exist_ok=True)
        at.symlink_to(tmp_path / "outside")
    else:
        at, _ = _linked(fr_root, tmp_path, feature, link)
    for ask in (
        lambda: run_migrations(wt, dry_run=False),
        lambda: is_stale(wt),
        lambda: known_merged(wt, "2026-11-q"),
    ):
        with pytest.raises(SettingsError, match=f"{re.escape(str(at))} is a link"):
            ask()
    assert mine.read_text() == before
    named = {i.path: i.message for i in validate_repo(wt).issues}
    # The placement's root: which merged features changed since their merge cannot be told.
    assert set(named) == {at, mine, fr_root} and "is a link" in named[at]


def test_a_copy_of_the_branch_keeps_a_linked_merge_record_a_link(
    ws: tuple[Path, Path], tmp_path: Path
) -> None:
    """A reader works from a copy while the checkout holds a file of the old layout. The record
    missing there would read as "it has not merged" (review d-r13)."""
    from fr.artifacts.layout import layout_for
    from fr.artifacts.paths import KIND_DIRS, snapshot_source
    from fr.ops.placement_writes import ops_journal
    from fr.placement.ledger import known_merged
    from fr.settings import SettingsError

    wt, fr_root = ws
    _linked(fr_root, tmp_path, "q", "after-merge/merged.yaml")
    git(fr_root, "push", "-q", "origin", "fr")
    old = fr_root / "features/feat__old" / KIND_DIRS["plan"] / "p/_meta.yaml"
    old.parent.mkdir(parents=True)
    old.write_text("slug: p\n")
    assert snapshot_source(layout_for(wt, read_only=True).root) is not None
    for ask in (lambda: known_merged(wt), lambda: ops_journal(wt, "2026-11-q--a")):
        with pytest.raises(SettingsError, match="is a link"):
            ask()


@pytest.mark.parametrize("yes", [False, True], ids=["preview", "--yes"])
def test_a_link_in_the_shared_epic_root_is_named_and_fails_nobodys_migration(
    ws: tuple[Path, Path], tmp_path: Path, yes: bool
) -> None:
    """Review d-r25: the preview and the run say the same."""
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root = ws
    (tmp_path / "notes.md").write_text("x\n")
    at = fr_root / "epics/e/notes.md"
    at.parent.mkdir(parents=True)
    at.symlink_to(tmp_path / "notes.md")
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "a link")
    git(fr_root, "push", "-q", "origin", "fr")
    args = ["migrate", "artifacts", *(["--yes"] if yes else [])]
    result = CliRunner().invoke(app, args, env={**os.environ, "FR_REPO_ROOT": str(wt)})
    assert result.exit_code == 0, result.output
    assert "epics/e/notes.md is a link" in result.output


@pytest.mark.parametrize("yes", [False, True], ids=["preview", "--yes"])
def test_a_linked_epic_root_is_named(ws: tuple[Path, Path], tmp_path: Path, yes: bool) -> None:
    """Review d-r32: every epic is passed over, so it is not all current."""
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root = ws
    (tmp_path / "epics").mkdir()
    (fr_root / "epics").symlink_to(tmp_path / "epics", target_is_directory=True)
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "a link")
    git(fr_root, "push", "-q", "origin", "fr")
    args = ["migrate", "artifacts", *(["--yes"] if yes else [])]
    result = CliRunner().invoke(app, args, env={**os.environ, "FR_REPO_ROOT": str(wt)})
    assert f"{fr_root / 'epics'} is a link" in result.output, result.output


@pytest.mark.parametrize("link", ["plans", "plans/p"])
def test_no_fr_ops_command_takes_a_linked_plan_of_the_placement_branch(
    ws: tuple[Path, Path], tmp_path: Path, link: str
) -> None:
    """Review d-r28: the absolute path is the one fr prints there."""
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root = ws
    outside = tmp_path / "outside"
    (outside / "p").mkdir(parents=True)
    at = make(fr_root, "2026-11", "other", branch="feat/other") / link
    at.parent.mkdir(exist_ok=True)
    at.symlink_to(outside if link == "plans" else outside / "p", target_is_directory=True)
    plan = fr_root / "features/2026-11/other/plans/p"
    for args in (["stub", "--yes"], ["trust"], ["status"]):
        result = CliRunner().invoke(app, ["ops", *args, "--plan", str(plan)])
        assert result.exit_code == 2 and "is a link" in result.output, result.output
    assert list((outside / "p").iterdir()) == []


@pytest.mark.parametrize("yes", [False, True], ids=["preview", "--yes"])
@pytest.mark.parametrize("target", ["features", "."])
def test_a_linked_epic_root_gives_no_way_into_another_feature(
    ws: tuple[Path, Path], target: str, yes: bool
) -> None:
    """Review d-r34: what `epics` leads to there has ordinary paths."""
    from fr.cli import app
    from fr.epic.root import EpicRootRefused, commit_epic
    from typer.testing import CliRunner

    wt, fr_root = ws
    theirs = _stale_plan(fr_root, "other", "b")
    before = theirs.read_text()
    (fr_root / "epics").symlink_to(target)
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "a link")
    git(fr_root, "push", "-q", "origin", "fr")
    args = ["migrate", "artifacts", *(["--yes"] if yes else [])]
    result = CliRunner().invoke(app, args, env={**os.environ, "FR_REPO_ROOT": str(wt)})
    assert result.exit_code == 0 and "epics is a link" in result.output, result.output
    assert "another feature's, not migrated here" in result.output  # review d-r35
    assert "migrated (epic root):" not in result.output.replace("not migrated (epic root):", "")
    assert theirs.read_text() == before
    with pytest.raises(EpicRootRefused, match="is a link"):
        commit_epic(wt, lambda top: [top / "x"], "m", retry=False)


def test_a_linked_epic_root_is_judged_as_the_remote_has_it(
    ws: tuple[Path, Path], tmp_path: Path
) -> None:
    """Review d-r36: once somebody removed the link, nobody is told to remove it."""
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root = ws
    (fr_root / "epics").symlink_to("features")
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "a link")
    git(fr_root, "push", "-q", "origin", "fr")
    git(fr_root, "rm", "-q", "epics")
    git(fr_root, "commit", "-qm", "no link")
    git(fr_root, "push", "-q", "origin", "fr")
    git(fr_root, "reset", "-q", "--hard", "HEAD^")
    env = {**os.environ, "FR_REPO_ROOT": str(wt)}
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"], env=env)
    assert result.exit_code == 0 and "is a link" not in result.output, result.output
