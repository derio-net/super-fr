"""`fr archive --branch` outside `repo` appends `merged: <sha>` and moves nothing (spec
2026-11-04-repo-feature-settings R25; plan 2026-11-12-placement-resolver phase 5,
task 2). Close-out and `fr debt` read merged status through `merged_features`.

Every repo is a local sandbox with bare remotes; no forge is reached.
"""

from __future__ import annotations

import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from typer.testing import CliRunner

from tests.fixture_loader import unit_fixture
from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import (
    EPOCH,
    ROW,
    FakeForge,
    Product,
    _home,
    _row,
    tick,
)
from tests.unit.settings_repo import feature_id_of, feature_path, git
from tests.unit.stealth_repo import tracked_files

__all__ = ["_home", "quiet", "stealthy"]

FIXTURE_PLAN = unit_fixture("v2_plan_minimal")
PLAN = "2026-11-13-a"
OWN_PLAN = f"{feature_id_of('a')}--a"
A_ROOT = feature_path("a")
NEXT_DAY = datetime.fromtimestamp(EPOCH, UTC) + timedelta(days=1)  # of the fixture's commits


def _fr(root: Path, *argv: str):
    clear_fold_cache()
    return CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})


def _complete_plan(root: Path, plan_id: str = PLAN, below: str = KIND_DIRS["plan"]) -> Path:
    """A plan whose phases are all complete, written into *root*."""
    plan = root / below / plan_id.rpartition("--")[2]
    shutil.copytree(FIXTURE_PLAN, plan)
    meta = yaml.safe_load((plan / "_meta.yaml").read_text())
    meta["plan"] = plan_id
    (plan / "_meta.yaml").write_text(yaml.safe_dump(meta, sort_keys=False))
    phase = yaml.safe_load((plan / "01.yaml").read_text())
    phase["state"]["completion"]["at"] = "2026-11-13T00:00:00+00:00"
    (plan / "01.yaml").write_text(yaml.safe_dump(phase, sort_keys=False))
    return plan


def _seed(product: Product, name: str, wt: Path, push: str = "origin fr") -> None:
    """Commit feature *name*'s root in the placement worktree *wt* and push it, so the
    archive's commit is the only one that follows."""
    tick()
    git(wt, "add", "-A", "--", f"{product.feature_root(name).relative_to(wt)}")
    git(wt, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q",
        "--allow-empty", "-m", f"chore(fr): seed {name}")  # fmt: skip
    remote, branch = push.split()
    git(wt, "push", "-q", remote, f"HEAD:{branch}")


def _files(wt: Path, rev: str) -> list[str]:
    return git(wt, "show", "--format=", "--name-only", rev).split()


# --- quiet -------------------------------------------------------------------------


def test_archive_branch_records_merged_and_moves_nothing(quiet: CleanProduct) -> None:
    fr_root = quiet.space.root
    quiet.feature("a", rows=[_row(ROW)])
    quiet.complete_plan("a")
    _seed(quiet, "a", fr_root)
    sha = quiet.merge("a")
    product_head = git(quiet.root, "rev-parse", "HEAD").strip()
    result = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert result.exit_code == 0, result.output
    assert sha[:12] in result.output
    cache = quiet.after("a", "merged")
    assert yaml.safe_load(cache.read_text()) == [
        {"merged": sha, "head": git(quiet.root, "rev-parse", "feat/a").strip(), "landed": True}
    ]
    # one commit on fr, touching only the cache, and pushed
    assert _files(fr_root, "HEAD") == [f"{A_ROOT}/after-merge/merged.yaml"]
    assert git(fr_root, "rev-parse", "HEAD") == git(quiet.root, "rev-parse", "origin/fr")
    assert git(fr_root, "status", "--porcelain").strip() == ""
    # nothing moved: no implemented/ anywhere below the feature root, the plan in place
    assert not list(quiet.feature_root("a").rglob("implemented"))
    assert (quiet.at("a", "plan", "a") / "_meta.yaml").is_file()
    # nothing on the product branch
    assert git(quiet.root, "rev-parse", "HEAD").strip() == product_head
    assert git(quiet.root, "status", "--porcelain", "--untracked-files=all").strip() == ""


def test_archive_branch_records_the_head_that_landed_and_evidence_without_one(
    quiet: CleanProduct,
) -> None:
    heads = quiet.three_heads("a")
    sha = quiet.merge("a")
    others = set(quiet.three_heads("b"))
    quiet.merge("b", ff=True)
    records = {}
    for name in "ab":
        done = _fr(quiet.root, "archive", "--branch", f"feat/{name}")
        assert done.exit_code == 0, done.output
        records[name] = quiet.after(name, "merged").read_bytes()
        again = _fr(quiet.root, "archive", "--branch", f"feat/{name}")
        assert again.exit_code == 0 and quiet.after(name, "merged").read_bytes() == records[name]
    assert yaml.safe_load(records["a"]) == [{"merged": sha, "head": heads[-1], "landed": True}]
    (unproven,) = yaml.safe_load(records["b"])
    assert "head" not in unproven and "landed" not in unproven
    assert set(unproven["evidence"]) == others


def test_archive_branch_twice_writes_once(quiet: CleanProduct) -> None:
    quiet.feature("a")
    _seed(quiet, "a", quiet.space.root)
    quiet.merge("a")
    assert _fr(quiet.root, "archive", "--branch", "feat/a").exit_code == 0
    head = git(quiet.space.root, "rev-parse", "HEAD")
    again = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert again.exit_code == 0, again.output
    assert "already recorded" in again.output
    assert git(quiet.space.root, "rev-parse", "HEAD") == head


def test_archive_branch_refuses_an_unmerged_branch(quiet: CleanProduct) -> None:
    quiet.feature("a")
    _seed(quiet, "a", quiet.space.root)
    head = git(quiet.space.root, "rev-parse", "HEAD")
    result = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert result.exit_code == 2, result.output
    assert "not merged" in " ".join(result.output.split())
    assert not (quiet.after("a", "merged")).exists()
    assert git(quiet.space.root, "rev-parse", "HEAD") == head


def test_archive_branch_with_no_feature_root_has_nothing_to_record(quiet: CleanProduct) -> None:
    quiet.feature("a")
    shutil.rmtree(quiet.feature_root("a"))
    quiet.merge("a")
    result = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert result.exit_code == 0, result.output
    assert "nothing to archive" in result.output


def test_archive_without_branch_is_refused_naming_branch(quiet: CleanProduct) -> None:
    result = _fr(quiet.root, "archive", "--all")
    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    assert "not available under placement quiet" in flat and "--branch" in flat


# --- close-out and debt read merged status through merged_features ----------------


def test_plan_sweep_reads_merged_status_through_merged_features(quiet: CleanProduct) -> None:
    from fr.archive import merge_evidence
    from fr.closeout import owed_artifacts, plan_sweep

    quiet.feature("a")
    quiet.complete_plan("a")
    _seed(quiet, "a", quiet.space.root)
    unmerged = plan_sweep(quiet.root, merge_evidence(quiet.root, fetch=False))
    assert unmerged.archivable == [] and unmerged.complete_unmerged == [OWN_PLAN]
    quiet.merge("a")
    sweep = plan_sweep(quiet.root, merge_evidence(quiet.root, fetch=False))
    assert sweep.archivable == [OWN_PLAN]
    assert sweep.commands[OWN_PLAN] == "fr archive --branch feat/a"
    owed = owed_artifacts(quiet.root, sweep.evidence).owed
    assert [o.clear for o in owed] == ["fr archive --branch feat/a"]
    assert _fr(quiet.root, "archive", "--branch", "feat/a").exit_code == 0
    done = plan_sweep(quiet.root, merge_evidence(quiet.root, fetch=False))
    assert done.archivable == [] and OWN_PLAN not in done.complete_unmerged  # archived


def test_debt_lists_a_merged_feature_plan_with_its_archive_command(quiet: CleanProduct) -> None:
    from fr.debt.engine import compute

    quiet.feature("a")
    quiet.complete_plan("a")
    _seed(quiet, "a", quiet.space.root)
    quiet.merge("a")
    report = compute(quiet.root, forge=None, now=datetime.now(UTC))
    (plan,) = report.plans.archivable
    assert plan.name == OWN_PLAN and plan.command == "fr archive --branch feat/a"
    assert plan.merged_at is not None


@pytest.mark.parametrize("installed", ["10.0.0rc1", "10.0.0"])
@pytest.mark.parametrize("comment", ["", "  # supported major"])
def test_debt_reads_a_merged_plan_past_its_ceiling_without_rewriting_it(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch, installed: str, comment: str
) -> None:
    """Release 50078840539: a completed plan became stale at the next major."""
    from fr.debt.engine import compute
    from fr.parser import PlanSchemaError, parse

    quiet.feature("a")
    plan = quiet.complete_plan("a")
    meta = plan / "_meta.yaml"
    data = yaml.safe_load(meta.read_text())
    data.pop("fr_version", None)
    original = yaml.safe_dump(data) + f"fr_version: '>=4.20.0,<10.0.0'{comment}\n"
    meta.write_text(original)
    _seed(quiet, "a", quiet.space.root)
    quiet.merge("a")
    monkeypatch.setattr("fr.parser.INSTALLED_FR_VERSION", installed)

    plans = compute(quiet.root, forge=None, now=datetime(2100, 1, 1, tzinfo=UTC)).plans

    assert [p.name for p in plans.archivable] == [OWN_PLAN]
    assert not plans.stale and not plans.manual_open
    assert meta.read_text() == original
    with pytest.raises(PlanSchemaError, match="requires fr_version"):
        parse(plan)  # executing a plan still requires a compatible version


@pytest.mark.parametrize(
    "constraint",
    [">=11.0.0", "==9.5.0", "!=10.0.0", "broken", ">=4,<10,!=10.0.0", "~=9.5", "==9.*"],
)
def test_cross_feature_read_still_refuses_other_version_exclusions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, constraint: str
) -> None:
    from fr.parser import PlanSchemaError, parse

    plan = _complete_plan(tmp_path)
    meta = plan / "_meta.yaml"
    data = yaml.safe_load(meta.read_text())
    data["fr_version"] = constraint
    meta.write_text(yaml.safe_dump(data))
    monkeypatch.setattr("fr.parser.INSTALLED_FR_VERSION", "10.0.0")
    with pytest.raises(PlanSchemaError, match="fr_version"):
        parse(plan, cross_feature=True)


@pytest.mark.parametrize("problem", ["01.yaml", "_prose.md", "newer fr"])
def test_one_unreadable_plan_does_not_hide_its_completed_sibling(
    quiet: CleanProduct,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    problem: str,
) -> None:
    from fr.archive import merge_evidence
    from fr.closeout import plan_sweep
    from fr.parser import PlanSchemaError, parse

    quiet.feature("a")
    quiet.complete_plan("a")
    other = f"{feature_id_of('a')}--other"
    bad = _complete_plan(quiet.feature_root("a"), other, "plans")
    meta = bad / "_meta.yaml"
    data = yaml.safe_load(meta.read_text())
    data["fr_version"] = ">=4.20.0,<10.0.0"
    if problem == "newer fr":
        data["schema_version"] = 3
    else:
        (bad / problem).write_bytes(b"\xff\n")
    meta.write_text(yaml.safe_dump(data))
    _seed(quiet, "a", quiet.space.root)
    quiet.merge("a")
    monkeypatch.setattr("fr.parser.INSTALLED_FR_VERSION", "10.0.0rc1")
    with pytest.raises(PlanSchemaError, match=problem):
        parse(bad, cross_feature=True)
    capsys.readouterr()
    sweep = plan_sweep(quiet.root, merge_evidence(quiet.root, fetch=False))
    assert sweep.archivable == [OWN_PLAN]
    assert sweep.in_progress == [other]
    if problem == "newer fr":
        err = capsys.readouterr().err
        assert other in err and "newer fr" in err


# --- stealth -----------------------------------------------------------------------


def test_stealth_archive_records_in_the_tracking_repo_only(stealthy: CleanProduct) -> None:
    from fr.placement import stealth

    wt = stealth.tracking_root(stealthy.space)
    target_origin = Path(git(stealthy.ops, "remote", "get-url", "origin").strip())
    stealthy.feature("a")
    _seed(stealthy, "a", wt, push="origin main")
    sha = stealthy.merge("a")
    refs_before = git(target_origin, "for-each-ref", "--format=%(refname) %(objectname)")
    result = _fr(stealthy.root, "archive", "--branch", "feat/a")
    assert result.exit_code == 0, result.output
    track = Path(git(wt, "remote", "get-url", "origin").strip())
    rel = stealthy.feature_root("a").relative_to(wt).as_posix()
    assert f"{rel}/after-merge/merged.yaml" in tracked_files(track)
    assert sha in git(track, "show", f"main:{rel}/after-merge/merged.yaml")
    # nothing reached the target: its refs are exactly as before
    assert git(target_origin, "for-each-ref", "--format=%(refname) %(objectname)") == refs_before
    assert not list(stealthy.feature_root("a").rglob("implemented"))


def test_debt_dates_an_unmerged_feature_plan_by_its_branch(quiet: CleanProduct) -> None:
    """An unmerged feature's plan is dated by its code branch (named in `feature.yaml`), never
    listed with an unknown age because the product's history holds no fr file."""
    from fr.debt.engine import compute

    quiet.feature("a")
    plan = quiet.complete_plan("a")
    phase = yaml.safe_load((plan / "01.yaml").read_text())
    phase["state"]["completion"]["at"] = None
    (plan / "01.yaml").write_text(yaml.safe_dump(phase, sort_keys=False))
    report = compute(quiet.root, forge=None, now=NEXT_DAY, stale_days=30)
    assert [p.name for p in report.plans.stale] == []  # active the day before, by feat/a's commit


# --- review p5 findings ------------------------------------------------------------


def test_archive_records_a_deleted_branch_by_its_recorded_heads(quiet: CleanProduct) -> None:
    """p5-r3: the branch is gone everywhere; `heads` (what `fr push` recorded) is enough."""
    quiet.feature("a")
    sha = quiet.merge("a")
    quiet.delete_branch("a")
    result = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert result.exit_code == 0, result.output
    assert f"recorded: feat/a merged at {sha[:12]}" in result.output


def test_archive_records_a_squash_merge_the_forge_reports(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p5-r2: no head is on the default ref; the forge's merged PR is, and the record it
    leaves is a cache the next (forge-less) read can trust on its recorded head."""
    from fr.placement import merged
    from fr.placement.merged import MergedPr

    quiet.feature("a")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    squashed = quiet.merge("a", squash=True)
    refused = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert refused.exit_code == 2, refused.output
    flat = " ".join(refused.output.split())
    assert "no merge of its own commits" in flat and "squash or rebase merge" in flat
    assert "no origin remote names a forge repository" in flat
    forge = FakeForge({"feat/a": [MergedPr(7, head, squashed)]})
    monkeypatch.setattr(merged, "forge_for", lambda root: (forge, ""))
    result = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert result.exit_code == 0, result.output
    assert f"merged at {squashed[:12]} (PR #7, by the forge)" in result.output
    record = yaml.safe_load((quiet.after("a", "merged")).read_text())
    assert record == [{"merged": squashed, "head": head, "landed": True, "pr": 7}]
    monkeypatch.setattr(merged, "forge_for", lambda root: (None, "not read (offline)"))
    (a,) = quiet.view().features
    assert a.how == "record" and a.cached


def test_archive_pushes_a_record_whose_push_was_refused(quiet: CleanProduct) -> None:
    """p5-r7: a rerun after a refused push pushes the record, never "nothing to write"."""
    fr_root = quiet.space.root
    quiet.feature("a")
    quiet.merge("a")
    origin = Path(git(quiet.root, "remote", "get-url", "origin").strip())
    hook = origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho refused >&2\nexit 1\n")
    hook.chmod(0o755)
    first = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert first.exit_code == 2, first.output
    assert git(fr_root, "rev-parse", "HEAD") != git(fr_root, "rev-parse", "origin/fr")
    again = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert again.exit_code == 2, again.output
    flat = " ".join(again.output.split())
    assert "not pushed" in flat and "merged.yaml" in flat
    hook.unlink()
    done = _fr(quiet.root, "archive", "--branch", "feat/a")
    assert done.exit_code == 0, done.output
    assert "pushed the record" in done.output
    assert git(fr_root, "rev-parse", "HEAD") == git(fr_root, "rev-parse", "origin/fr")


def test_debt_dates_a_quiet_plan_by_its_fr_history(quiet: CleanProduct) -> None:
    """p5-r8: the plan lives in the fr worktree; its activity is that path's history
    there, and close-out reports where the resolver put it."""
    from fr.archive import merge_evidence
    from fr.closeout import owed_artifacts
    from fr.debt.engine import compute

    quiet.feature("a", push=False, code=False)
    plan = quiet.complete_plan("a")
    phase = yaml.safe_load((plan / "01.yaml").read_text())
    phase["state"]["completion"]["at"] = None
    (plan / "01.yaml").write_text(yaml.safe_dump(phase, sort_keys=False))
    git(quiet.root, "branch", "-q", "-D", "feat/a")  # no code branch to date it by
    _seed(quiet, "a", quiet.space.root)
    report = compute(quiet.root, forge=None, now=NEXT_DAY, stale_days=30)
    assert [p.name for p in report.plans.stale] == []  # active: its fr commit is recent
    later = compute(quiet.root, forge=None, now=datetime(2100, 1, 1, tzinfo=UTC), stale_days=30)
    (stale,) = later.plans.stale
    assert stale.last_activity is not None  # dated, never "unknown age"
    quiet.feature("b")
    quiet.complete_plan("b")
    _seed(quiet, "b", quiet.space.root)
    quiet.merge("b")
    owed = owed_artifacts(quiet.root, merge_evidence(quiet.root, fetch=False)).owed
    (o,) = [o for o in owed if o.kind == "plan"]
    assert o.path == quiet.at("b", "plan", "b")
