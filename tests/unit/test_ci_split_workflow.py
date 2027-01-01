"""Pins the CI test layout of spec 2026-11-01-ci-speed §3.B/§3.C (R4-R7, R12).

`plan` picks ONE durations file per run, every shard splits by it,
`collect` + `split-check` prove the shards ran exactly the collected set. A queue
run seals the shards' timings and the landing stores them for the next plan
(spec 2026-12-batch-ci-reliability R1-R4). One leg, on the requires-python floor
(#1589).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
CI = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
JOBS: dict[str, Any] = CI["jobs"]


def _needs(job: str) -> list[str]:
    n = JOBS[job].get("needs", [])
    return [n] if isinstance(n, str) else list(n)


def _steps_text(job: str) -> str:
    return "\n".join(f"{s.get('uses', '')} {s.get('run', '')}" for s in JOBS[job]["steps"])


def _pytest_step(job: str) -> dict[str, Any]:
    steps = [s for s in JOBS[job]["steps"] if "uv run pytest" in str(s.get("run", ""))]
    assert len(steps) == 1, steps
    return steps[0]


QUEUE_OR_MAIN_PUSH = (
    "github.event_name == 'push' && (github.ref == 'refs/heads/main'"
    " || startsWith(github.ref, 'refs/heads/fr-queue/'))"
)
STORED = "timings/suite-timings.json"
KEY_PREFIX = "suite-timings-v1-"


def _uses(job: str, action: str) -> list[dict[str, Any]]:
    return [s for s in JOBS[job]["steps"] if action in str(s.get("uses", ""))]


def _running(job: str, text: str) -> dict[str, Any]:
    (step,) = [s for s in JOBS[job]["steps"] if text in str(s.get("run", ""))]
    return step


def test_plan_job_restores_the_stored_timings_chooses_and_uploads_one_artifact() -> None:
    """2026-12-batch-ci-reliability R4: one file per run, from the stored timings or the
    committed one, dated by its last commit, so the checkout has the whole history."""
    plan = JOBS["plan"]
    assert plan["timeout-minutes"] == 5
    (checkout,) = _uses("plan", "actions/checkout")
    assert checkout["with"]["fetch-depth"] == 0
    (restore,) = _uses("plan", "actions/cache/restore")
    assert restore["with"] == {
        "path": STORED,
        "key": f"{KEY_PREFIX}none",
        "restore-keys": KEY_PREFIX,
    }
    choose = _running("plan", "shard_timings.py choose")
    assert " ".join(choose["run"].split()) == (
        f"python3 scripts/shard_timings.py choose --stored {STORED}"
        " --committed .test_durations -o plan/durations-plan.json"
    )
    steps = plan["steps"]
    assert steps.index(restore) < steps.index(choose)
    (upload,) = _uses("plan", "upload-artifact")
    assert upload["with"]["name"] == "durations-plan"
    assert upload["with"]["path"] == "plan/durations-plan.json"


def test_test_job_splits_ten_ways_by_the_plans_file() -> None:
    test = JOBS["test"]
    assert "plan" in _needs("test")
    assert test["timeout-minutes"] == 20
    assert test["strategy"]["matrix"]["shard"] == list(range(1, 11))
    assert "python" not in test["strategy"]["matrix"]
    run = _pytest_step("test")["run"]
    for flag in (
        "--splits 10",
        "--splitting-algorithm least_duration",
        "--store-durations",
        "--clean-durations",
        "--durations-path shard-durations.json",
    ):
        assert flag in run, flag
    steps = test["steps"]
    cp = next(
        i
        for i, s in enumerate(steps)
        if "shard-durations.json" in str(s.get("run", ""))
        and "cp " in s["run"]
        and "durations-plan.json" in s["run"]
    )
    assert cp < steps.index(_pytest_step("test"))


def test_collect_job_collects_once_with_the_shards_addopts_and_no_split() -> None:
    collect = JOBS["collect"]
    assert collect["timeout-minutes"] == 10
    assert "strategy" not in collect
    upload = next(s for s in collect["steps"] if "upload-artifact" in str(s.get("uses", "")))
    assert upload["with"]["name"] == "collected"
    run = _pytest_step("collect")["run"]
    assert "--collect-only -q" in run
    assert '-o addopts="--strict-markers"' in run
    assert "--splits" not in run and "--cov" not in run


def test_no_job_reads_or_writes_the_old_cache_entries() -> None:
    """R4: `test-durations-*` holds no run, commit or time, so nothing reads it again."""
    assert "test-durations" not in yaml.safe_dump(JOBS)


def test_a_shard_uploads_its_timings_only_when_it_succeeded() -> None:
    """R1: a shard cut off by the time limit would upload its untouched copy of the plan."""
    (upload,) = [
        s
        for s in _uses("test", "upload-artifact")
        if str(s["with"]["name"]).startswith("durations-")
    ]
    assert upload["with"]["name"] == "durations-shard-${{ matrix.shard }}"
    assert upload["with"]["path"] == "shard-durations.json"
    assert upload["if"] == "success()"


def test_split_check_seals_and_publishes_only_queue_and_main_pushes_after_the_check() -> None:
    """R1: the sealed file is uploaded as `suite-timings`, kept 7 days, and only after the
    check passed (a step with no status function runs only when the steps before it did).
    R3: neither step can fail the job or outlast it. Step limits are whole minutes, so each
    has one, and the 5-minute job keeps 3 for checkout, downloads and the check."""
    sc = JOBS["split-check"]
    assert set(_needs("split-check")) == {"classify", "test", "collect"}  # ci-economy R15
    assert sc["timeout-minutes"] == 5
    steps = sc["steps"]
    check = _running("split-check", "split_check.py check")
    assert "if" not in check and "continue-on-error" not in check
    seal = _running("split-check", "shard_timings.py seal")
    assert " ".join(seal["run"].split()) == (
        "python3 scripts/shard_timings.py seal -o sealed/suite-timings.json"
        " shards/durations-shard-*/shard-durations.json"
    )
    (upload,) = _uses("split-check", "upload-artifact")
    assert upload["with"] == {
        "name": "suite-timings",
        "path": "sealed/suite-timings.json",
        "retention-days": 7,
    }
    for step in (seal, upload):
        assert step["if"] == QUEUE_OR_MAIN_PUSH
        assert "success()" not in step["if"] and "always()" not in step["if"]
        assert step["continue-on-error"] is True
        assert step["timeout-minutes"] == 1
    assert steps.index(check) < steps.index(seal) < steps.index(upload)
    assert [s for s in steps if "if" in s] == [seal, upload]
    assert sc["timeout-minutes"] - sum(s["timeout-minutes"] for s in (seal, upload)) >= 3


def test_split_check_stores_nothing_itself() -> None:
    """Storing lives in one job, `store-timings`, also for a full run on main."""
    text = yaml.safe_dump(JOBS["split-check"])
    assert "actions/cache" not in text and "shard_timings.py accept" not in text


STORE_IF = (
    "!cancelled() && (needs.classify.outputs.lane == 'landed'"
    " || (needs.classify.outputs.lane == 'full' && github.event_name == 'push'"
    " && github.ref == 'refs/heads/main' && needs.split-check.result == 'success'))"
)
TIMINGS_RUN = (
    "${{ needs.classify.outputs.lane == 'landed' && needs.classify.outputs.trusted_run"
    " || github.run_id }}"
)


def _store_steps() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    (restore,) = _uses("store-timings", "actions/cache/restore")
    accept = _running("store-timings", "shard_timings.py accept")
    (save,) = _uses("store-timings", "actions/cache/save")
    steps = JOBS["store-timings"]["steps"]
    assert steps.index(restore) < steps.index(accept) < steps.index(save)
    return restore, accept, save


def test_store_timings_runs_on_a_landing_and_a_full_main_push_with_read_scopes() -> None:
    """R2: the landing stores the trusted queue run's sealed timings in main's cache; a full
    run on main stores its own, once its split-check succeeded. A cancelled run starts it
    not at all."""
    job = JOBS["store-timings"]
    assert set(_needs("store-timings")) == {"classify", "split-check"}
    assert job["if"] == STORE_IF
    assert job["permissions"] == {"actions": "read", "contents": "read"}
    assert job["env"] == {"TIMINGS_RUN": TIMINGS_RUN}
    (checkout,) = _uses("store-timings", "actions/checkout")
    assert checkout["with"]["persist-credentials"] is False
    (download,) = _uses("store-timings", "download-artifact")
    assert download["with"] == {
        "name": "suite-timings",
        "path": "incoming",
        "run-id": "${{ env.TIMINGS_RUN }}",
        "github-token": "${{ github.token }}",
    }


LISTING = "cache-listing.json"


def test_store_timings_accepts_and_saves_only_while_the_stored_timings_are_known() -> None:
    """R3: the stored file restored, `accept` judging the sealed file against the run it
    must come from, and a save under the key `accept` printed, only then.

    The pinned restore logs a cache fault (a 5xx, a failed download or extraction) and ends
    in success with no key, exactly as a miss does, so its outcome cannot tell them apart.
    When it matched no key, the next step lists main's caches under the prefix; `accept`
    then stores only when that listing succeeded and lists none, and with a matched key only
    when its file is there (scripts/shard_timings.py `unknown_store`). A restore that failed
    or timed out outright starts no `accept` at all."""
    restore, accept, save = _store_steps()
    assert restore["id"] == "restore"
    assert restore["with"] == {
        "path": STORED,
        "key": f"{KEY_PREFIX}none",
        "restore-keys": KEY_PREFIX,
    }
    listing = _running("store-timings", "key=suite-timings-v1-&")
    steps = JOBS["store-timings"]["steps"]
    assert steps.index(restore) < steps.index(listing) < steps.index(accept)
    assert listing["if"] == "steps.restore.outputs.cache-matched-key == ''"
    assert listing["env"] == {"GH_TOKEN": "${{ github.token }}", "REPO": "${{ github.repository }}"}
    assert " ".join(listing["run"].split()) == (
        'gh api "repos/$REPO/actions/caches?key=suite-timings-v1-&ref=refs/heads/main&per_page=1"'
        f" > {LISTING}.tmp && mv {LISTING}.tmp {LISTING}"
    )
    assert accept["id"] == "accept"
    assert accept["if"] == "steps.restore.outcome == 'success'"
    assert " ".join(accept["run"].split()) == (
        "python3 scripts/shard_timings.py accept --incoming incoming/suite-timings.json"
        f' --stored {STORED} --matched-key "$MATCHED_KEY" --listing {LISTING}'
        f' --run "$TIMINGS_RUN" --sha "$GITHUB_SHA" -o {STORED}'
    )
    # Values reach the script through env, never interpolated into it.
    assert accept["env"] == {"MATCHED_KEY": "${{ steps.restore.outputs.cache-matched-key }}"}
    for step in (listing, accept):
        assert "${{" not in step["run"]
    assert save["with"] == {"path": STORED, "key": "${{ steps.accept.outputs.key }}"}
    assert save["if"] == "steps.accept.outputs.key != ''"


def test_every_step_of_store_timings_that_can_fail_continues() -> None:
    """R3: failing to store timings never turns a landing red. A step's own time limit
    is a failure `continue-on-error` covers; the job's would cancel it, so the steps'
    limits together stay below the job's."""
    job = JOBS["store-timings"]
    for step in job["steps"]:
        assert step["continue-on-error"] is True, step
        assert step["timeout-minutes"] <= 3, step
    assert job["timeout-minutes"] > sum(step["timeout-minutes"] for step in job["steps"])


def test_store_timings_says_stored_only_after_the_save_shows_in_mains_caches() -> None:
    """l-errors-r4: the pinned save swallows its errors, so a step after it lists the key in
    main's caches and says "stored" or warns "not stored"; values through env, the parsing in
    the tested script."""
    _, _, save = _store_steps()
    said = _running("store-timings", "shard_timings.py stored")
    steps = JOBS["store-timings"]["steps"]
    assert steps.index(save) + 1 == steps.index(said) == len(steps) - 1
    assert said["if"] == "steps.accept.outputs.key != ''"
    assert said["env"] == {
        "GH_TOKEN": "${{ github.token }}",
        "REPO": "${{ github.repository }}",
        "KEY": "${{ steps.accept.outputs.key }}",
    }
    assert "${{" not in said["run"]
    assert " ".join(said["run"].split()) == (
        'gh api "repos/$REPO/actions/caches?key=$KEY&ref=refs/heads/main&per_page=100"'
        " > saved-listing.json.tmp && mv saved-listing.json.tmp saved-listing.json;"
        ' python3 scripts/shard_timings.py stored --key "$KEY" --listing saved-listing.json'
    )


def test_the_stored_file_is_one_path_wherever_it_is_cached() -> None:
    """A cache is found only under the paths it was saved with."""
    paths = {
        s["with"]["path"]
        for job in JOBS.values()
        for s in job["steps"]
        if "actions/cache/" in str(s.get("uses", ""))
    }
    assert paths == {STORED}


def test_split_check_checks_the_one_leg() -> None:
    text = _steps_text("split-check")
    assert text.count("split_check.py check") == 1
    assert "--collected collected/collected.txt" in text
    assert "durations-shard-*" in text
    assert "collected-py" not in text and "py3" not in text


def test_ci_ok_needs_the_new_jobs() -> None:
    assert {"plan", "collect", "split-check", "store-timings"} <= set(_needs("ci-ok"))
