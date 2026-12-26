"""Test Plan steps and `fr closeout outcome` (spec 2026-10-11-debt-engine §E, R17, R18)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import fr.git as fr_git
import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.journal.model import journal_path, owed_fields, parse_journal
from fr.spec import test_plan_steps as plan_steps
from typer.testing import CliRunner

runner = CliRunner()

_REAL_DEFAULT_BRANCH_ANSWER = fr_git.default_branch_answer

SLUG = "2026-10-11-widget"
SPEC_REL = f"{ARTIFACT_ROOT}/specs/{SLUG}-design.md"
RUN_ID = "2026-10-11-feat-widget"

SPEC = """# Widget

## Requirements

1. not a Test Plan step

## Test Plan

Post-merge rows only.

1. Dispatch the workflow with `debt: true`. The issue is renamed
   in place, and no second issue is opened.
2. Second step.

   A continuation paragraph.
- A dash step
* A star step
  - nested, still step 4's
3. Fifth step

## Implementation Plans
"""


# --- the parser (R17) -----------------------------------------------------


def test_test_plan_steps_numbers_top_level_items_by_position() -> None:
    steps = plan_steps(SPEC)
    assert [s.n for s in steps] == [1, 2, 3, 4, 5]
    assert steps[0].text == (
        "Dispatch the workflow with `debt: true`. The issue is renamed in place, and no "
        "second issue is opened."
    )
    assert steps[1].text == "Second step. A continuation paragraph."
    assert steps[2].text == "A dash step"
    assert steps[3].text == "A star step - nested, still step 4's"
    assert steps[4].text == "Fifth step"


@pytest.mark.parametrize("heading", ["### Checks", "#### More", "#####\tNotes", "######"])
def test_child_heading_ends_the_step_not_the_test_plan(heading: str) -> None:
    text = (
        "## Test Plan\n"
        "1. [tester] Run it\n"
        "twice.\n"
        f"{heading}\n"
        "Notes for the next check.\n"
        "1. [ops-post] Watch it.\n"
    )
    first, second = plan_steps(text)
    assert (first.n, first.gate, first.text) == (1, "tester", "Run it twice.")
    assert first.raw == ("1. [tester] Run it", "twice.")
    assert (second.n, second.gate, second.text) == (2, "ops-post", "Watch it.")


def test_heading_like_continuations_stay_in_the_step() -> None:
    text = "## Test Plan\n- Check\n###hash\n  ### nested\n```\n### example\n```\n"
    (step,) = plan_steps(text)
    assert step.text == "Check ###hash ### nested ``` ### example ```"


@pytest.mark.parametrize(("outer", "inner"), [("~~~", "```"), ("````", "```")])
def test_child_heading_inside_a_fenced_example_stays_in_the_step(outer: str, inner: str) -> None:
    before = (outer, inner, "## Test Plan", "- Not a step", inner, outer)
    example = (f"{outer}markdown", inner, "### Example", "## Still code", inner, outer)
    plan = ("## Test Plan", "- Read this:", *example, "### Next", "- Finish.")
    first, second = plan_steps("\n".join((*before, *plan)))
    assert first.raw == ("- Read this:", *example)
    assert first.text == "Read this: " + " ".join(example)
    assert second.text == "Finish."


def test_inline_backtick_spans_do_not_hide_the_next_tagged_step() -> None:
    text = """## Test Plan
1. [tester] Compare the two reStructuredText literals:
``` ``old`` ``` and
``` ``new`` ```.
### Deployment
2. [ops-post] Verify the deployment.
"""
    first, second = plan_steps(text)
    assert (first.n, first.gate) == (1, "tester")
    assert first.text == (
        "Compare the two reStructuredText literals: ``` ``old`` ``` and ``` ``new`` ```."
    )
    assert (second.n, second.gate, second.text) == (2, "ops-post", "Verify the deployment.")


def test_child_heading_preserves_the_prose_only_step() -> None:
    (step,) = plan_steps("## Test Plan\n### Checks\nRun it by hand.\n")
    assert step.text == "### Checks Run it by hand."


def test_a_test_plan_with_no_list_is_one_step() -> None:
    text = "# X\n\n## Test Plan\n\nRun the thing by hand\nand look.\n\n## Next\n"
    steps = plan_steps(text)
    assert [(s.n, s.text) for s in steps] == [(1, "Run the thing by hand and look.")]


def test_no_test_plan_is_no_steps() -> None:
    assert plan_steps("# X\n\n## Requirements\n\n1. a\n") == []


def test_a_list_inside_a_code_fence_is_not_a_step() -> None:
    text = "## Test Plan\n\n1. real\n\n```\n- not a step\n```\n2. also real\n"
    assert [s.text for s in plan_steps(text)] == ["real", "also real"]


# --- the verb (R18) -------------------------------------------------------


def _repo(tmp_path: Path, spec: str = SPEC) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / SPEC_REL).parent.mkdir(parents=True)
    (tmp_path / SPEC_REL).write_text(spec)
    cursor = tmp_path / f"{ARTIFACT_ROOT}/runs" / f"{RUN_ID}.yaml"
    cursor.parent.mkdir(parents=True)
    cursor.write_text(
        yaml.safe_dump(
            {
                "schema_version": 10,
                "run": RUN_ID,
                "workflow": "fr-goal@1",
                "branch": "feat/widget",
                "started": "2026-10-11T09:00:00Z",
                "cursor": "deliver",
                "steps": {
                    "spec": {"state": "done", "emitted": {"spec": SPEC_REL}},
                    "deliver": {"state": "done"},
                },
            }
        )
    )
    return tmp_path


def _outcome(*args: str):  # noqa: ANN202
    return runner.invoke(app, ["closeout", "outcome", "--run", RUN_ID, *args])


@pytest.fixture(autouse=True)
def _off_the_default_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    """R6: under placement `repo` an outcome refuses on the default branch, or when fr cannot
    tell. These repos have no remote, so say HEAD is on a branch unless a test says otherwise."""
    monkeypatch.setattr("fr.git.default_branch_answer", lambda root: False)


def _entries(root: Path):  # noqa: ANN202
    path = journal_path(root, "spec", SLUG)
    return parse_journal(path.read_text()) if path.exists() else []


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _repo(tmp_path)
    # fr commits the outcome itself; CI has no global git identity.
    for key, value in (("user.email", "t@e"), ("user.name", "t")):
        subprocess.run(["git", "config", key, value], cwd=root, check=True)
    monkeypatch.chdir(root)
    return root


def test_na_over_a_range_writes_one_discovery_per_step(repo: Path) -> None:
    res = _outcome("--step", "1-3", "--na", "--reason", "in CI")
    assert res.exit_code == 0, res.output
    entries = _entries(repo)
    assert [(e.id, e.kind) for e in entries] == [
        ("test-plan-step-1", "discovery"),
        ("test-plan-step-2", "discovery"),
        ("test-plan-step-3", "discovery"),
    ]
    assert "in CI" in entries[0].body
    assert "Dispatch the workflow" in entries[0].body


def test_ran_writes_a_discovery_with_its_evidence(repo: Path) -> None:
    res = _outcome("--step", "2", "--ran", "--evidence", "issue #9 renamed")
    assert res.exit_code == 0, res.output
    (entry,) = _entries(repo)
    assert entry.id == "test-plan-step-2" and entry.kind == "discovery"
    assert "issue #9 renamed" in entry.body


def test_owed_writes_an_owed_entry_with_its_key(repo: Path) -> None:
    res = _outcome("--step", "4", "--owed", "--why", "needs the workflow on main")
    assert res.exit_code == 0, res.output
    (entry,) = _entries(repo)
    assert entry.id == "test-plan-step-4" and entry.kind == "owed"
    fields = owed_fields(entry)
    assert fields["owed_key"] == f"spec:{SLUG}#step4"
    assert fields["why"] == "needs the workflow on main"
    assert fields["what"] == "A star step - nested, still step 4's"
    assert f"fr closeout outcome --run {RUN_ID} --step 4 --ran" in fields["how"]


@pytest.mark.parametrize(
    "args",
    [
        ["--step", "1"],
        ["--step", "1", "--ran", "--evidence", "e", "--na", "--reason", "r"],
        ["--step", "1", "--ran"],
        ["--step", "1", "--owed"],
        ["--step", "1", "--na"],
        ["--step", "1", "--ran", "--why", "w"],
        ["--step", "1", "--na", "--reason", "r", "--evidence", "e"],
    ],
)
def test_exactly_one_outcome_with_its_own_text(repo: Path, args: list[str]) -> None:
    res = _outcome(*args)
    assert res.exit_code == 2, res.output
    assert _entries(repo) == []


@pytest.mark.parametrize("step", ["0", "6", "3-9", "4-2", "x", "-1", "1-"])
def test_an_out_of_range_or_malformed_step_is_refused(repo: Path, step: str) -> None:
    res = _outcome("--step", step, "--na", "--reason", "r")
    assert res.exit_code == 2, res.output
    assert _entries(repo) == []


def test_a_step_already_recorded_is_refused_and_nothing_is_written(repo: Path) -> None:
    assert _outcome("--step", "2", "--na", "--reason", "r").exit_code == 0
    res = _outcome("--step", "1-3", "--ran", "--evidence", "e")
    assert res.exit_code == 2, res.output
    assert "test-plan-step-2" in res.output
    assert [e.id for e in _entries(repo)] == ["test-plan-step-2"]


def test_an_unknown_run_is_refused(repo: Path) -> None:
    res = runner.invoke(
        app, ["closeout", "outcome", "--run", "nope", "--step", "1", "--na", "--reason", "r"]
    )
    assert res.exit_code == 2, res.output


@pytest.mark.parametrize("bad", ["../x", "-x", "a/b"])
def test_a_run_id_that_is_not_a_bare_id_is_refused(repo: Path, bad: str) -> None:
    res = runner.invoke(
        app, ["closeout", "outcome", "--run", bad, "--step", "1", "--na", "--reason", "r"]
    )
    assert res.exit_code == 2, res.output


def test_a_spec_with_no_test_plan_is_refused(tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    root = _repo(tmp_path, spec="# Widget\n\n## Requirements\n\n1. a\n")
    monkeypatch.chdir(root)
    res = _outcome("--step", "1", "--na", "--reason", "r")
    assert res.exit_code == 2, res.output
    assert "Test Plan" in res.output


# --- review p3-r2 / p3-r9 -------------------------------------------------


def test_a_fenced_heading_neither_ends_nor_starts_the_test_plan() -> None:
    text = (
        "# X\n\n```\n## Test Plan\n- fenced, not the section\n```\n\n"
        "## Test Plan\n\n1. first\n\n   ```bash\n# set up\n   ```\n2. second\n\n"
        "## Next\n\n1. not a step\n"
    )
    assert [s.text for s in plan_steps(text)] == ["first ```bash # set up ```", "second"]


def test_an_empty_test_plan_is_one_step_that_says_so() -> None:
    assert [(s.n, s.text) for s in plan_steps("## Test Plan\n\n## Next\n")] == [
        (1, "(Test Plan section has no steps)")
    ]


def test_outcome_command_prints_one_pasteable_line_per_alternative() -> None:
    from fr.archive import outcome_command

    lines = outcome_command("--run r1", 3)
    assert lines == [
        "fr closeout outcome --run r1 --step 3 --ran --evidence '<what it showed>'",
        "fr closeout outcome --run r1 --step 3 --owed --why '<why not now>'",
        "fr closeout outcome --run r1 --step 3 --na --reason '<why it does not apply>'",
    ]


# --- review p3-r3(b) / p3-r7 ----------------------------------------------


def _on_main_with_origin(tmp_path: Path, root: Path) -> None:
    """Commit the fixture on `main` and give it a real origin whose default ref is
    `main` (`origin/HEAD`), so `default_branch_answer` reads git, not a stub."""
    bare = tmp_path.parent / f"{tmp_path.name}-origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    for args in (
        ["checkout", "-q", "-b", "main"],
        ["add", "-A"],
        ["-c", "user.email=t@e", "-c", "user.name=t", "commit", "-qm", "seed"],
        ["remote", "add", "origin", str(bare)],
        ["push", "-q", "-u", "origin", "main"],
        ["remote", "set-head", "origin", "main"],
    ):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def real_default_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Undo the module's `_off_the_default_branch` stub: git answers."""
    monkeypatch.setattr("fr.git.default_branch_answer", _REAL_DEFAULT_BRANCH_ANSWER)


def test_r6_on_the_default_branch_in_real_git_the_outcome_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_default_branch: None
) -> None:
    """l-tests-r3: no stubbed answer; HEAD on `main`, origin's default ref."""
    root = _repo(tmp_path)
    journal = journal_path(root, "spec", SLUG)
    journal.parent.mkdir(parents=True)
    journal.write_text(
        "# Journal: x\n\n"
        "<!-- fr:journal kind=discovery scope=spec id=d1 created=2026-01-01T00:00:00 -->\n"
        "### d1 · discovery · t\n"
    )
    _on_main_with_origin(tmp_path, root)
    monkeypatch.chdir(root)
    before = journal.read_bytes()

    res = _outcome("--step", "1", "--na", "--reason", "r")

    assert res.exit_code == 2, res.output
    assert "refusing to record on the default branch" in " ".join(res.output.split())
    assert journal.read_bytes() == before


def test_an_outcome_on_a_detached_head_says_the_journal_is_uncommitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_default_branch: None
) -> None:
    """Review p3-r3(b): a recorded outcome fr could not commit says so. R6 refuses the
    default branch, so this pins the context that can still leave it uncommitted: a
    detached HEAD (readably not the default branch, and fr never commits there)."""
    root = _repo(tmp_path)
    _on_main_with_origin(tmp_path, root)
    subprocess.run(["git", "checkout", "-q", "--detach"], cwd=root, check=True)
    monkeypatch.chdir(root)
    res = _outcome("--step", "1", "--na", "--reason", "r")
    assert res.exit_code == 0, res.output
    assert "uncommitted" in res.output and "fr archive" in res.output


@pytest.mark.parametrize("answer", [True, None])
def test_outcome_refuses_on_the_default_branch_before_writing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, answer: bool | None
) -> None:
    assert _outcome("--step", "2", "--na", "--reason", "r").exit_code == 0
    journal = journal_path(repo, "spec", SLUG)
    before = journal.read_bytes()
    monkeypatch.setattr("fr.git.default_branch_answer", lambda root: answer)

    res = _outcome("--step", "1", "--na", "--reason", "r")

    assert res.exit_code == 2, res.output
    out = " ".join(res.output.split())
    if answer is True:
        assert "refusing to record on the default branch" in out
    else:  # l-errors-r1: an unreadable default ref is not "on the default branch"
        assert "on the default branch" not in out
        assert "fr cannot tell whether HEAD is the default branch" in out
        assert "git remote set-head origin -a" in out and "checkout.defaultRemote" in out
    assert f"fr isolation up --branch chore/closeout-{RUN_ID}" in out
    assert journal.read_bytes() == before

    res = runner.invoke(
        app, ["closeout", "outcome", "--spec", SPEC_REL, "--step", "1", "--na", "--reason", "r"]
    )
    assert res.exit_code == 2, res.output
    assert f"fr isolation up --branch chore/closeout-{SLUG}" in res.output
    assert journal.read_bytes() == before


def test_outcome_refuses_when_the_default_branch_cannot_be_read(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("fr.git.default_branch_answer", lambda root: None)
    res = _outcome("--step", "1", "--na", "--reason", "r")
    assert res.exit_code == 2, res.output
    assert not journal_path(repo, "spec", SLUG).exists()


def test_an_owed_entry_written_to_an_old_stamp_journal_restamps_it(repo: Path) -> None:
    from fr.artifacts import ARTIFACT_KINDS

    path = journal_path(repo, "spec", SLUG)
    path.parent.mkdir(parents=True)
    path.write_text(
        "# Journal: x\n\n"
        "<!-- fr:journal kind=discovery scope=spec id=d1 created=2026-01-01T00:00:00 -->\n"
        "### d1 · discovery · t\n"
    )
    res = _outcome("--step", "4", "--owed", "--why", "later")
    assert res.exit_code == 0, res.output
    assert ARTIFACT_KINDS["journal"].read_version(path) == ARTIFACT_KINDS["journal"].current_version
    assert [e.id for e in _entries(repo)] == ["d1", "test-plan-step-4"]


# --- a step that names rows walks them (spec 2026-11-27-ops-gate-truth R8, R9) ---------

W_SLUG = "2026-11-27-gizmo"
W_SPEC = f"{ARTIFACT_ROOT}/specs/{W_SLUG}-design.md"
W_FRAGMENT = f"docs/acceptance/features/{W_SLUG}.yaml"
W_TEXT = """# Gizmo

R1. it works.

## Verification

strategy: live
gate: devops
- r1: live — needs the merged build
- r2: live — two harnesses
- r3: none — unit tests

## Test Plan

1. [devops] (rows: r1) Run it live.
2. [devops] (rows: r2) Run it on both.
3. (rows: r3) Check the unit.
4. (rows: zz) Unknown row.
5. (rows: r1, r2) Both.
6. Check the rest by hand.
"""


def _w_row(rid: str, **extra: object) -> dict[str, object]:
    return {
        "id": rid,
        "capability": "Gizmo",
        "acceptance": f"{rid} works",
        "origin": [f"spec:{W_SLUG}#R1"],
        "status": "walk-owed",
        "notes": "owed",
        **extra,
    }


def _w_fragment(rows: list[dict[str, object]]) -> str:
    return yaml.safe_dump(
        {"schema_version": 1, "feature": W_SLUG, "repo": "acme/gizmo", "rows": rows},
        sort_keys=False,
    )


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout


def _walk_repo(tmp_path: Path, *, merged: bool = False, settings: str | None = None) -> Path:
    """A repo on `feat/gizmo` whose origin's `main` holds the spec (and, when *merged*, the
    rows' fragment); otherwise the fragment is pending on the branch."""
    from fr.acceptance.fold import clear_fold_cache

    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    root = tmp_path / "gizmo"
    (root / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (root / W_SPEC).write_text(W_TEXT)
    (root / ".github/workflows").mkdir(parents=True)
    (root / ".github/workflows/ci.yml").write_text("on: push\n")
    if settings is not None:
        (root / ".fr").mkdir()
        (root / ".fr/settings.yaml").write_text(settings)
    rows = [
        _w_row("r1", issues=["acme/gizmo#7"]),
        _w_row("r2", harnesses=["a", "b"]),
        _w_row("r3"),
    ]
    (root / "docs/acceptance/features").mkdir(parents=True)
    _git(tmp_path, "init", "-q", "-b", "main", str(root))
    for k, v in (("user.email", "t@example.com"), ("user.name", "T"), ("commit.gpgsign", "false")):
        _git(root, "config", k, v)
    _git(root, "remote", "add", "origin", str(bare))
    if merged:
        (root / W_FRAGMENT).write_text(_w_fragment(rows))
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "feat: gizmo spec")
    _git(root, "push", "-q", "-u", "origin", "main")
    _git(root, "fetch", "-q", "origin")
    _git(root, "checkout", "-q", "-b", "feat/gizmo")
    if not merged:
        (root / W_FRAGMENT).write_text(_w_fragment(rows))
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "rows")
    clear_fold_cache()
    return root


@pytest.fixture(autouse=True)
def _closeout_forge(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.fakes import FakeGhClient

    gh = FakeGhClient()
    gh.add_issue("acme/gizmo", 7)
    gh.add_issue("acme/widgets", 7)
    monkeypatch.setattr("fr.hostclient.client_for", lambda _: gh)


def _w(root: Path, monkeypatch: pytest.MonkeyPatch, *args: str):  # noqa: ANN202
    from fr.acceptance.fold import clear_fold_cache

    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    clear_fold_cache()
    return runner.invoke(app, ["closeout", "outcome", "--spec", W_SPEC, *args])


def _w_rows(root: Path) -> dict[str, object]:
    from fr.acceptance.fold import clear_fold_cache, load_effective

    clear_fold_cache()
    return {r.id: r for r in load_effective(root).rows}


def _commits(root: Path) -> int:
    return int(_git(root, "rev-list", "--count", "HEAD").strip())


def test_ran_on_a_step_naming_a_row_walks_it_in_the_same_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)
    before = _commits(root)

    res = _w(root, monkeypatch, "--step", "1", "--ran", "--evidence", "E")

    assert res.exit_code == 0, res.output
    assert _commits(root) == before + 1
    changed = _git(root, "show", "--name-only", "--format=", "HEAD").split()
    assert W_FRAGMENT in changed and any("journals" in p for p in changed)
    r1 = _w_rows(root)["r1"]
    assert r1.status == "walked"  # type: ignore[attr-defined]
    (walk,) = r1.walks  # type: ignore[attr-defined]
    assert (walk.strategy, walk.harness, walk.model, walk.outcome) == (
        "live", "operator", "human", "pass"
    )  # fmt: skip
    assert walk.evidence == "Test Plan step 1: E"
    assert "r1: walked" in res.output


def test_harness_and_model_override_the_walk_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)

    res = _w(root, monkeypatch, "--step", "1", "--ran", "--evidence", "E",
             "--harness", "h", "--model", "m")  # fmt: skip

    assert res.exit_code == 0, res.output
    (walk,) = _w_rows(root)["r1"].walks  # type: ignore[attr-defined]
    assert (walk.harness, walk.model) == ("h", "m")


def test_a_row_naming_two_harnesses_keeps_its_status_and_names_the_one_owed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)

    res = _w(root, monkeypatch, "--step", "2", "--ran", "--evidence", "E", "--harness", "a")

    assert res.exit_code == 0, res.output
    r2 = _w_rows(root)["r2"]
    assert r2.status == "walk-owed" and len(r2.walks) == 1  # type: ignore[attr-defined]
    assert "r2:" in res.output and "still owed: b" in res.output


@pytest.mark.parametrize("args", [["--na", "--reason", "x"], ["--owed", "--why", "y"]])
def test_na_and_owed_write_no_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    root = _walk_repo(tmp_path)

    res = _w(root, monkeypatch, "--step", "1", *args)

    assert res.exit_code == 0, res.output
    assert _w_rows(root)["r1"].walks == ()  # type: ignore[attr-defined]


def test_supersede_ran_adds_a_second_walk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _walk_repo(tmp_path)
    assert _w(root, monkeypatch, "--step", "1", "--ran", "--evidence", "E").exit_code == 0

    res = _w(root, monkeypatch, "--step", "1", "--ran", "--evidence", "F", "--supersede")

    assert res.exit_code == 0, res.output
    walks = _w_rows(root)["r1"].walks  # type: ignore[attr-defined]
    assert [w.evidence for w in walks] == ["Test Plan step 1: E", "Test Plan step 1: F"]


@pytest.mark.parametrize("step", ["3", "4"])
def test_an_unknown_row_or_a_row_on_strategy_none_refuses_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    root = _walk_repo(tmp_path)
    head = _git(root, "rev-parse", "HEAD")

    res = _w(root, monkeypatch, "--step", step, "--ran", "--evidence", "E")

    assert res.exit_code == 2, res.output
    assert "nothing written" in res.output
    assert _git(root, "rev-parse", "HEAD") == head
    assert _git(root, "status", "--porcelain") == ""


def test_under_acceptance_off_the_pointer_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path, settings="artifacts:\n  acceptance: off\n")

    res = _w(root, monkeypatch, "--step", "4", "--ran", "--evidence", "E")

    assert res.exit_code == 0, res.output
    changed = _git(root, "show", "--name-only", "--format=", "HEAD").split()
    assert W_FRAGMENT not in changed
    assert _w_rows(root)["r1"].walks == ()  # type: ignore[attr-defined]


def test_a_merged_row_is_amended_into_the_specs_fragment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path, merged=True)

    res = _w(root, monkeypatch, "--step", "1", "--ran", "--evidence", "E")

    assert res.exit_code == 0, res.output
    fragment = yaml.safe_load((root / W_FRAGMENT).read_text())
    assert fragment.get("amendments"), fragment
    assert _w_rows(root)["r1"].status == "walked"  # type: ignore[attr-defined]


def test_the_freed_issue_gets_its_close_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)

    res = _w(root, monkeypatch, "--step", "1", "--ran", "--evidence", "E")

    assert res.exit_code == 0, res.output
    assert "acme/gizmo#7: every row citing it is walk-verified" in res.output
    assert "gh issue close 7 --repo acme/gizmo" in res.output


def test_a_run_spec_takes_the_run_and_walks_its_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)
    cursor = root / f"{ARTIFACT_ROOT}/runs/2026-11-27-feat-gizmo.yaml"
    cursor.parent.mkdir(parents=True)
    cursor.write_text(
        yaml.safe_dump(
            {
                "schema_version": 10,
                "run": "2026-11-27-feat-gizmo",
                "workflow": "fr-goal@1",
                "branch": "feat/gizmo",
                "started": "2026-11-27T09:00:00Z",
                "cursor": "deliver",
                "steps": {
                    "spec": {"state": "done", "emitted": {"spec": W_SPEC}},
                    "deliver": {"state": "done"},
                },
            }
        )
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "run")
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    res = runner.invoke(
        app, ["closeout", "outcome", "--run", "2026-11-27-feat-gizmo", "--step", "1",
              "--ran", "--evidence", "E"],
    )  # fmt: skip

    assert res.exit_code == 0, res.output
    assert _w_rows(root)["r1"].status == "walked"  # type: ignore[attr-defined]


def test_p2_r1_a_walk_the_pr_head_carries_does_not_discharge_a_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stage-written walks count owed harnesses over the walks the PR head does not carry
    (R12): `--pr-head <sha>` names that head."""
    root = _walk_repo(tmp_path)
    head_walk = {"strategy": "live", "harness": "b", "model": "m", "outcome": "pass",
                 "at": "2026-11-27T08:00:00Z", "evidence": "head"}  # fmt: skip
    rows = [_w_row("r1", issues=["acme/gizmo#7"]),
            _w_row("r2", harnesses=["a", "b"], walks=[head_walk]), _w_row("r3")]  # fmt: skip
    (root / W_FRAGMENT).write_text(_w_fragment(rows))
    _git(root, "commit", "-qam", "the PR head walks b")
    head = _git(root, "rev-parse", "HEAD").strip()

    res = _w(root, monkeypatch, "--step", "2", "--ran", "--evidence", "E", "--harness", "a",
             "--pr-head", head)  # fmt: skip

    assert res.exit_code == 0, res.output
    assert _w_rows(root)["r2"].status == "walk-owed"  # type: ignore[attr-defined]
    assert "still owed: b" in res.output


# --- lens review: the PR head is read from its own tree, and failures refuse -----------


def test_l_security_r4_a_head_only_fragment_still_counts_as_the_heads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fragment the head carries that the working tree no longer has is still read."""
    root = _walk_repo(tmp_path)
    head_walk = {"strategy": "live", "harness": "b", "model": "m", "outcome": "pass",
                 "at": "2026-11-27T08:00:00Z", "evidence": "head"}  # fmt: skip
    other = "docs/acceptance/features/elsewhere.yaml"
    (root / other).write_text(yaml.safe_dump({
        "schema_version": 1, "feature": "elsewhere", "repo": "acme/gizmo",
        "rows": [_w_row("r2", harnesses=["a", "b"], walks=[head_walk])],
    }, sort_keys=False))  # fmt: skip
    rows = [_w_row("r1", issues=["acme/gizmo#7"]),
            _w_row("r2", harnesses=["a", "b"], walks=[head_walk]), _w_row("r3")]  # fmt: skip
    (root / W_FRAGMENT).write_text(_w_fragment([r for r in rows if r["id"] != "r2"]))
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "the PR head walks b, in another fragment")
    head = _git(root, "rev-parse", "HEAD").strip()
    _git(root, "rm", "-q", other)  # the row moves back; the head's fragment is gone here
    (root / W_FRAGMENT).write_text(_w_fragment(rows))
    _git(root, "commit", "-qam", "row moved back with the head's walk")

    res = _w(root, monkeypatch, "--step", "2", "--ran", "--evidence", "E", "--harness", "a",
             "--pr-head", head)  # fmt: skip

    assert res.exit_code == 0, res.output
    assert _w_rows(root)["r2"].status == "walk-owed"  # type: ignore[attr-defined]


def test_l_errors_r7_an_unknown_pr_head_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)
    before = _commits(root)

    res = _w(root, monkeypatch, "--step", "2", "--ran", "--evidence", "E", "--pr-head",
             "0123456789abcdef0123456789abcdef01234567")  # fmt: skip

    assert res.exit_code == 2, res.output
    assert "is not a commit in this checkout" in res.output
    assert _commits(root) == before


def test_l_errors_r8_an_unreadable_cursor_named_with_run_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import closeout_cmd

    root = _walk_repo(tmp_path)
    monkeypatch.setattr(closeout_cmd, "_spec_of_run", lambda r, run_id: root / W_SPEC)
    cursor = root / f"{ARTIFACT_ROOT}/runs/r-broken.yaml"
    cursor.parent.mkdir(parents=True)
    cursor.write_text("run: [\n")
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))

    res = runner.invoke(app, ["closeout", "outcome", "--run", "r-broken", "--step", "1",
                              "--ran", "--evidence", "E"])  # fmt: skip

    assert res.exit_code == 2, res.output
    assert "cursor of run r-broken cannot be read" in res.output


def test_l_errors_r10_a_close_command_failure_is_reported_never_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance import walks as walks_mod
    from fr.acceptance.model import AcceptanceError

    root = _walk_repo(tmp_path)

    def broken(*a, **k):  # noqa: ANN002, ANN003, ANN202
        raise AcceptanceError("the fold cannot be read")

    monkeypatch.setattr(walks_mod, "close_commands", broken)

    res = _w(root, monkeypatch, "--step", "1", "--ran", "--evidence", "E")

    assert res.exit_code == 2, res.output
    assert "the outcome is recorded, but its close commands cannot be read" in res.output
    assert "Traceback" not in res.output


# --- R7-R8: --ran / --na discharge an owed step ------------------------------------------


def _owed_step(root: Path, n: int = 1, *, filed: str | None = "acme/widgets#7") -> Path:
    """The spec journal with an owed `test-plan-step-<n>`, filed as an issue by default."""
    from fr.journal.model import JournalEntry, append_journal_entry, owed_body, resolution_entry

    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/acme/widgets.git"],
        cwd=root,
        check=True,
    )
    path = journal_path(root, "spec", SLUG)
    owed = JournalEntry(
        kind="owed",
        scope="spec",
        id=f"test-plan-step-{n}",
        created="2026-10-11T10:00:00+00:00",
        title=f"Test Plan step {n} owed",
        body=owed_body(what="step", why="needs main", how="x", key=f"spec:{SLUG}#step{n}"),
    )
    append_journal_entry(path, SLUG, owed)
    if filed:
        append_journal_entry(
            path,
            SLUG,
            resolution_entry(
                target=owed,
                scope="spec",
                taken={owed.id},
                created="2026-10-11T11:00:00+00:00",
                state="open",
                body="filed",
                filed_as=filed,
            ),
        )
    return path


@pytest.mark.parametrize("case", ["leaf", "parent", "unknown"])
def test_frozen_guidance_requires_a_clear_child_read(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    from fr.commands.closeout_cmd import _frozen_guidance
    from fr.issue_relations import QualifiedIssue

    from tests.unit.fakes import FakeGhClient

    _owed_step(repo)
    gh = FakeGhClient()
    monkeypatch.setattr("fr.hostclient.client_for", lambda _: gh)
    if case != "unknown":
        gh.add_issue("acme/widgets", 7)
    if case == "parent":
        gh.add_issue("acme/widgets", 8, parent=QualifiedIssue("acme/widgets", 7))
    _frozen_guidance(repo, _entries(repo), [1])
    output = capsys.readouterr().out
    assert ("close acme/widgets#7 by hand" in output) == (case == "leaf")
    if case != "leaf":
        assert "Refs acme/widgets#7" in output
    assert gh.attempted_mutations == 0


def _open_owed(root: Path) -> list[str]:
    from fr.journal.model import open_owed_ids

    return open_owed_ids(_entries(root))


@pytest.mark.parametrize(
    "flags", [["--ran", "--evidence", "E"], ["--na", "--reason", "R"]], ids=["ran", "na"]
)
def test_ran_or_na_over_an_owed_step_discharges_it_in_the_same_commit(
    repo: Path, flags: list[str]
) -> None:
    _owed_step(repo)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@e", "-c", "user.name=t", "commit", "-qm", "seed"],
        cwd=repo,
        check=True,
    )
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=True)
    before = _commits(repo)

    res = _outcome("--step", "1", *flags, "--supersede")

    assert res.exit_code == 0, res.output
    assert _commits(repo) == before + 1, res.output
    assert _open_owed(repo) == []
    entries = _entries(repo)
    resolved = [e for e in entries if e.resolves == "test-plan-step-1" and e.state == "fixed"]
    assert len(resolved) == 1
    assert "Closes acme/widgets#7" in res.output


def test_a_pr_head_outcome_supersedes_the_owed_entry_without_resolving_it(repo: Path) -> None:
    _owed_step(repo)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@e", "-c", "user.name=t", "commit", "-qm", "seed"],
        cwd=repo,
        check=True,
    )
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=True)
    sha = _git(repo, "rev-parse", "HEAD").strip()

    res = _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede", "--pr-head", sha)

    assert res.exit_code == 0, res.output
    assert _open_owed(repo) == ["test-plan-step-1"]
    assert "Closes" not in res.output


def test_owed_names_the_command_that_discharges_it(repo: Path) -> None:
    res = _outcome("--step", "1", "--owed", "--why", "needs main")
    assert res.exit_code == 0, res.output
    (owed,) = [e for e in _entries(repo) if e.kind == "owed"]
    how = owed_fields(owed)["how"]
    assert how == (
        f"fr closeout outcome --run {RUN_ID} --step 1 --ran --evidence "
        "'<what it showed>' --supersede"
    )


def test_owed_by_spec_names_the_spec_selector(repo: Path) -> None:
    res = runner.invoke(
        app, ["closeout", "outcome", "--spec", SPEC_REL, "--step", "1", "--owed", "--why", "w"]
    )
    assert res.exit_code == 0, res.output
    (owed,) = [e for e in _entries(repo) if e.kind == "owed"]
    assert owed_fields(owed)["how"] == (
        f"fr closeout outcome --spec {SPEC_REL} --step 1 --ran --evidence "
        "'<what it showed>' --supersede"
    )


# --- R9: a step that names no rows prints the walk lines for the spec's walk-owed rows ---


def test_ran_on_a_step_naming_no_rows_prints_a_walk_line_for_each_walk_owed_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)
    before = _w_rows(root)

    res = _w(root, monkeypatch, "--step", "6", "--ran", "--evidence", "the E log")

    assert res.exit_code == 0, res.output
    assert "row r1 is walk-owed; if this step walked it, record it:" in res.output
    assert (
        "fr acceptance set-status --id r1 --status walked --walk 'the E log' "
        "--harness operator --model human --strategy live --walk-outcome pass "
        f"--notes '<what the walk proved>' --feature {W_SLUG}"
    ) in " ".join(res.output.split())
    assert "row r2 is walk-owed" in res.output
    assert "row r3" not in res.output  # strategy none: there is no walk to record
    assert _w_rows(root) == before  # it moves no row


def test_under_acceptance_off_no_walk_line_is_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path, settings="artifacts:\n  acceptance: off\n")

    res = _w(root, monkeypatch, "--step", "6", "--ran", "--evidence", "E")

    assert res.exit_code == 0, res.output
    assert "walk-owed" not in res.output


def test_no_discharge_supersedes_the_owed_entry_without_resolving_it(repo: Path) -> None:
    """Review p2-r1: the DevOps stage marks every outcome call `--no-discharge`, n/a
    included, so a stage outcome never resolves an owed entry or prints `Closes`."""
    _owed_step(repo)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@e", "-c", "user.name=t", "commit", "-qm", "seed"],
        cwd=repo,
        check=True,
    )
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=True)

    res = _outcome("--step", "1", "--na", "--reason", "R", "--supersede", "--no-discharge")

    assert res.exit_code == 0, res.output
    assert _open_owed(repo) == ["test-plan-step-1"]
    assert "Closes" not in res.output


def test_a_walk_line_keeps_the_status_of_a_row_still_owed_on_another_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p2-r3: r2 names harnesses a and b; a walk on `a` leaves it owed on `b`,
    so the printed command keeps `walk-owed` instead of marking it walked."""
    root = _walk_repo(tmp_path)

    res = _w(root, monkeypatch, "--step", "6", "--ran", "--evidence", "E", "--harness", "a")

    assert res.exit_code == 0, res.output
    out = " ".join(res.output.split())
    assert "(it stays walk-owed: still owed on b)" in out
    assert "fr acceptance set-status --id r2 --status walk-owed --walk E --harness a" in out


@pytest.mark.parametrize("why", ["AcceptanceError", "SettingsError"])
def test_l_errors_r3_an_unreadable_matrix_warns_after_the_outcome_is_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, why: str
) -> None:
    """The walk hints run after the outcome is written: an unreadable matrix is one warning
    line, never silence and never a refusal. A link on the placement branch is a
    `SettingsError` (gh#2027, review d-r16)."""
    from fr.acceptance.model import AcceptanceError
    from fr.settings import SettingsError

    root = _walk_repo(tmp_path)
    before = _commits(root)

    def broken(*a, **k):  # noqa: ANN002, ANN003, ANN202
        raise {"AcceptanceError": AcceptanceError, "SettingsError": SettingsError}[why](
            "the fold cannot be read"
        )

    monkeypatch.setattr("fr.requirements.load_spec_matrix", broken)

    res = _w(root, monkeypatch, "--step", "6", "--ran", "--evidence", "E")

    assert res.exit_code == 0, res.output
    assert _commits(root) == before + 1
    out = " ".join(res.output.split())
    assert (
        f"warning: fr could not read the rows citing {W_SPEC} (the fold cannot be read); "
        "check walk-owed rows with fr acceptance status"
    ) in out


@pytest.mark.parametrize(
    "flags", [["--ran", "--evidence", "E"], ["--na", "--reason", "R"]], ids=["ran", "na"]
)
def test_l_errors_r4_an_unreadable_spec_journal_refuses_before_writing(
    repo: Path, flags: list[str]
) -> None:
    """Read as empty, an owed step would be recorded over and never discharged: refuse."""
    path = _owed_step(repo)
    entry = (
        "\n<!-- fr:journal kind=discovery scope=spec id=d1 created=2026-01-01T00:00:00 -->\n"
        "### d1 · discovery · t\n"
    )
    path.write_text(path.read_text() + entry + entry)  # a duplicate id does not parse
    before = path.read_bytes()

    res = _outcome("--step", "1", *flags, "--supersede")

    assert res.exit_code == 2, res.output
    out = " ".join(res.output.split())
    assert "cannot be read" in out and "nothing written" in out
    assert path.read_bytes() == before


# --- l-tests-r2: R7's discharge, end to end ----------------------------------------------


def _seeded_owed(repo: Path, *, filed: str | None = "acme/widgets#7") -> None:
    """An owed (by default filed) step 1, committed, with HEAD on a feature branch."""
    _owed_step(repo, filed=filed)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@e", "-c", "user.name=t", "commit", "-qm", "seed"],
        cwd=repo,
        check=True,
    )
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=True)


def _fixed_resolutions(root: Path) -> list[object]:
    return [e for e in _entries(root) if e.resolves == "test-plan-step-1" and e.state == "fixed"]


@pytest.mark.parametrize(
    "flags", [["--ran", "--evidence", "E"], ["--na", "--reason", "R"]], ids=["ran", "na"]
)
def test_r7_where_the_discharge_does_not_travel_the_issue_is_closed_through_the_forge(
    repo: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str]
) -> None:
    """Under quiet or stealth (or on the default branch) no PR carries a `Closes` line, so
    `discharge_filed` closes the filed issue itself, as `fr journal resolve` does."""
    from fr.commands import journal_cmd

    from tests.unit.test_debt_owed import OwnedGh

    _seeded_owed(repo)
    gh = OwnedGh()
    gh.add_issue(
        "acme/widgets", 7, labels={"fr:owed"}, body=f"Owed\n\n<!-- fr-owed:spec:{SLUG}#step1 -->"
    )
    monkeypatch.setattr(journal_cmd, "_discharge_travels", lambda root: False)
    monkeypatch.setattr(journal_cmd, "_make_gh_client", lambda: gh)

    res = _outcome("--step", "1", *flags, "--supersede")

    assert res.exit_code == 0, res.output
    closes = [kw for n, kw in gh.calls if n == "edit_issue_state"]
    assert [(c["number"], c["state"]) for c in closes] == [(7, "CLOSED")]
    assert gh.issues[("acme/widgets", 7)].state == "CLOSED"
    assert "closed acme/widgets#7" in res.output
    assert "Closes acme/widgets#7" not in res.output


def test_r7_an_unfiled_owed_step_is_resolved_and_prints_no_closes_line(repo: Path) -> None:
    _seeded_owed(repo, filed=None)

    res = _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede")

    assert res.exit_code == 0, res.output
    assert len(_fixed_resolutions(repo)) == 1
    assert _open_owed(repo) == []
    assert "Closes" not in res.output


@pytest.mark.parametrize(
    "flags", [["--ran", "--evidence", "it showed E"], ["--na", "--reason", "it does not apply"]]
)
def test_r7_the_resolution_body_is_the_outcomes_text(repo: Path, flags: list[str]) -> None:
    _seeded_owed(repo)

    res = _outcome("--step", "1", *flags, "--supersede")

    assert res.exit_code == 0, res.output
    (resolution,) = _fixed_resolutions(repo)
    assert resolution.body.strip() == flags[2]  # type: ignore[attr-defined]


def test_r7_a_second_ran_after_a_discharge_resolves_nothing_again(repo: Path) -> None:
    _seeded_owed(repo)
    assert _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede").exit_code == 0

    res = _outcome("--step", "1", "--ran", "--evidence", "F", "--supersede")

    assert res.exit_code == 0, res.output
    assert len(_fixed_resolutions(repo)) == 1
    assert "Closes" not in res.output


# --- review p4-r4: under quiet and stealth the artifact pin's walks are excluded too ----


def test_p4_r4_a_walk_the_artifact_pin_carries_does_not_discharge_a_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--artifact-pin <sha>` (with `--pr-head`) unions the walks the pin carries
    (`fr.ops.placement.pin_walks`, which reads every feature's fragments at the pin) into
    the head-free exclusion."""
    from fr.acceptance.model import Walk
    from fr.ops import placement

    root = _walk_repo(tmp_path)
    pin_walk = {"strategy": "live", "harness": "b", "model": "m", "outcome": "pass",
                "at": "2026-11-27T08:00:00Z", "evidence": "pin"}  # fmt: skip
    rows = [_w_row("r1", issues=["acme/gizmo#7"]),
            _w_row("r2", harnesses=["a", "b"], walks=[pin_walk]), _w_row("r3")]  # fmt: skip
    (root / W_FRAGMENT).write_text(_w_fragment(rows))
    _git(root, "commit", "-qam", "the artifact branch carries a walk on b")
    head = _git(root, "rev-parse", "HEAD~1").strip()  # the PR head: no walk
    seen: list[tuple[Path, str]] = []

    def pin_walks(at: Path, sha: str) -> dict[str, set[Walk]]:
        seen.append((at, sha))
        return {"r2": {Walk.model_validate(pin_walk)}}

    monkeypatch.setattr(placement, "pin_walks", pin_walks)
    res = _w(root, monkeypatch, "--step", "2", "--ran", "--evidence", "E", "--harness", "a",
             "--pr-head", head, "--artifact-pin", "f" * 40)  # fmt: skip

    assert res.exit_code == 0, res.output
    assert seen and seen[0][1] == "f" * 40
    assert _w_rows(root)["r2"].status == "walk-owed"  # type: ignore[attr-defined]
    assert "still owed: b" in res.output


def test_p4_r4_an_unreadable_artifact_pin_refuses_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _walk_repo(tmp_path)
    head = _git(root, "rev-parse", "HEAD").strip()
    before = _commits(root)
    # repo placement has no artifact pin: the real read refuses
    res = _w(root, monkeypatch, "--step", "2", "--ran", "--evidence", "E", "--pr-head", head,
             "--artifact-pin", "f" * 40)  # fmt: skip
    assert res.exit_code == 2, res.output
    assert _commits(root) == before
    res = _w(root, monkeypatch, "--step", "2", "--ran", "--evidence", "E",
             "--artifact-pin", "f" * 40)  # fmt: skip
    assert res.exit_code == 2, res.output
    assert "--pr-head" in res.output
    assert _commits(root) == before


def test_a_step_owed_again_after_its_filing_is_closed_by_one_discharge(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1819: owe, file, owe again, then discharge: the step is one debt, its filed issue is
    the one the discharge closes, and the earlier entry is never filed again."""
    from fr.commands import journal_cmd

    from tests.unit.fakes import FakeGhClient

    _owed_step(repo)  # owed, filed as acme/widgets#7
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=repo, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=True)

    again = _outcome("--step", "1", "--owed", "--why", "still needs main", "--supersede")

    assert again.exit_code == 0, again.output
    owed = [e.id for e in _entries(repo) if e.kind == "owed"]
    assert len(owed) == 2 and _open_owed(repo) == [owed[1]]
    gh = FakeGhClient()
    monkeypatch.setattr(journal_cmd, "_make_gh_client", lambda: gh)
    for eid, says in ((owed[0], f"superseded by {owed[1]}"), (owed[1], "already filed as")):
        filed = runner.invoke(
            app, ["journal", "file", "--scope", "spec", "--slug", SLUG, "--id", eid]
        )
        assert says in " ".join(filed.output.split()), filed.output
    assert gh.attempted_mutations == 0

    ran = _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede")

    assert ran.exit_code == 0, ran.output
    assert _open_owed(repo) == []
    assert "Closes acme/widgets#7" in ran.output


# --- the owed entry of a step is found by its key, whatever its id ------------------------


def _owe_by_key(root: Path) -> None:
    """An owed entry of step 1 whose id is its own, as a record may write it."""
    from fr.journal.model import JournalEntry, append_journal_entry, owed_body

    entry = JournalEntry(
        kind="owed",
        scope="spec",
        id="deploy-owed",
        created="2026-10-11T09:00:00+00:00",
        title="the deploy is owed",
        body=owed_body(what="deploy", why="needs main", how="x", key=f"spec:{SLUG}#step1"),
    )
    append_journal_entry(journal_path(root, "spec", SLUG), SLUG, entry)


def _owed_twice_by_key(repo: Path, latest: str) -> None:
    """Step 1 owed as `deploy-owed` and as `test-plan-step-1`, *latest* the second; the second
    one stands for the issue acme/widgets#7. Committed, with HEAD on a feature branch."""
    if latest == "test-plan-step-1":
        _owe_by_key(repo)
        _owed_step(repo)
    else:
        _owed_step(repo)
        _owe_by_key(repo)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=repo, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=True)


_RAN_OR_NA = pytest.mark.parametrize(
    "flags", [["--ran", "--evidence", "E"], ["--na", "--reason", "R"]], ids=["ran", "na"]
)


@_RAN_OR_NA
@pytest.mark.parametrize("latest", ["deploy-owed", "test-plan-step-1"])
def test_an_outcome_discharges_the_steps_latest_owed_entry_whatever_its_id(
    repo: Path, flags: list[str], latest: str
) -> None:
    _owed_twice_by_key(repo, latest)
    assert _open_owed(repo) == [latest]

    res = _outcome("--step", "1", *flags, "--supersede")

    assert res.exit_code == 0, res.output
    assert [e.resolves for e in _entries(repo) if e.state == "fixed"] == [latest]
    assert _open_owed(repo) == []
    assert res.output.count("Closes acme/widgets#7") == 1, res.output


@pytest.mark.parametrize("latest", ["deploy-owed", "test-plan-step-1"])
def test_the_issue_of_the_discharged_entry_is_closed_once_where_no_pr_carries_it(
    repo: Path, monkeypatch: pytest.MonkeyPatch, latest: str
) -> None:
    from fr.commands import journal_cmd

    from tests.unit.test_debt_owed import OwnedGh

    _owed_twice_by_key(repo, latest)
    gh = OwnedGh()
    gh.add_issue(
        "acme/widgets", 7, labels={"fr:owed"}, body=f"Owed\n\n<!-- fr-owed:spec:{SLUG}#step1 -->"
    )
    monkeypatch.setattr(journal_cmd, "_discharge_travels", lambda root: False)
    monkeypatch.setattr(journal_cmd, "_make_gh_client", lambda: gh)

    res = _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede")

    assert res.exit_code == 0, res.output
    closes = [kw for n, kw in gh.calls if n == "edit_issue_state"]
    assert [(c["number"], c["state"]) for c in closes] == [(7, "CLOSED")]


@_RAN_OR_NA
def test_an_outcome_of_a_step_with_no_open_owed_entry_discharges_none(
    repo: Path, flags: list[str]
) -> None:
    """The latest entry is discharged already; the one it superseded is not owed."""
    _owed_twice_by_key(repo, "deploy-owed")
    argv = ["journal", "resolve", "--scope", "spec", "--slug", SLUG, "--state", "fixed"]
    done = runner.invoke(app, [*argv, "--note", "deployed", "--id", "deploy-owed"])
    assert done.exit_code == 0, done.output

    res = _outcome("--step", "1", *flags, "--supersede")

    assert res.exit_code == 0, res.output
    assert [e.resolves for e in _entries(repo) if e.state == "fixed"] == ["deploy-owed"]
    assert "Closes" not in res.output


def test_a_step_owed_only_under_another_id_is_discharged_with_no_supersede(repo: Path) -> None:
    """No outcome of the step is recorded yet, so there is none to record over."""
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=False)
    _owe_by_key(repo)

    res = _outcome("--step", "1", "--ran", "--evidence", "E")

    assert res.exit_code == 0, res.output
    assert _open_owed(repo) == []


def test_an_owed_outcome_is_its_steps_whatever_name_its_key_holds(repo: Path) -> None:
    """A spec and its journal renamed by hand: the old key names a spec fr does not know."""
    _owed_step(repo)
    path = journal_path(repo, "spec", SLUG)
    path.write_text(path.read_text().replace(f"spec:{SLUG}#step1", "spec:its-old-name#step1"))
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=repo, check=True)
    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=True)

    again = _outcome("--step", "1", "--owed", "--why", "not yet", "--supersede")
    assert again.exit_code == 0, again.output
    assert len(_open_owed(repo)) == 1

    res = _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede")

    assert res.exit_code == 0, res.output
    assert _open_owed(repo) == []
    assert res.output.count("Closes acme/widgets#7") == 1, res.output


def test_the_issue_filed_under_a_steps_earlier_key_is_closed(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Owed and filed, the spec renamed, owed again: the issue's marker holds the earlier key."""
    from fr.commands import journal_cmd

    from tests.unit.test_debt_owed import OwnedGh

    _owed_step(repo)
    path = journal_path(repo, "spec", SLUG)
    path.write_text(path.read_text().replace(f"spec:{SLUG}#step1", "spec:its-old-name#step1"))
    gh = OwnedGh()
    marker = "<!-- fr-owed:spec:its-old-name#step1 -->"
    gh.add_issue("acme/widgets", 7, labels={"fr:owed"}, body=f"Owed\n\n{marker}")
    monkeypatch.setattr(journal_cmd, "_discharge_travels", lambda root: False)
    monkeypatch.setattr(journal_cmd, "_make_gh_client", lambda: gh)

    again = _outcome("--step", "1", "--owed", "--why", "not yet", "--supersede")
    assert again.exit_code == 0, again.output
    res = _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede")

    assert res.exit_code == 0, res.output
    closes = [kw for n, kw in gh.calls if n == "edit_issue_state"]
    assert [(c["number"], c["state"]) for c in closes] == [(7, "CLOSED")]


def test_an_owed_entry_keyed_by_a_name_the_spec_had_is_the_steps(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A conversion renames the spec and leaves the keys its journal holds."""
    from fr.artifacts.layout import TodayLayout

    subprocess.run(["git", "checkout", "-q", "-b", "feat/widget"], cwd=repo, check=False)
    _owe_by_key(repo)
    path = journal_path(repo, "spec", SLUG)
    path.write_text(path.read_text().replace(f"spec:{SLUG}#step1", "spec:its-old-name#step1"))
    monkeypatch.setattr(
        TodayLayout, "known_as", lambda self, kind, name: frozenset({name, "its-old-name"})
    )

    res = _outcome("--step", "1", "--ran", "--evidence", "E", "--supersede")

    assert res.exit_code == 0, res.output
    assert _open_owed(repo) == []
