"""`fr.run.ci_evidence.verify_ci` — spec 2026-10-07-cloud-triage R22, §I steps 1-6.

Every test runs over a tmp repo whose `origin` is a bare repo at
`../derio-net/super-fr.git` (so `origin_slug` reads `derio-net/super-fr`, and
`git ls-remote` really answers) and a `FakeGhClient` serving check records read
from the CAPTURED fixtures (`tests/fixtures/github_rest/commit_checks/`) through
the real REST client. Where a state could not be captured (a failed, skipped or
cancelled gate on an otherwise green head, a gate that is itself
`in_progress`), the test derives it from the captured green records and says so.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.real_ghrestclient import RealGhRestClient
from fr.run.ci_evidence import (
    CI_PENDING_EXIT,
    WALK_LIMIT,
    CiEvidenceRefused,
    CiPending,
    load_gate_checks,
    verify_ci,
)
from fr.run.code_tree import code_tree

from tests.unit.config_paths import profiles_file
from tests.unit.fakes import FakeGhClient
from tests.unit.test_commit_checks import BASE, MomentGh, _sha

pytestmark = pytest.mark.own_artifacts

REPO = "derio-net/super-fr"
BRANCH = "feat/x"


def _captured(moment: str) -> list[dict[str, Any]]:
    """The records `commit_checks` reads from a captured moment."""
    return RealGhRestClient(run=MomentGh(moment)).commit_checks(REPO, _sha(moment))


def _with(moment: str, name: str, **fields: Any) -> list[dict[str, Any]]:
    """DERIVED from a captured moment: check *name*'s record with *fields* changed."""
    out = _captured(moment)
    for r in out:
        if r["name"] == name:
            r.update(fields)
    return out


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


def _world(
    tmp_path: Path, *, ci_yaml: str | None = "gate_checks: [ci-ok]\n", workflows: bool = True
) -> tuple[Path, FakeGhClient, str]:
    """A pushed branch with an open PR. Returns `(repo, client, head sha)`."""
    bare = tmp_path / "derio-net" / "super-fr.git"
    bare.parent.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    repo = tmp_path / "work"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", BRANCH)
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    _git(repo, "remote", "add", "origin", "../derio-net/super-fr.git")
    (repo / "src").mkdir()
    (repo / "src" / "x.py").write_text("x = 1\n")
    if workflows:
        (repo / ".github" / "workflows").mkdir(parents=True)
        (repo / ".github" / "workflows" / "ci.yml").write_text("on: pull_request\n")
    if ci_yaml is not None:
        (repo / ".fr").mkdir()
        (repo / ".fr" / "ci.yaml").write_text(ci_yaml)
    (repo / ARTIFACT_ROOT / "runs").mkdir(parents=True)
    (repo / ARTIFACT_ROOT / "runs" / "r1.yaml").write_text("run: r1\n")
    head = _commit(repo, "seed")
    _git(repo, "push", "-q", "origin", BRANCH)
    client = FakeGhClient()
    client.add_pr(REPO, 7, head_ref=BRANCH)
    client.commit_checks_by_sha[(REPO, head)] = _captured("green-head")
    return repo, client, head


def _forge_calls(client: FakeGhClient) -> list[str]:
    return [name for name, _ in client.calls]


# --- green -----------------------------------------------------------------


def test_a_green_gate_on_head_is_the_witness(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path)

    witness = verify_ci(repo, client)

    assert witness == f"ci:{head}+{BASE};tree={code_tree(repo)}"


def test_a_bookkeeping_commit_on_a_tested_sha_needs_no_new_run(tmp_path: Path) -> None:
    repo, client, tested = _world(tmp_path)
    (repo / ARTIFACT_ROOT / "runs" / "r1.yaml").write_text("run: r1\nstep: x\n")
    head = _commit(repo, "chore(fr): run r1 — resolve")
    _git(repo, "push", "-q", "origin", BRANCH)

    witness = verify_ci(repo, client)

    assert witness.startswith(f"ci:{tested}+{BASE};tree=")
    assert ("commit_checks", {"repo": REPO, "sha": head}) in client.calls


def test_a_code_commit_on_a_tested_sha_is_not_covered(tmp_path: Path) -> None:
    """The walk stops at the first commit whose code tree differs: the new head
    has no checks yet, so CI is still to report — pending, never the old run."""
    repo, client, _ = _world(tmp_path)
    (repo / "src" / "x.py").write_text("x = 2\n")
    _commit(repo, "code")
    _git(repo, "push", "-q", "origin", BRANCH)

    with pytest.raises(CiPending):
        verify_ci(repo, client)


def test_a_gate_re_run_green_after_a_failed_attempt_counts(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha[(REPO, head)] = _captured("rerun")

    witness = verify_ci(repo, client)

    # f1919d4's PR is merged, so GitHub names no base for its runs.
    assert witness.startswith(f"ci:{head}+unknown;tree=")


def test_a_failing_non_gate_check_is_ignored(tmp_path: Path) -> None:
    """DERIVED: the captured green head (`green-head/`) with `lint` failed."""
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha[(REPO, head)] = _with("green-head", "lint", conclusion="failure")

    assert verify_ci(repo, client).startswith(f"ci:{head}+")


# --- pending ---------------------------------------------------------------


def test_a_running_ci_with_no_gate_yet_is_pending(tmp_path: Path) -> None:
    """The captured mid-run head: shards in progress, `ci-ok` not yet created."""
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha[(REPO, head)] = _captured("pending")

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert head in str(exc.value) and "resolve again" in str(exc.value)
    assert CI_PENDING_EXIT == 75


def test_an_in_progress_gate_is_pending(tmp_path: Path) -> None:
    """DERIVED: the captured green head (`green-head/`) with `ci-ok` itself in progress."""
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha[(REPO, head)] = _with(
        "green-head", "ci-ok", status="in_progress", conclusion=""
    )

    with pytest.raises(CiPending):
        verify_ci(repo, client)


def test_a_head_with_no_checks_yet_is_pending(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha.pop((REPO, head))

    with pytest.raises(CiPending):
        verify_ci(repo, client)


# --- refused (exit 2) -----------------------------------------------------


@pytest.mark.parametrize("conclusion", ["failure", "timed_out", "skipped"])
def test_a_gate_that_did_not_succeed_is_refused_with_its_url(
    tmp_path: Path, conclusion: str
) -> None:
    """DERIVED: the captured green head (`green-head/`) with `ci-ok` concluded otherwise."""
    repo, client, head = _world(tmp_path)
    records = _with("green-head", "ci-ok", conclusion=conclusion)
    client.commit_checks_by_sha[(REPO, head)] = records
    url = next(r["url"] for r in records if r["name"] == "ci-ok")

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "ci-ok" in str(exc.value) and conclusion in str(exc.value) and url in str(exc.value)


def test_a_cancelled_gate_waits_while_a_run_is_still_going(tmp_path: Path) -> None:
    """Spec 2026-11-24-ci-economy R3: a cancelled gate run was superseded, so `deliver`
    waits (exit 75) while anything on the sha still runs. DERIVED from the captured
    green head: `ci-ok` cancelled, another check still in progress."""
    repo, client, head = _world(tmp_path)
    records = _with("green-head", "ci-ok", conclusion="cancelled")
    other = next(r for r in records if r["name"] != "ci-ok")
    other.update(status="in_progress", conclusion=None)
    client.commit_checks_by_sha[(REPO, head)] = records

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert "ci-ok" in str(exc.value)


def test_a_cancelled_gate_nothing_replaces_is_refused_naming_a_rerun(tmp_path: Path) -> None:
    """Review p1-r1: once nothing on the sha runs, no run will replace the cancelled gate,
    so `deliver` refuses, naming it and the re-run, rather than wait forever. DERIVED
    from the captured green head with `ci-ok` cancelled."""
    repo, client, head = _world(tmp_path)
    records = _with("green-head", "ci-ok", conclusion="cancelled")
    client.commit_checks_by_sha[(REPO, head)] = records
    url = next(r["url"] for r in records if r["name"] == "ci-ok")

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    words = str(exc.value)
    assert "ci-ok" in words and "cancelled" in words and "re-run" in words and url in words


def test_a_cancelled_gate_replaced_by_a_green_one_of_its_workflow_passes(
    tmp_path: Path,
) -> None:
    """Review #1647: a cancelled `ci-ok` beside a successful `ci-ok` of the same workflow
    on the sha (a client that does not keep only the latest run per workflow and name) is
    replaced, so the gate passes rather than waiting on nothing. DERIVED from the
    captured green head with a cancelled copy of `ci-ok` added."""
    repo, client, head = _world(tmp_path)
    records = _captured("green-head")
    gate = next(r for r in records if r["name"] == "ci-ok")
    records.insert(0, {**gate, "conclusion": "cancelled"})
    client.commit_checks_by_sha[(REPO, head)] = records

    assert verify_ci(repo, client).startswith(f"ci:{head}+")


def test_a_cancelled_gate_of_another_workflow_beside_a_green_one_is_refused(
    tmp_path: Path,
) -> None:
    """Review #1647: a same-named check of another workflow replaces nothing (as
    `queue_exec._unreplaced` reads it), and once nothing on the sha runs nothing will:
    the wait is bounded by a refusal naming the re-run, never pending forever. DERIVED
    from the captured green head with a cancelled `ci-ok` of another workflow added."""
    repo, client, head = _world(tmp_path)
    records = _captured("green-head")
    gate = next(r for r in records if r["name"] == "ci-ok")
    records.append({**gate, "workflow": "Other", "conclusion": "cancelled"})
    client.commit_checks_by_sha[(REPO, head)] = records

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "ci-ok" in str(exc.value) and "re-run" in str(exc.value)


def test_an_absent_gate_on_a_finished_head_is_refused(tmp_path: Path) -> None:
    """DERIVED: the captured green head (`green-head/`) without its `ci-ok` record."""
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha[(REPO, head)] = [
        r for r in _captured("green-head") if r["name"] != "ci-ok"
    ]

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "ci-ok" in str(exc.value) and "absent" in str(exc.value)


def test_an_unpushed_head_is_refused_naming_it(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path)
    (repo / "src" / "x.py").write_text("x = 2\n")
    head = _commit(repo, "code")

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert head[:12] in str(exc.value) and "push" in str(exc.value)
    assert "commit_checks" not in _forge_calls(client)


def test_a_dirty_code_path_is_refused_naming_it(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path)
    (repo / "src" / "x.py").write_text("x = 3\n")

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "src/x.py" in str(exc.value)
    assert client.calls == []


def test_no_open_pr_is_refused(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path)
    client.prs[(REPO, 7)]["state"] = "CLOSED"

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "no open pull request" in str(exc.value)


def test_a_conflicting_pr_is_refused(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path)
    client.prs[(REPO, 7)]["mergeable"] = "CONFLICTING"

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "conflict" in str(exc.value).lower()


def test_ci_none_is_refused_before_any_forge_call(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path, workflows=False)

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "none" in str(exc.value)
    assert client.calls == []


def test_a_non_github_forge_is_refused_before_any_forge_call(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path)
    (repo / ".devcontainer").mkdir()
    profiles_file(repo).write_text(
        "schema_version: 2\nforge: {type: gitlab, host: gitlab.example.com}\n"
    )
    _commit(repo, "gitlab")
    _git(repo, "push", "-q", "origin", BRANCH)

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "gitlab" in str(exc.value)
    assert client.calls == []


# --- the gate names --------------------------------------------------------


def test_the_gate_names_come_from_ci_yaml_at_head(tmp_path: Path) -> None:
    repo, _, _ = _world(tmp_path, ci_yaml="gate_checks: [ci-ok, lint]\n")
    (repo / ".fr" / "ci.yaml").write_text("gate_checks: [other]\n")  # uncommitted

    assert load_gate_checks(repo) == ["ci-ok", "lint"]


def test_without_ci_yaml_the_required_checks_are_the_gates(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path, ci_yaml=None)
    client.required_names[(REPO, "main")] = ["lint"]
    client.commit_checks_by_sha[(REPO, head)] = _with("green-head", "ci-ok", conclusion="failure")

    assert load_gate_checks(repo) is None
    assert verify_ci(repo, client).startswith(f"ci:{head}+")  # ci-ok is no gate here
    assert ("required_check_names", {"repo": REPO, "base": "main"}) in client.calls


def test_with_no_gates_declared_ci_is_refused_naming_both_ways(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path, ci_yaml=None)

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert ".fr/ci.yaml" in str(exc.value) and "required" in str(exc.value)


@pytest.mark.parametrize("text", ["gate_checks: []\n", "gate_checks: ci-ok\n", "- ci-ok\n"])
def test_a_malformed_ci_yaml_is_refused(tmp_path: Path, text: str) -> None:
    repo, _, _ = _world(tmp_path, ci_yaml=text)

    with pytest.raises(CiEvidenceRefused) as exc:
        load_gate_checks(repo)

    assert ".fr/ci.yaml" in str(exc.value)


def test_this_repo_declares_ci_ok_as_its_gate(own_config_root: Path) -> None:
    import yaml

    data = yaml.safe_load((own_config_root / ".fr" / "ci.yaml").read_text())

    # `tests: ci` (spec 2026-11-19-local-suite-cost R8): CI is this repo's suite
    # evidence, and `fast_tier` its own fast tier (fr ships none). `request_label` lifts
    # ci.yml's deferred lane (spec 2026-11-29-run-state-ci-cost R6).
    assert data == {
        "gate_checks": ["ci-ok"],
        "tests": "ci",
        "fast_tier": (
            "uv run pytest --fr-scope {base} --fr-scope-budget 120 --fr-scope-deadline 240 "
            "--fr-ended -n 4 -q --no-cov"
        ),
        "request_label": "ci:run",
    }


# --- p2-r1: without a file, the required NAMES, reported or not ------------


def test_required_gates_with_nothing_reported_are_pending(tmp_path: Path) -> None:
    """Right after a push no check exists yet: pending, never "no gates"."""
    repo, client, head = _world(tmp_path, ci_yaml=None)
    client.required_names[(REPO, "main")] = ["ci-ok"]
    client.commit_checks_by_sha.pop((REPO, head))

    with pytest.raises(CiPending):
        verify_ci(repo, client)


def test_a_partially_reported_required_set_is_pending(tmp_path: Path) -> None:
    """Captured mid-run head: `lint` reported green, `ci-ok` not created yet."""
    repo, client, head = _world(tmp_path, ci_yaml=None)
    client.required_names[(REPO, "main")] = ["lint", "ci-ok"]
    client.commit_checks_by_sha[(REPO, head)] = _captured("pending")

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert "ci-ok" in str(exc.value)


# --- p2-r2: the gate set is base ∪ HEAD ------------------------------------


def _base_declares(repo: Path, text: str) -> None:
    """Put *text* as `.fr/ci.yaml` on `origin/main` (pushed, then fetched)."""
    _git(repo, "checkout", "-q", "-b", "base-side")
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "ci.yaml").write_text(text)
    _commit(repo, "base gates")
    _git(repo, "push", "-q", "origin", "base-side:main")
    _git(repo, "checkout", "-q", BRANCH)
    _git(repo, "fetch", "-q", "origin")


def test_a_branch_cannot_drop_a_gate_its_base_declares(tmp_path: Path) -> None:
    """DERIVED: the captured green head (`green-head/`) with `ci-ok` failed. HEAD's file names
    only `lint`; the base's still names `ci-ok`, so the failure counts."""
    repo, client, head = _world(tmp_path, ci_yaml="gate_checks: [lint]\n")
    _base_declares(repo, "gate_checks: [ci-ok]\n")
    client.commit_checks_by_sha[(REPO, head)] = _with("green-head", "ci-ok", conclusion="failure")

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client)

    assert "ci-ok" in str(exc.value)


def test_a_base_file_alone_declares_the_gates(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path, ci_yaml=None)
    _base_declares(repo, "gate_checks: [ci-ok]\n")

    assert verify_ci(repo, client).startswith(f"ci:{head}+{BASE}")
    assert "required_check_names" not in _forge_calls(client)


# --- p2-r3: the witness's base ---------------------------------------------


def test_a_run_whose_pr_moved_on_witnesses_an_unknown_base(tmp_path: Path) -> None:
    """Captured `green/`: a green commit whose PR's head had already moved on
    when it was read, so no listed PR's head is the CI sha."""
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha[(REPO, head)] = _captured("green")

    assert verify_ci(repo, client).startswith(f"ci:{head}+unknown;tree=")


# --- p2-r4: a failed gate with a re-run in flight ---------------------------


def test_a_failed_gate_while_its_workflow_re_runs_is_pending(tmp_path: Path) -> None:
    """DERIVED: the captured green head (`green-head/`) with `ci-ok` failed and one CI shard
    back `in_progress` — a re-run whose new `ci-ok` does not exist yet."""
    repo, client, head = _world(tmp_path)
    records = _with("green-head", "ci-ok", conclusion="failure")
    shard = next(r for r in records if r["name"] == "test (py3.11, 1)")
    assert shard["workflow"] == "CI"
    shard.update(status="in_progress", conclusion="")
    client.commit_checks_by_sha[(REPO, head)] = records

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert shard["url"] in str(exc.value)


def test_a_failed_gate_while_another_workflow_runs_is_refused(tmp_path: Path) -> None:
    """DERIVED: as above, but the unfinished check is another workflow's."""
    repo, client, head = _world(tmp_path)
    records = _with("green-head", "ci-ok", conclusion="failure")
    other = next(r for r in records if r["workflow"] not in {"CI", ""})
    other.update(status="in_progress", conclusion="")
    client.commit_checks_by_sha[(REPO, head)] = records

    with pytest.raises(CiEvidenceRefused):
        verify_ci(repo, client)


# --- p2-r5: a walk no CI ever answered ---------------------------------------


def _committed_at(repo: Path) -> float:
    return float(_git(repo, "log", "-1", "--format=%ct", "HEAD"))


def test_no_check_on_a_fresh_head_is_pending(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha.pop((REPO, head))
    at = _committed_at(repo)

    with pytest.raises(CiPending):
        verify_ci(repo, client, now=lambda: at + 14 * 60)


def test_no_check_fifteen_minutes_on_is_refused(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha.pop((REPO, head))
    at = _committed_at(repo)

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, now=lambda: at + 15 * 60)

    assert f"no CI ran for {head[:12]}" in str(exc.value)


# --- p2-r6: a pending message says where to look -----------------------------


def test_pending_names_each_unfinished_checks_url(tmp_path: Path) -> None:
    """Captured mid-run head: every in-progress check's URL is in the message."""
    repo, client, head = _world(tmp_path)
    records = _captured("pending")
    client.commit_checks_by_sha[(REPO, head)] = records
    running = [r["url"] for r in records if r["status"] != "completed"]
    assert running

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert all(url in str(exc.value) for url in running)


def test_pending_with_nothing_reported_names_the_prs_checks_page(tmp_path: Path) -> None:
    repo, client, head = _world(tmp_path)
    client.commit_checks_by_sha.pop((REPO, head))

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert f"https://github.com/{REPO}/pull/7/checks" in str(exc.value)


# --- p2-r7: the open-PR lookup reads no files ---------------------------------


def test_the_open_pr_lookup_reads_no_files(tmp_path: Path) -> None:
    repo, client, _ = _world(tmp_path)

    verify_ci(repo, client)

    assert "list_prs_by_head" not in _forge_calls(client)
    assert ("open_pr_in_repo", {"repo": REPO, "branch": BRANCH}) in client.calls


# --- p2-r10: the walk's bounds -------------------------------------------------


def _bookkeeping(repo: Path, n: int) -> str:
    runs = repo / ARTIFACT_ROOT / "runs" / "r1.yaml"
    head = ""
    for i in range(n):
        runs.write_text(f"run: r1\nstep: {i}\n")
        head = _commit(repo, f"chore(fr): run r1 — {i}")
    _git(repo, "push", "-q", "origin", BRANCH)
    return head


def test_a_tested_sha_fifty_commits_back_is_the_last_one_walked(tmp_path: Path) -> None:
    repo, client, tested = _world(tmp_path)
    _bookkeeping(repo, WALK_LIMIT - 1)

    assert verify_ci(repo, client).startswith(f"ci:{tested}+")


def test_a_tested_sha_past_the_walk_limit_is_never_read(tmp_path: Path) -> None:
    repo, client, tested = _world(tmp_path)
    _bookkeeping(repo, WALK_LIMIT)

    with pytest.raises(CiPending):
        verify_ci(repo, client)

    read = [c["sha"] for name, c in client.calls if name == "commit_checks"]
    assert len(read) == WALK_LIMIT and tested not in read


def test_a_code_change_then_its_revert_breaks_the_walk_at_the_change(tmp_path: Path) -> None:
    """HEAD's tree equals the tested sha's again, but the walk stops at the
    commit between them: CI never tested the reverted history's head."""
    repo, client, tested = _world(tmp_path)
    (repo / "src" / "x.py").write_text("x = 2\n")
    _commit(repo, "code")
    (repo / "src" / "x.py").write_text("x = 1\n")
    _commit(repo, "revert code")
    _git(repo, "push", "-q", "origin", BRANCH)
    assert code_tree(repo, tested) == code_tree(repo)

    with pytest.raises(CiPending):
        verify_ci(repo, client)

    assert ("commit_checks", {"repo": REPO, "sha": tested}) not in client.calls


# --- batch-ci-evidence-truth R1-R4: a cancelled run's check is superseded ---


def _bookkept(tmp_path: Path, gate: dict[str, Any]) -> tuple[Path, FakeGhClient, str, str]:
    """A tested commit whose `ci-ok` is *gate* (DERIVED from the captured green head), then
    a bookkeeping commit on the same code tree as HEAD. Returns `(repo, client, tested, head)`."""
    repo, client, tested = _world(tmp_path)
    client.commit_checks_by_sha[(REPO, tested)] = _with("green-head", "ci-ok", **gate)
    (repo / ARTIFACT_ROOT / "runs" / "r1.yaml").write_text("run: r1\nstep: x\n")
    head = _commit(repo, "chore(fr): run r1 — resolve")
    _git(repo, "push", "-q", "origin", BRANCH)
    return repo, client, tested, head


_CANCELLED = {"conclusion": "failure", "run_conclusion": "cancelled"}


def test_head_still_running_holds_pending_over_a_cancelled_parent(tmp_path: Path) -> None:
    repo, client, _tested, head = _bookkept(tmp_path, _CANCELLED)
    shard = {**_captured("pending")[0], "status": "in_progress", "conclusion": ""}
    shard.update(name="shard-1")
    client.commit_checks_by_sha[(REPO, head)] = [shard]

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert head in str(exc.value) and "shard-1" in str(exc.value)


def test_head_without_checks_waits_while_fresh_over_a_cancelled_parent(tmp_path: Path) -> None:
    repo, client, _tested, _head = _bookkept(tmp_path, _CANCELLED)
    at = _committed_at(repo)

    with pytest.raises(CiPending):
        verify_ci(repo, client, now=lambda: at + 60)

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, now=lambda: at + 20 * 60)
    assert "ci-ok" in str(exc.value) and "cancelled" in str(exc.value)
    assert "re-run" in str(exc.value)


def test_a_gate_that_failed_in_a_failed_run_is_still_failed(tmp_path: Path) -> None:
    repo, client, _tested, _head = _bookkept(
        tmp_path, {"conclusion": "failure", "run_conclusion": "failure"}
    )

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, now=lambda: _committed_at(repo) + 60)

    assert "did not succeed" in str(exc.value)


def test_a_green_gate_in_a_cancelled_run_is_accepted(tmp_path: Path) -> None:
    repo, client, tested, _head = _bookkept(
        tmp_path, {"conclusion": "success", "run_conclusion": "cancelled"}
    )

    assert verify_ci(repo, client).startswith(f"ci:{tested}+")


def test_heads_own_green_gate_is_still_accepted(tmp_path: Path) -> None:
    repo, client, tested, head = _bookkept(tmp_path, _CANCELLED)
    client.commit_checks_by_sha[(REPO, head)] = _captured("green-head")

    assert verify_ci(repo, client).startswith(f"ci:{head}+")


def test_a_failed_gate_whose_run_is_still_going_is_pending(tmp_path: Path) -> None:
    """Review p1-r2: `ci-ok` (`if: always()`) reports `failure` before its run's own
    conclusion turns `cancelled`; while that run is not completed, wait."""
    repo, client, _tested, _head = _bookkept(
        tmp_path, {"conclusion": "failure", "run_conclusion": "", "run_status": "in_progress"}
    )

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    # Lens l-errors-r1: the message names the red gate and why it is waited on, never
    # "no check reported yet" over a gate that did report.
    message = str(exc.value)
    assert "no check reported yet" not in message
    assert "ci-ok failure (" in message
    assert "waiting for its run to conclude (a push may be cancelling it)" in message


def test_a_status_left_pending_on_head_does_not_hold_the_walk(tmp_path: Path) -> None:
    """Review p1-r3: only an unfinished check RUN stops the walk; a commit status an
    integration leaves pending for good is walked past to the parent's gate."""
    repo, client, tested, head = _bookkept(tmp_path, {"conclusion": "success"})
    client.commit_checks_by_sha[(REPO, head)] = [
        {
            "name": "third-party/scan",
            "workflow": "",
            "status": "pending",
            "conclusion": "",
            "url": "",
            "base_sha": "",
            "run_status": "",
            "run_conclusion": "",
        }
    ]

    assert verify_ci(repo, client).startswith(f"ci:{tested}+")


# --- the declared request label (spec 2026-11-29-run-state-ci-cost R6) --------------------


@pytest.mark.parametrize(
    ("body", "want"),
    [
        ('gate_checks: [ci-ok]\nrequest_label: "ci:run"\n', "ci:run"),
        ("gate_checks: [ci-ok]\nrequest_label: ' ci:run '\n", "ci:run"),
        ("gate_checks: [ci-ok]\n", None),
        ('gate_checks: [ci-ok]\nrequest_label: ""\n', None),
        ("gate_checks: [ci-ok]\nrequest_label: '  '\n", None),
        ("gate_checks: [ci-ok]\nrequest_label: 3\n", None),
        ("gate_checks: [ci-ok]\nrequest_label: [ci:run]\n", None),
        ("", None),
    ],
)
def test_the_request_label_is_read_at_head_under_repo(
    tmp_path: Path, body: str, want: str | None
) -> None:
    from fr.run.ci_evidence import declared_request_label

    from tests.unit.test_tests_mode import _with_ci_yaml

    assert declared_request_label(_with_ci_yaml(tmp_path, body)) == want


def test_no_ci_yaml_declares_no_request_label(tmp_path: Path) -> None:
    from fr.run.ci_evidence import declared_request_label

    from tests.unit.test_tests_mode import _with_ci_yaml

    assert declared_request_label(_with_ci_yaml(tmp_path, None)) is None


def test_quiet_reads_the_request_label_from_the_configuration_branch(tmp_path: Path) -> None:
    """gh#2016: under quiet the declaration is `fr-config`'s, the file `ci.yml` reads."""
    from fr.run.ci_evidence import declared_request_label

    from tests.unit.test_config_protection_executors import _quiet_with_config

    root = _quiet_with_config(tmp_path, {".fr/ci.yaml": 'request_label: "ci:run"\n'})
    assert declared_request_label(root) == "ci:run"


def test_stealth_ignores_the_request_label(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R6 under stealth: the space is a configuration branch (its `ref` is set), so the key
    is not read. The space is stubbed: only its placement and ref matter here."""
    from fr.config.space import ConfigSpace
    from fr.run import ci_evidence

    from tests.unit.test_tests_mode import _with_ci_yaml

    root = _with_ci_yaml(tmp_path, 'gate_checks: [ci-ok]\nrequest_label: "ci:run"\n')
    space = ConfigSpace(
        placement="stealth",
        dir=root / ".fr",
        checkout=root,
        product=root,
        ref="origin/main-config",
    )
    monkeypatch.setattr(ci_evidence, "config_space", lambda r: space)
    assert ci_evidence.declared_request_label(root) is None


def test_request_label_is_not_a_guarded_key() -> None:
    """A guarded key of an unprotected configuration branch is ignored. `request_label` is
    still read there, to name the label for a person: `fr.ci_request` guards the write."""
    from fr.run.ci_evidence import GUARDED_CI_KEYS

    assert "request_label" not in GUARDED_CI_KEYS


def test_a_branch_only_request_label_change_is_ignored(tmp_path: Path) -> None:
    """Security review of phase 3: fr writes the label itself, so it is read where the
    branch cannot change it, the default branch. A branch's own value waits for its merge."""
    from fr.run.ci_evidence import declared_request_label

    from tests.unit.test_tests_mode import _git as git
    from tests.unit.test_tests_mode import _with_ci_yaml

    root = _with_ci_yaml(tmp_path, 'gate_checks: [ci-ok]\nrequest_label: "ci:run"\n')
    git(root, "switch", "-q", "-c", "feat/x")
    (root / ".fr" / "ci.yaml").write_text("gate_checks: [ci-ok]\nrequest_label: approved-fr\n")
    git(root, "commit", "-qam", "branch-only label")
    assert declared_request_label(root) == "ci:run"

    (root / ".fr" / "ci.yaml").unlink()
    git(root, "commit", "-qam", "a branch that drops the file")
    assert declared_request_label(root) == "ci:run"


def test_a_label_only_the_branch_declares_is_not_declared(tmp_path: Path) -> None:
    from fr.run.ci_evidence import declared_request_label

    from tests.unit.test_tests_mode import _git as git
    from tests.unit.test_tests_mode import _with_ci_yaml

    root = _with_ci_yaml(tmp_path, "gate_checks: [ci-ok]\n")
    git(root, "switch", "-q", "-c", "feat/x")
    (root / ".fr" / "ci.yaml").write_text('gate_checks: [ci-ok]\nrequest_label: "ci:run"\n')
    git(root, "commit", "-qam", "declare it on the branch")
    assert declared_request_label(root) is None


def test_this_checkouts_request_label_parses_alike_in_fr_and_ci_lane(
    own_config_root: Path,
) -> None:
    """R6: `ci.yml` (through `scripts/ci_lane.py`) and fr parse the same line alike. fr reads
    it at the default branch, so the pin compares the two parsers over this repo's own file."""
    import sys

    from fr.run.ci_evidence import request_label_of

    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "scripts"))
    import ci_lane
    import yaml

    mine = request_label_of(yaml.safe_load((own_config_root / ".fr" / "ci.yaml").read_text()))
    assert mine == ci_lane.request_label(root) == "ci:run"


# --- a stranded cancelled gate requests CI first (run-state-ci-cost R9) ---------------------


def _stranded(tmp_path: Path, *, declared: bool = True) -> tuple[Path, FakeGhClient, str]:
    """DERIVED from the captured green head: `ci-ok` cancelled, nothing running (a deferred
    run). With *declared*, the default branch declares `request_label: "ci:run"`."""
    body = 'gate_checks: [ci-ok]\nrequest_label: "ci:run"\n' if declared else None
    repo, client, head = _world(tmp_path, **({"ci_yaml": body} if body else {}))
    _git(repo, "push", "-q", "origin", f"{BRANCH}:main")
    _git(repo, "fetch", "-q", "origin")
    _git(repo, "remote", "set-head", "origin", "main")
    client.commit_checks_by_sha[(REPO, head)] = _with("green-head", "ci-ok", conclusion="cancelled")
    return repo, client, head


class _Request:
    def __init__(self, report: Any = None, error: Exception | None = None) -> None:
        self.report, self.error, self.calls = report, error, []

    def __call__(self, repo_root: Path, pr: int, client: Any, *, sha: str | None = None) -> Any:
        self.calls.append((pr, sha))
        if self.error is not None:
            raise self.error
        return self.report


def test_a_stranded_gate_with_a_request_that_changed_something_is_pending(
    tmp_path: Path,
) -> None:
    from fr.ci_request import RequestReport

    repo, client, head = _stranded(tmp_path)
    request = _Request(RequestReport(label="added", rerun=37794967352))

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client, request=request)

    assert request.calls == [(7, head)]
    assert "requested CI on PR #7" in str(exc.value) and "37794967352" in str(exc.value)


@pytest.mark.parametrize("how", ["unchanged", "failed"])
def test_a_stranded_gate_whose_request_changed_nothing_names_the_label(
    tmp_path: Path, how: str
) -> None:
    from fr.ci_request import CiRequestError, RequestReport

    repo, client, _ = _stranded(tmp_path)
    request = (
        _Request(RequestReport(label="present"))
        if how == "unchanged"
        else _Request(error=CiRequestError("HTTP 502"))
    )

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=request)

    words = str(exc.value)
    assert "ci:run" in words and "fr pr request-ci" in words
    assert ("HTTP 502" in words) is (how == "failed")


def test_a_stranded_gate_with_no_request_label_refuses_as_before(tmp_path: Path) -> None:
    repo, client, head = _stranded(tmp_path, declared=False)
    request = _Request()

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=request)

    url = next(r["url"] for r in client.commit_checks_by_sha[(REPO, head)] if r["name"] == "ci-ok")
    assert str(exc.value) == (
        f"tests: ci — gate check(s) ci-ok on {head[:12]} were cancelled and no run replaced "
        f"them: re-run the workflow ({url}), then resolve again."
    )
    assert request.calls == []


def test_the_witness_requests_through_request_ci_by_default(tmp_path: Path) -> None:
    """No injected request: `fr.ci_request.request_ci` labels the PR and re-runs the run."""
    repo, client, head = _stranded(tmp_path)
    client.prs[(REPO, 7)]["head_oid"] = head

    with pytest.raises(CiPending):
        verify_ci(repo, client)

    assert client.pr_labels[(REPO, 7)] == {"ci:run"}
    assert ("rerun_workflow_run", {"repo": REPO, "run_id": 37794967352}) in client.calls


def test_a_stranded_gate_whose_request_only_added_the_label_refuses(tmp_path: Path) -> None:
    """Review p3-r2: a `labeled` event starts no run, so a label alone is not pending."""
    from fr.ci_request import RequestReport

    repo, client, _ = _stranded(tmp_path)

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=_Request(RequestReport(label="added")))

    words = str(exc.value)
    assert "label added" in words and "started no run" in words
    assert "fr pr request-ci" in words


def test_a_stranded_gate_on_a_branch_label_the_default_lacks_names_it(tmp_path: Path) -> None:
    """Review p3-r1: the default branch declares no label, the branch does: a re-run would
    defer again, so the witness requests nothing and says why."""
    repo, client, head = _stranded(tmp_path, declared=False)
    (repo / ".fr" / "ci.yaml").write_text('gate_checks: [ci-ok]\nrequest_label: "ci:run"\n')
    _commit(repo, "adopt the request label")
    _git(repo, "push", "-q", "origin", BRANCH)
    client.commit_checks_by_sha[(REPO, _git(repo, "rev-parse", "HEAD"))] = (
        client.commit_checks_by_sha[(REPO, head)]
    )
    request = _Request()

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=request)

    assert (
        "this branch's .fr/ci.yaml defers on `ci:run`, which the default branch does not "
        "declare: add `ci:run` to the PR by hand and run `fr pr request-ci`, ask the operator to "
        "mark the PR ready, or merge the default branch if it renamed the label" in str(exc.value)
    )
    assert request.calls == []


def test_a_mismatch_the_request_finds_is_a_refusal_naming_it(tmp_path: Path) -> None:
    from fr.ci_request import CiRequestMismatchError

    repo, client, _ = _stranded(tmp_path)
    request = _Request(error=CiRequestMismatchError("this branch's .fr/ci.yaml defers on `ci:go`"))

    with pytest.raises(CiEvidenceRefused, match="defers on `ci:go`"):
        verify_ci(repo, client, request=request)


# --- p3-absent-ci-ok-not-requested ----------------------------------------------------------

DEFERRED_RUN = 46358251278


def _deferred_head(tmp_path: Path, *, cancelled: bool = True) -> tuple[Path, FakeGhClient, str]:
    """The captured deferred head (commit 8a5d0c746: `classify` success, `defer` cancelled,
    no `ci-ok`) served on the fixture's head. Without *cancelled*, DERIVED: the same run
    finished and nothing was cancelled."""
    from tests.unit.test_commit_checks import MomentGh, _sha

    repo, client, head = _stranded(tmp_path)
    records = RealGhRestClient(run=MomentGh("deferred-head")).commit_checks(
        REPO, _sha("deferred-head")
    )
    if not cancelled:
        for r in records:
            if r["run_id"] == DEFERRED_RUN:
                r.update(run_conclusion="success")
                if r["name"] == "defer":
                    r.update(conclusion="success")
    client.commit_checks_by_sha[(REPO, head)] = records
    client.prs[(REPO, 7)]["head_oid"] = head
    return repo, client, head


def test_an_absent_gate_on_a_cancelled_deferred_run_requests_ci(tmp_path: Path) -> None:
    repo, client, head = _deferred_head(tmp_path)

    with pytest.raises(CiPending) as exc:
        verify_ci(repo, client)

    assert client.pr_labels[(REPO, 7)] == {"ci:run"}
    assert ("rerun_workflow_run", {"repo": REPO, "run_id": DEFERRED_RUN}) in client.calls
    assert str(DEFERRED_RUN) in str(exc.value)


def test_an_absent_gate_on_a_deferred_run_whose_request_started_nothing_names_the_label(
    tmp_path: Path,
) -> None:
    from fr.ci_request import RequestReport

    repo, client, head = _deferred_head(tmp_path)
    request = _Request(RequestReport(label="present"))

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=request)

    assert request.calls == [(7, head)]
    words = str(exc.value)
    assert "ci:run" in words and "fr pr request-ci" in words and "started no run" in words


def test_an_absent_gate_without_a_cancelled_ci_run_still_refuses_as_absent(
    tmp_path: Path,
) -> None:
    repo, client, head = _deferred_head(tmp_path, cancelled=False)
    request = _Request()

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=request)

    assert str(exc.value) == (
        f"tests: ci — gate check ci-ok absent on {head[:12]}: CI finished without reporting it."
    )
    assert request.calls == []


# --- lens review: a deferral fr cannot see, and one whose cancel failed ----------------------


def test_an_absent_gate_beside_a_cancelled_check_of_no_known_run_names_the_deferral(
    tmp_path: Path,
) -> None:
    """l-errors-r8: DERIVED from the captured deferred head with the run join missed (no
    event, no path): fr cannot prove a deferral, so it says it may be one."""
    repo, client, head = _deferred_head(tmp_path)
    for r in client.commit_checks_by_sha[(REPO, head)]:
        r.update(run_event="", run_path="", run_conclusion="")
    request = _Request()

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=request)

    assert "possibly a deferred draft: `fr pr request-ci`" in str(exc.value)
    assert request.calls == []


def test_a_deferred_run_whose_cancel_failed_names_the_deferral(tmp_path: Path) -> None:
    """l-errors-r5: DERIVED from the captured green head: `defer` failed, so `ci-ok` failed.
    The refusal names the deferral and the label, not only red CI."""
    repo, client, head = _stranded(tmp_path)
    records = _with("green-head", "ci-ok", conclusion="failure")
    gate = next(r for r in records if r["name"] == "ci-ok")
    records.append({**gate, "name": "defer", "conclusion": "failure", "url": ""})
    client.commit_checks_by_sha[(REPO, head)] = records

    with pytest.raises(CiEvidenceRefused) as exc:
        verify_ci(repo, client, request=_Request())

    words = str(exc.value)
    assert "a deferred run whose cancel failed" in words
    assert "`ci:run`" in words and "fr pr request-ci" in words
    assert f"gh run rerun {gate['run_id']}" in words
