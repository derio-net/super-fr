"""Records and evidence land where fr reads them: a gate pass recorded after the merge
(gh#2214), a step record named through `..` (gh#2223) and a Test Plan that says there is
nothing to check (gh#2216)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import space_for
from fr.record.model import RECORD_SCHEMA_VERSION
from fr.spec import test_plan_refusal

from tests.unit.clean_product import clean_stealthy
from tests.unit.placement_product import _home
from tests.unit.settings_repo import feature_id_of, git, make_repo
from tests.unit.test_gate_cmd import REPO, _pass, _writes, forge
from tests.unit.test_placement_clean_tree import BRANCH, SHAPE, SPEC, Walk, walk
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["_home", "clean_stealthy", "forge", "walk"]

TICKETED = SHAPE.replace("schema: 1", "schema: 2").replace(
    "kind: agent", "kind: agent\n    station: developer\n    skill: craft"
)

RUN_OF_X = """\
run: 2026-02-x
workflow: fr-goal@1
branch: feat/x
started: '2026-02-01T09:00:00Z'
cursor: deliver
steps:
  deliver:
    state: done
"""

pytestmark = pytest.mark.own_artifacts


OLD_X = "features/2026-02/x"
HEAD_X = "b" * 40
"""The head that `feat/x` merged with, as its merge record says."""


def _file(repo: Path, rel: str, text: str) -> None:
    """Commit *text* as *rel* on the `fr` branch and push it."""
    top = space_for(repo).root
    (top / rel).parent.mkdir(parents=True, exist_ok=True)
    (top / rel).write_text(text)
    git(top, "add", "-A", ".")
    git(top, "commit", "-qm", f"chore(fr): {rel}")
    git(top, "push", "-q", "origin", "fr")


@pytest.fixture
def merged_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A quiet repo whose `feat/x` merged in an earlier month, its merge recorded."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "q").mkdir()
    repo = make_repo(tmp_path / "q")
    push_quiet_switch(repo, QUIET)
    sha = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "checkout", "-q", "-b", "feat/view")
    _file(repo, f"{OLD_X}/feature.yaml", f"fr_schema: 1\nbranch: feat/x\nbase: {sha}\n")
    _file(repo, f"{OLD_X}/after-merge/merged.yaml", f"- merged: {sha}\n  head: {HEAD_X}\n")
    monkeypatch.setattr("fr.archive_followups.owed_identity", lambda *a, **k: (REPO, ""))
    return repo


def _on_fr(repo: Path) -> list[str]:
    git(repo, "fetch", "-q", "origin")
    names = git(repo, "ls-tree", "-r", "--name-only", "origin/fr", "features").splitlines()
    return [n for n in names if n.endswith("gate-passes.yaml")]


@pytest.fixture
def pr(forge: Any, merged_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """PR 5 of `feat/x`, whose merge commit is the one *merged_repo* recorded."""
    monkeypatch.chdir(merged_repo)
    fake = forge(["gate:tester"])
    fake.prs[(REPO, 5)]["merge_commit"] = git(merged_repo, "rev-parse", "HEAD").strip()
    return fake


def test_a_pass_after_the_close_out_is_recorded_in_the_merged_feature(
    pr: Any, merged_repo: Path
) -> None:
    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _on_fr(merged_repo) == [f"{OLD_X}/after-merge/gate-passes.yaml"]
    text = git(merged_repo, "show", f"origin/fr:{_on_fr(merged_repo)[0]}")
    assert [p["gate"] for p in yaml.safe_load(text)["passes"]] == ["tester"]


def _merge_x(repo: Path, text: str) -> tuple[str, str]:
    """One more commit on `feat/x`, merged into main; (its head, the merge). The branch stays."""
    git(repo, "checkout", "-q", "-B", "feat/x", "main")
    (repo / "x.txt").write_text(text)
    git(repo, "add", "x.txt")
    git(repo, "commit", "-qm", text)
    head = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", f"Merge {text}", "feat/x")
    git(repo, "push", "-q", "origin", "main", "+feat/x")
    git(repo, "checkout", "-q", "feat/view")
    return head, git(repo, "rev-parse", "main").strip()


@pytest.mark.parametrize("key", ["head: {}", "evidence: [{}]"], ids=["head", "evidence"])
@pytest.mark.parametrize("is_feature", [True, False], ids=["a feature", "no feature"])
def test_the_live_head_of_a_branch_used_again_is_no_evidence(
    pr: Any, merged_repo: Path, is_feature: bool, key: str
) -> None:
    """Review d-r1: with the branch still there, git finds its head for every feature of it."""
    base = git(merged_repo, "rev-parse", "main").strip()
    _file(merged_repo, f"{OLD_X}/runs/x/run.yaml", RUN_OF_X)
    for month in ("2026-02", "2026-03"):
        head, merge = _merge_x(merged_repo, month)
        if month == "2026-03" and not is_feature:
            break
        _file(merged_repo, f"features/{month}/x/feature.yaml",
              f"fr_schema: 1\nbranch: feat/x\nbase: {base}\nheads: [{head}]\n")  # fmt: skip
        _file(merged_repo, f"features/{month}/x/after-merge/merged.yaml",
              f"- merged: {merge}\n  {key.format(head)}\n")  # fmt: skip
        base = merge
    pr.prs[(REPO, 5)] |= {"merge_commit": merge, "head_oid": head}

    result = _pass("--gate", "tester", "--yes")

    if is_feature:
        assert result.exit_code == 0, result.output
        assert _on_fr(merged_repo) == ["features/2026-03/x/after-merge/gate-passes.yaml"]
    else:
        assert result.exit_code == 2, result.output
        assert _on_fr(merged_repo) == []


def test_a_pass_finds_its_feature_by_the_evidence_of_a_fast_forward(
    pr: Any, merged_repo: Path
) -> None:
    """The record names the first commit that landed; the PR's head and merge commit are the
    last, which only `evidence` holds."""
    first, second = "a" * 40, "c" * 40
    third = pr.prs[(REPO, 5)]["merge_commit"]
    pr.prs[(REPO, 5)]["head_oid"] = third
    _file(merged_repo, f"{OLD_X}/after-merge/merged.yaml",
          f"- merged: {first}\n  evidence: [{first}, {second}, {third}]\n")  # fmt: skip

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _on_fr(merged_repo) == [f"{OLD_X}/after-merge/gate-passes.yaml"]


@pytest.mark.parametrize("own", [True, False], ids=["the branch used again", "another branch"])
def test_a_feature_cut_from_the_merge_does_not_claim_it(
    pr: Any, merged_repo: Path, own: bool
) -> None:
    """Review d-r8: the first push of a branch with no commit yet records its fork point."""
    merge = pr.prs[(REPO, 5)]["merge_commit"]
    branch = "feat/x" if own else "feat/later"
    _file(merged_repo, "features/2026-03/later/feature.yaml",
          f"fr_schema: 1\nbranch: {branch}\nbase: {merge}\nheads: [{merge}]\n")  # fmt: skip
    if not own:
        pr.prs[(REPO, 5)]["head_ref"] = "chore/other"

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _on_fr(merged_repo) == ([f"{OLD_X}/after-merge/gate-passes.yaml"] if own else [])


def test_an_invalid_feature_file_of_the_branch_is_refused_by_name(
    pr: Any, merged_repo: Path
) -> None:
    """Review d-r9: it is not "no feature's"."""
    _file(merged_repo, "features/2026-03/y/feature.yaml",
          "fr_schema: 1\nbranch: feat/y\nunknown: 1\n")  # fmt: skip
    pr.prs[(REPO, 5)]["head_ref"] = "feat/y"

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 2, result.output
    assert "features/2026-03/y/feature.yaml" in "".join(result.output.split())
    assert _writes(pr) == [] and _on_fr(merged_repo) == []


@pytest.mark.parametrize("broken", ["the recorded one", "the later one"])
def test_an_invalid_file_is_refused_beside_a_valid_one_of_the_branch(
    pr: Any, merged_repo: Path, broken: str
) -> None:
    """Review d-r10: the valid one is only what is left, not the PR's."""
    good, bad = "fr_schema: 1\nbranch: feat/x\n", "fr_schema: 1\nbranch: feat/x\nunknown: 1\n"
    first = broken == "the recorded one"
    _file(merged_repo, f"{OLD_X}/feature.yaml", bad if first else good + "base: " + "d" * 40 + "\n")
    _file(merged_repo, "features/2026-03/x/feature.yaml", good if first else bad)

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 2, result.output
    assert _writes(pr) == [] and _on_fr(merged_repo) == []


@pytest.mark.parametrize("key", ["head: {}", "evidence: [{}]"], ids=["head", "evidence"])
@pytest.mark.parametrize("later", ["", "pr: 5"], ids=["not recorded", "recorded"])
def test_a_converted_record_of_a_branch_used_again_is_no_match(
    pr: Any, merged_repo: Path, later: str, key: str
) -> None:
    """Review d-r11: it names this PR's merge, which was the default branch's commit then."""
    merge = pr.prs[(REPO, 5)]["merge_commit"]
    _file(merged_repo, f"{OLD_X}/after-merge/merged.yaml",
          f"- merged: {merge}\n  {key.format(merge)}\n")  # fmt: skip
    _file(merged_repo, f"{OLD_X}/runs/x/run.yaml", RUN_OF_X)
    _file(merged_repo, "features/2026-03/x/feature.yaml", "fr_schema: 1\nbranch: feat/x\n")
    if later:
        _file(merged_repo, "features/2026-03/x/after-merge/merged.yaml",
              f"- merged: {merge}\n  head: {HEAD_X}\n  {later}\n")  # fmt: skip

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == (0 if later else 2), result.output
    named = ["features/2026-03/x/after-merge/gate-passes.yaml"]
    assert _on_fr(merged_repo) == (named if later else [])


@pytest.mark.parametrize(
    ("source", "month"),
    [("alice/super-fr", "2026-03"), ("Derio-Net/super-fr", "2026-02"), ("bob/super-fr", None),
     ("", None)],
)  # fmt: skip
def test_a_branch_of_a_fork_is_not_this_repos_branch_of_that_name(
    pr: Any, merged_repo: Path, source: str, month: str | None
) -> None:
    """Review d-r12."""
    _file(merged_repo, "features/2026-03/x/feature.yaml",
          "fr_schema: 1\nbranch: feat/x\nfork: alice\n")  # fmt: skip
    pr.prs[(REPO, 5)]["head_repo"] = source

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    named = [f"features/{month}/x/after-merge/gate-passes.yaml"] if month else []
    assert _on_fr(merged_repo) == named


@pytest.mark.parametrize("has_own", [True, False], ids=["its own feature", "no feature"])
def test_a_record_a_conversion_wrote_claims_no_other_pull_request(
    pr: Any, merged_repo: Path, has_own: bool
) -> None:
    """Review d-r6, d-r7: its head is its merge, the default branch's commit of that moment. It
    names this PR's merge for a feature that has nothing to do with it, and another one for the
    PR's own."""
    merge = pr.prs[(REPO, 5)]["merge_commit"]
    _file(merged_repo, "features/2026-01/leak/feature.yaml", "fr_schema: 1\n")
    _file(merged_repo, "features/2026-01/leak/after-merge/merged.yaml",
          f"- merged: {merge}\n  head: {merge}\n")  # fmt: skip
    later = "c" * 40
    _file(merged_repo, f"{OLD_X}/after-merge/merged.yaml", f"- merged: {later}\n  head: {later}\n")
    if not has_own:
        pr.prs[(REPO, 5)]["head_ref"] = "chore/other"

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _on_fr(merged_repo) == ([f"{OLD_X}/after-merge/gate-passes.yaml"] if has_own else [])


def test_a_pr_that_is_no_features_passes_with_nothing_recorded(pr: Any, merged_repo: Path) -> None:
    pr.prs[(REPO, 5)] |= {"head_ref": "feat/unknown", "merge_commit": "a" * 40}

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert "no feature's" in result.output and "edit_pr_labels" in _writes(pr)
    assert _on_fr(merged_repo) == []


def test_a_repo_that_left_quiet_since_the_last_fetch_records_nothing(
    pr: Any, merged_repo: Path, tmp_path: Path
) -> None:
    """Review d-r13."""
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr-config", str(tmp_path / "q/origin.git"), str(other))
    switch = other / ".fr/settings.yaml"
    switch.write_text(switch.read_text().replace("placement: quiet", "placement: repo"))
    git(other, "commit", "-qam", "chore(fr): placement repo")
    git(other, "push", "-q", "origin", "fr-config")

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert "edit_pr_labels" in _writes(pr)
    assert _on_fr(merged_repo) == []


def test_a_feature_pushed_from_elsewhere_is_fetched_first(
    pr: Any, merged_repo: Path, tmp_path: Path
) -> None:
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "q/origin.git"), str(other))
    late = other / "features/2026-03/y/feature.yaml"
    late.parent.mkdir(parents=True)
    late.write_text("fr_schema: 1\nbranch: feat/y\n")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "chore(fr): y")
    git(other, "push", "-q", "origin", "fr")
    pr.prs[(REPO, 5)] |= {"head_ref": "feat/y", "merge_commit": "a" * 40}

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _on_fr(merged_repo) == ["features/2026-03/y/after-merge/gate-passes.yaml"]


@pytest.mark.parametrize("why", ["another merge", "two features"])
def test_a_pass_whose_feature_cannot_be_told_writes_nothing(
    pr: Any, merged_repo: Path, why: str
) -> None:
    """Refused before the label moves, with no directory made; `--run` names the feature."""
    _file(merged_repo, f"{OLD_X}/runs/x/run.yaml", RUN_OF_X)
    if why == "another merge":
        pr.prs[(REPO, 5)]["merge_commit"] = "a" * 40
    else:
        late = "c" * 40
        _file(merged_repo, "features/2026-03/x/feature.yaml", "fr_schema: 1\nbranch: feat/x\n")
        _file(merged_repo, f"{OLD_X}/after-merge/merged.yaml",
              f"- merged: {late}\n  head: {late}\n")  # fmt: skip
    before = git(space_for(merged_repo).root, "rev-parse", "HEAD")

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 2, result.output
    assert "PR #5" in result.output and "--run <id>" in result.output
    assert _writes(pr) == []
    assert git(space_for(merged_repo).root, "rev-parse", "HEAD") == before
    assert git(space_for(merged_repo).root, "status", "--porcelain") == ""

    assert "theirs: 2026-02-x)" in " ".join(result.output.split())
    named = _pass("--gate", "tester", "--run", "2026-02-x", "--yes")
    assert named.exit_code == 0, named.output
    assert _on_fr(merged_repo) == [f"{OLD_X}/after-merge/gate-passes.yaml"]


@pytest.mark.parametrize("later", [False, True], ids=["the recorded merge", "a merge not recorded"])
def test_a_branch_used_again_is_told_apart_by_the_merge(
    pr: Any, merged_repo: Path, later: bool
) -> None:
    _file(merged_repo, "features/2026-03/x/feature.yaml", "fr_schema: 1\nbranch: feat/x\n")
    if later:
        pr.prs[(REPO, 5)]["merge_commit"] = "a" * 40

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    month = "2026-03" if later else "2026-02"
    assert _on_fr(merged_repo) == [f"features/{month}/x/after-merge/gate-passes.yaml"]


def _push_from_elsewhere(repo: Path, tmp_path: Path, files: dict[str, str]) -> None:
    """Another host pushes *files* to `fr` while this clone has a commit of its own there."""
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "q/origin.git"), str(other))
    for rel, text in files.items():
        (other / rel).parent.mkdir(parents=True, exist_ok=True)
        (other / rel).write_text(text)
    git(other, "add", "-A")
    git(other, "commit", "-qm", "chore(fr): elsewhere")
    git(other, "push", "-q", "origin", "fr")
    _start(space_for(repo).root, "features/2026-01/mine", "feat/mine")


def _start(top: Path, rel: str, branch: str) -> None:
    """The feature *rel* of *branch*, committed in the checkout *top* and not pushed."""
    (top / rel).mkdir(parents=True)
    (top / rel / "feature.yaml").write_text(f"fr_schema: 1\nbranch: {branch}\n")
    git(top, "add", "-A", ".")
    git(top, "commit", "-qm", f"chore(fr): start {rel} for {branch}")


@pytest.mark.parametrize("branch", ["feat/y", "feat/x"], ids=["a new feature", "used again"])
def test_what_others_pushed_counts_beside_unpushed_commits_here(
    pr: Any, merged_repo: Path, tmp_path: Path, branch: str
) -> None:
    """Review d-r15."""
    files = {"features/2026-03/y/feature.yaml": f"fr_schema: 1\nbranch: {branch}\n"}
    if branch == "feat/x":  # here the first feature has no merge record yet
        git(space_for(merged_repo).root, "rm", "-q", f"{OLD_X}/after-merge/merged.yaml")
        git(space_for(merged_repo).root, "commit", "-qm", "chore(fr): not recorded")
        git(space_for(merged_repo).root, "push", "-q", "origin", "fr")
        files[f"{OLD_X}/after-merge/merged.yaml"] = (
            f"- merged: {'e' * 40}\n  head: {HEAD_X}\n  pr: 4\n"
        )
    _push_from_elsewhere(merged_repo, tmp_path, files)
    pr.prs[(REPO, 5)] |= {"head_ref": branch, "merge_commit": "a" * 40}

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _on_fr(merged_repo) == ["features/2026-03/y/after-merge/gate-passes.yaml"]


def test_a_preview_moves_no_commit_of_this_checkout(
    pr: Any, merged_repo: Path, tmp_path: Path
) -> None:
    """Review d-r18: nor does another session's uncommitted edit there stop it."""
    late = "fr_schema: 1\nbranch: [\n"  # what was pushed is what the preview judges
    _push_from_elsewhere(merged_repo, tmp_path, {"features/2026-03/y/feature.yaml": late})
    top = space_for(merged_repo).root
    before = git(top, "rev-parse", "HEAD")
    (top / "features/2026-01/mine/feature.yaml").write_text("fr_schema: 1\nbranch: feat/other\n")

    shown = _pass("--gate", "tester")
    pr.prs[(REPO, 5)]["head_ref"] = "feat/y"
    refused = _pass("--gate", "tester")

    assert shown.exit_code == 0 and "nothing done" in shown.output, shown.output
    assert "reads the pushed branch alone" in " ".join(shown.output.split())
    assert refused.exit_code == 2 and "features/2026-03/y" in "".join(refused.output.split())
    assert git(top, "rev-parse", "HEAD") == before


def test_a_preview_counts_the_commits_that_only_this_clone_has(pr: Any, merged_repo: Path) -> None:
    """Review d-r20: with nothing pushed that is not here, it reads what `--yes` will."""
    top = space_for(merged_repo).root
    _start(top, "features/2026-03/y", "feat/y")
    pr.prs[(REPO, 5)] |= {"head_ref": "feat/y", "merge_commit": "a" * 40}

    shown = _pass("--gate", "tester")

    assert shown.exit_code == 0, shown.output
    assert "recorded on the PR alone" not in " ".join(shown.output.split())
    assert "pushed branch alone" not in " ".join(shown.output.split())


def test_with_no_run_to_name_the_pass_stands_on_the_pr_alone(pr: Any, merged_repo: Path) -> None:
    """Review d-r16: a refusal would ask for a run that cannot exist, and hold the gate for good."""
    pr.prs[(REPO, 5)]["merge_commit"] = "a" * 40

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert "recorded on the PR alone" in " ".join(result.output.split())
    assert "edit_pr_labels" in _writes(pr) and _on_fr(merged_repo) == []


def test_an_order_skip_is_found_under_stealth(clean_stealthy: Any) -> None:
    """Review d-r17: the tracking clone, asked for its own layout, has the `repo` one."""
    from fr.ops.placement import ArtifactCheckout
    from fr.ops.placement_writes import _gate_passes

    clean_stealthy.feature("a")
    here = clean_stealthy.feature_root("a")
    rel = here.relative_to(clean_stealthy.wt).as_posix()
    co = ArtifactCheckout(clean_stealthy.wt, rel, "stealth", clean_stealthy.root, "feat/a")
    assert _gate_passes(co) == here / "after-merge/gate-passes.yaml"


def test_an_order_skip_is_recorded_in_the_stages_own_feature(merged_repo: Path) -> None:
    """gh#2214, the gate walker's half: its feature is the directory it runs from."""
    from fr.ops.placement import ArtifactCheckout
    from fr.ops.placement_writes import _gate_passes

    top = space_for(merged_repo).root
    co = ArtifactCheckout(top, OLD_X, "quiet", merged_repo, "feat/x")
    assert _gate_passes(co) == top / OLD_X / "after-merge/gate-passes.yaml"


def test_a_directory_of_records_alone_is_named_with_its_remedy(merged_repo: Path) -> None:
    from fr.artifacts.validate import validate_repo

    _file(merged_repo, "features/2026-03/x/after-merge/gate-passes.yaml",
          "schema_version: 1\npasses: []\n")  # fmt: skip

    said = [i for i in validate_repo(merged_repo).issues if "no feature" in i.message]

    assert [i.path.as_posix().rpartition("features/")[2] for i in said] == ["2026-03/x"]
    assert "2026-02/x" in said[0].message and "after-merge/" in said[0].message


def _design_record(walk: Walk) -> tuple[str, Path]:
    """A started run whose return is ticketed, and the record of its first step, committed
    and not applied."""
    (walk.shipped / "tiny.yaml").write_text(TICKETED)
    walk.fr("run", "start", "tiny", "--branch", BRANCH)
    run = feature_id_of("widget")
    walk.fr("run", "advance", run)
    spec = Path(walk.paths()["FR_SPEC_FILE"])
    spec.write_text(SPEC)
    record = Path(walk.paths()["FR_FEATURE_DIR"]) / "runs/widget/records/design.yaml"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(
        f"schema_version: {RECORD_SCHEMA_VERSION}\nrun: {run}\nstep: design\noutcome: done\n"
        f"ticket: {json.loads(walk.fr('run', 'status', run, '--json'))['unit']['ticket']}\n"
        f"journal:\n  - {{kind: decision, id: d1, title: scope}}\nemitted: {{spec: {spec}}}\n"
    )
    git(record.parent, "add", record.name)
    git(record.parent, "commit", "-qm", "chore(fr): record in progress")
    return run, record


@pytest.mark.parametrize("how", ["a link", "outside", "through a linked folder"])
def test_a_record_that_is_not_the_runs_own_is_one_line_of_refusal(walk: Walk, how: str) -> None:
    run, record = _design_record(walk)
    stray = walk.worktree / "design.yaml"
    stray.write_text(record.read_text())
    named = stray
    if how == "a link":
        named = record.with_name("linked.yaml")
        named.symlink_to(record)
    elif how == "through a linked folder":
        (record.parent / "elsewhere").symlink_to(walk.worktree)
        named = record.parent / "elsewhere" / "design.yaml"

    out = walk.fr("run", "resolve", run, "--step", "design", "--record", str(named), code=2)

    assert "records dir" in out and "Traceback" not in out
    assert record.exists()


def test_a_record_named_through_dot_dot_is_applied(walk: Walk) -> None:
    run, record = _design_record(walk)
    dotted = walk.worktree / os.path.relpath(record, walk.worktree)
    assert ".." in dotted.parts

    out = walk.fr("run", "resolve", run, "--step", "design", "--record", str(dotted))

    assert "design done" in out, out
    assert not record.exists()


# --- a Test Plan that says there is nothing to check (gh#2216) --------------------------------


def _with_plan(body: str) -> str:
    return SPEC.partition("## Test Plan")[0] + f"## Test Plan\n\n{body}\n"


@pytest.mark.parametrize(
    "body",
    [
        "None: every requirement is proven by CI before merge.",
        "No post-merge steps.",
        "Open the page and look.",
        "",
        "1. None: CI proves it all.",
        "- none",
    ],
)
def test_a_test_plan_fr_cannot_close_out_is_refused_with_the_accepted_form(body: str) -> None:
    why = test_plan_refusal(_with_plan(body), "s.md")
    assert why is not None
    assert "Nothing to walk: <reason>" in why and "s.md" in why


@pytest.mark.parametrize(
    "body",
    [
        "Nothing to walk: every requirement is proven by CI.",
        "1. Open the page.\n2. Nothing to walk: the rest is internal.",
        "1. None of the pages may break: open each.",
        "1. None (the default) is selected in the theme menu: open it and look.",
        "1. None - pick it in the menu.",
        "- None-root users: sign in as one.",
        "1. [tester] None: says the author.",
    ],
)
def test_a_real_step_is_never_read_as_none(body: str) -> None:
    assert test_plan_refusal(_with_plan(body), "s.md") is None


def test_a_step_that_accepts_the_spec_refuses_a_none_test_plan(walk: Walk) -> None:
    """At `brainstorm`, before anything is written: the author's own session."""
    from fr.ops.prose import spec_test_plan_refusal

    (walk.shipped / "tiny.yaml").write_text(SHAPE.replace("id: design", "id: brainstorm"))
    walk.fr("run", "start", "tiny", "--branch", BRANCH)
    run = feature_id_of("widget")
    walk.fr("run", "advance", run)
    spec = Path(walk.paths()["FR_SPEC_FILE"])
    spec.write_text(_with_plan("None: CI proves it.") + "\n## Design shape\n\nnone — text only\n")
    argv = ("run", "resolve", run, "--step", "brainstorm", "--state", "done")

    out = walk.fr(*argv, "--emitted", f"spec={spec}", code=2)

    assert "Nothing to walk: <reason>" in " ".join(out.split())
    assert spec_test_plan_refusal(walk.worktree, "s", spec) is not None


def test_a_merged_spec_is_not_asked_again(merged_repo: Path) -> None:
    """Review d-r5: its directory is frozen, so nobody could apply the remedy."""
    from fr.ops.prose import spec_test_plan_refusal

    text = _with_plan("None: CI proves it.")
    _file(merged_repo, f"{OLD_X}/spec.md", text)
    _file(merged_repo, "features/2026-03/y/feature.yaml", "fr_schema: 1\nbranch: feat/y\n")
    _file(merged_repo, "features/2026-03/y/spec.md", text)
    top = space_for(merged_repo).root

    assert spec_test_plan_refusal(merged_repo, "x", top / OLD_X / "spec.md") is None
    assert spec_test_plan_refusal(merged_repo, "y", top / "features/2026-03/y/spec.md") is not None


def test_under_repo_a_spec_the_default_branch_holds_is_not_asked_again(tmp_path: Path) -> None:
    from fr.ops.prose import spec_test_plan_refusal

    repo = make_repo(tmp_path)
    spec = repo / "spec.md"
    spec.write_text(_with_plan("None: CI proves it."))
    assert spec_test_plan_refusal(repo, "s", spec) is not None
    git(repo, "add", "spec.md")
    git(repo, "commit", "-qm", "spec")
    git(repo, "push", "-q", "origin", "main")
    assert spec_test_plan_refusal(repo, "s", spec) is None
    spec.write_text(_with_plan("None: another reason."))
    assert spec_test_plan_refusal(repo, "s", spec) is not None
