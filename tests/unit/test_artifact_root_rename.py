"""The artifact root is `docs/fr` under every placement (spec 2026-12-09-quiet-cutover R47,
R48; plan 2026-12-07-cutover phase 2).

Every repo here is a local sandbox with a bare origin; nothing reaches a network.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.view import view_for
from fr.settings import SettingsError

from tests.unit.placement_product import (  # noqa: F401  (fixtures)
    Product,
    calendar,
    converted_id_of,
    quiet,
)
from tests.unit.settings_repo import git

# --- task 1: the constant, and a quiet feature root below it --------------------------


def test_the_root_is_docs_fr() -> None:
    assert paths.ARTIFACT_ROOT == "docs/fr"
    assert paths.OLD_ARTIFACT_ROOT == "docs/superpowers"
    for kind, rel in paths.KIND_DIRS.items():
        if kind in paths.CONFIG_KINDS:
            continue
        if "acceptance" in kind:
            assert rel.startswith("docs/acceptance"), (kind, rel)
        else:
            assert rel == "docs/fr" or rel.startswith("docs/fr/"), (kind, rel)
    assert paths.ARTIFACT_TREES == ("docs/fr", "docs/acceptance")


def test_the_old_root_maps_to_the_new_one() -> None:
    old = paths.OLD_ARTIFACT_ROOT
    assert paths.from_old_root(f"{old}/plans/x/_meta.yaml") == "docs/fr/plans/x/_meta.yaml"
    assert paths.from_old_root(old) == "docs/fr"
    assert paths.from_old_root("docs/superpowers-x/y") is None
    assert paths.from_old_root("docs/acceptance/features/a.yaml") is None
    assert paths.from_old_root("docs/fr/plans/x") is None


def _write(root: Path, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def test_a_feature_root_below_docs_fr_is_read_by_the_view(quiet: Product) -> None:  # noqa: F811
    quiet.feature("a")
    froot = quiet.feature_root("a")
    _write(froot, "docs/fr/runs/r.yaml", "run: r\n")
    quiet.fr_commit("a")
    git(quiet.root, "fetch", "-q", "origin")
    assert view_for(quiet.root).show("run", "r.yaml", branch="feat/a") == "run: r\n"


# --- task 2 (b): a frozen quiet root still below the old name ---------------------------


@pytest.mark.usefixtures("calendar")
def test_a_quiet_feature_root_below_the_old_root_is_read_by_the_view(
    quiet: Product,  # noqa: F811
) -> None:
    quiet.feature("a")
    froot = quiet.feature_root("a")
    _write(froot, f"{paths.OLD_ARTIFACT_ROOT}/runs/r.yaml", "run: old\n")
    _write(froot, f"{paths.OLD_ARTIFACT_ROOT}/plans/p/_meta.yaml", "plan: p\n")
    quiet.fr_commit("a")
    git(quiet.root, "fetch", "-q", "origin")
    view = view_for(quiet.root)
    assert view.show("run", "r.yaml", branch="feat/a") == "run: old\n"
    (plan,) = view.files("plan", branch="feat/a").items()
    assert plan == (f"{converted_id_of('a')}--p/_meta.yaml", "plan: p\n")
    assert list(view.every("run")) == [converted_id_of("a")]


def test_a_feature_that_holds_one_file_below_both_roots_is_refused_by_the_view(
    quiet: Product,  # noqa: F811
) -> None:
    """Which of the two is meant cannot be told, and nothing is chosen for the operator."""
    quiet.feature("a")
    froot = quiet.feature_root("a")
    _write(froot, f"{paths.OLD_ARTIFACT_ROOT}/runs/r.yaml", "run: old\n")
    _write(froot, "docs/fr/runs/r.yaml", "run: new\n")
    quiet.fr_commit("a")
    git(quiet.root, "fetch", "-q", "origin")
    with pytest.raises(SettingsError, match="docs/superpowers/runs/r.yaml.*docs/fr/runs/r.yaml"):
        view_for(quiet.root).show("run", "r.yaml", branch="feat/a")


# --- the stealth leak refusal covers both roots ----------------------------------------


def test_the_stealth_refusal_owns_the_old_root_as_well_as_the_new_one() -> None:
    """R24's leak refusal (`is_fr_owned`) covers fr's own folders below either root: an
    unmigrated repo's, or an old branch's, `docs/superpowers/` is still fr's and never reaches
    a stealth target."""
    from fr.placement.stealth import is_fr_owned

    for rel in (
        f"{paths.OLD_ARTIFACT_ROOT}/plans/x",
        f"{paths.ARTIFACT_ROOT}/plans/x",
        f"{paths.ARTIFACT_ROOT}/implemented/specs/x.md",
        "docs/acceptance/x",
    ):
        assert is_fr_owned(rel), rel
        assert paths.placement_bound(rel), rel
    assert not is_fr_owned("docs/fr-config.md")


def test_a_stealth_targets_own_docs_below_the_root_are_not_frs() -> None:
    """Review p2-r2: `docs/fr` is also where a French-language project keeps its docs. The
    stealth leak refusal claims every folder and file fr writes below the new root and the
    whole old root, so only a path fr never writes (`docs/fr/index.md`) is the target's."""
    from fr.placement.stealth import is_fr_owned

    old, new = paths.OLD_ARTIFACT_ROOT, paths.ARTIFACT_ROOT
    for rel in (
        f"{old}/brainstorms/x",
        f"{old}/trackers.yaml",
        f"{old}/anything/x",
        f"{old}/top.md",
        f"{new}/debugging/x",
        f"{new}/brainstorms/x",
        f"{new}/audits/x.md",
        f"{new}/plans/x",
        f"{new}/models.yaml",
    ):
        assert is_fr_owned(rel), rel
    for rel in (f"{new}/index.md", f"{new}/guide/intro.md"):
        assert not is_fr_owned(rel), rel
    for kind, rel in paths.KIND_DIRS.items():
        if rel.startswith(f"{new}/"):
            assert is_fr_owned(f"{rel}/x"), kind


# --- task 3: `fr migrate artifacts --yes` renames the root as path moves ------------------

# Files no kind locates ride along with the located ones (R48: the whole tree moves).
_SPEC = "---\nfr_schema: {v}\n---\n# {name}\n"
_OLD_TREE = {
    "specs/2026-01-01-alpha-design.md": "",  # a current spec, filled in by `_old_repo`
    "implemented/specs/2025-12-01-old-design.md": "# old\n",
    "implemented/plans/2025-12-01-old/_meta.yaml": "plan: old\n",
    "audits/2026-01-01-audit.md": "# audit\n",
    "brainstorms/2026-01-01-idea.md": "# idea\n",
    "debugging/2026-01-01-bug.md": "# bug\n",
    "runs/r.shape.md": "shape\n",
}


def _old_repo(tmp_path: Path) -> Path:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    git(root, "checkout", "-q", "-b", "feat/rename")
    for rel, text in _OLD_TREE.items():
        _write(root, f"{paths.OLD_ARTIFACT_ROOT}/{rel}", text or _spec("alpha"))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "seed the old root")
    return root


def _spec(name: str) -> str:
    from fr.artifacts.registry import ARTIFACT_KINDS

    return _SPEC.format(v=ARTIFACT_KINDS["spec"].current_version, name=name)


def _blobs(root: Path, prefix: str) -> dict[str, str]:
    out = git(root, "ls-tree", "-r", "HEAD", "--", f"{prefix}/")
    found = {}
    for line in out.splitlines():
        meta, _, name = line.partition("\t")
        found[name.removeprefix(f"{prefix}/")] = meta.split()[2]
    return found


def _migrate_and_commit(root: Path) -> object:
    from fr.artifacts.commit import commit_migration, uncommitted_veto
    from fr.artifacts.runner import run_migrations

    report = run_migrations(root, dry_run=False, veto=uncommitted_veto(root))
    assert report.ok, report.failed
    return report, commit_migration(root, report, fr_version="9.9.9")


def test_the_rename_moves_every_file_and_changes_no_byte(tmp_path: Path) -> None:
    from fr.artifacts.validate import validate_repo

    root = _old_repo(tmp_path)
    before = _blobs(root, paths.OLD_ARTIFACT_ROOT)
    assert set(before) == set(_OLD_TREE)
    assert not validate_repo(root).ok  # the old root is stale for validation too

    _report, outcome = _migrate_and_commit(root)
    assert outcome.committed, outcome.reason  # type: ignore[attr-defined]
    assert _blobs(root, paths.OLD_ARTIFACT_ROOT) == {}
    assert _blobs(root, paths.ARTIFACT_ROOT) == before
    assert not (root / paths.OLD_ARTIFACT_ROOT).exists()
    subject = git(root, "log", "-1", "--format=%s").strip()
    assert subject.startswith("chore(fr): migrate"), subject
    changed = git(root, "show", "--name-only", "--format=", "HEAD").split()
    assert all(c.startswith(("docs/superpowers/", "docs/fr/")) for c in changed), changed
    assert git(root, "status", "--porcelain").strip() == ""
    assert validate_repo(root).ok, validate_repo(root).issues

    # A second run changes nothing.
    from fr.artifacts.runner import run_migrations

    assert run_migrations(root, dry_run=False).applied == ()


def test_the_cli_renames_the_root_and_its_commit_hint_stages_only_the_migration(
    tmp_path: Path, monkeypatch
) -> None:
    """Review p2-r6: the printed `git add` stages exactly the migration's own paths, never
    an operator's unrelated file below either root, and it is copy-pasteable as printed."""
    import subprocess

    from fr.cli import app
    from typer.testing import CliRunner

    root = _old_repo(tmp_path)
    _write(root, f"{paths.ARTIFACT_ROOT}/notes.md", "an operator's own file\n")
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    result = CliRunner().invoke(app, ["migrate", "artifacts", "--yes"])
    assert result.exit_code == 0, result.output
    flat = " ".join(result.output.split())
    assert f"{paths.OLD_ARTIFACT_ROOT} -> {paths.ARTIFACT_ROOT}" in flat
    lines = result.output.splitlines()
    add = next(line.strip() for line in lines if line.strip().startswith("git "))
    assert " add " in add, add
    subprocess.run(["sh", "-c", add], cwd=root, check=True)
    status = git(root, "status", "--porcelain").splitlines()
    assert sum(line.startswith("R  ") for line in status) == len(_OLD_TREE), status
    assert f"?? {paths.ARTIFACT_ROOT}/notes.md" in status, status


def test_both_roots_present_moves_what_is_left_below_the_old_one(tmp_path: Path) -> None:
    """The state an open branch reaches after it merges the renamed default branch."""
    root = _old_repo(tmp_path)
    first = "specs/2026-01-01-alpha-design.md"
    _write(root, f"{paths.ARTIFACT_ROOT}/{first}", _spec("alpha"))
    _write(root, f"{paths.ARTIFACT_ROOT}/specs/new-design.md", _spec("new"))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "the merge brought the new root")
    expected = {**_blobs(root, paths.OLD_ARTIFACT_ROOT), **_blobs(root, paths.ARTIFACT_ROOT)}
    _report, outcome = _migrate_and_commit(root)
    assert outcome.committed, outcome.reason  # type: ignore[attr-defined]
    assert _blobs(root, paths.OLD_ARTIFACT_ROOT) == {}
    assert _blobs(root, paths.ARTIFACT_ROOT) == expected


def test_a_destination_with_other_bytes_refuses_and_moves_nothing(tmp_path: Path) -> None:
    from fr.artifacts.runner import run_migrations

    root = _old_repo(tmp_path)
    _write(root, f"{paths.ARTIFACT_ROOT}/runs/r.shape.md", "another shape\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "a different file at the destination")
    report = run_migrations(root, dry_run=False)
    assert not report.ok
    assert any("r.shape.md" in str(f.path) for f in report.failed)
    assert any("already exists" in f.error for f in report.failed)
    assert git(root, "status", "--porcelain").strip() == ""
    assert set(_blobs(root, paths.OLD_ARTIFACT_ROOT)) == set(_OLD_TREE)


def test_one_uncommitted_file_holds_the_whole_rename(tmp_path: Path) -> None:
    from fr.artifacts.commit import uncommitted_veto
    from fr.artifacts.runner import run_migrations

    root = _old_repo(tmp_path)
    edited = root / paths.OLD_ARTIFACT_ROOT / "audits/2026-01-01-audit.md"
    edited.write_text("# audit, being edited\n")
    report = run_migrations(root, dry_run=False, veto=uncommitted_veto(root))
    assert [f.path for f in report.failed] == [edited]
    assert "uncommitted" in report.failed[0].error
    assert not (root / paths.ARTIFACT_ROOT).exists()
    assert sorted(git(root, "status", "--porcelain").splitlines()) == [
        f" M {paths.OLD_ARTIFACT_ROOT}/audits/2026-01-01-audit.md"
    ]


def test_the_rename_finds_nothing_on_a_placement_branch(
    quiet: Product,  # noqa: F811
) -> None:
    """Its old roots are the conversion's to move (`fr placement convert`)."""
    from fr.artifacts.root_rename import bases, plan

    quiet.feature("a")
    _write(quiet.feature_root("a"), f"{paths.OLD_ARTIFACT_ROOT}/runs/a.yaml", "run: a\n")
    quiet.fr_commit("a")
    git(quiet.root, "checkout", "-q", "feat/a")
    assert bases(quiet.root) == []
    assert list(plan(quiet.root).moves) == []


# --- the rename never moves a file through a symlink ------------------------------------


def _tree_outside(tmp_path: Path) -> Path:
    outside = tmp_path / "outside"
    outside.mkdir()
    return outside


def _nothing_moved(root: Path, outside: Path) -> None:
    assert set(_blobs(root, paths.OLD_ARTIFACT_ROOT)) == set(_OLD_TREE)
    assert all((root / paths.OLD_ARTIFACT_ROOT / rel).exists() for rel in _OLD_TREE)
    assert not any(p.is_file() for p in outside.rglob("*"))


def test_a_symlinked_new_root_pointing_outside_refuses(tmp_path: Path) -> None:
    from fr.artifacts.runner import run_migrations

    root = _old_repo(tmp_path)
    outside = _tree_outside(tmp_path)
    (root / paths.ARTIFACT_ROOT).symlink_to(outside, target_is_directory=True)
    report = run_migrations(root, dry_run=False)
    assert not report.ok
    assert any("symlink" in f.error and paths.ARTIFACT_ROOT in f.error for f in report.failed)
    _nothing_moved(root, outside)


def test_a_symlinked_intermediate_directory_refuses(tmp_path: Path) -> None:
    from fr.artifacts.runner import run_migrations

    root = _old_repo(tmp_path)
    outside = _tree_outside(tmp_path)
    (root / paths.ARTIFACT_ROOT).mkdir(parents=True)
    (root / paths.ARTIFACT_ROOT / "audits").symlink_to(outside, target_is_directory=True)
    report = run_migrations(root, dry_run=False)
    assert not report.ok
    assert any("symlink" in f.error and "audits" in f.error for f in report.failed)
    _nothing_moved(root, outside)


def test_a_symlinked_source_refuses(tmp_path: Path) -> None:
    from fr.artifacts.runner import run_migrations

    root = _old_repo(tmp_path)
    outside = _tree_outside(tmp_path)
    (outside / "secret").mkdir()
    link = root / paths.OLD_ARTIFACT_ROOT / "audits" / "linked.md"
    link.symlink_to(outside / "secret" / "x.md")
    report = run_migrations(root, dry_run=False)
    assert not report.ok
    assert [f.path for f in report.failed] == [link]
    assert "symlink" in report.failed[0].error
    _nothing_moved(root, outside)
    assert link.is_symlink()


def test_a_symlinked_old_root_refuses_rather_than_staying_stale(tmp_path: Path) -> None:
    """Review p2-r5: a symlinked old root is never walked through, and it is no silent skip
    either (the tree would stay stale for good): the rename refuses it, naming it."""
    from fr.artifacts import root_rename
    from fr.artifacts.runner import run_migrations

    root = _old_repo(tmp_path)
    outside = _tree_outside(tmp_path)
    old = root / paths.OLD_ARTIFACT_ROOT
    (outside / "tree").mkdir()
    for child in old.iterdir():
        child.rename(outside / "tree" / child.name)
    old.rmdir()
    old.symlink_to(outside / "tree", target_is_directory=True)
    assert root_rename.is_pending(root)
    refused = root_rename.plan(root).refusals
    assert [p for p, _ in refused] == [old]
    assert "symlink" in refused[0][1] and "fr migrate artifacts --yes" in refused[0][1]
    report = run_migrations(root, dry_run=False)
    assert [f.path for f in report.failed] == [old]
    assert old.is_symlink() and not (root / paths.ARTIFACT_ROOT).exists()


def test_the_config_kinds_old_paths_move_to_the_configuration_space_not_the_new_root(
    tmp_path: Path,
) -> None:
    """`LEGACY_CONFIG` names files below the old root that S1 moves to `.fr/`: the rename
    leaves them to that mover, so one migration carries them out of the old root once."""
    root = _old_repo(tmp_path)
    _write(root, f"{paths.OLD_ARTIFACT_ROOT}/models.yaml", "opencode:\n  hard: m\n")
    _write(root, f"{paths.OLD_ARTIFACT_ROOT}/trackers.yaml", "{}\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "old config")

    from fr.artifacts import root_rename

    planned = {m.source.relative_to(root).as_posix() for m in root_rename.plan(root).moves}
    assert f"{paths.OLD_ARTIFACT_ROOT}/models.yaml" not in planned
    assert f"{paths.OLD_ARTIFACT_ROOT}/trackers.yaml" not in planned

    _migrate_and_commit(root)
    assert not (root / paths.ARTIFACT_ROOT / "models.yaml").exists()
    assert not (root / paths.ARTIFACT_ROOT / "trackers.yaml").exists()
    assert (root / ".fr/trackers.yaml").is_file()
    assert (root / ".fr/models.yaml").read_text() == "opencode:\n  hard: m\n"
    assert not root_rename.is_pending(root)


@pytest.mark.parametrize("context", ["interactive", "ci"])
def test_the_gate_reports_the_rename_in_one_line(tmp_path: Path, context: str) -> None:
    """Review p2-r4: the CLI-entry gate reports the root rename as one line with the count,
    as `fr migrate artifacts` does, never one line per moved file (thousands in this repo)."""
    from fr.artifacts import trigger

    root = _old_repo(tmp_path)
    lines: list[str] = []
    trigger.ensure_artifacts_current(
        argv=["apply"],
        invoked_subcommand="apply",
        env={},
        repo_root=root,
        context=context,  # type: ignore[arg-type]
        commit=lambda r, report: None,
        err=lines.append,
    )
    assert not [line for line in lines if "rename the artifact root" in line], lines
    renamed = [line for line in lines if f"{paths.OLD_ARTIFACT_ROOT} ->" in line]
    assert len(renamed) == 1, lines
    assert f"{len(_OLD_TREE)} file(s) moved" in renamed[0]


# --- review p2-r1: a reader that finds only the old root refuses (R48) -------------------


@pytest.mark.parametrize("command", ["status", "debt", "usage", "gate", "lenses"])
def test_an_exempt_reader_refuses_a_tree_below_only_the_old_root(
    tmp_path: Path, monkeypatch, command: str
) -> None:
    """The gate never migrates for the read-only commands, so on an unmigrated repo they
    would read an empty `docs/fr` and report nothing. R48: for one minor release such a
    reader refuses, exit 2, naming the command and `fr migrate artifacts --yes`."""
    from fr.artifacts.trigger import OLD_ROOT_READERS, refuse_only_old_root

    assert command in OLD_ROOT_READERS
    root = _old_repo(tmp_path)
    lines: list[str] = []
    with pytest.raises(Exception) as refused:
        refuse_only_old_root(root, command, lines.append)
    assert getattr(refused.value, "exit_code", None) == 2
    said = " ".join(lines)
    assert f"fr {command}" in said and "fr migrate artifacts --yes" in said, said
    assert paths.OLD_ARTIFACT_ROOT in said


def test_the_cli_refuses_fr_status_below_only_the_old_root(tmp_path: Path, monkeypatch) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    root = _old_repo(tmp_path)
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    result = CliRunner().invoke(app, ["status"])
    assert result.exit_code == 2, result.output
    assert "fr migrate artifacts --yes" in result.output
    from fr.artifacts import trigger

    for argv, env in ((["status", "--help"], {}), (["status"], {"FR_SKIP_MIGRATION": "1"})):
        trigger.ensure_artifacts_current(  # help, and the explicit bypass, are not refused
            argv=argv, invoked_subcommand="status", env=env, repo_root=root, err=print
        )


def test_a_reader_proceeds_once_the_new_root_exists(tmp_path: Path) -> None:
    from fr.artifacts.trigger import refuse_only_old_root

    root = _old_repo(tmp_path)
    _migrate_and_commit(root)
    refuse_only_old_root(root, "status", lambda line: None)  # no refusal
    plain = tmp_path / "plain"
    plain.mkdir()
    refuse_only_old_root(plain, "status", lambda line: None)  # no fr tree at all
