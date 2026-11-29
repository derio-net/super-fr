"""`ci.yml`'s lanes, concurrency and landed skip (spec 2026-11-24-ci-economy R1, R2, R5-R7,
R15-R17), and its deferred lane (spec 2026-11-29-run-state-ci-cost R2, R4, R16, R17). The
decisions live in `scripts/ci_lane.py` (`test_ci_lane.py`, `test_ci_lane_deferred.py`); this
pins the workflow that calls it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

CI = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
WORKFLOW: dict[str, Any] = yaml.safe_load(CI.read_text("utf-8"))
JOBS: dict[str, Any] = WORKFLOW["jobs"]
SHARD_JOBS = ("plan", "collect", "test", "split-check", "coverage")
FULL = "needs.classify.outputs.lane == 'full'"
LIGHT = "needs.classify.outputs.lane == 'light'"
NOT_LANDED = "needs.classify.outputs.lane != 'landed'"
NOT_DEFERRED = "needs.classify.outputs.lane != 'deferred'"
DEFERRED = "needs.classify.outputs.lane == 'deferred'"


def _needs(job: str) -> list[str]:
    needs = JOBS[job].get("needs", [])
    return [needs] if isinstance(needs, str) else list(needs)


def _run_text(job: str) -> str:
    return "\n".join(str(s.get("run", "")) for s in JOBS[job]["steps"])


def _checkout(job: str) -> dict[str, Any]:
    return next(s for s in JOBS[job]["steps"] if "actions/checkout" in str(s.get("uses", "")))


# R1
def test_pull_request_runs_share_a_group_and_cancel_only_there() -> None:
    assert WORKFLOW["concurrency"] == {
        "group": (
            "${{ github.event_name == 'pull_request' && format('ci-pr-{0}', github.ref)"
            " || format('ci-{0}-{1}', github.event_name, github.run_id) }}"
        ),
        "cancel-in-progress": "${{ github.event_name == 'pull_request' }}",
    }


# R2, R17
def test_ci_ok_always_runs_and_asks_the_verdict() -> None:
    ci_ok = JOBS["ci-ok"]
    assert ci_ok["if"] == "always()"
    assert set(_needs("ci-ok")) == set(JOBS) - {"ci-ok"}
    assert {"classify", "scoped-tests"} <= set(_needs("ci-ok"))
    step = next(s for s in ci_ok["steps"] if "ci_lane.py verdict" in str(s.get("run", "")))
    assert step["env"]["LANE"] == "${{ needs.classify.outputs.lane }}"
    assert step["env"]["NEEDS"] == "${{ toJSON(needs) }}"
    assert step["env"]["TRUSTED_RUN"] == "${{ needs.classify.outputs.trusted_run }}"


# R5, R15
def test_classify_reads_full_history_with_read_only_permissions() -> None:
    classify = JOBS["classify"]
    assert _checkout("classify")["with"]["fetch-depth"] == 0
    assert classify["permissions"] == {
        "contents": "read",
        "actions": "read",
        "checks": "read",
        "pull-requests": "read",
    }
    assert classify["outputs"]["lane"] == "${{ steps.lane.outputs.lane }}"
    assert classify["outputs"]["trusted_run"] == "${{ steps.lane.outputs.trusted_run }}"
    assert "needs" not in classify and "if" not in classify


def test_classify_chooses_the_subcommand_by_event() -> None:
    step = next(s for s in JOBS["classify"]["steps"] if s.get("id") == "lane")
    run = step["run"]
    assert step["env"]["EVENT"] == "${{ github.event_name }}"
    assert step["env"]["REF"] == "${{ github.ref }}"
    # A push to main (landed) and a pull request (its own PR, read live: run-state-ci-cost
    # R3, R17) read the forge; nothing else gets a token (lens review l-security-r2).
    assert step["env"]["GH_TOKEN"] == (
        "${{ (github.event_name == 'pull_request' || (github.event_name == 'push'"
        " && github.ref == 'refs/heads/main')) && github.token || '' }}"
    )
    push_main = run.index('"$EVENT" = push') < run.index("ci_lane.py landed")
    assert push_main and "refs/heads/main" in run
    assert 'ci_lane.py landed --sha "$GITHUB_SHA" --run "$GITHUB_RUN_ID"' in run
    assert '"$EVENT" = pull_request' in run
    assert 'ci_lane.py classify --base "$BASE_REF" --pr "$PR" --repo "$REPO"' in run
    assert run.count("--pr") == 1  # only the pull_request branch names the PR
    assert step["env"]["PR"] == "${{ github.event.pull_request.number }}"
    assert step["env"]["BASE_REF"] == "${{ github.base_ref }}"
    # Any other event (a merge group, an fr-queue/** push) is full.
    assert 'echo "lane=full" >> "$GITHUB_OUTPUT"' in run


# R15, R16
@pytest.mark.parametrize("job", SHARD_JOBS)
def test_the_shard_jobs_run_only_in_the_full_lane(job: str) -> None:
    assert "classify" in _needs(job)
    assert JOBS[job]["if"] == FULL  # the whole expression: `<full> || true` must fail


def test_the_shard_jobs_keep_their_own_needs() -> None:
    assert set(_needs("test")) == {"classify", "plan"}
    assert set(_needs("split-check")) == {"classify", "test", "collect"}
    assert set(_needs("coverage")) == {"classify", "test"}


def test_scoped_tests_runs_the_fr_scope_tier_in_the_light_lane() -> None:
    job = JOBS["scoped-tests"]
    assert _needs("scoped-tests") == ["classify"]
    assert job["if"] == LIGHT
    assert _checkout("scoped-tests")["with"]["fetch-depth"] == 0
    step = next(s for s in job["steps"] if "--fr-scope" in str(s.get("run", "")))
    assert 'pytest --fr-scope "origin/$BASE_REF"' in step["run"]
    assert step["env"]["BASE_REF"] == "${{ github.base_ref }}"


# R5, R17
@pytest.mark.parametrize(
    "job",
    sorted(
        set(JOBS)
        - {"classify", "ci-ok", "defer", "scoped-tests", "validate-artifacts", *SHARD_JOBS}
    ),
)
def test_every_other_job_needs_classify_and_skips_in_the_landed_and_deferred_lanes(
    job: str,
) -> None:
    assert "classify" in _needs(job)
    both = f"{NOT_LANDED} && {NOT_DEFERRED}"
    expected = {"change-fragment": f"github.event_name == 'pull_request' && {both}"}
    assert JOBS[job]["if"] == expected.get(job, both)


def test_validate_artifacts_runs_in_every_lane_but_deferred() -> None:
    job = JOBS["validate-artifacts"]
    assert _needs("validate-artifacts") == ["classify"]
    assert job["if"] == NOT_DEFERRED
    strict = [s for s in job["steps"] if s.get("run") == "fr validate artifacts"]
    assert len(strict) == 1
    # Review p2-r1: the strict step must run on a push to main (the landed lane's guarantee,
    # R5) and the lenient one only on a pull request or a queue push.
    assert strict[0]["if"] == (
        "github.event_name != 'pull_request' && !startsWith(github.ref, 'refs/heads/fr-queue/')"
    )
    lenient = [
        s for s in job["steps"] if s.get("run") == "fr validate artifacts --allow-migratable"
    ]
    assert len(lenient) == 1
    assert lenient[0]["if"] == (
        "github.event_name == 'pull_request' || startsWith(github.ref, 'refs/heads/fr-queue/')"
    )


def test_classify_runs_on_the_runners_own_python() -> None:
    """Review p2-r3: every job waits on `classify`, so it installs nothing; the stdlib-only
    script runs on the runner's python3."""
    steps = JOBS["classify"]["steps"]
    assert not any("setup-uv" in str(s.get("uses", "")) for s in steps)
    script = next(s["run"] for s in steps if s.get("id") == "lane")
    assert "python3 scripts/ci_lane.py landed" in script
    assert "python3 scripts/ci_lane.py classify" in script
    assert "uv run" not in script


def test_change_fragment_keeps_its_own_condition() -> None:
    assert JOBS["change-fragment"]["if"] == (
        f"github.event_name == 'pull_request' && {NOT_LANDED} && {NOT_DEFERRED}"
    )


# R7
def test_split_check_saves_the_plan_on_main_as_before() -> None:
    saves = [s for s in JOBS["split-check"]["steps"] if "if" in s]
    assert [s["if"] for s in saves] == [
        "github.event_name == 'push' && github.ref == 'refs/heads/main'",
        "github.event_name == 'push' && github.ref == 'refs/heads/main'",
    ]
    assert saves[1]["with"]["key"] == "test-durations-${{ github.run_id }}"
    caches = [
        s
        for job in JOBS.values()
        for s in job["steps"]
        if "actions/cache/save" in str(s.get("uses", ""))
    ]
    assert caches == [saves[1]]


# Lens review l-security-r2: the jobs this feature added hold read-only tokens and keep
# no credential in the checkout that runs a pull request's code.
@pytest.mark.parametrize("job", ["classify", "scoped-tests", "ci-ok"])
def test_the_lane_jobs_keep_no_credential_in_their_checkout(job: str) -> None:
    assert _checkout(job)["with"]["persist-credentials"] is False
    assert JOBS[job]["permissions"].get("contents") == "read"
    assert set(JOBS[job]["permissions"].values()) == {"read"}


def test_ci_yml_default_token_is_read_only_contents() -> None:
    assert WORKFLOW.get("permissions") == {"contents": "read"}


def test_every_workflow_declares_workflow_level_permissions() -> None:
    for path in sorted(CI.parent.glob("*.yml")):
        doc = yaml.safe_load(path.read_text("utf-8"))
        assert "permissions" in doc, f"{path.name} has no workflow-level permissions"


# ── The deferred lane (spec 2026-11-29-run-state-ci-cost) ─────────────────


# R2: a label added for any other reason (gate:*, verification:*) starts no run.
def test_pull_request_names_its_types_and_not_labeled() -> None:
    on = WORKFLOW.get("on", WORKFLOW.get(True))
    assert on["pull_request"]["types"] == ["opened", "synchronize", "reopened", "ready_for_review"]


# R4, R17
def test_defer_cancels_its_own_run_and_runs_no_checked_out_code() -> None:
    job = JOBS["defer"]
    assert _needs("defer") == ["classify"]
    assert job["if"] == DEFERRED
    assert job["permissions"] == {"actions": "write"}
    assert job["timeout-minutes"] == 5
    assert not any("actions/checkout" in str(s.get("uses", "")) for s in job["steps"])
    runs = [s for s in job["steps"] if "run" in s]
    assert len(runs) == 1
    run = runs[0]["run"]
    assert "actions/runs/${{ github.run_id }}/force-cancel" in run
    assert "-X POST" in run
    assert "180" in run  # the poll is bounded at 3 minutes
    assert run.rstrip().endswith("exit 1")
    assert runs[0]["env"]["GH_TOKEN"] == "${{ github.token }}"


# R4: ci-ok waits on defer, so it has not started when the cancel arrives.
def test_ci_ok_needs_defer() -> None:
    assert "defer" in _needs("ci-ok")


# R4, R16: only classify, defer and ci-ok can run in the deferred lane.
@pytest.mark.parametrize("job", sorted(set(JOBS) - {"classify", "defer", "ci-ok"}))
def test_every_other_job_is_skipped_in_the_deferred_lane(job: str) -> None:
    cond = str(JOBS[job].get("if", ""))
    assert NOT_DEFERRED in cond or cond in (FULL, LIGHT), f"{job}: {cond!r}"


# R17: on a pull request run, no job but defer holds a write scope.
def test_no_job_but_defer_holds_a_write_permission() -> None:
    writers = sorted(
        job
        for job, spec in JOBS.items()
        if "write" in {str(v) for v in (spec.get("permissions") or {}).values()}
    )
    assert writers == ["defer"]
