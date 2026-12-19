"""A historical 00.yaml is a read convention, never a new numbering scheme (#2119)."""

from pathlib import Path

import pytest
from fr.artifacts.layout import layout_for, repo_rel
from fr.artifacts.paths import to_old_root
from fr.artifacts.registry import artifact_kind
from fr.artifacts.structure import validate_plan
from fr.artifacts.validate import validate_artifact, validate_repo
from fr.ops.load import load_ops
from fr.parser import PlanSchemaError, parse, parse_folder, parse_strict
from fr.placement import convert, unconverted
from fr.placement.pins import pins_of

from tests.unit import old_branch
from tests.unit import test_placement_move as move
from tests.unit.settings_repo import git, make_repo

_home = move._home
SLUG = "2026-01-04-bootstrap"
ISSUE = "https://github.com/example/project/issues/42"
ZERO = f"""schema_version: 2
phase:
  number: 0
  title: Prepare
  tag: manual
  tracking_issue: {ISSUE}
tasks:
- number: 1
  title: Prepare
  steps:
  - id: P0.T1.S1
    text: |
      ```yaml
      # manual-operation
      id: prepare
      summary: Prepare the project
      status: done
      ```
state:
  steps:
    P0.T1.S1: {{state: x, note: 'See #42'}}
  completion: {{at: '2026-01-04'}}
"""
ONE = move._phase("agentic", True).replace("  number: 1", "  number: 1\n  depends_on: [0]")


def _files(folder: str) -> dict[str, str]:
    return {
        **move._plan_files(folder, SLUG, f"{SLUG}-design.md", ONE),
        f"{folder}/{SLUG}/00.yaml": ZERO,
        f"{folder}/{SLUG}/_prose.md": "Start with P0.T1.S1.\n",
    }


def _check(plan: Path, root: Path) -> None:
    # A repo sweep can skip archives, and move_check compares deltas, not success.
    assert validate_artifact(artifact_kind("plan"), plan / "_meta.yaml") == ()
    parsed = parse(plan, say_unnamed=False)
    zero, one = parsed.phases
    assert (zero.phase.number, one.phase.number) == (0, 1)
    assert zero.phase.tag == "manual" and zero.phase.tracking_issue == ISSUE
    assert one.phase.depends_on == (0,)
    step = zero.tasks[0].steps[0]
    assert step.id == "P0.T1.S1"
    assert zero.state.steps[step.id].note == "See #42"
    assert parsed.prose == "Start with P0.T1.S1.\n"
    assert parsed.phase_texts == {0: ZERO, 1: ONE}
    op = load_ops(plan, root).get("prepare")
    assert op is not None and op.legacy_done and op.source == plan / "00.yaml"
    for rel, text in _files("plans").items():
        assert (plan / Path(rel).name).read_bytes() == text.encode()


@pytest.mark.parametrize("kind", ["plan-archived", "plan-legacy-archived"])
@pytest.mark.parametrize("old", [False, True])
def test_archives_read_zero_but_strict_and_dispatch_do_not(tmp_path: Path, kind: str, old: bool):
    folder = repo_rel(kind)
    if old:
        folder = to_old_root(folder)
        assert folder is not None
    files = _files(folder)
    for rel, text in files.items():
        move._write(tmp_path, rel, text)
    plan = tmp_path / folder / SLUG
    _check(plan, tmp_path)
    alias = plan / ".." / plan.name
    assert parse(alias).phases[0].phase.number == 0
    assert not validate_plan(alias / "_meta.yaml")
    with pytest.raises(PlanSchemaError, match="contiguous 1"):
        parse_strict(plan)
    with pytest.raises(PlanSchemaError, match="00.yaml"):
        parse_folder(plan, files={Path(rel).name: text for rel, text in files.items()})


@pytest.mark.parametrize(
    "folder", [repo_rel("plan"), "implemented/plans", "features/2026-01/x/plans"]
)
def test_skip_version_check_does_not_make_a_live_plan_historical(tmp_path: Path, folder: str):
    for rel, text in _files(folder).items():
        move._write(tmp_path, rel, text)
    plan = tmp_path / folder / SLUG
    with pytest.raises(PlanSchemaError, match="00.yaml"):
        parse(plan, enforce_fr_version=False)
    assert "00.yaml" in validate_plan(plan / "_meta.yaml")[0]


@pytest.mark.parametrize(
    "bad",
    [
        ZERO.replace("number: 0", "number: -1"),
        ZERO.replace("P0.T1.S1:", "P1.T1.S1:"),
        ZERO.replace("tag: manual", "tag: manual\n  unknown: true"),
    ],
)
def test_archive_still_validates_the_whole_phase(tmp_path: Path, bad: str):
    folder = repo_rel("plan-archived")
    for rel, text in _files(folder).items():
        move._write(tmp_path, rel, bad if rel.endswith("00.yaml") else text)
    assert "00.yaml" in validate_plan(tmp_path / folder / SLUG / "_meta.yaml")[0]


@pytest.mark.parametrize("spec_kind", ["spec-archived", "spec"])
def test_move_preserves_zero_in_closed_and_partly_archived_features(tmp_path: Path, spec_kind: str):
    root = make_repo(tmp_path)
    folder = repo_rel("plan-archived")
    files = _files(folder)
    files[repo_rel(spec_kind, f"{SLUG}-design")] = "---\nfr_schema: 4\n---\n# Bootstrap\n"
    move._merge(root, "feat/bootstrap", files)
    git(root, "fetch", "-q", "origin")
    _check(root / folder / SLUG, root)
    move._run(root, "quiet")
    layout = layout_for(root, read_only=True)
    _check(layout.path("plan", SLUG), root)
    assert not validate_repo(root).issues


@pytest.mark.parametrize("kind", ["plan-archived", "plan-legacy-archived"])
def test_a_live_run_does_not_hide_an_archive_on_either_move(tmp_path: Path, kind: str):
    from tests.unit.test_placement_move_clean import _cursor

    root = make_repo(tmp_path)
    folder = repo_rel(kind)
    files = _files(folder)
    files[repo_rel("spec", f"{SLUG}-design")] = "---\nfr_schema: 4\n---\n# Bootstrap\n"
    files[repo_rel("run", "r-bootstrap")] = _cursor("r-bootstrap", "feat/bootstrap", SLUG, SLUG)
    move._merge(root, "feat/bootstrap", files)
    git(root, "fetch", "-q", "origin")
    move._run(root, "quiet")
    layout = layout_for(root, read_only=True)
    plan = layout.path("plan", SLUG)
    _check(plan, root)
    assert layout.emitted(f"{folder}/{SLUG}/00.yaml") == plan / "00.yaml"
    move._land(root, "chore/fr-placement-move-to-quiet")
    move._run(root, "repo")
    move._land(root, "chore/fr-placement-move-to-repo")
    _check(root / folder / SLUG, root)
    assert parse(root / folder / SLUG).spec_path == repo_rel("spec", f"{SLUG}-design")
    assert not (root / repo_rel("plan", SLUG)).exists()


def test_a_live_alias_to_an_archive_still_requires_positive_numbers(tmp_path: Path):
    folder = repo_rel("plan-archived")
    for rel, text in _files(folder).items():
        move._write(tmp_path, rel, text)
    live = tmp_path / repo_rel("plan", SLUG)
    live.parent.mkdir()
    live.symlink_to(tmp_path / folder / SLUG, target_is_directory=True)
    with pytest.raises(PlanSchemaError, match="00.yaml"):
        parse(live)
    assert "00.yaml" in validate_plan(live / "_meta.yaml")[0]


@pytest.mark.parametrize("kind", ["plan-archived", "plan-legacy-archived"])
def test_conversion_keeps_archive_identity_without_a_closeout(tmp_path: Path, kind: str):
    from fr.artifacts.clean_layout import clean_over

    repo = tmp_path / "repo"
    old = old_branch
    facts = old.product(repo, old.MERGES)["feat/x"]
    files = old.bookkeeping(old.X, "feat/x", facts, merged=True)
    files.update(_files(f"{old.X}/{repo_rel(kind)}"))
    tip = old.commits(repo, "refs/heads/fr", [(old.T0, files)])
    made = convert.build(repo, tip, default_branch="main")
    pins = pins_of({f.id: f.file for f in made.joined.features})
    assert convert.build(repo, tip, default_branch="main", pins=pins).sha == made.sha
    copy = unconverted._copy(repo, made.sha, "", made.sha)
    layout = clean_over(copy, "quiet", product=repo)
    plan = layout.emitted(f"{repo_rel(kind, SLUG)}/_meta.yaml").parent
    _check(plan, repo)
    assert layout.emitted(f"{repo_rel(kind, SLUG)}/00.yaml") == plan / "00.yaml"


def test_an_old_closeout_does_not_archive_a_live_plan_of_another_merge(tmp_path: Path):
    repo = tmp_path / "repo"
    old = old_branch
    facts = old.product(repo, old.MERGES)["feat/x"]
    git(repo, "remote", "add", "origin", str(tmp_path / "origin.git"))
    files = old.bookkeeping(old.X, "feat/x", facts)
    files.update(_files(f"{old.X}/{repo_rel('plan')}"))
    files[f"{old.X}/merged.yaml"] = (
        f"- merged: {'a' * 40}\n  closeout: true\n"
        + old.record(facts)
        + "  moved: true\n  archived: [other]\n"
    )
    tip = old.commits(repo, "refs/heads/fr", [(old.T0, files)])
    sha = convert.build(repo, tip, default_branch="main").sha
    copy = unconverted._copy(repo, sha, "", sha)
    plan = next(copy.rglob("00.yaml")).parent
    assert "00.yaml" in validate_plan(plan / "_meta.yaml")[0]


@pytest.mark.parametrize("claim", ["closeout: true", f"moved: true\n  archived: [{SLUG}]"])
def test_a_stale_last_record_cannot_archive_a_live_plan(tmp_path: Path, claim: str):
    repo = tmp_path / "repo"
    old = old_branch
    merges = old.product(repo, old.MERGES)
    git(repo, "remote", "add", "origin", str(tmp_path / "origin.git"))
    facts = merges["feat/x"]
    files = old.bookkeeping(old.X, "feat/x", facts)
    files.update(_files(f"{old.X}/{repo_rel('plan')}"))
    other = merges[f"moved/{old.SPEC}"][2]
    files[f"{old.X}/merged.yaml"] = old.record(facts) + f"- merged: {other}\n  {claim}\n"
    tip = old.commits(repo, "refs/heads/fr", [(old.T0, files)])
    sha = convert.build(repo, tip, default_branch="main").sha
    copy = unconverted._copy(repo, sha, "", sha)
    plan = next(copy.rglob("00.yaml")).parent
    assert "00.yaml" in validate_plan(plan / "_meta.yaml")[0]


def test_converted_old_branch_uses_the_archived_plan_name_not_its_sibling(tmp_path: Path):
    repo = tmp_path / "repo"
    old = old_branch
    facts = old.product(repo, old.MERGES)["feat/x"]
    git(repo, "remote", "add", "origin", str(tmp_path / "origin.git"))
    files = old.bookkeeping(old.X, "feat/x", facts)
    files.update(_files(f"{old.X}/{repo_rel('plan')}"))
    files[f"{old.X}/merged.yaml"] = old.record(facts) + f"  moved: true\n  archived: [{SLUG}]\n"
    tip = old.commits(repo, "refs/heads/fr", [(old.T0, files)])
    sha = convert.build(repo, tip, default_branch="main").sha
    copy = unconverted._copy(repo, sha, "", sha)
    plan = next(copy.rglob("00.yaml")).parent
    _check(plan, repo)
    sibling = plan.with_name("other")
    for path in plan.iterdir():
        move._write(sibling, path.name, path.read_text())
    assert "00.yaml" in validate_plan(sibling / "_meta.yaml")[0]
