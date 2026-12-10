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
BOOKKEEPING = "needs.classify.outputs.lane == 'bookkeeping'"
NOT_BOOKKEEPING = "needs.classify.outputs.lane != 'bookkeeping'"
NOT_REUSED = "needs.classify.outputs.lane != 'reused'"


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
    # A push to main (landed) and a same-repo pull request (its own PR, read live:
    # run-state-ci-cost R3, R17) read the forge; nothing else gets a token (lens review
    # l-security-r2). A fork PR's checkout runs the fork's own ci_lane.py, so it gets none
    # (l-security-r1): its reads fail and it does not defer.
    assert step["env"]["GH_TOKEN"] == (
        "${{ ((github.event_name == 'pull_request'"
        " && github.event.pull_request.head.repo.full_name == github.repository)"
        " || (github.event_name == 'push' && github.ref == 'refs/heads/main'))"
        " && github.token || '' }}"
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


# R5, R17, and run-state-ci-cost R13: the code jobs skip in the bookkeeping lane too.
@pytest.mark.parametrize(
    "job",
    sorted(
        set(JOBS)
        - {
            "classify",
            "ci-ok",
            "defer",
            "scoped-tests",
            "validate-artifacts",
            "artifact-tests",
            *SHARD_JOBS,
        }
    ),
)
def test_every_other_job_needs_classify_and_skips_in_the_landed_and_deferred_lanes(
    job: str,
) -> None:
    assert "classify" in _needs(job)
    both = f"{NOT_LANDED} && {NOT_DEFERRED}"
    code = f"{both} && {NOT_BOOKKEEPING} && {NOT_REUSED}"
    expected = {
        "change-fragment": f"github.event_name == 'pull_request' && {code}",
        "docs-check": f"{both} && {NOT_REUSED}",
        "site-build": f"{both} && {NOT_REUSED}",
    }
    assert JOBS[job]["if"] == expected.get(job, code)


def test_validate_artifacts_runs_in_every_lane_but_deferred_and_reused() -> None:
    job = JOBS["validate-artifacts"]
    assert _needs("validate-artifacts") == ["classify"]
    assert job["if"] == f"{NOT_DEFERRED} && {NOT_REUSED}"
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
        f" && {NOT_BOOKKEEPING} && {NOT_REUSED}"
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
# ci-ok's notice is a workflow command and needs no write scope (run-state-ci-cost R17).
@pytest.mark.parametrize("job", ["classify", "scoped-tests", "artifact-tests", "ci-ok"])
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
    assert NOT_DEFERRED in cond or cond in (FULL, LIGHT, BOOKKEEPING), f"{job}: {cond!r}"


# ── The bookkeeping lane (spec 2026-11-29-run-state-ci-cost R11-R13, R16) ──

# R13: every job that reads only the code tree, which equals the trusted run's.
SKIPPED_IN_BOOKKEEPING = (
    "lint",
    "typecheck",
    "plan",
    "collect",
    "test",
    "split-check",
    "coverage",
    "scoped-tests",
    "opencode-plugin-test",
    "version-sync",
    "change-fragment",
)


def _runs_in(job: str, lane: str, event: str = "pull_request") -> bool:
    """Evaluate a job's `if` for one lane and event: the conditions here use only `==`,
    `!=`, `&&` and `||` over the lane output and the event name."""
    cond = JOBS[job].get("if")
    if cond is None:
        return True
    expr = (
        cond.replace("needs.classify.outputs.lane", repr(lane))
        .replace("github.event_name", repr(event))
        .replace("&&", " and ")
        .replace("||", " or ")
    )
    return bool(eval(expr, {"__builtins__": {}}))  # noqa: S307 - our own workflow file


def test_artifact_tests_runs_the_reads_records_tests_in_the_bookkeeping_lane() -> None:
    job = JOBS["artifact-tests"]
    assert _needs("artifact-tests") == ["classify"]
    assert job["if"] == BOOKKEEPING
    # R13, R22 (amendment 2026-11-30): ten minutes, and a per-test limit inside them.
    assert job["timeout-minutes"] == 10
    assert job["permissions"] == {"contents": "read"}
    assert _checkout("artifact-tests")["with"]["persist-credentials"] is False
    runs = [s["run"] for s in job["steps"] if "run" in s and "pytest" in s["run"]]
    assert runs == [
        'uv run pytest -o addopts="--strict-markers" -m reads_records --no-cov -n 4 --timeout=120'
        " --fr-ended"
    ]


def test_every_ci_test_run_tests_the_side_of_s1s_gate_the_release_ships() -> None:
    """Every release from main is fr 9.2 or later, past S1's transition gate, but fr in a
    PR checkout is still 9.1: tests that ran green on every PR turned the release red at
    9.2.0-rc.1 for a day and a half. So every CI pytest that runs tests through this repo's
    conftest passes `--fr-ended` (tests/conftest.py `_s1_transition_side`), which runs them
    as fr 9.2 does. Collection runs no test, and a `--noconftest` run has no such option.
    The flag is redundant, never wrong, once fr itself is 9.2 (gh#1796 then removes it)."""
    missing = []
    for name, job in JOBS.items():
        for step in job.get("steps", []):
            run = " ".join(str(step.get("run", "")).split())
            if "pytest" not in run or "--collect-only" in run or "--noconftest" in run:
                continue
            if "--fr-ended" not in run:
                missing.append(f"{name}: {run[:90]}")
    assert missing == []


# R22: only artifact-tests passes a per-test limit; no other job, so no other session.
def test_no_other_job_passes_a_per_test_timeout() -> None:
    passing = {
        job
        for job, spec in JOBS.items()
        for step in spec.get("steps", [])
        if "--timeout" in str(step.get("run", ""))
    }
    assert passing == {"artifact-tests"}


# R23: the reused lane runs nothing but the classifier and ci-ok.
@pytest.mark.parametrize("event", ["pull_request", "push", "merge_group"])
def test_every_job_but_classify_and_ci_ok_skips_in_the_reused_lane(event: str) -> None:
    ran = {job for job in set(JOBS) - {"ci-ok"} if _runs_in(job, "reused", event)}
    assert ran == {"classify"}
    assert JOBS["ci-ok"]["if"] == "always()"


@pytest.mark.parametrize("job", SKIPPED_IN_BOOKKEEPING)
def test_the_code_jobs_skip_in_the_bookkeeping_lane(job: str) -> None:
    assert not _runs_in(job, "bookkeeping")
    assert NOT_BOOKKEEPING in JOBS[job]["if"] or JOBS[job]["if"] in (FULL, LIGHT)


@pytest.mark.parametrize(
    "job", ["validate-artifacts", "docs-check", "site-build", "artifact-tests"]
)
def test_the_artifact_jobs_run_in_the_bookkeeping_lane(job: str) -> None:
    assert _runs_in(job, "bookkeeping")


@pytest.mark.parametrize("lane", ["full", "light", "landed", "deferred"])
def test_artifact_tests_runs_in_no_other_lane(lane: str) -> None:
    for event in ("pull_request", "push", "merge_group"):
        assert not _runs_in("artifact-tests", lane, event)


# The other lanes keep their jobs: adding `bookkeeping` to a condition must not skip a
# job in a lane that ran it before.
@pytest.mark.parametrize(
    ("lane", "jobs"),
    [
        ("full", set(JOBS) - {"defer", "scoped-tests", "artifact-tests", "ci-ok"}),
        ("light", set(JOBS) - {"defer", "artifact-tests", "ci-ok", *SHARD_JOBS}),
        ("landed", {"classify", "validate-artifacts"}),
        ("deferred", {"classify", "defer"}),
    ],
)
def test_each_other_lane_runs_the_jobs_it_ran_before(lane: str, jobs: set[str]) -> None:
    ran = {job for job in set(JOBS) - {"ci-ok"} if _runs_in(job, lane)}
    assert ran == jobs


def test_ci_ok_needs_artifact_tests() -> None:
    assert "artifact-tests" in _needs("ci-ok")


# R12: ci-ok records `<lane> <tree>` on its own check run before the verdict.
def test_ci_ok_records_its_lane_before_the_verdict() -> None:
    ci_ok = JOBS["ci-ok"]
    # A `::notice` workflow command needs no token scope (R17, review p2-r2).
    assert ci_ok["permissions"] == {"contents": "read"}
    steps = ci_ok["steps"]
    record = [i for i, s in enumerate(steps) if "ci_lane.py record" in str(s.get("run", ""))]
    verdict = [i for i, s in enumerate(steps) if "ci_lane.py verdict" in str(s.get("run", ""))]
    assert len(record) == 1 and len(verdict) == 1
    assert record[0] < verdict[0]
    assert all("actions/checkout" in str(s.get("uses", "")) for s in steps[: record[0]])
    step = steps[record[0]]
    assert step["if"] == (
        "github.event_name == 'pull_request' && needs.classify.outputs.lane != 'deferred'"
    )
    assert step["run"] == 'python3 scripts/ci_lane.py record --lane "$LANE" --rev "$GITHUB_SHA"'
    assert step["env"]["LANE"] == "${{ needs.classify.outputs.lane }}"
    # The checkout is the merge commit the run tested (the default ref on pull_request).
    assert "ref" not in _checkout("ci-ok").get("with", {})


def test_classify_passes_the_head_ref_and_the_merge_sha_on_a_pull_request() -> None:
    step = next(s for s in JOBS["classify"]["steps"] if s.get("id") == "lane")
    run = step["run"]
    assert step["env"]["HEAD_REF"] == "${{ github.head_ref }}"
    # R11 (review p2-r1): the PR head sha is GitHub's, so its code tree binds the trust.
    assert step["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
    pr_branch = run[run.index('"$EVENT" = pull_request') :]
    assert (
        'ci_lane.py classify --base "$BASE_REF" --pr "$PR" --repo "$REPO"'
        ' --head-ref "$HEAD_REF" --merge-sha "$GITHUB_SHA" --head-sha "$HEAD_SHA"'
    ) in pr_branch
    # R16: only the pull_request branch reaches the deferred and bookkeeping code.
    assert run.count("classify") == 1 and run.count("--head-ref") == 1


# R17: no PR-run job but defer holds a write scope (review p2-r2).
def test_only_defer_holds_a_write_permission() -> None:
    writers = {
        job: {k: v for k, v in (spec.get("permissions") or {}).items() if v == "write"}
        for job, spec in JOBS.items()
    }
    assert {job: w for job, w in writers.items() if w} == {
        "defer": {"actions": "write"},
    }
