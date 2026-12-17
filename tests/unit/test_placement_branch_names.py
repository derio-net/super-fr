"""What `fr placement migrate-branch` writes takes no name from a feature that is there (spec
2026-12-12-fr-branch-layout R9, R22; review p7-r1, p7-r2, p7-r3).

A branch in flight during a move may have changed a file of another feature: its spec, a journal,
its plan, its run. That feature keeps its file and every name it had. What the branch changed is
kept in the branch's own feature, and the person is told where. The branch's feature has the
workspace's branch, whatever a cursor names.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import fold_of_space
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import drift, quiet, unconverted
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit import test_placement_move as base
from tests.unit import test_placement_move_clean as clean
from tests.unit.settings_repo import git, make_repo

_home = base._home

ONE = "2026-01-05-one"
SPEC = f"{KIND_DIRS['spec']}/{ONE}-design.md"
SPEC_JOURNAL = f"{KIND_DIRS['journal-specs']}/{ONE}.md"
PLAN = f"{KIND_DIRS['plan']}/{ONE}/_meta.yaml"
PLAN_JOURNAL = f"{KIND_DIRS['journal-plans']}/{ONE}.md"
DEBUG = f"{KIND_DIRS['journal-debug']}/2026-02-08-slow.md"
RUN = f"{KIND_DIRS['run']}/{ONE}-run.yaml"
ROWS = f"{KIND_DIRS['acceptance-fragment']}/{ONE}.yaml"
LEGACY = f"{KIND_DIRS['acceptance-fragment']}/legacy.yaml"
AUDITS = f"{ARTIFACT_ROOT}/audits"
LOOSE = KIND_DIRS["acceptance-fragment"].replace("/features", "/evidence")
AUDIT = f"{AUDITS}/2026-01-01-first.md"
PIECE = f"{LOOSE}/old/log.txt"
ASIDE = "evidence/changed-elsewhere"

NAMES = {
    SPEC: ("spec", f"{ONE}-design"),
    SPEC_JOURNAL: ("journal-specs", ONE),
    PLAN: ("plan", ONE),
    PLAN_JOURNAL: ("journal-plans", ONE),
    DEBUG: ("journal-debug", "2026-02-08-slow"),
    RUN: ("run", f"{ONE}-run"),
    ROWS: ("acceptance-fragment", ONE),
}


def _repo(tmp_path: Path) -> Path:
    root = make_repo(tmp_path)
    base._merge(root, "feat/one", {**clean._work(ONE, "feat/one"), SPEC_JOURNAL: "# one\n"})
    base._merge(root, "docs/note", {DEBUG: "# slow\n"})
    base._merge(root, "docs/shared", {
        AUDIT: "# first\n", PIECE: "a log\n",
        LEGACY: base._fragment("legacy", [base._row("old-row")], []),
        "scripts/validate-plans.sh": "#!/bin/sh\n",
    })  # fmt: skip
    (root / "scripts/validate-plans.sh").chmod(0o755)
    git(root, "commit", "-qam", "chore: executable")
    git(root, "push", "-q", "origin", "HEAD:main")
    git(root, "fetch", "-q", "origin")
    return root


def _flight(root: Path, files: Mapping[str, str], branch: str = "feat/inflight") -> Path:
    ws = HostWorktreeTarget(root).up(profile=None, branch=branch).worktree
    for rel, text in files.items():
        base._write(ws, rel, text)
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "feat(x): in flight")
    git(ws, "push", "-q", "origin", branch)
    return ws


def _changed(root: Path, rel: str) -> str:
    return git(root, "show", f"origin/main:{rel}") + "# in flight\n"


def _migrate(ws: Path) -> str:
    said: list[str] = []
    drift.migrate_branch(ws, emit=said.append)
    return "\n".join(said)


def _again(ws: Path, tip: str) -> None:
    """The branch as it was before the command took its files off, here and on origin."""
    git(ws, "reset", "-q", "--hard", tip)
    git(ws, "push", "-q", "--force", "origin", "HEAD:feat/inflight")


def _features(root: Path) -> dict[str, str]:
    """Path -> blob of every file below the features directory of the pushed branch."""
    lines = git(base._origin(root), "ls-tree", "-r", "fr", "--", "features").splitlines()
    return {line.split("\t")[1]: line.split()[2] for line in lines}


def _answers(root: Path) -> dict[str, str]:
    quiet.fast_forward(root)
    unconverted.clear()
    layout = layout_for(root, read_only=True)
    out = {rel: layout.rel(*name) for rel, name in NAMES.items()}
    out |= {f"path {rel}": layout.name_of(layout.emitted(rel)) for rel in (*NAMES, AUDIT, PIECE)}
    return out


def _rows(root: Path) -> Any:
    fold = fold_of_space(root, layout_for(root, read_only=True))
    return [r.model_dump() for r in fold.matrix.rows], fold.revisions, fold.owners


def _own(root: Path, before: Mapping[str, str]) -> tuple[str, dict[str, Any], set[str]]:
    """(the new feature's directory, its feature.yaml, its files) beside what was there."""
    after = _features(root)
    assert {p: b for p, b in after.items() if p in before} == dict(before)
    new = set(after) - set(before)
    (at,) = {"/".join(p.split("/")[:3]) for p in new}
    entry = yaml.safe_load(git(base._origin(root), "show", f"fr:{at}/feature.yaml"))
    return at, entry, {p.removeprefix(f"{at}/") for p in new}


# --- p7-r1: an old name stays with the feature that holds it ----------------------------------


@pytest.mark.parametrize("own", [False, True], ids=["alone", "beside-its-own-work"])
@pytest.mark.parametrize("rel", list(NAMES), ids=[k for k, _ in NAMES.values()])
def test_a_changed_file_of_another_feature_takes_no_name_from_it(
    tmp_path: Path, rel: str, own: bool
) -> None:
    root = _repo(tmp_path)
    mine = clean._work("2026-04-01-mine", "feat/inflight") if own else {}
    text = _changed(root, rel)
    ws = _flight(root, {**mine, rel: text})
    base._run(root, "quiet")
    before, names, rows = _features(root), _answers(root), _rows(root)
    said = _migrate(ws)

    at, entry, files = _own(root, before)
    assert entry["branch"] == "feat/inflight"
    assert _answers(root) == names
    assert _rows(root) == rows
    kept = f"{ASIDE}/{rel.removeprefix('docs/')}"
    assert kept in files
    assert git(base._origin(root), "show", f"fr:{at}/{kept}") == text
    assert rel in said and f"{at}/{kept}" in said
    formerly = yaml.safe_dump(entry.get("formerly") or {})
    assert ONE not in formerly and "slow" not in formerly
    if own:
        assert {"spec.md", "plans/mine/_meta.yaml", "plans/mine/journal.md"} <= files
        assert [f for f in files if f.startswith("runs/") and f.endswith("run.yaml")]
        layout = layout_for(root, read_only=True)
        assert layout.rel("spec", "2026-04-01-mine-design") == f"{at}/spec.md"
    for command in (["acceptance", "check", "--no-fetch"], ["debt", "--offline"],
                    ["spec", "show", ONE]):  # fmt: skip
        done = CliRunner().invoke(app, command, env={"FR_REPO_ROOT": str(root)})
        assert "more than one" not in done.output, done.output


def test_a_second_run_of_the_command_finds_nothing_left_to_write(tmp_path: Path) -> None:
    """Killed after its first commit, the command writes the same again: nothing."""
    root = _repo(tmp_path)
    files = {**clean._work("2026-04-01-mine", "feat/inflight"), SPEC: _changed(root, SPEC),
             f"{AUDITS}/2026-04-02-new.md": "# new\n", f"{LOOSE}/new/log.txt": "new\n"}  # fmt: skip
    ws = _flight(root, files)
    tip = git(ws, "rev-parse", "HEAD").strip()
    base._run(root, "quiet")
    _migrate(ws)
    once = git(base._origin(root), "rev-parse", "fr")
    _again(ws, tip)
    _migrate(ws)
    assert git(base._origin(root), "rev-parse", "fr") == once


def test_a_branch_with_a_feature_keeps_a_change_of_another_there_too(tmp_path: Path) -> None:
    """The branch migrated once, and then changed a file of another feature in its own tree."""
    root = _repo(tmp_path)
    ws = _flight(root, clean._work("2026-04-01-mine", "feat/inflight"))
    tip = git(ws, "rev-parse", "HEAD").strip()
    base._run(root, "quiet")
    _migrate(ws)
    before, names = _features(root), _answers(root)
    _again(ws, tip)
    for rel in (SPEC, RUN):
        base._write(ws, rel, _changed(root, rel))
    base._write(ws, f"{AUDITS}/2026-04-02-new.md", "# new\n")
    base._write(ws, f"{LOOSE}/new/log.txt", "new\n")
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "feat(x): more")
    said = _migrate(ws)
    at, files = "features/2026-04/inflight", set(_features(root)) - set(before)
    assert files == {f"{at}/{ASIDE}/{r.removeprefix('docs/')}" for r in (SPEC, RUN)} | {
        f"{at}/evidence/new/log.txt"
    }
    assert SPEC in said and RUN in said
    assert _answers(root) == names
    assert git(base._origin(root), "show", "fr:repo/audits/2026-04-02-new.md") == "# new\n"


def test_names_that_changed_are_refused_before_anything_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last look, whatever the rules before it missed: here nothing is told apart."""
    from fr.placement import move_branch

    root = _repo(tmp_path)
    ws = _flight(root, {SPEC: _changed(root, SPEC)})
    base._run(root, "quiet")
    before = (
        git(base._origin(root), "rev-parse", "fr"),
        git(quiet.worktree_path(root), "rev-parse", "HEAD"),
    )
    monkeypatch.setattr(move_branch, "_holder", lambda *a: ("", ""))
    with pytest.raises(SettingsError, match=ONE):
        _migrate(ws)
    assert before == (
        git(base._origin(root), "rev-parse", "fr"),
        git(quiet.worktree_path(root), "rev-parse", "HEAD"),
    )


def test_a_name_that_may_be_an_unreadable_features_is_refused(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    ws = _flight(root, {DEBUG: _changed(root, DEBUG)})
    base._run(root, "quiet")
    shared = quiet.ensure_worktree(root)
    bad = shared / "features/2026-02/slow/feature.yaml"
    bad.write_text(bad.read_text() + "nonsense: 1\n")
    git(shared, "commit", "-qam", "chore: bad")
    with pytest.raises(SettingsError, match="features/2026-02/slow/feature.yaml"):
        _migrate(ws)


# --- p7-r2: what belongs to no feature ----------------------------------------------------------


def _repo_file(root: Path, rel: str) -> str:
    return git(base._origin(root), "show", f"fr:repo/{rel}")


def test_a_new_audit_and_a_new_piece_of_evidence_go_beside_those_that_are_there(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    new = {f"{AUDITS}/2026-04-02-new.md": "# new\n", f"{LOOSE}/new/log.txt": "new\n"}
    ws = _flight(root, {**new, **clean._work("2026-04-01-mine", "feat/inflight")})
    base._run(root, "quiet")
    had = yaml.safe_load(_repo_file(root, "formerly.yaml"))
    names = _answers(root)
    _migrate(ws)
    assert _repo_file(root, "audits/2026-04-02-new.md") == "# new\n"
    assert _repo_file(root, "evidence/new/log.txt") == "new\n"
    now = yaml.safe_load(_repo_file(root, "formerly.yaml"))
    assert now["paths"].items() >= had["paths"].items()
    assert {k: v for k, v in now.items() if k != "paths"} == {
        k: v for k, v in had.items() if k != "paths"
    }
    assert _answers(root) == names
    layout = layout_for(root, read_only=True)
    assert layout.name_of(layout.emitted(f"{LOOSE}/new/log.txt")) == "repo/evidence/new/log.txt"


def test_a_change_of_a_shared_file_that_nobody_else_made_goes_to_its_place(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    ws = _flight(root, {AUDIT: _changed(root, AUDIT), PIECE: _changed(root, PIECE)})
    base._run(root, "quiet")
    _migrate(ws)
    assert _repo_file(root, "audits/2026-01-01-first.md").endswith("# in flight\n")
    assert _repo_file(root, "evidence/old/log.txt").endswith("# in flight\n")


def test_a_shared_file_that_changed_on_both_sides_is_kept_beside_and_named(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    ws = _flight(root, {AUDIT: _changed(root, AUDIT)})
    base._run(root, "quiet")
    shared = quiet.ensure_worktree(root)
    (shared / "repo/audits/2026-01-01-first.md").write_text("# first, changed there\n")
    git(shared, "commit", "-qam", "chore: there")
    git(shared, "push", "-q", "origin", "fr")  # the other side's change, as it published it
    before = _features(root)
    said = _migrate(ws)
    at, _, files = _own(root, before)
    kept = f"{ASIDE}/{AUDIT.removeprefix('docs/')}"
    assert kept in files
    assert _repo_file(root, "audits/2026-01-01-first.md") == "# first, changed there\n"
    for named in (AUDIT, "repo/audits/2026-01-01-first.md", f"{at}/{kept}"):
        assert named in said, said


@pytest.mark.parametrize("more", [True, False], ids=["a-row-more", "a-row-changed"])
def test_a_change_of_the_legacy_rows_changes_no_row_that_is_there(
    tmp_path: Path, more: bool
) -> None:
    root = _repo(tmp_path)
    rows = (
        [base._row("old-row"), base._row("new-row")]
        if more
        else [{**base._row("old-row"), "capability": "x"}]
    )
    ws = _flight(root, {LEGACY: base._fragment("legacy", rows, [])})
    base._run(root, "quiet")
    had, before = _rows(root)[0], _features(root)
    said = _migrate(ws)
    quiet.fast_forward(root)
    now = _rows(root)[0]
    assert now == had
    _, _, files = _own(root, before)
    assert f"{ASIDE}/{LEGACY.removeprefix('docs/')}" in files
    assert LEGACY in said and "fr acceptance a" in said


def test_a_new_epic_goes_among_the_epics(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    ws = _flight(root, {f"{KIND_DIRS['epic']}/big.md": "---\nfr_schema: 1\n---\n# big\n"})
    base._run(root, "quiet")
    before = _features(root)
    _migrate(ws)
    assert git(base._origin(root), "show", "fr:epics/big/epic.md").endswith("# big\n")
    assert _features(root) == before  # it is no feature's, so it starts none


# --- p7-r3: the workspace's branch ----------------------------------------------------------------


@pytest.mark.parametrize("named", ["main", "fr", "feat/one", "feat/inflight"])
def test_the_feature_has_the_workspaces_branch_whatever_its_cursor_names(
    tmp_path: Path, named: str
) -> None:
    root = _repo(tmp_path)
    ws = _flight(root, clean._work("2026-04-01-mine", named))
    base._run(root, "quiet")
    before = _features(root)
    _migrate(ws)
    at, entry, files = _own(root, before)
    assert at == "features/2026-04/inflight"
    assert entry["branch"] == "feat/inflight"
    assert [f for f in files if f.startswith("runs/") and f.endswith("run.yaml")]
    quiet.fast_forward(root)
    unconverted.clear()
    assert layout_for(ws).start() == "2026-04-inflight"


# --- a file of a feature that went to the archive --------------------------------------------


def _archived(rel: str) -> str:
    kind, _ = NAMES[rel]
    to = kind.replace("journal-", "journal-archived-") if "-" in kind else f"{kind}-archived"
    return rel.replace(KIND_DIRS[kind], KIND_DIRS[to])


@pytest.mark.parametrize("own", [False, True], ids=["alone", "beside-its-own-work"])
@pytest.mark.parametrize("rel", [r for r in NAMES if r != ROWS],
                         ids=[k for r, (k, _) in NAMES.items() if r != ROWS])  # fmt: skip
def test_an_archived_file_of_another_feature_is_that_features_too(
    tmp_path: Path, rel: str, own: bool
) -> None:
    """The old path is the archive's, and the name is the live one's: found on a copy of this
    repository, where most features had been archived."""
    root = _repo(tmp_path)
    base.tick()
    for old in (r for r in NAMES if r != ROWS):
        (root / _archived(old)).parent.mkdir(parents=True, exist_ok=True)
        git(root, "mv", old, _archived(old))
    git(root, "commit", "-qm", "chore: archive")
    git(root, "push", "-q", "origin", "HEAD:main")
    git(root, "fetch", "-q", "origin")
    gone = _archived(rel)
    mine = clean._work("2026-04-01-mine", "feat/inflight") if own else {}
    ws = _flight(root, {**mine, gone: _changed(root, gone)})
    base._run(root, "quiet")
    before, names, rows = _features(root), _answers(root), _rows(root)
    said = _migrate(ws)
    _, entry, files = _own(root, before)
    assert (entry["branch"], _answers(root), _rows(root)) == ("feat/inflight", names, rows)
    assert f"{ASIDE}/{gone.removeprefix('docs/')}" in files and gone in said


def test_a_feature_that_its_own_branch_archived_stays_whole(tmp_path: Path) -> None:
    """The branch migrated once, and then archived its own files in its tree."""
    root = _repo(tmp_path)
    ws = _flight(root, clean._work("2026-04-01-mine", "feat/inflight"))
    tip = git(ws, "rev-parse", "HEAD").strip()
    base._run(root, "quiet")
    _migrate(ws)
    before = _features(root)
    _again(ws, tip)
    spec = f"{KIND_DIRS['spec']}/2026-04-01-mine-design.md"
    to = f"{KIND_DIRS['spec-archived']}/2026-04-01-mine-design.md"
    (ws / to).parent.mkdir(parents=True, exist_ok=True)
    git(ws, "mv", spec, to)
    git(ws, "commit", "-qm", "chore: archive")
    _migrate(ws)
    after = _features(root)
    entry = "features/2026-04/inflight/feature.yaml"  # a head more, and nothing else
    assert {**after, entry: ""} == {**before, entry: ""}
