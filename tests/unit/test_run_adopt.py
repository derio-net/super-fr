"""`fr run adopt` — in-flight work acquires a cursor (2026-08-30 spec §3.E).

The inference table this file pins, verbatim from the spec:

    | Observed                        | Cursor lands on                  |
    | spec only                       | plan                             |
    | plan exists, no phase complete  | implement                        |
    | some phases complete            | implement (per-phase state kept) |
    | all phases complete, no PR      | review                           |
    | PR open                         | deliver                          |

Two properties matter as much as the table itself:

1. **Archival must still key on `emitted.plan`** (2026-08-14 spec §4.B). An
   adopted plan's run is named after the plan by default (super-fr#1219), but a
   started run's id is `<date>-<flattened-branch>` and `--run-id` can be
   anything, so the archival tests name a run id that does NOT resemble the plan
   slug — a fixture where the two coincide would pass against a name-keyed
   lookup and prove nothing.
2. **A completed plan gets no run.** Adoption exists for work still in flight;
   a cursor over finished work is noise. Both directions are asserted.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml as _yaml
from fr.archive import archive_plan_dir, find_run_for_plan
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.cli import app
from fr.run import units
from fr.run.adopt import AdoptError, adopt_run, adoptable_plans
from fr.run.model import load_run_state, run_path
from typer.testing import CliRunner

from tests.unit.shipped_env import defaults_root

pytestmark = pytest.mark.own_artifacts

runner_cli = CliRunner()

# Deliberately unlike any run id derived from the branches used below
# (`<date>-feat-widget-machinery`, `<date>-feat-cogwheels`): no shared date,
# no shared words. See the module docstring.
PLAN_SLUG = "2019-03-04-thermosiphon-rebuild"
SPEC_REL = f"{ARTIFACT_ROOT}/specs/2019-03-04-thermosiphon-rebuild-design.md"
BRANCH = "feat/widget-machinery"


# --- fixtures -------------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr.strip()}")


def _repo(tmp_path: Path, repo_root: Path) -> tuple[Path, Path]:
    """A git repo with a superpowers tree, plus a shipped-workflows dir
    holding the REAL `fr-goal` manifest — adoption infers cursors against the
    shape that actually ships, not a convenient stand-in."""
    sp = tmp_path / ARTIFACT_ROOT
    (sp / "plans").mkdir(parents=True)
    (sp / "specs").mkdir()
    (sp / "implemented" / "plans").mkdir(parents=True)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")

    shipped = tmp_path / "_shipped"
    shipped.mkdir()
    shutil.copy(
        repo_root / "plugins" / "super-fr" / "defaults" / "workflows" / "fr-goal.yaml",
        shipped / "fr-goal.yaml",
    )
    return tmp_path, shipped


def _as_linked_worktree(repo: Path) -> Path:
    """Move `repo`'s superpowers tree into a REAL linked worktree and mark it.

    `fr run start` corroborates the marker's `mode` (review r5-e3):
    `mode: worktree` means "this IS a linked worktree", checked structurally
    with `git rev-parse --git-dir/--git-common-dir`. A marker dropped into a
    plain checkout is precisely the forgery that check refuses, so a fixture
    that needs `fr run start` has to be the real thing.
    """
    # Sibling of the test's own tmp dir, named after it: pytest tmp roots are
    # shared between tests in a run, so a fixed name collides.
    wt = repo.parent.resolve() / f"{repo.name}-fr-worktree"
    _git(repo, "worktree", "add", "-q", "-b", BRANCH.replace("/", "-") + "-wt", str(wt))
    (wt / ".fr-isolation").write_text(
        json.dumps({"toplevel": str(wt), "branch": BRANCH, "mode": "worktree"})
    )
    return wt


def _write_spec(repo: Path, rel: str = SPEC_REL) -> str:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\nfr_schema: 3\n---\n# Thermosiphon rebuild\n\nStatus: design\n")
    return rel


def _phase_yaml(number: int, *, ticked: bool) -> str:
    state = "x" if ticked else '" "'
    return f"""schema_version: 2
phase:
  number: {number}
  title: Phase {number}
  tag: agentic
  depends_on: []
  tracking_issue: null
tasks:
  - number: 1
    title: Task
    steps:
      - id: P{number}.T1.S1
        text: Do the thing
state:
  steps:
    P{number}.T1.S1:
      state: {state}
      ticked_at: null
      note: null
  completion:
    at: null
    note: null
    observed_prs: []
"""


def _write_plan(
    repo: Path,
    *,
    slug: str = PLAN_SLUG,
    phases: int = 3,
    complete: int = 0,
    spec: str | None = SPEC_REL,
) -> Path:
    """A plan with `phases` phases, the first `complete` of them fully ticked."""
    plan_dir = repo / ARTIFACT_ROOT / "plans" / slug
    plan_dir.mkdir(parents=True)
    meta = {
        "schema_version": 2,
        "plan": slug,
        "spec": spec,
        "target_repo": "derio-net/super-fr",
        "created": "2019-03-04",
    }
    (plan_dir / "_meta.yaml").write_text(_yaml.safe_dump(meta, sort_keys=False))
    (plan_dir / "_prose.md").write_text("# Prose\n")
    for n in range(1, phases + 1):
        (plan_dir / f"{n:02d}.yaml").write_text(_phase_yaml(n, ticked=n <= complete))
    return plan_dir


def _commit_all(repo: Path) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "fixture")


def _invoke(repo: Path, shipped: Path, argv: list[str]):
    env = {
        **os.environ,
        "FR_REPO_ROOT": str(repo),
        "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(shipped, "workflows")),
    }
    return runner_cli.invoke(app, argv, env=env)


# --- the inference table --------------------------------------------------


def test_spec_only_lands_the_cursor_on_plan(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    spec_rel = _write_spec(repo)

    state = adopt_run(repo, repo / spec_rel, branch=BRANCH, shipped_root=shipped)

    assert state.cursor == "plan"
    assert state.steps["brainstorm"].state == "done"
    assert state.steps["spec-review"].state == "done"
    assert state.steps["plan"].state == "pending"
    assert state.steps["implement"].state == "pending"
    # The spec is the one artifact that exists, and it is recorded as such.
    assert state.steps["brainstorm"].emitted == {"spec": spec_rel}


def test_a_plan_with_no_phase_complete_lands_on_implement(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=0)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert state.cursor == "implement"
    assert state.steps["plan"].state == "done"
    assert state.steps["plan-review"].state == "done"
    assert state.steps["implement"].state == "pending"
    # The grouped shape has no trailing `review` step — per-phase review
    # lives inside `implement`'s members.
    assert "review" not in state.steps
    assert state.steps["implement"].members == ["implement-phase", "review-phase"]


def test_some_phases_complete_lands_on_implement_with_per_phase_state(
    tmp_path: Path, repo_root: Path
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=4, complete=2)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert state.cursor == "implement"
    # Per-phase state lands on the step that fans out per phase (`for_each:
    # phase`), which for the shipped fr-goal shape is `implement` — keyed on
    # the first member, since adoption reconstructs implement progress and
    # never review outcomes.
    assert units.unit_states(state.steps["implement"]) == {
        "phase/1/implement-phase": "done",
        "phase/2/implement-phase": "done",
        "phase/3/implement-phase": "pending",
        "phase/4/implement-phase": "pending",
    }


def test_all_phases_complete_with_no_pr_lands_on_the_group_with_review_pending(
    tmp_path: Path, repo_root: Path
) -> None:
    """The grouped shape has no trailing `review` step, so the inferred
    `review` cursor lands on the `implement` group instead — implement
    members done, review members pending, with a note saying why. Fail soft,
    downward: review outcomes are unobservable from disk."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=3)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert state.cursor == "implement"
    assert state.steps["implement"].state == "pending"
    assert units.unit_states(state.steps["implement"]) == {
        "phase/1/implement-phase": "done",
        "phase/2/implement-phase": "done",
        "phase/3/implement-phase": "done",
    }
    assert state.steps["deliver"].state == "pending"


def test_an_open_pr_lands_the_cursor_on_the_lens_review_before_deliver(
    tmp_path: Path, repo_root: Path
) -> None:
    """An open PR proves the run reached `deliver`; the lens review before it
    (spec 2026-11-12-review-lenses R13) leaves no artifact, so it is owed and the
    cursor lands on it. Before that step shipped this landed on `deliver`."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)
    url = "https://github.com/derio-net/super-fr/pull/451"

    state = adopt_run(
        repo,
        plan_dir,
        branch=BRANCH,
        shipped_root=shipped,
        pr_url=url,
        pr_state=lambda _url: "OPEN",
    )

    assert state.cursor == "lens-review"
    assert state.steps["lens-review"].state == "pending"
    assert state.steps["journal-check"].state == "done"
    assert state.steps["implement"].state == "done"
    assert units.unit_states(state.steps["implement"]) == {
        "phase/1/implement-phase": "done",
        "phase/2/implement-phase": "done",
    }
    assert state.steps["deliver"].state == "pending"
    # `deliver` is the step that `emits: [pr]`, so that is where the PR is
    # recorded — even though the step has not run: the artifact demonstrably
    # exists, the run just has not finished delivering it.
    assert state.steps["deliver"].emitted == {"pr": url}


def test_a_merged_or_closed_pr_is_not_an_open_one(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)

    state = adopt_run(
        repo,
        plan_dir,
        branch=BRANCH,
        shipped_root=shipped,
        pr_url="https://github.com/derio-net/super-fr/pull/451",
        pr_state=lambda _url: "MERGED",
    )

    assert state.cursor == "implement"


def test_an_undeterminable_pr_state_lands_on_the_group_and_says_so(
    tmp_path: Path, repo_root: Path
) -> None:
    """Offline (or an unresolvable PR) must never be reported as `deliver`.

    `pr_status_by_url` fails soft — `None` for every not-found/error
    condition — so "cannot tell" is a real answer, and the conservative row
    (the `implement` group, review members pending) is where it lands.
    """
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)

    state = adopt_run(
        repo,
        plan_dir,
        branch=BRANCH,
        shipped_root=shipped,
        pr_url="https://github.com/derio-net/super-fr/pull/451",
        pr_state=lambda _url: None,
    )

    assert state.cursor == "implement"
    assert state.steps["deliver"].emitted is None


# --- what an adopted run records ------------------------------------------


def test_the_adopted_run_records_its_emitted_spec_and_plan(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    spec_rel = _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=1)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert state.steps["brainstorm"].emitted == {"spec": spec_rel}
    assert state.steps["plan"].emitted == {"plan": f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}"}
    # Written where every other run file lives, and it round-trips.
    path = run_path(repo, state.run)
    assert path.is_file()
    assert load_run_state(repo, state.run) == state


def test_archival_finds_the_adopted_run_by_emitted_plan_not_by_name(
    tmp_path: Path, repo_root: Path
) -> None:
    """The whole point of recording `emitted.plan` (2026-08-14 spec §4.B).

    The plan slug and the run id share nothing — assert that first, so this
    test cannot silently degrade into one a name-keyed lookup would pass. An
    adopted plan's run takes the plan's name by default (#1219), so the id here
    is an explicit `--run-id`, as `fr run start`'s branch-derived ones are.
    """
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)

    state = adopt_run(
        repo, plan_dir, branch=BRANCH, run_id="2026-01-02-feat-widget-machinery",
        shipped_root=shipped,
    )  # fmt: skip

    assert PLAN_SLUG not in state.run
    assert "widget-machinery" in state.run
    assert find_run_for_plan(repo, Path(f"{ARTIFACT_ROOT}/plans") / PLAN_SLUG) == state.run


def test_archiving_the_plan_moves_the_adopted_run_with_it(tmp_path: Path, repo_root: Path) -> None:
    """End-to-end: adopt, then archive the plan, and the run follows it into
    implemented/runs/ — the behaviour `_archive_run` implements by keying on
    `emitted.plan`."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=1, complete=1)
    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)
    _commit_all(repo)

    archive_plan_dir(repo, plan_dir)

    assert not run_path(repo, state.run).exists()
    assert (repo / ARTIFACT_ROOT / "implemented" / "runs" / f"{state.run}.yaml").is_file()


def test_adopt_refuses_when_a_run_already_exists(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=1)
    adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    with pytest.raises(AdoptError) as e:
        adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)
    assert "already" in str(e.value)


def test_adopt_refuses_a_target_that_is_neither_a_plan_dir_nor_a_spec(
    tmp_path: Path, repo_root: Path
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    with pytest.raises(AdoptError):
        adopt_run(repo, repo / "docs" / "nope", branch=BRANCH, shipped_root=shipped)


def test_adopt_refuses_a_shape_without_the_inferred_step(tmp_path: Path, repo_root: Path) -> None:
    """A `unit: phase` shape has no `plan`/`review`/`deliver` step, so a run
    cursor cannot land on one. Refuse loudly rather than invent a step."""
    repo, shipped = _repo(tmp_path, repo_root)
    (shipped / "phase-only.yaml").write_text(
        "workflow: phase-only\nschema: 1\nunit: phase\n"
        "steps:\n  - id: implement\n    kind: agent\n    needs: [spec, plan]\n"
    )
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=1, complete=1)

    with pytest.raises(AdoptError) as e:
        adopt_run(repo, plan_dir, branch=BRANCH, workflow="phase-only", shipped_root=shipped)
    assert "review" in str(e.value)


# --- the CLI --------------------------------------------------------------


def test_cli_adopt_writes_the_run_and_reports_the_cursor(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=1)

    result = _invoke(repo, shipped, ["run", "adopt", str(plan_dir), "--branch", BRANCH])

    assert result.exit_code == 0, result.output
    assert "implement" in result.output
    runs = list((repo / ARTIFACT_ROOT / "runs").glob("*.yaml"))
    assert len(runs) == 1


def test_cli_adopt_reports_member_progress_when_the_cursor_is_past_flat_implement(
    tmp_path: Path, repo_root: Path
) -> None:
    """r4-f10, regrouped. The progress line read `state.steps[state.cursor].items`,
    but `items` hangs off the FAN-OUT step (`implement`). Under the flat shape
    adoption landed the cursor on `review` past it; under the grouped shape the
    cursor lands ON the group with review members pending — the line now counts
    member outcomes and labels them honestly, so "3/3" never reads as reviewed.
    """
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=3)

    result = _invoke(repo, shipped, ["run", "adopt", str(plan_dir), "--branch", BRANCH])

    assert result.exit_code == 0, result.output
    assert "cursor: implement" in result.output
    assert "3/3 phase members complete" in result.output
    assert "review" in result.output, "the fixup note names the pending review members"


def test_cli_adopt_still_reports_progress_on_the_fan_out_step(
    tmp_path: Path, repo_root: Path
) -> None:
    """The case that already worked must keep working — with member keys the
    count covers implement outcomes and says so."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=4, complete=2)

    result = _invoke(repo, shipped, ["run", "adopt", str(plan_dir), "--branch", BRANCH])

    assert result.exit_code == 0, result.output
    assert "2/4 phase members complete" in result.output


def test_cli_adopt_exits_two_when_a_run_already_exists(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=1)
    adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    result = _invoke(repo, shipped, ["run", "adopt", str(plan_dir), "--branch", BRANCH])

    assert result.exit_code == 2


# --- which plans are offered (Task 2's shared predicate) ------------------


def test_adoptable_plans_lists_in_flight_plans_with_no_run(tmp_path: Path, repo_root: Path) -> None:
    repo, _shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, slug=PLAN_SLUG, phases=3, complete=1)

    assert [p.name for p in adoptable_plans(repo)] == [PLAN_SLUG]


def test_a_complete_plan_is_never_offered(tmp_path: Path, repo_root: Path) -> None:
    """Spec §3.E: a cursor over finished work is noise."""
    repo, _shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, slug=PLAN_SLUG, phases=2, complete=2)

    assert adoptable_plans(repo) == ()


def test_a_plan_that_already_has_a_run_is_not_offered_again(
    tmp_path: Path, repo_root: Path
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=1)
    assert adoptable_plans(repo) == (plan_dir,)

    adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert adoptable_plans(repo) == ()


def test_a_malformed_plan_is_skipped_not_offered(tmp_path: Path, repo_root: Path) -> None:
    repo, _shipped = _repo(tmp_path, repo_root)
    broken = repo / ARTIFACT_ROOT / "plans" / "2019-01-01-broken"
    broken.mkdir(parents=True)
    (broken / "_meta.yaml").write_text("not: a plan\n")

    assert adoptable_plans(repo) == ()


def test_an_open_pr_over_an_unfinished_plan_does_not_reach_deliver(
    tmp_path: Path, repo_root: Path
) -> None:
    """A state the spec's table does not name.

    The last two rows are one observation refined ("all phases complete" plus
    "and there is a PR"), so an open PR over unfinished work is a phase PR, not
    the delivery. Landing on `deliver` there would declare the implementation
    over while phases are still pending.
    """
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=1)

    state = adopt_run(
        repo,
        plan_dir,
        branch=BRANCH,
        shipped_root=shipped,
        pr_url="https://github.com/derio-net/super-fr/pull/451",
        pr_state=lambda _url: "OPEN",
    )

    assert state.cursor == "implement"


def test_a_plan_with_no_phases_yet_is_in_flight_not_finished(
    tmp_path: Path, repo_root: Path
) -> None:
    """`all([])` is vacuously true — a skeleton plan must not read as done."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=0)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert state.cursor == "implement"
    assert units.unit_keys(state.steps["implement"]) == ()
    assert adoptable_plans(repo) == ()  # ...but it now has a run


# --- the migration offers adoption (Task 2) -------------------------------


def test_migrate_artifacts_reports_the_offer_and_creates_no_run(
    tmp_path: Path, repo_root: Path
) -> None:
    """Offered, not forced: without `--adopt` the migration names the plans and
    the command, and writes nothing."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, phases=3, complete=1)

    result = _invoke(repo, shipped, ["migrate", "artifacts"])

    assert result.exit_code == 0, result.output
    assert PLAN_SLUG in result.output
    assert "fr run adopt" in result.output
    assert not (repo / ARTIFACT_ROOT / "runs").exists()


def test_migrate_artifacts_adopt_adopts_in_flight_work(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, phases=3, complete=1)
    _commit_all(repo)  # so the branch (and therefore the run id) is derivable

    result = _invoke(repo, shipped, ["migrate", "artifacts", "--yes", "--adopt"])

    assert result.exit_code == 0, result.output
    runs = list((repo / ARTIFACT_ROOT / "runs").glob("*.yaml"))
    assert len(runs) == 1
    assert "implement" in result.output


def test_migrate_artifacts_adopt_gives_a_complete_plan_no_run(
    tmp_path: Path, repo_root: Path
) -> None:
    """The other direction: a cursor over finished work is noise (spec §3.E)."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, phases=2, complete=2)
    _commit_all(repo)

    result = _invoke(repo, shipped, ["migrate", "artifacts", "--yes", "--adopt"])

    assert result.exit_code == 0, result.output
    assert not (repo / ARTIFACT_ROOT / "runs").exists()
    assert PLAN_SLUG not in result.output


def test_migrate_artifacts_adopt_without_yes_is_a_dry_run(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, phases=3, complete=1)

    result = _invoke(repo, shipped, ["migrate", "artifacts", "--adopt"])

    assert result.exit_code == 0, result.output
    assert "would adopt 1" in result.output
    assert not (repo / ARTIFACT_ROOT / "runs").exists()


# --- review r5-b1/b2: `--run-id` and absolute emitted paths ---------------


def test_adopt_refuses_a_traversing_run_id(tmp_path: Path, repo_root: Path) -> None:
    """`fr run start` and `fr run adopt` are the two writers of a run file,
    so both need the gate — fixing only one leaves the traversal open."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)

    with pytest.raises(AdoptError, match="must match"):
        adopt_run(repo, plan_dir, branch=BRANCH, run_id="../../../escaped", shipped_root=shipped)

    assert list(tmp_path.rglob("escaped.yaml")) == []


def test_adopt_refuses_a_run_id_with_a_slash(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)

    with pytest.raises(AdoptError, match="must match"):
        adopt_run(repo, plan_dir, branch=BRANCH, run_id="weird/id", shipped_root=shipped)


def _worktree_with_plan(tmp_path: Path, repo_root: Path, *, complete: int = 0):
    """A base repo carrying a plan, plus the linked worktree a run is born in."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, phases=2, complete=complete)
    _commit_all(repo)
    wt = _as_linked_worktree(repo)
    return wt, shipped, wt / ARTIFACT_ROOT / "plans" / PLAN_SLUG


def _drive_to_plan_step(wt: Path, shipped: Path, plan_dir: Path) -> None:
    """`fr run start` … `resolve plan --emitted plan=<ABSOLUTE path>`."""
    assert (
        _invoke(
            wt, shipped, ["run", "start", "fr-goal", "--branch", BRANCH, "--run-id", "r-first"]
        ).exit_code
        == 0
    )
    from tests.unit.requirements_support import seed_requirements
    from tests.unit.spec_review_support import spec_review_evidence

    seed_requirements(wt, SPEC_REL)
    # Since 2026-09-24 spec §E, spec-review is verified against the spec journal
    # of the spec brainstorm emitted, so brainstorm emits it and the review
    # carries its evidence.
    for step in ("brainstorm", "spec-review"):
        assert _invoke(wt, shipped, ["run", "advance", "r-first"]).exit_code == 0
        extra = (
            ["--emitted", f"spec={SPEC_REL}", "--answered-by", "agent"]
            if step == "brainstorm"
            else spec_review_evidence(wt, SPEC_REL)
        )
        resolved = _invoke(
            wt, shipped, ["run", "resolve", "r-first", "--step", step, "--state", "done", *extra]
        )
        assert resolved.exit_code == 0, resolved.output
    assert _invoke(wt, shipped, ["run", "advance", "r-first"]).exit_code == 0
    resolved = _invoke(
        wt,
        shipped,
        [
            "run",
            "resolve",
            "r-first",
            "--step",
            "plan",
            "--state",
            "done",
            # ABSOLUTE — what an agent following SKILL.md passes.
            "--emitted",
            f"plan={plan_dir}",
        ],
    )
    assert resolved.exit_code == 0, resolved.output


def test_adopt_does_not_create_a_second_run_for_a_plan_recorded_absolutely(
    tmp_path: Path, repo_root: Path
) -> None:
    """Live repro of r5-b2: a run whose `emitted.plan` was stored as an
    ABSOLUTE path was invisible to `find_run_for_plan`, so `fr run adopt`
    happily minted a SECOND run for the same plan — and `fr archive` would
    have left the first behind."""
    wt, shipped, plan_dir = _worktree_with_plan(tmp_path, repo_root)

    _drive_to_plan_step(wt, shipped, plan_dir)

    plan_rel = Path(f"{ARTIFACT_ROOT}/plans") / PLAN_SLUG
    assert find_run_for_plan(wt, plan_rel) == "r-first"
    assert plan_dir not in adoptable_plans(wt)


def test_archive_moves_a_run_whose_plan_was_emitted_absolutely(
    tmp_path: Path, repo_root: Path
) -> None:
    """The other half of the same no-op: `fr archive` locates the run by
    `emitted.plan`, so an absolute value left the run file in `runs/` forever
    while its plan moved to `implemented/`."""
    wt, shipped, plan_dir = _worktree_with_plan(tmp_path, repo_root, complete=2)

    _drive_to_plan_step(wt, shipped, plan_dir)
    _commit_all(wt)

    archive_plan_dir(wt, plan_dir)

    assert not run_path(wt, "r-first").exists()
    assert (wt / ARTIFACT_ROOT / "implemented" / "runs" / "r-first.yaml").exists()


# --- review r5-e4: what `fr run adopt` accepts ---------------------------


def test_adopt_refuses_a_plan_outside_this_repos_plans_directory(
    tmp_path: Path, repo_root: Path
) -> None:
    """The argument names a plan folder; anything else is a typo or a
    traversal, and inferring a cursor from it produces a run about nothing."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    stray = tmp_path / "elsewhere" / PLAN_SLUG
    stray.mkdir(parents=True)
    (stray / "_meta.yaml").write_text(
        f"schema_version: 2\nplan: {PLAN_SLUG}\ntarget_repo: derio-net/super-fr\n"
        "created: '2019-03-04'\n"
    )

    with pytest.raises(AdoptError, match=f"{ARTIFACT_ROOT}/plans"):
        adopt_run(repo, stray, branch=BRANCH, shipped_root=shipped)


def test_adopt_refuses_an_archived_plan(tmp_path: Path, repo_root: Path) -> None:
    """Archived work is not in flight — a cursor over it is noise, and
    `implemented/` is frozen by definition (2026-08-30 spec §2)."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    archived = repo / ARTIFACT_ROOT / "implemented" / "plans" / PLAN_SLUG
    archived.mkdir(parents=True)
    (archived / "_meta.yaml").write_text(
        f"schema_version: 2\nplan: {PLAN_SLUG}\ntarget_repo: derio-net/super-fr\n"
        "created: '2019-03-04'\n"
    )
    (archived / "01.yaml").write_text(_phase_yaml(1, ticked=False))

    with pytest.raises(AdoptError, match="archived"):
        adopt_run(repo, archived, branch=BRANCH, shipped_root=shipped)


def test_adopt_refuses_a_traversing_plan_argument(tmp_path: Path, repo_root: Path) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=1)
    traversal = repo / ARTIFACT_ROOT / "plans" / ".." / ".." / ".." / plan_dir.name

    with pytest.raises(AdoptError):
        adopt_run(repo, traversal, branch=BRANCH, shipped_root=shipped)


def test_adopt_is_idempotent_and_names_the_existing_run(tmp_path: Path, repo_root: Path) -> None:
    """A plan with a run already has a cursor. Minting a second one splits the
    control log in two — and `fr archive` moves only one of them."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)

    first = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    with pytest.raises(AdoptError, match=first.run):
        adopt_run(repo, plan_dir, branch=BRANCH, run_id="second", shipped_root=shipped)
    assert not run_path(repo, "second").exists()


def test_adopt_refuses_a_pr_in_a_different_repo_than_the_plans_target(
    tmp_path: Path, repo_root: Path
) -> None:
    """`--pr` says "this PR delivers this plan". A PR in another repo does
    not, and recording it would make `deliver` point at someone else's work."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=1, complete=1)

    with pytest.raises(AdoptError, match="derio-net/super-fr"):
        adopt_run(
            repo,
            plan_dir,
            branch=BRANCH,
            pr_url="https://github.com/other-org/other-repo/pull/9",
            shipped_root=shipped,
        )


def test_a_plan_whose_phases_are_all_manual_is_still_in_flight(
    tmp_path: Path, repo_root: Path
) -> None:
    """`[manual]` is a routing attribute, not a lifecycle state (2026-08-14
    §4.C): a human-only phase is still queued, then done. Treating such a plan
    as finished would deny a cursor to the work most likely to need one."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)
    for n in (1, 2):
        phase = plan_dir / f"{n:02d}.yaml"
        phase.write_text(phase.read_text().replace("tag: agentic", "tag: manual"))

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert state.cursor == "implement"


def test_adopt_refuses_a_shape_missing_the_inferred_step(tmp_path: Path, repo_root: Path) -> None:
    """Adoption lands the cursor on a step NAME; a shape without it cannot
    carry the run, and guessing a nearby step would put the cursor somewhere
    the operator never chose."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)
    (shipped / "no-implement.yaml").write_text(
        "workflow: no-implement\nschema: 1\nunit: run\n"
        "steps:\n  - id: brainstorm\n    kind: agent\n    emits: [spec]\n"
        "  - id: plan\n    kind: agent\n    needs: [spec]\n    emits: [plan]\n"
    )

    with pytest.raises(AdoptError, match="implement"):
        adopt_run(repo, plan_dir, branch=BRANCH, workflow="no-implement", shipped_root=shipped)


# --- adopting against a grouped for_each shape (methodology restoration) ---

_GROUPED_SHAPE = """workflow: grouped
schema: 1
unit: run
steps:
  - id: plan
    kind: agent
    emits: [spec, plan]
  - id: implement
    kind: agent
    needs: [plan]
    for_each: phase
    emits: [journal:plan]
    steps:
      - id: code
        kind: agent
        needs: [plan]
        emits: [journal:plan]
      - id: peer-review
        kind: agent
        needs: [journal:plan]
        emits: [journal:plan]
  - id: deliver
    kind: cli
    run: "true"
    needs: [journal:plan]
"""


def _adopt_grouped(repo: Path, shipped: Path, plan_dir: Path):
    (shipped / "grouped.yaml").write_text(_GROUPED_SHAPE)
    return adopt_run(repo, plan_dir, branch=BRANCH, workflow="grouped", shipped_root=shipped)


def test_adopt_against_a_grouped_shape_keys_items_on_the_first_member(
    tmp_path: Path, repo_root: Path
) -> None:
    """Adoption reconstructs implement progress, never review outcomes: a
    ticked-complete phase proves its implement member, keyed
    `phase/<n>/<first-member>`; the review members stay pending for the next
    `advance` to dispatch."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=1)

    state = _adopt_grouped(repo, shipped, plan_dir)

    assert state.cursor == "implement"
    assert units.unit_states(state.steps["implement"]) == {
        "phase/1/code": "done",
        "phase/2/code": "pending",
        "phase/3/code": "pending",
    }
    assert state.steps["implement"].members == ["code", "peer-review"]


def test_adopt_of_an_all_complete_plan_lands_on_the_group_with_review_pending(
    tmp_path: Path, repo_root: Path
) -> None:
    """No trailing `review` step exists in a grouped shape, so the inferred
    `review` cursor would be unadoptable — it lands on the group instead, with
    the implement members done and the review members pending (fail soft,
    downward: review outcomes are unobservable from disk)."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)

    state = _adopt_grouped(repo, shipped, plan_dir)

    assert state.cursor == "implement"
    assert units.unit_states(state.steps["implement"]) == {
        "phase/1/code": "done",
        "phase/2/code": "done",
    }


# --- #496: both writers of `items` record a manual phase identically -------


def _with_manual_phase(plan_dir: Path, n: int) -> Path:
    phase = plan_dir / f"{n:02d}.yaml"
    phase.write_text(phase.read_text().replace("tag: agentic", "tag: manual"))
    return plan_dir


def test_adoption_records_a_manual_phase_as_manual_not_as_a_member(
    tmp_path: Path, repo_root: Path
) -> None:
    """Spec §3.D.3: **both** writers of a group's item map change.

    `build_run_state` reconstructs per-phase item state independently of
    `advance`; if only `advance` learned about manual phases, a resumed run
    would disagree with a started one about which phases the fan-out will
    ever dispatch — and the disagreement would surface as a `phase/<n>/code`
    key that `advance` refuses to pick up and `resolve` refuses to record.
    """
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _with_manual_phase(_write_plan(repo, phases=3, complete=1), 3)

    state = _adopt_grouped(repo, shipped, plan_dir)

    assert units.unit_states(state.steps["implement"]) == {
        "phase/1/code": "done",
        "phase/2/code": "pending",
        "phase/3": "manual",
    }


def test_adoption_marks_a_complete_manual_phase_manual_too(tmp_path: Path, repo_root: Path) -> None:
    """The same decision `advance` makes, for the same reason: the marker
    keys on `tag` alone, never on completion. A ticked front-loaded manual
    phase waits on nobody (review `r4-f1`) but is still not work this run
    did, and keeping the predicate completion-free is what lets the two
    writers agree without either parsing state."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _with_manual_phase(_write_plan(repo, phases=2, complete=1), 1)

    state = _adopt_grouped(repo, shipped, plan_dir)

    assert units.unit_states(state.steps["implement"]) == {
        "phase/1": "manual",
        "phase/2/code": "pending",
    }


def test_plan_phase_numbers_delegates_to_the_tag_aware_reader(
    tmp_path: Path, repo_root: Path
) -> None:
    """One plan-reading path behind both questions (P5.T1.S3). `numbers` is
    every phase whatever its tag — the fan-out filters the tags itself rather
    than re-deriving which phases exist, which is the narrowing that produced
    #496 in the first place."""
    from fr.run.adopt import plan_phase_numbers, plan_phase_tags

    repo, _ = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _with_manual_phase(_write_plan(repo, phases=3), 3)
    rel = str(plan_dir.relative_to(repo))

    assert plan_phase_tags(repo, rel) == {1: "agentic", 2: "agentic", 3: "manual"}
    assert plan_phase_numbers(repo, rel) == [1, 2, 3]


def test_cli_adopt_counts_only_the_phases_that_will_be_dispatched(
    tmp_path: Path, repo_root: Path
) -> None:
    """ "2/4 phase members complete" over a plan whose 4th phase is `[manual]`
    reads as two units of agentic work left. One is: the manual phase will
    never be dispatched, so counting it as outstanding is the same narrowing
    #496 is about, moved into the summary line. It is named instead."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _with_manual_phase(_write_plan(repo, phases=4, complete=2), 4)

    result = _invoke(repo, shipped, ["run", "adopt", str(plan_dir), "--branch", BRANCH])

    assert result.exit_code == 0, result.output
    assert "2/3 phase members complete" in result.output, result.output
    assert "phase/4" in result.output and "manual" in result.output, result.output


# --- adoption writes the v5 shape directly (unit-record spec §4.F.1) ---------


def test_adopt_writes_a_current_version_cursor_in_the_unit_record_shape(
    tmp_path: Path, repo_root: Path
) -> None:
    """`fr run adopt` is the first WRITER of unit state, so it is the one
    place a brand-new cursor could still be born in the old shape. It is born
    current: stamped with the registry's version, carrying `units`, and
    structurally valid as fr's own validator reads it."""
    from fr.artifacts.registry import artifact_kind
    from fr.artifacts.structure import validate_run

    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=2)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    path = run_path(repo, state.run)
    raw = _yaml.safe_load(path.read_text())
    assert raw["schema_version"] == artifact_kind("run").current_version
    assert "accounting" not in raw
    implement = raw["steps"]["implement"]
    assert "items" not in implement and "dispatch" not in implement
    assert set(implement["units"]) == {
        "phase/1/implement-phase",
        "phase/2/implement-phase",
        "phase/3/implement-phase",
    }
    assert validate_run(path) == []


def test_a_phase_adoption_found_complete_is_a_done_unit_with_no_attempts(
    tmp_path: Path, repo_root: Path
) -> None:
    """fr never dispatched it. An EMPTY history is the honest record of that;
    inventing an attempt so every `done` unit looks alike would be exactly the
    fabrication the dispatch-holder spec's §3 forbids — and it would put a
    `dispatched` timestamp on the cursor for a moment that never happened."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=3, complete=2)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    record = state.steps["implement"]
    for key in units.unit_keys(record):
        assert units.attempts(record, key) == ()
        assert units.open_attempt(record, key) is None
    assert units.unit_state(record, "phase/1/implement-phase") == "done"
    # ...and on disk it is `{state: done}` — no padded `attempts: []`.
    raw = _yaml.safe_load(run_path(repo, state.run).read_text())
    assert raw["steps"]["implement"]["units"]["phase/1/implement-phase"] == {"state": "done"}
    assert raw["steps"]["implement"]["units"]["phase/3/implement-phase"] == {"state": "pending"}


# --- a cursor fr has not migrated YET is still a cursor ----------------------


def test_a_plan_whose_cursor_is_still_in_the_v4_shape_is_not_offered_for_adoption(
    tmp_path: Path, repo_root: Path
) -> None:
    """Found by running `fr migrate artifacts` (the PREVIEW) over this repo the
    moment the `run` kind moved to 5: it offered to adopt four plans that
    already HAD a cursor. `find_run_for_plan` read each cursor with the live
    model, the live model no longer knows `items`, and an unreadable cursor is
    skipped — so a stale cursor was indistinguishable from no cursor.

    The preview is merely wrong. The dangerous case is a cursor the 4 -> 5
    rewrite REFUSES (a partial measurement): it stays v4 forever, and
    `fr migrate artifacts --yes --adopt` would then write a second cursor for
    the same plan beside it. So the match falls back to the frozen reader —
    `emitted.plan` is the same fact in every version."""
    from fr.artifacts.registry import artifact_kind

    fixture = repo_root / "tests/fixtures/run_cursors/v4/2026-09-20-unit-record-unification-r2.yaml"
    slug = "2026-09-20-unit-record-unification"
    repo, _shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, slug=slug, phases=3, complete=1)
    assert adoptable_plans(repo) == (plan_dir,)

    runs = repo / ARTIFACT_ROOT / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    stale = runs / fixture.name
    stale.write_bytes(fixture.read_bytes())
    assert artifact_kind("run").read_version(stale) < artifact_kind("run").current_version

    assert find_run_for_plan(repo, Path(f"{ARTIFACT_ROOT}/plans") / slug) == fixture.stem
    assert adoptable_plans(repo) == ()


# --- R8: adoption infers historical reviews (spec 2026-10-05 §D) -------------


def _review_entry(phase: int, **extra: object) -> dict[str, object]:
    return {"kind": "review", "id": f"rev-{phase}", "phase": phase, "title": "r", **extra}


def _adopt_reviewed(
    tmp_path: Path, repo_root: Path, entries: list[dict[str, object]], *, visual: bool = False
) -> tuple[object, list[str]]:
    """Adopt a two-phase, all-complete plan against the shipped `fr-goal`
    shape, with `entries` in its plan journal."""
    from fr.test_support import build_plan_journal

    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)
    if visual:
        from tests.unit.requirements_support import row, write_matrix

        phase = plan_dir / "02.yaml"
        phase.write_text(
            phase.read_text().replace("tag: agentic\n", "tag: agentic\n  acceptance:\n  - ui-row\n")
        )
        out = row(SPEC_REL, rid="ui-row", status="ci")
        out["visual"] = {"states": ["accepted"], "interactions": ["20 cap"]}
        write_matrix(repo, [out])
    if entries:
        build_plan_journal(repo, PLAN_SLUG, entries)
    notes: list[str] = []
    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped, notes=notes)
    return state, notes


def test_adoption_marks_journal_reviewed_phases_done_as_historical(
    tmp_path: Path, repo_root: Path
) -> None:
    fixed = [
        {"kind": "finding", "id": "f-1", "phase": 1, "state": "open", "title": "f"},
        {"kind": "finding", "id": "f-1-fix", "state": "fixed", "resolves": "f-1", "title": "x"},
    ]
    state, _ = _adopt_reviewed(tmp_path, repo_root, [*fixed, _review_entry(1), _review_entry(2)])

    record = state.steps["implement"]  # type: ignore[attr-defined]
    assert units.unit_state(record, "phase/1/review-phase") == "done"
    assert units.evidence_of(record, "phase/1/review-phase") == {
        "review": "rev-1",
        "reviewer": "historical",
        "findings": "f-1",
    }
    assert units.evidence_of(record, "phase/2/review-phase") == {
        "review": "rev-2",
        "reviewer": "historical",
        "findings": "none",
    }
    assert record.state == "done"
    assert state.cursor == "journal-check"  # type: ignore[attr-defined]


def test_adoption_leaves_a_phase_with_an_open_finding_pending(
    tmp_path: Path, repo_root: Path
) -> None:
    open_f = {"kind": "finding", "id": "f-2", "phase": 2, "state": "open", "title": "f"}
    state, notes = _adopt_reviewed(
        tmp_path, repo_root, [_review_entry(1), _review_entry(2), open_f]
    )

    record = state.steps["implement"]  # type: ignore[attr-defined]
    assert units.unit_state(record, "phase/1/review-phase") == "done"
    assert units.unit_state(record, "phase/2/review-phase") in (None, "pending")
    assert state.cursor == "implement"  # type: ignore[attr-defined]
    assert any("phase 2 has open findings: f-2" in n for n in notes)


def test_adoption_leaves_a_phase_with_an_unauthorized_fix_pending(
    tmp_path: Path, repo_root: Path
) -> None:
    chain = [
        {"kind": "finding", "id": "f-2", "phase": 2, "state": "open", "title": "f"},
        {"kind": "finding", "id": "f-2-oos", "state": "open", "out_of_scope": True,
         "resolves": "f-2", "title": "oos"},
        {"kind": "finding", "id": "f-2-fix", "state": "fixed", "resolves": "f-2", "title": "x"},
    ]  # fmt: skip
    state, notes = _adopt_reviewed(
        tmp_path, repo_root, [_review_entry(1), _review_entry(2), *chain]
    )

    record = state.steps["implement"]  # type: ignore[attr-defined]
    assert units.unit_state(record, "phase/2/review-phase") in (None, "pending")
    assert state.cursor == "implement"  # type: ignore[attr-defined]
    assert any("phase 2" in n and "f-2" in n and "without the operator" in n for n in notes)


def test_adoption_leaves_a_leftovers_phase_with_an_open_carried_finding_pending(
    tmp_path: Path, repo_root: Path
) -> None:
    """Spec 2026-12-01-run-leftovers-phase R9: a generated leftovers phase counts the
    findings its marker carries, each folded in its own journal, before it is inferred
    reviewed."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path
    from fr.test_support import build_plan_journal

    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)
    marker = {"kind": "decision", "id": "leftovers-phase", "phase": 2, "title": "m",
              "body": "Phase 2 carries:\n\n- spec/carried/s1"}  # fmt: skip
    build_plan_journal(repo, PLAN_SLUG, [_review_entry(1), _review_entry(2), marker])
    append_journal_entry(
        journal_path(repo, "spec", "carried"), "carried",
        JournalEntry(kind="finding", scope="spec", id="s1", created="2026-12-01T00:00:00",
                     title="carried", state="open"),
    )  # fmt: skip
    notes: list[str] = []

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped, notes=notes)

    record = state.steps["implement"]
    assert units.unit_state(record, "phase/1/review-phase") == "done"
    assert units.unit_state(record, "phase/2/review-phase") in (None, "pending")
    assert any("phase 2" in n and "spec/carried/s1" in n for n in notes), notes


def test_adoption_leaves_a_phase_with_no_review_entry_pending(
    tmp_path: Path, repo_root: Path
) -> None:
    state, notes = _adopt_reviewed(tmp_path, repo_root, [_review_entry(1)])

    record = state.steps["implement"]  # type: ignore[attr-defined]
    assert units.unit_state(record, "phase/1/review-phase") == "done"
    assert units.unit_state(record, "phase/2/review-phase") in (None, "pending")
    assert state.cursor == "implement"  # type: ignore[attr-defined]
    assert any("no `kind=review` entry for phase 2" in n for n in notes)


def test_adoption_leaves_a_phase_owing_visual_evidence_pending(
    tmp_path: Path, repo_root: Path
) -> None:
    state, notes = _adopt_reviewed(
        tmp_path, repo_root, [_review_entry(1), _review_entry(2)], visual=True
    )

    record = state.steps["implement"]  # type: ignore[attr-defined]
    assert units.unit_state(record, "phase/2/review-phase") in (None, "pending")
    assert state.cursor == "implement"  # type: ignore[attr-defined]
    assert any("phase 2 owes visual evidence" in n for n in notes)


def test_a_review_entry_created_after_adoption_started_is_not_historical(
    tmp_path: Path, repo_root: Path
) -> None:
    state, notes = _adopt_reviewed(
        tmp_path, repo_root, [_review_entry(1), _review_entry(2, created="2999-01-01T00:00:00")]
    )

    record = state.steps["implement"]  # type: ignore[attr-defined]
    assert units.unit_state(record, "phase/2/review-phase") in (None, "pending")
    assert any("phase 2" in n and "not before this run started" in n for n in notes)


# --- super-fr#1219: adopted runs are named after their plan (R9-R12) -------


def test_a_plan_adopted_with_no_run_id_is_named_after_its_folder(
    tmp_path: Path, repo_root: Path
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)

    state = adopt_run(repo, plan_dir, branch=BRANCH, shipped_root=shipped)

    assert state.run == PLAN_SLUG
    assert run_path(repo, PLAN_SLUG).is_file()


def test_a_spec_only_adoption_keeps_the_branch_derived_id(tmp_path: Path, repo_root: Path) -> None:
    """A spec stem would be the id its plan's later adoption needs (R9)."""
    from fr.run.steps import derive_run_id

    repo, shipped = _repo(tmp_path, repo_root)
    spec_rel = _write_spec(repo)

    state = adopt_run(repo, repo / spec_rel, branch=BRANCH, shipped_root=shipped)

    assert state.run == derive_run_id(BRANCH)
    assert state.run != PLAN_SLUG


def test_an_explicit_run_id_wins_and_an_existing_one_still_refuses(
    tmp_path: Path, repo_root: Path
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)
    other = _write_plan(repo, slug="2019-05-06-other-plan", phases=2)

    state = adopt_run(repo, plan_dir, branch=BRANCH, run_id="chosen-id", shipped_root=shipped)
    assert state.run == "chosen-id"

    with pytest.raises(AdoptError, match="already exists"):
        adopt_run(repo, other, branch=BRANCH, run_id="chosen-id", shipped_root=shipped)


def _with_origin(repo: Path, tmp_path: Path) -> None:
    """A bare `origin` whose HEAD is `main`, fetched so `origin/HEAD` resolves."""
    remote = tmp_path.parent / f"{tmp_path.name}-origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-q", "origin", "main")
    _git(repo, "fetch", "-q", "origin")
    _git(repo, "remote", "set-head", "origin", "main")


def _default_branch_notes(notes: list[str]) -> list[str]:
    return [n for n in notes if "default branch" in n]


def test_adopting_onto_the_default_branch_warns_once_naming_it_and_branch(
    tmp_path: Path, repo_root: Path
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)
    _commit_all(repo)
    _with_origin(repo, tmp_path)
    notes: list[str] = []

    state = adopt_run(repo, plan_dir, shipped_root=shipped, notes=notes)

    assert state.branch == "main"
    (warning,) = _default_branch_notes(notes)
    assert "`main`" in warning and "--branch" in warning


def test_adopting_onto_another_branch_or_with_no_remote_does_not_warn(
    tmp_path: Path, repo_root: Path
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2)
    other = _write_plan(repo, slug="2019-05-06-other-plan", phases=2)
    _commit_all(repo)
    notes: list[str] = []
    adopt_run(repo, plan_dir, shipped_root=shipped, notes=notes)  # on main, no remote
    assert _default_branch_notes(notes) == []

    _with_origin(repo, tmp_path)
    _git(repo, "checkout", "-q", "-b", "feat/elsewhere")
    notes = []
    adopt_run(repo, other, shipped_root=shipped, notes=notes)
    assert _default_branch_notes(notes) == []


def test_migrate_adopt_adopts_every_in_flight_plan_on_one_branch(
    tmp_path: Path, repo_root: Path
) -> None:
    """R10: three plans on one branch used to collide on one `<date>-<branch>` id."""
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    slugs = [PLAN_SLUG, "2019-05-06-other-plan", "2019-07-08-third-plan"]
    for slug in slugs:
        _write_plan(repo, slug=slug, phases=2)
    _commit_all(repo)
    _git(repo, "checkout", "-q", "-b", BRANCH)

    result = _invoke(repo, shipped, ["migrate", "artifacts", "--yes", "--adopt"])

    assert result.exit_code == 0, result.output
    assert "could not adopt" not in result.output
    runs = sorted(p.stem for p in (repo / ARTIFACT_ROOT / "runs").glob("*.yaml"))
    assert runs == sorted(slugs)
    again = _invoke(repo, shipped, ["migrate", "artifacts", "--adopt"])
    assert again.exit_code == 0, again.output
    assert "would adopt" not in again.output


# --- an unreadable PR is named, never silently dropped (2026-11-28 R5) ----------


class _RaisingForge:
    def pr_status_by_url(self, url: str) -> dict[str, object]:
        raise RuntimeError("login page: SSO")


def test_default_pr_state_warns_with_the_read_failure_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.adopt import default_pr_state

    monkeypatch.setattr("fr.hostclient.client_for", lambda root: _RaisingForge())
    calls: list[str] = []

    assert (
        default_pr_state(tmp_path, warn=calls.append)(
            "https://github.com/derio-net/super-fr/pull/3"
        )
        is None
    )
    pr = "https://github.com/derio-net/super-fr/pull/3"
    assert calls == [f"warning: could not read the state of PR {pr}: login page: SSO"]


class _SoftFailingForge:
    def pr_status_by_url(self, url: str) -> None:
        return None  # how every adapter answers an ordinary forge error


def test_default_pr_state_warns_when_the_adapter_answers_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-errors-r1: the adapters fail soft, so `None` is the common unread state."""
    from fr.forge_body import NO_STATE
    from fr.run.adopt import default_pr_state

    monkeypatch.setattr("fr.hostclient.client_for", lambda root: _SoftFailingForge())
    calls: list[str] = []
    pr = "https://github.com/derio-net/super-fr/pull/3"

    assert default_pr_state(tmp_path, warn=calls.append)(pr) is None
    assert calls == [f"warning: could not read the state of PR {pr}: {NO_STATE}"]


def test_adopt_run_forwards_warn_to_the_default_pr_state(
    tmp_path: Path, repo_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, phases=2, complete=2)
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: _RaisingForge())
    calls: list[str] = []

    adopt_run(
        repo,
        repo / ARTIFACT_ROOT / "plans" / PLAN_SLUG,
        branch=BRANCH,
        pr_url="https://github.com/derio-net/super-fr/pull/3",
        shipped_root=shipped,
        warn=calls.append,
    )

    assert len(calls) == 1 and "https://github.com/derio-net/super-fr/pull/3" in calls[0]


def test_the_adopt_command_prints_the_read_failure_on_stderr(
    tmp_path: Path, repo_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    plan_dir = _write_plan(repo, phases=2, complete=2)
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: _RaisingForge())
    cli = CliRunner()

    env = {
        **os.environ,
        "FR_REPO_ROOT": str(repo),
        "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(shipped, "workflows")),
    }
    result = cli.invoke(
        app,
        [
            "run",
            "adopt",
            str(plan_dir),
            "--branch",
            BRANCH,
            "--pr",
            "https://github.com/derio-net/super-fr/pull/3",
        ],
        env=env,
    )

    assert (
        "warning: could not read the state of PR https://github.com/derio-net/super-fr/pull/3"
        in result.stderr
    )


def test_migrate_adoption_prints_the_read_failure_on_stderr(
    tmp_path: Path, repo_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, shipped = _repo(tmp_path, repo_root)
    _write_spec(repo)
    _write_plan(repo, phases=3, complete=1)
    _commit_all(repo)
    real = adopt_run

    def adopting(repo_root_: Path, plan_dir: Path, **kw):  # type: ignore[no-untyped-def]
        kw["warn"]("warning: could not read the state of PR https://example.com/o/r/pull/9: x")
        return real(repo_root_, plan_dir, **kw)

    monkeypatch.setattr("fr.run.adopt.adopt_run", adopting)
    cli = CliRunner()
    env = {
        **os.environ,
        "FR_REPO_ROOT": str(repo),
        "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(shipped, "workflows")),
    }

    result = cli.invoke(app, ["migrate", "artifacts", "--yes", "--adopt"], env=env)

    assert "could not read the state of PR https://example.com/o/r/pull/9" in result.stderr


# --- a moved quiet repo: adopt a plan by its slug (spec 2026-12-09-quiet-cutover R45) ---

SPEC_D = "2026-01-05-delta"
FRAG_DIR = KIND_DIRS["acceptance-fragment"]


def _v2_plan(slug: str) -> dict[str, str]:
    """A parseable unstarted plan (one agentic phase, nothing ticked), at its live path."""
    from tests.fixture_loader import read_templated, unit_fixture

    src = unit_fixture("v2_plan_minimal")
    plan = f"{KIND_DIRS['plan']}/{slug}"
    meta = read_templated(src / "_meta.yaml")
    meta = meta.replace("plan: 2026-05-09-fixture-minimal", f"plan: {slug}")
    meta = meta.replace(
        f"spec: {KIND_DIRS['spec']}/fixture-spec-design.md", f"spec: {slug}-design.md"
    )
    return {
        f"{plan}/_meta.yaml": meta,
        f"{plan}/01.yaml": read_templated(src / "01.yaml"),
        f"{KIND_DIRS['journal-plans']}/{slug}.md": f"# Journal: {slug}\n",
        f"{KIND_DIRS['spec']}/{slug}-design.md": "---\nfr_schema: 3\n---\n# delta\n",
        f"{KIND_DIRS['journal-specs']}/{slug}.md": f"# Journal: {slug}\n",
    }


@pytest.fixture
def moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A repo moved to quiet holding the unstarted plan SPEC_D under `moved/<spec slug>`,
    and a workspace on a new branch: (product clone, workspace)."""
    from fr.isolation.hostworktree import HostWorktreeTarget
    from fr.placement import move

    from tests.unit.settings_repo import make_repo
    from tests.unit.test_placement_move import _land, _merge, _origin

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    root = make_repo(tmp_path)
    _merge(root, "feat/delta", _v2_plan(SPEC_D))
    move.move(root, "quiet", emit=lambda _l: None)
    assert _origin(root).is_dir()
    _land(root, "chore/fr-placement-move-to-quiet")  # the removal PR merged
    state = HostWorktreeTarget(root).up(profile=None, branch="feat/adopt")
    monkeypatch.chdir(state.worktree)
    return root, Path(state.worktree)


def _fr_tree(root: Path) -> dict[str, str]:
    from tests.unit.settings_repo import git

    origin = Path(git(root, "config", "--get", "remote.origin.url").strip())
    out = {}
    for line in git(origin, "ls-tree", "-r", "--full-tree", "fr").splitlines():
        meta, _, name = line.partition("\t")
        out[name] = meta.split()[2]
    return out


def test_a_bare_plan_slug_of_a_moved_repo_is_rehomed_into_the_callers_feature_root(
    moved: tuple[Path, Path],
) -> None:
    from tests.unit.settings_repo import git

    root, ws = moved
    origin = Path(git(root, "config", "--get", "remote.origin.url").strip())
    before = _fr_tree(root)
    tip = git(origin, "rev-parse", "fr").strip()
    src = f"features/moved__{SPEC_D}"
    dst = "features/feat__adopt"
    plan = f"{KIND_DIRS['plan']}/{SPEC_D}"
    journal = f"{KIND_DIRS['journal-plans']}/{SPEC_D}.md"

    state = adopt_run(ws, Path(SPEC_D))

    after = _fr_tree(root)
    commits = git(origin, "rev-list", f"{tip}..fr").split()
    names = {c: git(origin, "show", "--no-renames", "--name-only", "--format=", c) for c in commits}
    rehome = [c for c in commits if f"{src}/{plan}/_meta.yaml" in names[c].split()]
    assert len(rehome) == 1  # one commit carries the plan and its journal
    for rel in (f"{plan}/_meta.yaml", f"{plan}/01.yaml", journal):
        assert f"{src}/{rel}" not in after
        assert after[f"{dst}/{rel}"] == before[f"{src}/{rel}"]  # the blob id kept
    for rel in (f"{KIND_DIRS['spec']}/{SPEC_D}-design.md", f"{FRAG_DIR}/{SPEC_D}.yaml"):
        if f"{src}/{rel}" in before:
            assert f"{src}/{rel}" in after  # the spec and its fragment stay
    assert f"{src}/{KIND_DIRS['journal-specs']}/{SPEC_D}.md" in after
    assert state.cursor == "implement"
    emitted = {k: v for rec in state.steps.values() for k, v in (rec.emitted or {}).items()}
    assert emitted.get("spec") == f"spec:{SPEC_D}"
    assert emitted.get("plan", "").rstrip("/") == plan


def test_a_slug_two_roots_hold_is_refused_and_nothing_moves(
    moved: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.view import ArtifactView

    root, ws = moved
    before = _fr_tree(root)
    real = ArtifactView.every

    def twice(self: ArtifactView, kind: str, **kw: object) -> dict[str, dict[str, str]]:
        got = real(self, kind, **kw)  # type: ignore[arg-type]
        if kind == "plan":
            got = {**got, "moved__other": got[f"moved__{SPEC_D}"]}
        return got

    monkeypatch.setattr(ArtifactView, "every", twice)
    with pytest.raises(AdoptError, match="two|more than one"):
        adopt_run(ws, Path(SPEC_D))
    assert _fr_tree(root) == before


def test_a_slug_a_run_already_emitted_is_refused_and_nothing_moves(
    moved: tuple[Path, Path],
) -> None:
    root, ws = moved
    adopt_run(ws, Path(SPEC_D))  # the first adoption: now a run names the plan
    before = _fr_tree(root)
    with pytest.raises(AdoptError, match="already has a run"):
        adopt_run(ws, Path(SPEC_D), run_id="second")
    assert _fr_tree(root) == before


def test_an_archived_plan_slug_is_refused(
    moved: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run import adopt

    root, ws = moved
    before = _fr_tree(root)
    monkeypatch.setattr(adopt, "_closed_out_feature", lambda view, fid: True)
    with pytest.raises(AdoptError, match="archived"):
        adopt_run(ws, Path(SPEC_D))
    assert _fr_tree(root) == before


@pytest.mark.parametrize(
    "kw",
    [
        {"workflow": "no-such-shape"},  # a workflow error
        {"pr_url": "https://github.com/someone/elsewhere/pull/7"},  # a PR in another repo
        {"branch": ""},  # no branch: HEAD detached
    ],
)
def test_an_adoption_refused_after_the_lookup_moves_nothing(
    moved: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, kw: dict[str, str]
) -> None:
    """Review p4-r6: adoption's own refusals run before the re-home is pushed."""
    from fr.run import adopt

    root, ws = moved
    before = _fr_tree(root)
    if kw.get("branch") == "":
        monkeypatch.setattr(adopt, "current_branch", lambda _root: None)
        kw = {}
    with pytest.raises(AdoptError):
        adopt_run(ws, Path(SPEC_D), **kw)  # type: ignore[arg-type]
    assert _fr_tree(root) == before


def test_an_adoption_refused_on_an_existing_run_id_moves_nothing(
    moved: tuple[Path, Path],
) -> None:
    from fr.run.model import run_path

    root, ws = moved
    taken = run_path(ws, "taken")
    taken.parent.mkdir(parents=True, exist_ok=True)
    taken.write_text("run: taken\n")
    before = _fr_tree(root)
    with pytest.raises(AdoptError, match="already exists"):
        adopt_run(ws, Path(SPEC_D), run_id="taken")
    assert _fr_tree(root) == before


def test_a_plan_already_rehomed_still_cites_its_spec(moved: tuple[Path, Path]) -> None:
    """Review p4-r6: a plan a refused adoption left in this feature root (before the fix)
    is adopted with its spec cited logically, read from its `_meta.yaml`."""
    from fr.placement import quiet

    root, ws = moved
    rels = [f"{KIND_DIRS['plan']}/{SPEC_D}", f"{KIND_DIRS['journal-plans']}/{SPEC_D}.md"]
    quiet.rehome(root, f"moved__{SPEC_D}", "feat__adopt", rels, "chore(fr): re-home")

    state = adopt_run(ws, Path(SPEC_D))

    emitted = {k: v for rec in state.steps.values() for k, v in (rec.emitted or {}).items()}
    assert emitted.get("spec") == f"spec:{SPEC_D}"
