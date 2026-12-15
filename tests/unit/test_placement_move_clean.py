"""What `fr placement move` writes is the clean layout (spec 2026-12-12-fr-branch-layout R22;
plan 2026-12-12-fr-branch-layout phase 7).

One engine says where a file goes: the rules of `fr.placement.join`, which the conversion of an
old branch asks too. So a moved repository has no directory of a made-up branch, a run is beside
the spec and the plan it built, one whose cursor names the default branch or `fr` is joined to
its plan (#1994), and each feature froze at the merge that brought it to the default branch.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from fr.placement import move, quiet, stealth
from fr.placement.merged import merged_features
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit import test_placement_move as base
from tests.unit.settings_repo import git, make_repo, write_own
from tests.unit.stealth_repo import make_tracking

_home = base._home  # the sandbox of every move: a home of its own, a clock that only goes on
SPECS, PLANS, RUNS = (KIND_DIRS[k] for k in ("spec", "plan", "run"))
FRAG = KIND_DIRS["acceptance-fragment"]


def _cursor(run: str, branch: str, spec: str, plan: str) -> str:
    return (
        f"run: {run}\nbranch: {branch}\nsteps:\n"
        f"  brainstorm:\n    emitted:\n      spec: {SPECS}/{spec}-design.md\n"
        f"  plan:\n    emitted:\n      plan: {PLANS}/{plan}\n"
    )


def _work(slug: str, branch: str, *, done: bool = True) -> dict[str, str]:
    """One feature as a merged pull request leaves it under `repo`: a spec, its rows, a plan
    with its journal, and the run that built them."""
    return {
        f"{SPECS}/{slug}-design.md": f"---\nfr_schema: 3\n---\n# {slug}\n",
        f"{FRAG}/{slug}.yaml": base._fragment(slug, [base._row(f"{slug[11:]}-row")], []),
        **base._plan_files(PLANS, slug, f"{slug}-design.md", base._phase("agentic", done)),
        f"{KIND_DIRS['journal-plans']}/{slug}.md": f"# {slug}\n",
        f"{RUNS}/{slug}-run.yaml": _cursor(f"{slug}-run", branch, slug, slug),
    }


def _repo(tmp_path: Path) -> Path:
    """Three features: one a branch's, two whose cursors name `main` and `fr` (#1994)."""
    root = make_repo(tmp_path)
    base._merge(root, "feat/one", _work("2026-01-05-one", "feat/one"))
    base._merge(root, "feat/two", _work("2026-01-06-two", "main"))
    base._merge(root, "feat/three", _work("2026-02-07-three", "fr"))
    base._merge(root, "docs/note", {f"{KIND_DIRS['journal-debug']}/2026-02-08-slow.md": "# slow\n"})
    git(root, "fetch", "-q", "origin")
    return root


def _paths(repo: Path, ref: str, below: str = "") -> list[str]:
    listed = git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
    return [p.removeprefix(below) for p in listed if p.startswith(below)]


def _is_clean(listed: list[str]) -> None:
    assert listed
    assert not [p for p in listed if "moved" in p or f"{paths.ARTIFACT_ROOT}/" in p], listed
    assert {p.split("/")[0] for p in listed} <= {
        "README.md", "epics", "features", "repo", "settings.yaml",
    }  # fmt: skip


WHOLE = [
    "acceptance.yaml", "after-merge/merged.yaml", "feature.yaml", "spec.md",
]  # fmt: skip


def _is_joined(listed: list[str]) -> None:
    """Each feature's spec, rows, plan, journal and run are in one directory."""
    for where in ("2026-01/one", "2026-01/two", "2026-02/three"):
        mine = [p.removeprefix(f"features/{where}/") for p in listed
                if p.startswith(f"features/{where}/")]  # fmt: skip
        name = where.partition("/")[2]
        assert set(WHOLE) <= set(mine), mine
        assert f"plans/{name}/_meta.yaml" in mine and f"plans/{name}/journal.md" in mine, mine
        assert [p for p in mine if p.startswith("runs/") and p.endswith("/run.yaml")], mine
    assert "features/2026-02/slow/debug/slow.md" in listed, listed


def test_a_move_to_quiet_puts_each_run_beside_its_spec_and_plan(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    base._run(root, "quiet")
    listed = _paths(base._origin(root), "fr")
    _is_clean(listed)
    _is_joined(listed)


def test_a_move_to_stealth_puts_each_run_beside_its_spec_and_plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_placement_move_push_gate import FakePrompt

    monkeypatch.setattr(move, "_prompt", FakePrompt)
    root, bare = _repo(tmp_path), make_tracking(tmp_path)
    base._run(root, "stealth", tracking=f"{bare}@main")
    listed = _paths(bare, "main", f"{stealth.target_dir(root)}/")
    _is_clean(listed)
    _is_joined(listed)


def _entry(root: Path, fid: str) -> Any:
    return yaml.safe_load(git(base._origin(root), "show", f"fr:features/{fid}/feature.yaml"))


def test_a_run_that_names_the_default_branch_gives_its_feature_no_branch(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    base._run(root, "quiet")
    assert _entry(root, "2026-01/one")["branch"] == "feat/one"
    assert _entry(root, "2026-01/two").get("branch") is None
    assert _entry(root, "2026-02/three").get("branch") is None


def test_each_merged_feature_freezes_at_its_merge(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    base._run(root, "quiet")
    layout = layout_for(root, read_only=True)
    view = merged_features(layout, root)
    merges = {}
    for name in ("one", "two", "three"):
        merges[name] = git(
            root, "log", "--first-parent", "-1", "--format=%H", "origin/main", "--",
            f"{SPECS}/2026-0{2 if name == 'three' else 1}-0{'5one 6two 7three'.split(name)[0][-1]}-"
            f"{name}-design.md",
        ).strip()  # fmt: skip
    for fid, name in (("2026-01-one", "one"), ("2026-01-two", "two"), ("2026-02-three", "three")):
        found = view.get(fid)
        assert found is not None, view
        assert found.sha == merges[name]
        for kind in ("spec", "acceptance-fragment", "plan", "run"):
            commit, why = layout.frozen_commit(found, kind)
            assert commit, why
            ct = git(root, "log", "-1", "--format=%ct", commit).strip()
            assert ct == git(root, "log", "-1", "--format=%ct", found.sha).strip()


def test_what_a_joined_feature_was_made_of_is_said_in_the_commit_that_makes_the_file(
    tmp_path: Path,
) -> None:
    """Whose rows merged when, and every other record of the parts: a reader judges them by the
    first version of `feature.yaml` (`fr.placement.rows_stand`), so nothing is added later."""
    root = _repo(tmp_path)
    tmp = {f"{SPECS}/2026-01-05-one-design.md": "---\nfr_schema: 3\n---\n# one, again\n"}
    base._merge(root, "feat/again", tmp)  # the spec's part is younger than the run's
    git(root, "fetch", "-q", "origin")
    base._run(root, "quiet")
    origin = base._origin(root)
    rel = "features/2026-01/one/feature.yaml"
    assert len(git(origin, "log", "--format=%H", "fr", "--", rel).split()) == 1
    kept = _entry(root, "2026-01/one")["formerly"]
    head = git(root, "rev-parse", "origin/main").strip()
    assert kept["acceptance_merged"] == head
    assert [p["merged"] for p in kept["merge_records"]] == [head]


def test_two_moves_of_one_commit_write_the_same_branch(tmp_path: Path) -> None:
    """Names and dates come from the repository alone, never from when the move ran."""
    trees = []
    for n in ("a", "b"):
        (tmp_path / n).mkdir()
    base._CLOCK = __import__("itertools").count(1)
    first = _repo(tmp_path / "a")
    base._run(first, "quiet")
    trees.append(git(base._origin(first), "log", "--format=%T %ct", "fr", "--", "features"))
    git(base._origin(first), "update-ref", "-d", "refs/heads/fr")
    git(base._origin(first), "update-ref", "-d", "refs/heads/fr-config")
    second = tmp_path / "b" / "repo"
    git(tmp_path, "clone", "-q", str(base._origin(first)), str(second))
    git(second, "config", "user.name", "t")
    git(second, "config", "user.email", "t@example.invalid")
    git(second, "push", "-q", "origin", "--delete", "chore/fr-placement-move-to-quiet")
    quiet._CACHE.clear()
    base._run(second, "quiet")
    trees.append(git(base._origin(second), "log", "--format=%T %ct", "fr", "--", "features"))
    assert trees[0] == trees[1]


# --- a spec nobody started, and one that cannot be told (R7) -----------------------------


def _three_specs(tmp_path: Path) -> Path:
    root = _repo(tmp_path)
    waits, unsure = "2026-03-01-waits", "2026-03-02-unsure"
    phase = (
        base._phase("agentic", False)
        .replace("steps: {}", "steps:\n    P1.T1.S1: {state: ' ', ticked_at: null}")
        .replace(
            "tasks: []",
            "tasks:\n- number: 1\n  title: T\n  steps:\n  - {id: P1.T1.S1, text: Do it}",
        )
    )
    base._merge(
        root,
        "docs/specs",
        {
            f"{SPECS}/{waits}-design.md": "---\nfr_schema: 3\n---\n# waits\n",
            f"{FRAG}/{waits}.yaml": base._fragment(waits, [base._row("waits-row")], []),
            **base._plan_files(PLANS, waits, f"{waits}-design.md", phase),
            f"{SPECS}/{unsure}-design.md": "---\nfr_schema: 3\n---\n# unsure\n",
            f"{FRAG}/{unsure}.yaml": base._fragment(unsure, [base._row("unsure-row")], []),
        },
    )
    git(root, "fetch", "-q", "origin")
    return root


def test_a_spec_nobody_started_stays_open_for_the_branch_that_takes_it(tmp_path: Path) -> None:
    root = _three_specs(tmp_path)
    out = "\n".join(base._run(root, "quiet"))
    listed = _paths(base._origin(root), "fr")
    waits = _entry(root, "2026-03/waits")
    assert waits.get("branch") is None and waits.get("base") is None and not waits.get("heads")
    assert "features/2026-03/waits/after-merge/merged.yaml" not in listed
    assert waits["formerly"]["acceptance_merged"]  # its rows stay merged
    assert "features/2026-01/one/after-merge/merged.yaml" in listed  # the delivered one
    assert "features/2026-03/unsure/after-merge/merged.yaml" in listed  # it keeps its record
    assert any("2026-03-waits" in line and "nobody started" in line for line in out.splitlines())
    assert any("2026-03-unsure" in line and "cannot tell" in line for line in out.splitlines())


def test_the_branch_that_takes_a_spec_nobody_started_gets_its_feature(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The move left it open: `fr run adopt` on a branch of its own gives it that branch."""
    from fr.isolation.hostworktree import HostWorktreeTarget

    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    root = _three_specs(tmp_path)
    base._run(root, "quiet")
    base._land(root, "chore/fr-placement-move-to-quiet")
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/takes-it").worktree
    layout = layout_for(ws)
    (plan,) = layout.held("plan", feature="2026-03-waits").values()
    monkeypatch.chdir(ws)
    monkeypatch.setenv("FR_REPO_ROOT", str(ws))
    done = CliRunner().invoke(app, ["run", "adopt", str(plan), "--branch", "feat/takes-it"])
    assert done.exit_code == 0, done.output
    claimed = quiet.worktree_path(ws) / "features/2026-03/waits/feature.yaml"
    claim = yaml.safe_load(claimed.read_text())
    assert claim["branch"] == "feat/takes-it"
    assert claim["base"]
    assert claim["formerly"]["acceptance_merged"]


# --- there and back -------------------------------------------------------------------------


def _bound(repo: Path, ref: str) -> dict[str, str]:
    """Path -> blob of every artifact of the product at *ref*."""
    return {p: b for p, (_, b) in base._tree(repo, ref).items() if paths.placement_bound(p)}


def test_a_repository_that_moves_to_quiet_and_back_has_the_files_it_had(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _three_specs(tmp_path)
    before = _bound(root, "origin/main")
    want = {rel: base._carried(root, rel, blob) for rel, blob in before.items()}
    base._run(root, "quiet")
    base._land(root, "chore/fr-placement-move-to-quiet")
    assert not _bound(root, "origin/main")
    out = "\n".join(base._run(root, "repo"))
    assert "paused" in out and "left in place" not in out
    assert _bound(base._origin(root), move.COPY_BRANCH) == want


def test_a_branch_that_goes_to_quiet_and_back_has_the_files_it_had(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The feature of one branch, which `fr placement migrate-branch` carries each way."""
    from fr.isolation.hostworktree import HostWorktreeTarget
    from fr.placement import drift

    from tests.unit import test_placement_drift as drifting

    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    root = make_repo(tmp_path)
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/one").worktree
    for rel, text in _work("2026-01-05-one", "feat/one").items():
        base._write(ws, rel, text)
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "feat: one")
    before = _bound(ws, "HEAD")
    drifting._switch_to(root, drifting.QUIET)
    quiet.ensure_config_branch(root)
    drift.migrate_branch(ws, emit=lambda _: None)

    assert not _bound(ws, "HEAD")
    listed = _paths(base._origin(root), "fr", "features/2026-01/one/")
    assert set(listed) == {
        "acceptance.yaml", "feature.yaml", "spec.md", "plans/one/_meta.yaml",
        "plans/one/01.yaml", "plans/one/journal.md", "runs/one-run/run.yaml",
    }  # fmt: skip
    assert _entry(root, "2026-01/one")["branch"] == "feat/one"

    drifting._switch_to(root, drifting.QUIET.replace("placement: quiet", "placement: repo"))
    drift.migrate_branch(ws, emit=lambda _: None)
    assert _bound(ws, "HEAD") == before


def test_a_repository_that_renamed_its_old_root_moves_as_it_merged(tmp_path: Path) -> None:
    """What merged before the rename merged under the old names: the check reads both."""
    root = make_repo(tmp_path)
    old = {p.replace(paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT, 1): text
           for p, text in _work("2026-01-05-one", "feat/one").items()
           if not p.startswith(FRAG)}  # fmt: skip
    base._merge(root, "feat/one", old)
    git(root, "fetch", "-q", "origin")
    merge = git(root, "rev-parse", "origin/main").strip()
    git(root, "mv", paths.OLD_ARTIFACT_ROOT, paths.ARTIFACT_ROOT)
    git(root, "commit", "-qm", "refactor: rename the artifact root")
    git(root, "push", "-q", "origin", "HEAD:main")
    git(root, "fetch", "-q", "origin")
    base._run(root, "quiet")
    view = merged_features(layout_for(root, read_only=True), root)
    assert [(f.feature, f.sha) for f in view.features] == [("2026-01-one", merge)]


def _merge_of(root: Path, branch: str) -> str:
    return git(root, "log", "-1", "--format=%H", f"--grep=^Merge {branch}$", "origin/main").strip()


def test_two_specs_of_one_branch_freeze_each_at_its_own_merge(tmp_path: Path) -> None:
    """A branch name used again later: the first feature keeps the merge that brought it."""
    root = make_repo(tmp_path)
    base._merge(root, "feat/again", _work("2026-01-05-one", "feat/again"))
    git(root, "fetch", "-q", "origin")
    first = _merge_of(root, "feat/again")
    base._merge(root, "feat/again", _work("2026-02-07-later", "feat/again"))
    git(root, "fetch", "-q", "origin")
    second = _merge_of(root, "feat/again")
    base._run(root, "quiet")
    view = merged_features(layout_for(root, read_only=True), root)
    assert {f.feature: f.sha for f in view.features} == {
        "2026-01-again": first, "2026-02-again": second,
    }  # fmt: skip


def test_each_debugging_note_freezes_at_its_own_merge(tmp_path: Path) -> None:
    """Notes of `debugging/` are no artifact kind under `repo`; each becomes a feature's debug
    journal, whose older stamp a reader migrates in memory."""
    root = make_repo(tmp_path)
    merges = {}
    for name in ("slow", "stuck"):
        note = {f"{paths.ARTIFACT_ROOT}/debugging/2026-01-05-{name}.md": f"# {name}\n"}
        base._merge(root, f"fix/{name}", note)
        git(root, "fetch", "-q", "origin")
        merges[f"2026-01-{name}"] = _merge_of(root, f"fix/{name}")
    base._run(root, "quiet")
    view = merged_features(layout_for(root, read_only=True), root)
    assert {f.feature: f.sha for f in view.features} == merges


@pytest.mark.parametrize("live", [False, True])
def test_a_feature_of_two_pieces_owes_a_close_out_when_a_file_of_it_is_live(
    tmp_path: Path, live: bool
) -> None:
    """The rows and the debug journal of one fix merged apart: whether it was closed out is
    said of both together, never of the piece that happens to be read last."""
    root = make_repo(tmp_path)
    slug = "2026-01-05-target"
    journal = KIND_DIRS["journal-debug" if live else "journal-archived-debug"]
    debug = {f"{journal}/{slug}.md": "# target\n"}
    rows = {f"{FRAG}/{slug}.yaml": base._fragment(slug, [base._row("target-row")], [])}
    for branch, files in (("fix/target", debug), ("docs/rows", rows)):
        base._merge(root, branch, files)
    git(root, "fetch", "-q", "origin")
    base._run(root, "quiet")
    view = merged_features(layout_for(root, read_only=True), root)
    assert [(f.feature, f.cached) for f in view.features] == [("2026-01-target", not live)]


@pytest.mark.parametrize("merged", ["2026-01-05-one", "2026-03-01-waits"])
def test_a_branch_that_changed_another_features_plan_writes_nothing_in_that_feature(
    tmp_path: Path, merged: str
) -> None:
    """A branch in flight during the move, with a change of a plan of a feature that merged, or
    of one nobody started: what it did is its own, beside it, and that feature stays as it was."""
    from fr.isolation.hostworktree import HostWorktreeTarget
    from fr.placement import drift

    root = _three_specs(tmp_path)
    base._merge(root, "chore/wrapper", {"scripts/validate-plans.sh": "#!/bin/sh\n"})
    (root / "scripts/validate-plans.sh").chmod(0o755)
    git(root, "add", "scripts/validate-plans.sh")
    git(root, "commit", "-qm", "chore: executable")
    git(root, "push", "-q", "origin", "HEAD:main")
    git(root, "fetch", "-q", "origin")
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/inflight").worktree
    plan = ws / PLANS / merged / "01.yaml"
    plan.write_text(plan.read_text() + "# in flight\n")
    (ws / ".changes").mkdir(exist_ok=True)
    (ws / ".changes" / "feat-inflight.yaml").write_text("bump: patch\nsummary: in flight\n")
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "feat(x): in flight")
    git(ws, "push", "-q", "origin", "feat/inflight")
    base._run(root, "quiet")
    origin = base._origin(root)
    before = git(origin, "ls-tree", "-r", "fr", "--", "features")
    drift.migrate_branch(ws, emit=lambda _: None)
    after = git(origin, "ls-tree", "-r", "fr", "--", "features").splitlines()
    assert set(before.splitlines()) <= set(after)
    new = {line.split("\t")[1] for line in set(after) - set(before.splitlines())}
    at = {p.split("/inflight/")[0] for p in new}
    assert len(at) == 1 and all("/inflight/" in p for p in new), new
    name = merged[11:]
    kept = f"evidence/changed-elsewhere/{PLANS.removeprefix('docs/')}/{merged}/01.yaml"
    assert {p.split("/inflight/")[1] for p in new} == {"feature.yaml", "change.yaml", kept}
    text = git(origin, "show", f"fr:{at.pop()}/inflight/{kept}")
    assert text.endswith("# in flight\n")
    # the plan's name still means the plan, not the part of it that the branch changed
    quiet.fast_forward(root)
    layout = layout_for(root, read_only=True)
    for kind in ("plan", "journal-plans"):
        assert f"/{name}/plans/{name}" in layout.rel(kind, merged)
    where = layout.emitted(f"{PLANS}/{merged}/01.yaml")
    assert f"/{name}/plans/{name}/01.yaml" in where.as_posix()


def test_a_stealth_run_goes_to_quiet_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.isolation.hostworktree import HostWorktreeTarget

    from tests.unit import test_placement_drift as drifting

    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    root, bare = make_repo(tmp_path), make_tracking(tmp_path)
    drifting._switch_to(root, drifting.QUIET)
    quiet.ensure_config_branch(root)
    ws = (
        HostWorktreeTarget(root)
        .up(profile=None, branch="feat/s", stealth=stealth.parse_ref(f"{bare}@main"))
        .worktree
    )
    here = write_own(ws, {"runs/s/run.yaml": "run: s\nbranch: feat/s\n", "spec.md": "# s\n"})
    (run,) = layout_for(ws).held("run")
    tracking = stealth.tracking_root(paths.space_for(ws))
    git(tracking, "push", "-q", "origin", "HEAD:main")
    top = here.relative_to(tracking / stealth.target_dir(ws)).as_posix()
    held = {p: (here / p).read_text() for p in ("feature.yaml", "spec.md", "runs/s/run.yaml")}

    base._run(ws, "quiet", run=run)

    origin = base._origin(root)
    _is_clean(_paths(origin, "fr"))
    assert {p: git(origin, "show", f"fr:{top}/{p}") for p in held} == held
    assert f"{top}/" not in git(bare, "ls-tree", "-r", "--name-only", "main")


@pytest.mark.parametrize("asked", ["its own id", "an id it never had", "an alias of its name"])
def test_a_converted_stealth_run_is_moved_by_its_own_run_id(
    asked: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run #2000's conversion filed under `runs/<folder>/` keeps its old id in its `run:`
    field and in `formerly.runs`: `--run` takes that id, the one `fr run status` shows, and
    not only the name the layout serves the file by. An id the run never had is refused."""
    from fr.isolation.hostworktree import HostWorktreeTarget

    from tests.unit import test_placement_drift as drifting

    old = "2026-12-01-feat-s"
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    root, bare = make_repo(tmp_path), make_tracking(tmp_path)
    drifting._switch_to(root, drifting.QUIET)
    quiet.ensure_config_branch(root)
    ws = (
        HostWorktreeTarget(root)
        .up(profile=None, branch="feat/s", stealth=stealth.parse_ref(f"{bare}@main"))
        .worktree
    )
    here = write_own(ws, {"runs/s/run.yaml": f"run: {old}\nbranch: feat/s\n", "spec.md": "# s\n"})
    claim = yaml.safe_load((here / "feature.yaml").read_text())
    formerly = {**claim, "formerly": {"runs": {"s": old}}}
    write_own(ws, {"feature.yaml": yaml.safe_dump(formerly, sort_keys=False)}, "chore(fr): was")
    tracking = stealth.tracking_root(paths.space_for(ws))
    git(tracking, "push", "-q", "origin", "HEAD:main")
    top = here.relative_to(tracking / stealth.target_dir(ws)).as_posix()

    if asked == "an alias of its name":  # the layout reads `<month>/<name>`; no run id is it
        served = next(iter(layout_for(ws).held("run")))
        with pytest.raises(move.MoveError, match="not a run id"):
            base._run(ws, "quiet", run=f"{served[:7]}/{served[8:]}")
        return
    if asked == "an id it never had":
        with pytest.raises(move.MoveError, match="is not in this workspace's feature"):
            base._run(ws, "quiet", run="2026-12-01-feat-other")
        return
    base._run(ws, "quiet", run=old)

    origin = base._origin(root)
    assert git(origin, "show", f"fr:{top}/runs/s/run.yaml") == f"run: {old}\nbranch: feat/s\n"


# --- what the move asks of its own copy -----------------------------------------------------


def _drop(rel: str) -> Callable[[Path], None]:
    return lambda at: (at / rel).unlink()


def _edit(rel: str, old: str, new: str) -> Callable[[Path], None]:
    def edit(at: Path) -> None:
        text = (at / rel).read_text()
        assert old in text, text
        (at / rel).write_text(text.replace(old, new))

    return edit


def _put(rel: str, text: str) -> Callable[[Path], None]:
    def put(at: Path) -> None:
        (at / rel).parent.mkdir(parents=True, exist_ok=True)
        (at / rel).write_text(text)

    return put


def _swap(at: Path) -> None:
    one, two = at / "features/2026-01/one/spec.md", at / "features/2026-01/two/spec.md"
    held = one.read_text()
    one.write_text(two.read_text())
    two.write_text(held)


ONE = "features/2026-01/one"
TWO = "features/2026-01/two"


@pytest.mark.parametrize(
    ("edit", "says"),
    [
        (_drop(f"{ONE}/spec.md"), r"specs/2026-01-05-one-design\.md: its path finds"),
        (_edit(f"{ONE}/spec.md", "# 2026-01-05-one", "# else"), "its content is another"),
        (_swap, r"2026-01-06-two-design\.md: its content is another"),
        (_drop(f"{ONE}/feature.yaml"), "2026-01-one|2026-01-05-one"),
        (_drop(f"{ONE}/after-merge/merged.yaml"), "2026-01-one: it has no merge record"),
        (_put(f"{ONE}/plans/one/09.yaml", "x: 1\n"), r"plans/one/09\.yaml: no file of the source"),
        (_put("repo/stray.md", "x\n"), r"repo/stray\.md"),
        (_put(f"{ONE}/runs/one/extra.txt", "x\n"), r"extra\.txt: no file of the source"),
        (
            _edit(f"{ONE}/feature.yaml", "branch: feat/one", "branch: feat/other"),
            "2026-01-one: its branch is feat/other, and its run names feat/one",
        ),
        (
            _edit(f"{ONE}/feature.yaml", "branch: feat/one\n", ""),
            "2026-01-one: it has no branch, and its run names feat/one",
        ),
        (
            _edit(f"{TWO}/feature.yaml", "fr_schema: 1\n", "fr_schema: 1\nbranch: feat/two\n"),
            "2026-01-two: its branch is feat/two, and no run of the source names it",
        ),
    ],
    ids=[
        "lost",
        "edited",
        "swapped",
        "unnamed",
        "unmerged",
        "added",
        "stray",
        "unexplained",
        "another-branch",
        "no-branch",
        "a-branch-nobody-names",
    ],
)
def test_verify_names_what_is_wrong_with_a_copy_and_nothing_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit: Callable[[Path], None], says: str
) -> None:
    root = _repo(tmp_path)
    base.break_copy(monkeypatch, edit)
    with pytest.raises(move.MoveError, match=f"verify refused.*(?:{says})"):
        base._run(root, "quiet")
    assert not git(base._origin(root), "branch", "--list", "fr", "fr-config").strip()
    assert quiet.read_switch(root) is None


def test_what_a_row_waits_for_is_compared_too() -> None:
    """A row that one more gate takes out of debt reads the same in both, and what it waits for
    is in no other part of the fold (review p7-r7)."""
    from fr.acceptance.fold import Awaiting, Effective
    from fr.acceptance.model import Matrix, Row
    from fr.placement import move_check

    row = Row.model_validate(base._row("a-row"))
    done = row.model_copy(update={"status": "walked"})
    matrix = Matrix.model_construct(rows=[row])
    one = Effective(matrix, {}, frozenset(), {}, (), (), (),
                    awaiting={"a-row": (Awaiting(done, ("tester", "feat/one")),)})  # fmt: skip
    for other in ({}, {"a-row": (Awaiting(done, ("devops", "feat/one")),)},
                  {"a-row": (Awaiting(row, ("tester", "feat/one")),)}):  # fmt: skip
        two = Effective(matrix, {}, frozenset(), {}, (), (), (), awaiting=other)
        for was, now in ((one, two), (two, one)):
            out = move_check.Report()
            move_check._same_rows(was, now, out, whole=True)
            assert len(out.problems) == 1 and "a-row" in out.problems[0], out.problems


def test_a_file_that_only_keeps_a_directory_is_named_and_not_carried(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    base._merge(root, "chore/keep", {f"{FRAG}/.gitkeep": ""})
    git(root, "fetch", "-q", "origin")
    out = base._run(root, "quiet")
    assert [line for line in out if f"{FRAG}/.gitkeep" in line and "not carried" in line], out


# --- a tracking repository that more people can read ---------------------------------------


@pytest.mark.parametrize("source", ["repo", "quiet"])
@pytest.mark.parametrize("answer", ["public", None], ids=["more visible", "unreadable"])
def test_the_copy_is_not_pushed_to_a_tracking_repository_more_people_can_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str | None, source: str
) -> None:
    """Asked at the push itself: what was asked before the copy is not what is true now. From
    quiet the copy holds every version, so it is what keeps that history where it may be read."""
    from tests.unit.test_placement_move_push_gate import FakePrompt

    monkeypatch.setattr(move, "_prompt", FakePrompt)
    root, bare = _repo(tmp_path), make_tracking(tmp_path)
    if source == "quiet":
        base._run(root, "quiet")
        base._land(root, "chore/fr-placement-move-to-quiet")
    real = move._push_stealth

    def later(*args: Any) -> None:
        stealth.reset_caches()
        monkeypatch.setattr(
            stealth, "visibility", lambda repo, at=None: answer if repo == str(bare) else "private"
        )
        real(*args)

    monkeypatch.setattr(move, "_push_stealth", later)
    with pytest.raises(SettingsError, match="more visible|cannot read the visibility"):
        base._run(root, "stealth", tracking=f"{bare}@main")
    assert "features/" not in git(bare, "ls-tree", "-r", "--name-only", "main")
