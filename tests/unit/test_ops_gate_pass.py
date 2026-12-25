"""`fr gate pass --gate devops --run` (spec 2026-10-22-fr-ops R14): it folds only the
recorded evidence in the checkout, never probing live, and refuses while a plan op is
not DONE/N/A by that evidence or a step whose effective gate is devops has no outcome.
The forge is faked; every probe entry point is booby-trapped."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import gate_cmd
from fr.journal.model import JournalEntry, append_journal_entry, journal_path
from fr.ops.evidence import record_op
from fr.run.model import RunState, StepRecord, save_run_state
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.requirements_support import row, write_matrix

REPO = "derio-net/super-fr"
SPEC = f"{ARTIFACT_ROOT}/specs/2026-10-22-s-design.md"
PLAN = f"{ARTIFACT_ROOT}/plans/p"
OPS = """schema_version: 1
ops:
  - id: checked
    summary: has a check
    phase: pre-merge
    check: 'true'
  - id: by-hand
    summary: no check
    phase: post-merge
"""


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "r"
    (root / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (root / SPEC).write_text(
        "# S\n\n## Verification\n\nstrategy: none\ngate: developer\n\n## Test Plan\n\n"
        "- [devops] walk the stage\n- [tester] click the page\n"
    )
    write_matrix(root, [row(SPEC, rid="r1")])
    (root / PLAN).mkdir(parents=True)
    (root / PLAN / "ops.yaml").write_text(OPS)
    save_run_state(
        root,
        RunState(
            run="run-1",
            workflow="fr-goal@1",
            branch="feat/x",
            started="2026-10-22T00:00:00+00:00",
            cursor="deliver",
            steps={
                "brainstorm": StepRecord(state="done", emitted={"spec": SPEC}),
                "plan": StepRecord(state="done", emitted={"plan": PLAN}),
            },
        ),
    )
    _git(root, "init", "-q", "-b", "chore/ops-p")
    monkeypatch.chdir(root)
    # Import every module that binds a probe runner by name BEFORE patching: one first
    # imported while the patch is live would keep `_no_probe` for the rest of the worker.
    import fr.ops.apply
    import fr.ops.engine
    import fr.ops.helpers
    import fr.ops.identity  # noqa: F401

    for target in ("run_probe", "run_probe_full", "run_interactive"):
        monkeypatch.setattr(f"fr.ops.probe.{target}", _no_probe)
    monkeypatch.setattr("fr.ops.engine.run_probe", _no_probe)
    monkeypatch.setattr("fr.ops.engine.ShellRunner.__call__", _no_probe)
    return root


def _no_probe(*a: object, **k: object) -> Any:
    raise AssertionError("fr gate pass ran a probe")


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch) -> Any:
    def install(labels: list[str], head_ref: str = "feat/x") -> FakeGhClient:
        fake = FakeGhClient()
        fake.prs[(REPO, 5)] = {
            "state": "MERGED", "draft": False, "head_ref": head_ref, "base_ref": "main",
            "mergeable": "UNKNOWN", "title": "t", "body": "b", "labels": list(labels),
        }  # fmt: skip
        monkeypatch.setattr(gate_cmd, "client_for_target", lambda *a: fake)
        monkeypatch.setattr("fr._hosts.origin_slug", lambda root: None)
        return fake

    return install


def _pass(*args: str) -> Any:
    return CliRunner().invoke(
        app, ["gate", "pass", "--repo", REPO, "--pr", "5", "--notes", "ops done", *args]
    )


def _outcome(root: Path, n: int) -> None:
    slug = "2026-10-22-s"
    entry = JournalEntry(
        kind="discovery",
        scope="spec",
        id=f"test-plan-step-{n}",
        created="2026-10-22T10:00:00+00:00",
        title=f"step {n} ran",
        body="ran it",
    )
    append_journal_entry(journal_path(root, "spec", slug), slug, entry)


def _all_recorded(root: Path) -> None:
    record_op(root, "p", op="checked", result="done", phase="pre-merge")
    record_op(
        root, "p", op="by-hand", result="attested", phase="post-merge", attested_by="operator"
    )
    _outcome(root, 1)


def test_it_refuses_listing_every_open_op_and_unrecorded_devops_step(
    repo: Path, forge: Any
) -> None:
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 2, res.output
    assert "checked" in res.output and "by-hand" in res.output
    assert "never checked" in res.output
    assert "step 1" in res.output and "walk the stage" in res.output
    assert "step 2" not in res.output  # a [tester] step is the tester gate's


def test_recorded_open_and_apply_only_evidence_do_not_close_an_op(repo: Path, forge: Any) -> None:
    _all_recorded(repo)
    record_op(repo, "p", op="checked", result="open", phase="pre-merge", reason="key missing")
    record_op(
        repo, "p", op="by-hand", result="open", phase="post-merge",
        reason="applied; no check — attest it",
    )  # fmt: skip
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 2 and "key missing" in res.output and "by-hand" in res.output


def test_it_passes_once_everything_is_recorded(repo: Path, forge: Any) -> None:
    _all_recorded(repo)
    fake = forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1", "--yes")
    assert res.exit_code == 0, res.output
    assert any(c[0] == "edit_pr_labels" for c in fake.calls)


def test_without_run_it_matches_the_pr_head_ref_to_a_run_branch(repo: Path, forge: Any) -> None:
    forge(["gate:devops"])
    res = _pass("--gate", "devops")
    assert res.exit_code == 2 and "run-1" in res.output


def test_p3_r1_no_matching_run_refuses_naming_run(repo: Path, forge: Any) -> None:
    forge(["gate:devops"], head_ref="feat/elsewhere")
    res = _pass("--gate", "devops")
    assert res.exit_code == 2 and "--run" in res.output


def test_p3_r1_an_empty_head_ref_refuses(repo: Path, forge: Any) -> None:
    forge(["gate:devops"], head_ref="")
    res = _pass("--gate", "devops")
    assert res.exit_code == 2 and "--run" in res.output


def test_p3_r1_an_unreadable_cursor_is_a_refusal_not_no_run(repo: Path, forge: Any) -> None:
    (repo / f"{ARTIFACT_ROOT}/runs/broken.yaml").write_text("run: [\n")
    forge(["gate:devops"], head_ref="feat/elsewhere")
    res = _pass("--gate", "devops")
    assert res.exit_code == 2 and "broken.yaml" in res.output


def test_p3_r1_outside_a_checkout_refuses(
    repo: Path, forge: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "nowhere"
    outside.mkdir()
    monkeypatch.chdir(outside)
    forge(["gate:devops"], head_ref="feat/elsewhere")
    res = _pass("--gate", "devops")
    assert res.exit_code == 2 and "--run" in res.output


def test_p3_r1_no_run_evidence_passes_a_row_only_gate_and_says_so(repo: Path, forge: Any) -> None:
    fake = forge(["gate:devops"], head_ref="feat/elsewhere")
    res = _pass("--gate", "devops", "--no-run-evidence", "--yes")
    assert res.exit_code == 0, res.output
    comments = [str(c[1]) for c in fake.calls if c[0] == "comment_pr"]
    assert comments and "--no-run-evidence" in comments[0]


def test_p3_r1_no_run_evidence_is_refused_when_a_run_names_the_branch(
    repo: Path, forge: Any
) -> None:
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--no-run-evidence")
    assert res.exit_code == 2 and "run-1" in res.output


def test_p3_r4_an_owed_devops_step_does_not_close(repo: Path, forge: Any) -> None:
    from fr.journal.model import owed_body

    record_op(repo, "p", op="checked", result="done", phase="pre-merge")
    record_op(
        repo, "p", op="by-hand", result="attested", phase="post-merge", attested_by="operator"
    )
    slug = "2026-10-22-s"
    body = owed_body(what="walk the stage", why="later", how="x", key=f"spec:{slug}#step1")
    owed = JournalEntry(
        kind="owed", scope="spec", id="test-plan-step-1",
        created="2026-10-22T10:00:00+00:00", title="Test Plan step 1 owed", body=body,
    )  # fmt: skip
    append_journal_entry(journal_path(repo, "spec", slug), slug, owed)
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 2 and "step 1" in res.output and "owed" in res.output


def test_p3_r6_an_unreadable_section_is_a_refusal_not_a_traceback(repo: Path, forge: Any) -> None:
    _all_recorded(repo)
    text = (repo / SPEC).read_text().replace("gate: developer", "gate: developer\ngate: tester")
    (repo / SPEC).write_text(text)
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 2, res.output
    assert res.exception is None or isinstance(res.exception, SystemExit)


def test_p3_r7_an_archived_run_is_found(repo: Path, forge: Any) -> None:
    _all_recorded(repo)
    src = repo / f"{ARTIFACT_ROOT}/runs/run-1.yaml"
    dst = repo / f"{ARTIFACT_ROOT}/implemented/runs/run-1.yaml"
    dst.parent.mkdir(parents=True)
    src.rename(dst)
    forge(["gate:devops"])
    assert _pass("--gate", "devops", "--run", "run-1").exit_code == 0
    assert _pass("--gate", "devops").exit_code == 0


def test_an_unknown_run_is_refused(repo: Path, forge: Any) -> None:
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "nope")
    assert res.exit_code == 2 and "nope" in res.output


def test_the_tester_pass_refuses_naming_an_unrecorded_tester_step(repo: Path, forge: Any) -> None:
    """ops-gate-truth R11: `--gate tester` refuses on `gate_blockers` for the run."""
    forge(["gate:tester"])
    res = _pass("--gate", "tester", "--run", "run-1")
    assert res.exit_code == 2, res.output
    assert "step 2" in res.output and "click the page" in res.output


def _tester_row(root: Path, **extra: object) -> None:
    text = (
        (root / SPEC)
        .read_text()
        .replace("gate: developer\n", "gate: developer\n- r1: live — the tester walks it\n")
    )
    (root / SPEC).write_text(text)
    write_matrix(root, [{**row(SPEC, rid="r1", status="walk-owed"), **extra}])


def test_the_tester_pass_refuses_naming_an_unwalked_tester_row(repo: Path, forge: Any) -> None:
    _tester_row(repo)
    _outcome(repo, 2)
    forge(["gate:tester"])
    res = _pass("--gate", "tester", "--run", "run-1")
    assert res.exit_code == 2, res.output
    assert "row r1 (tester)" in res.output and "step 2" not in res.output


def test_the_tester_pass_passes_once_its_rows_and_steps_are_closed(repo: Path, forge: Any) -> None:
    walk = {"strategy": "live", "harness": "a", "model": "m", "outcome": "pass",
            "at": "2026-11-27T10:00:00Z", "evidence": "e"}  # fmt: skip
    _tester_row(repo, status="walked", walks=[walk])
    _outcome(repo, 2)
    forge(["gate:tester"])
    res = _pass("--gate", "tester", "--run", "run-1")
    assert res.exit_code == 0, res.output


def test_the_tester_pass_with_no_run_behaves_as_today(repo: Path, forge: Any) -> None:
    forge(["gate:tester"], head_ref="feat/other")
    res = _pass("--gate", "tester")
    assert res.exit_code == 0, res.output


def test_a_legacy_done_op_is_closed_by_its_status(repo: Path, forge: Any) -> None:
    (repo / PLAN / "ops.yaml").unlink()
    (repo / PLAN / "01.yaml").write_text(
        "phase: 1\ntitle: t\ntasks:\n  - id: P1.T1\n    title: t\n    steps:\n"
        "      - id: P1.T1.S1\n        text: |\n          x\n          ```yaml\n"
        "          # manual-operation\n          id: old\n          why_manual: ui\n"
        "          status: done\n          ```\n"
    )
    _outcome(repo, 1)
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 0, res.output


def test_a_near_miss_test_plan_heading_is_a_refusal_not_a_traceback(repo: Path, forge: Any) -> None:
    """super-fr#1315: a numbered `## 6. Test Plan` hides every devops step. `fr gate
    pass` must refuse naming the fix — never pass, never die in a traceback."""
    _all_recorded(repo)
    text = (repo / SPEC).read_text().replace("## Test Plan", "## 6. Test Plan (post-merge)")
    (repo / SPEC).write_text(text)
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 2, res.output
    assert res.exception is None or isinstance(res.exception, SystemExit)
    assert 'rename it to "## Test Plan"' in " ".join(res.output.split())


def test_l_errors_r6_an_unreadable_setting_is_a_refusal_not_a_traceback(
    repo: Path, forge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.settings import SettingsError

    forge(["gate:devops"])

    def broken(root: Path, feature: str) -> bool:
        raise SettingsError(".fr/settings.yaml: not a mapping")

    monkeypatch.setattr("fr.settings.disabled", broken)
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 2, res.output
    assert "its exit cannot be read" in res.output and "not a mapping" in res.output


_OLD_SHAPE = """run: {run}
workflow: fr-goal@1
branch: {branch}
started: '2026-09-09T00:00:00+00:00'
cursor: implement
steps:
  implement:
    state: running
    items:
      p1: done
"""


def _archived_old_cursor(root: Path, run: str, branch: str) -> Path:
    """A frozen archived cursor of a shape the live model no longer reads (a pre-v5
    `steps.<step>.items`), as `implemented/runs/2026-09-09-feat-issue-464.yaml` is."""
    path = root / f"{ARTIFACT_ROOT}/implemented/runs/{run}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_OLD_SHAPE.format(run=run, branch=branch))
    return path


def test_gh1869_an_archived_cursor_of_an_older_shape_does_not_block_a_run_less_pass(
    repo: Path, forge: Any
) -> None:
    """super-fr#1869: an archived cursor naming another branch is never parsed with the
    live model, so its older shape refuses nothing."""
    _all_recorded(repo)
    _archived_old_cursor(repo, "2026-09-09-feat-issue-464", "feat/issue-464")
    forge(["gate:devops"])
    res = _pass("--gate", "devops")
    assert res.exit_code == 0, res.output


def test_gh1869_an_unreadable_cursor_naming_the_head_ref_still_refuses(
    repo: Path, forge: Any
) -> None:
    """An archived cursor the live model cannot read that names the PR's head ref may be
    this PR's run: still a refusal, naming the file and `--run`."""
    _all_recorded(repo)
    _archived_old_cursor(repo, "old-x", "feat/x")
    forge(["gate:devops"])
    res = _pass("--gate", "devops")
    assert res.exit_code == 2, res.output
    assert "old-x.yaml" in res.output and "--run" in res.output


def test_gh1869_a_cursor_whose_branch_cannot_be_read_still_refuses(repo: Path, forge: Any) -> None:
    (repo / f"{ARTIFACT_ROOT}/runs/nobranch.yaml").write_text("run: nobranch\nbranch: [1]\n")
    forge(["gate:devops"], head_ref="feat/elsewhere")
    res = _pass("--gate", "devops")
    assert res.exit_code == 2 and "nobranch.yaml" in res.output


def test_gh1880_a_step_naming_an_undeclared_environment_is_a_refusal_not_a_traceback(
    repo: Path, forge: Any
) -> None:
    """super-fr#1880: `TestPlanInstanceError` from `gate_blockers` refuses (exit 2), as
    the driver's read already does, never a traceback."""
    _all_recorded(repo)
    text = (repo / SPEC).read_text().replace("- [devops] walk", "- [devops@prod] walk")
    (repo / SPEC).write_text(text)
    forge(["gate:devops"])
    res = _pass("--gate", "devops", "--run", "run-1")
    assert res.exit_code == 2, res.output
    assert res.exception is None or isinstance(res.exception, SystemExit)
    assert "'prod'" in res.output and "run-1" in res.output


@pytest.mark.parametrize(
    ("labels", "gate"),
    [
        (["gate:ops-post"], "ops-post"),
        (["gate:devops"], "ops-post"),  # a PR labelled before the split (R29b)
        (["gate:devops"], "devops"),  # the old name given by hand
    ],
)
def test_an_open_post_merge_op_holds_ops_post_under_either_name(
    repo: Path, forge: Any, labels: list[str], gate: str
) -> None:
    """Spec 2026-12-09-gates-and-queue R29a/R29b (review finding on phase 1): the gate's
    readers compare against `ops-post`, so an open op still holds it, whatever the label."""
    _outcome(repo, 1)
    record_op(repo, "p", op="checked", result="done", phase="pre-merge")
    fake = forge(labels)
    res = _pass("--gate", gate, "--run", "run-1", "--yes")
    assert res.exit_code == 2, res.output
    assert "op by-hand" in res.output and "op checked" not in res.output
    assert not any(c[0] == "edit_pr_labels" for c in fake.calls)


def test_ops_post_passes_an_old_label_once_closed_and_writes_the_new_name(
    repo: Path, forge: Any
) -> None:
    _all_recorded(repo)
    fake = forge(["gate:devops"])
    res = _pass("--gate", "ops-post", "--run", "run-1", "--yes")
    assert res.exit_code == 0, res.output
    edits = [c for c in fake.calls if c[0] == "edit_pr_labels"]
    assert edits and "gate:ops-post-passed" in repr(edits[-1])
    assert "devops" not in repr(edits[-1])
