"""`scripts/ci_lane.py`: which lane a CI run takes, and whether `ci-ok` passes it
(spec 2026-11-24-ci-economy R5, R15, R17).

The fixture repos live under `tmp_path`; the forge payloads are captures
(`tests/fixtures/ci_lane/README.md`). Nothing here reads this checkout's git state.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import ci_lane  # noqa: E402

# ── Task 1: lane_for and classify (R15) ───────────────────────────────────


@pytest.mark.parametrize(
    "paths",
    [
        ["docs/x.md"],
        [".changes/a.yaml"],
        ["README.md"],
        [".test_durations"],
        [f"{ARTIFACT_ROOT}/runs/r.yaml", "AGENTS.md", ".changes/b.yaml"],
    ],
)
def test_a_change_with_nothing_installable_tested_or_in_ci_is_light(paths: list[str]) -> None:
    assert ci_lane.lane_for(paths) == "light"


@pytest.mark.parametrize(
    "paths",
    [
        ["packages/fr/src/fr/x.py"],
        ["scripts/x.py"],
        ["plugins/super-fr/skills/a/SKILL.md"],
        ["tests/unit/test_x.py"],
        [".github/workflows/ci.yml"],
        ["docs/x.md", "packages/fr/src/fr/x.py"],
        ["docs/x.md", "tests/conftest.py"],
        [],
    ],
)
def test_an_installable_tested_or_ci_path_or_no_path_is_full(paths: list[str]) -> None:
    assert ci_lane.lane_for(paths) == "full"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _write_commit(repo: Path, rel: str, message: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(message + "\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return tmp_path


def _pr_checkout(tmp: Path, pr_path: str, *, base_moves: str | None = None) -> Path:
    """A clone checked out the way `pull_request` checks out: HEAD is a merge commit
    whose first parent is the base tip and second parent the PR head."""
    origin = tmp / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    _write_commit(origin, "packages/fr/src/fr/x.py", "base")
    _git(origin, "checkout", "-q", "-b", "feat/x")
    _write_commit(origin, pr_path, "pr change")
    _git(origin, "checkout", "-q", "main")
    if base_moves:
        _write_commit(origin, base_moves, "base moves")
    clone = tmp / "clone"
    _git(tmp, "clone", "-q", str(origin), str(clone))
    _git(clone, "fetch", "-q", "origin", "feat/x")
    _git(clone, "merge", "-q", "--no-ff", "-m", "merge", "FETCH_HEAD")
    return clone


def _outputs(path: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if line)


def test_classify_reads_a_docs_only_pull_request_as_light(isolated_git: Path) -> None:
    clone = _pr_checkout(isolated_git, "docs/guide.md")
    out = isolated_git / "github_output"
    code = ci_lane.main(["classify", "--base", "main"], cwd=clone, env={"GITHUB_OUTPUT": str(out)})
    assert code == 0
    assert _outputs(out) == {"lane": "light"}


def test_classify_diffs_against_the_merge_base_not_the_moved_base_tip(isolated_git: Path) -> None:
    # The base moved an installable path after the PR branched: that is not the PR's change.
    clone = _pr_checkout(isolated_git, "docs/guide.md", base_moves="scripts/y.py")
    out = isolated_git / "github_output"
    ci_lane.main(["classify", "--base", "main"], cwd=clone, env={"GITHUB_OUTPUT": str(out)})
    assert _outputs(out) == {"lane": "light"}


def test_classify_reads_an_installable_pull_request_as_full(isolated_git: Path) -> None:
    clone = _pr_checkout(isolated_git, "packages/fr/src/fr/y.py")
    out = isolated_git / "github_output"
    ci_lane.main(["classify", "--base", "main"], cwd=clone, env={"GITHUB_OUTPUT": str(out)})
    assert _outputs(out) == {"lane": "full"}


def test_classify_reads_a_single_parent_head_against_the_merge_base(isolated_git: Path) -> None:
    clone = _pr_checkout(isolated_git, "docs/guide.md")
    _git(clone, "reset", "-q", "--hard", "HEAD^2")
    out = isolated_git / "github_output"
    ci_lane.main(["classify", "--base", "main"], cwd=clone, env={"GITHUB_OUTPUT": str(out)})
    assert _outputs(out) == {"lane": "light"}


def test_classify_is_full_when_git_cannot_read_the_diff(isolated_git: Path) -> None:
    clone = _pr_checkout(isolated_git, "docs/guide.md")
    out = isolated_git / "github_output"
    code = ci_lane.main(
        ["classify", "--base", "no-such-branch"], cwd=clone, env={"GITHUB_OUTPUT": str(out)}
    )
    assert code == 0
    assert _outputs(out) == {"lane": "full"}


def test_classify_is_full_outside_a_git_repo(isolated_git: Path) -> None:
    out = isolated_git / "github_output"
    ci_lane.main(["classify", "--base", "main"], cwd=isolated_git, env={"GITHUB_OUTPUT": str(out)})
    assert _outputs(out) == {"lane": "full"}


# ── Task 2: landed (R5) ───────────────────────────────────────────────────

FIXTURES = REPO / "tests" / "fixtures" / "ci_lane"
SHA = "d52f788b0821c2350c9736e5429bc7eca3e07cdd"
THIS_RUN = 99999999999


def _main_push_runs() -> dict:
    return json.loads((FIXTURES / "runs_main_push.json").read_text())


def _captured_ci_run(**changes: object) -> dict:
    runs = _main_push_runs()["workflow_runs"]
    run = next(r for r in runs if r["path"] == ".github/workflows/ci.yml")
    return {**run, **changes}


def _payload(*runs: dict) -> dict:
    return {"total_count": len(runs), "workflow_runs": list(runs)}


def test_a_successful_ci_push_run_on_an_fr_queue_branch_is_trusted() -> None:
    queue_run = _captured_ci_run(head_branch="fr-queue/s/slot-1", id=45430000001)
    payload = _payload(*_main_push_runs()["workflow_runs"], queue_run)
    assert ci_lane.landed_run(payload, THIS_RUN, SHA) == 45430000001


@pytest.mark.parametrize(
    "run",
    [
        pytest.param(
            json.loads((FIXTURES / "run_pull_request.json").read_text())
            | {"head_branch": "fr-queue/s/slot-1"},
            id="a pull_request run",
        ),
        pytest.param(_captured_ci_run(), id="the main push run"),
        pytest.param(
            _captured_ci_run(head_branch="fr-queue/s/slot-1", path=".github/workflows/release.yml"),
            id="another workflow's path",
        ),
        pytest.param(
            _captured_ci_run(head_branch="fr-queue/s/slot-1", conclusion="failure"), id="a failure"
        ),
        pytest.param(
            _captured_ci_run(
                head_branch="fr-queue/s/slot-1", conclusion=None, status="in_progress"
            ),
            id="still running",
        ),
        pytest.param(
            _captured_ci_run(head_branch="fr-queue/s/slot-1", id=THIS_RUN), id="this run itself"
        ),
        pytest.param(
            _captured_ci_run(head_branch="feat/fr-queue/x"), id="fr-queue/ not at the start"
        ),
        *(
            pytest.param(
                _captured_ci_run(head_branch="fr-queue/s/slot-1", conclusion=c), id=f"a {c} run"
            )
            for c in ("cancelled", "skipped", "neutral", "timed_out")
        ),
        pytest.param(
            _captured_ci_run(head_branch="fr-queue/s/slot-1", head_sha="0" * 40),
            id="another sha than the one asked about",
        ),
    ],
)
def test_no_other_run_is_trusted(run: dict) -> None:
    assert ci_lane.landed_run(_payload(run), THIS_RUN, SHA) is None


@pytest.mark.parametrize("payload", [{}, [], "x", {"workflow_runs": "x"}, {"workflow_runs": [1]}])
def test_a_payload_of_the_wrong_shape_trusts_nothing(payload: object) -> None:
    assert ci_lane.landed_run(payload, THIS_RUN, SHA) is None


class _Gh:
    def __init__(self, stdout: str = "", returncode: int = 0, raises: bool = False) -> None:
        self.stdout, self.returncode, self.raises = stdout, returncode, raises
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        self.calls.append(argv)
        if self.raises:
            raise FileNotFoundError("gh")
        return subprocess.CompletedProcess(argv, self.returncode, self.stdout, "err")


def _landed(tmp_path: Path, gh: _Gh) -> dict[str, str]:
    out = tmp_path / "github_output"
    out.touch()
    code = ci_lane.main(
        ["landed", "--sha", SHA, "--run", str(THIS_RUN), "--repo", "derio-net/super-fr"],
        env={"GITHUB_OUTPUT": str(out)},
        runner=gh,
    )
    assert code == 0
    return _outputs(out)


def test_landed_names_the_trusted_run(tmp_path: Path) -> None:
    queue_run = _captured_ci_run(head_branch="fr-queue/s/slot-1", id=45430000001)
    gh = _Gh(json.dumps(_payload(queue_run)))
    assert _landed(tmp_path, gh) == {"lane": "landed", "trusted_run": "45430000001"}
    assert gh.calls == [
        [
            "gh",
            "api",
            f"repos/derio-net/super-fr/actions/runs?head_sha={SHA}&event=push&per_page=100",
        ]
    ]


def test_landed_is_full_when_no_run_qualifies(tmp_path: Path) -> None:
    assert _landed(tmp_path, _Gh(json.dumps(_main_push_runs()))) == {"lane": "full"}


@pytest.mark.parametrize(
    "gh",
    [_Gh("", returncode=1), _Gh("not json"), _Gh(raises=True)],
    ids=["gh fails", "non-JSON", "no gh"],
)
def test_landed_is_full_when_the_forge_cannot_be_read(
    tmp_path: Path, gh: _Gh, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _landed(tmp_path, gh) == {"lane": "full"}
    # The job log says why (lens review l-errors-r1): a degraded lookup is not a choice.
    assert "taking the full lane" in capsys.readouterr().err


def test_classify_says_why_when_git_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ci_lane.pull_request_lane("main", cwd=tmp_path) == "full"  # not a repository
    assert "taking the full lane" in capsys.readouterr().err


# ── Task 3: verdict (R17) ─────────────────────────────────────────────────

JOBS = (
    "classify",
    "defer",
    "lint",
    "typecheck",
    "plan",
    "collect",
    "test",
    "split-check",
    "coverage",
    "scoped-tests",
    "validate-artifacts",
    "opencode-plugin-test",
    "version-sync",
    "change-fragment",
    "docs-check",
    "site-build",
    "store-timings",
)
SHARDS = ("plan", "collect", "test", "split-check", "coverage")


def _needs(default: str, **results: str) -> dict[str, dict[str, object]]:
    out: dict[str, dict[str, object]] = {}
    for job in JOBS:
        result = results.get(job.replace("-", "_"), default)
        out[job] = {"result": result, "outputs": {}}
    return out


# `store-timings` runs in the landed lane and on a full push to main (2026-12-batch-ci-
# reliability R2, R3); a pull request's full run has it skipped.
def _full(**results: str) -> dict[str, dict[str, object]]:
    skipped = {"defer": "skipped", "scoped_tests": "skipped", "store_timings": "skipped"}
    return _needs("success", **{**skipped, **results})


def _light(**results: str) -> dict[str, dict[str, object]]:
    shards = {job.replace("-", "_"): "skipped" for job in SHARDS}
    skipped = {"defer": "skipped", "store_timings": "skipped"}
    return _needs("success", **{**skipped, **shards, **results})


def test_the_verdict_fixtures_name_exactly_ci_oks_needs() -> None:
    # The verdict tests build `needs` from JOBS; a job ci.yml adds to ci-ok's needs that
    # JOBS lacks is a shape no verdict test exercises (the `defer` drift, p1-r1).
    import yaml

    workflow = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
    assert set(workflow["jobs"]["ci-ok"]["needs"]) == set(JOBS)


def test_the_light_lane_passes_with_defer_skipped() -> None:
    # `defer` runs only on the deferred lane, so it is skipped on every light run.
    ok, reason = ci_lane.verdict("light", _light())
    assert ok, reason


def _landed_needs(**results: str) -> dict[str, dict[str, object]]:
    ran = {"classify": "success", "validate_artifacts": "success", "store_timings": "success"}
    return _needs("skipped", **{**ran, **results})


@pytest.mark.parametrize(
    ("lane", "needs"),
    [
        ("full", _full()),
        ("full", _full(change_fragment="skipped")),  # skipped by its own condition off a PR
        ("full", _full(scoped_tests="success")),
        ("light", _light()),
        ("landed", _landed_needs()),
    ],
)
def test_a_lane_whose_jobs_did_what_it_asks_passes(lane: str, needs: dict) -> None:
    ok, _ = ci_lane.verdict(lane, needs)
    assert ok


@pytest.mark.parametrize("bad", ["failure", "cancelled"])
@pytest.mark.parametrize("lane", ["full", "light", "landed"])
@pytest.mark.parametrize("job", ["lint", "validate-artifacts", "classify"])
def test_a_failed_or_cancelled_job_fails_every_lane(lane: str, job: str, bad: str) -> None:
    needs = {"full": _full, "light": _light, "landed": _landed_needs}[lane]()
    needs[job]["result"] = bad
    ok, reason = ci_lane.verdict(lane, needs)
    assert not ok
    assert job in reason


@pytest.mark.parametrize("bad", ["skipped", "failure", "cancelled"])
@pytest.mark.parametrize("job", ["collect", "test", "split-check", "coverage"])
def test_full_needs_the_shards_to_have_run(job: str, bad: str) -> None:
    needs = _full()
    needs[job]["result"] = bad
    ok, reason = ci_lane.verdict("full", needs)
    assert not ok
    assert job in reason


@pytest.mark.parametrize("bad", ["skipped", "failure", "cancelled"])
def test_light_needs_the_scoped_tests_to_have_run(bad: str) -> None:
    ok, reason = ci_lane.verdict("light", _light(scoped_tests=bad))
    assert not ok
    assert "scoped-tests" in reason


@pytest.mark.parametrize("job", ["lint", "typecheck", "docs-check", "change-fragment", "classify"])
def test_light_skips_only_the_shard_jobs(job: str) -> None:
    needs = _light()
    needs[job]["result"] = "skipped"
    ok, reason = ci_lane.verdict("light", needs)
    assert not ok
    assert job in reason


def test_the_landed_lane_passes_with_its_timings_stored() -> None:
    # 2026-12-batch-ci-reliability R2, R3: storing is the landing's own job, and its steps
    # continue on error, so it ends a success; a lane it does not run has it skipped.
    ok, reason = ci_lane.verdict("landed", _landed_needs())
    assert ok, reason
    assert _landed_needs()["store-timings"]["result"] == "success"
    for lane, needs in (("full", _full()), ("light", _light())):
        assert needs["store-timings"]["result"] == "skipped"
        ok, reason = ci_lane.verdict(lane, needs)
        assert ok, reason
    ok, reason = ci_lane.verdict("full", _full(store_timings="success"))
    assert ok, reason


# R3: failing to store timings never turns a landing, or a full run on main, red. In the
# two lanes that run `store-timings`, its failed or cancelled job passes, named in the
# reason; every other job's still fails them (test_a_failed_or_cancelled_job_fails_every_lane).
@pytest.mark.parametrize("bad", ["failure", "cancelled"])
@pytest.mark.parametrize("lane", ["landed", "full"])
def test_a_failed_store_of_the_timings_passes_and_is_named(lane: str, bad: str) -> None:
    needs = {"full": _full, "landed": _landed_needs}[lane](store_timings=bad)
    ok, reason = ci_lane.verdict(lane, needs)
    assert ok, reason
    assert f"store-timings={bad}" in reason
    needs["lint" if lane == "full" else "validate-artifacts"]["result"] = bad
    ok, reason = ci_lane.verdict(lane, needs)
    assert not ok


# The light and reused lanes never run it, so there a bad result of it still fails.
@pytest.mark.parametrize("bad", ["failure", "cancelled"])
@pytest.mark.parametrize("lane", ["light", "reused"])
def test_a_lane_that_never_stores_stays_strict_on_store_timings(lane: str, bad: str) -> None:
    needs = _light() if lane == "light" else _needs("skipped", classify="success")
    assert ci_lane.verdict(lane, needs)[0]
    needs["store-timings"]["result"] = bad
    ok, reason = ci_lane.verdict(lane, needs)
    assert not ok
    assert "store-timings" in reason


@pytest.mark.parametrize("job", ["validate-artifacts", "classify"])
def test_landed_needs_the_classifier_and_the_strict_validation(job: str) -> None:
    needs = _landed_needs()
    needs[job]["result"] = "skipped"
    ok, reason = ci_lane.verdict("landed", needs)
    assert not ok
    assert job in reason


@pytest.mark.parametrize("lane", ["", "fast", None])
def test_a_missing_or_unknown_lane_fails(lane: str | None) -> None:
    ok, reason = ci_lane.verdict(lane, _full())
    assert not ok
    assert "lane" in reason


def test_an_unknown_result_fails() -> None:
    ok, reason = ci_lane.verdict("full", _full(lint="timed_out"))
    assert not ok
    assert "lint" in reason


def test_verdict_reads_its_inputs_from_the_environment(capsys: pytest.CaptureFixture[str]) -> None:
    env = {"LANE": "landed", "NEEDS": json.dumps(_landed_needs()), "TRUSTED_RUN": "45430000001"}
    assert ci_lane.main(["verdict"], env=env) == 0
    line = capsys.readouterr().out.strip()
    assert len(line.splitlines()) == 1
    assert "landed" in line and "45430000001" in line


@pytest.mark.parametrize(
    "env",
    [
        {"LANE": "full", "NEEDS": json.dumps(_full(test="failure"))},
        {"LANE": "full"},
        {"LANE": "full", "NEEDS": "not json"},
        {"LANE": "full", "NEEDS": "[]"},
        {"NEEDS": json.dumps(_full())},
    ],
    ids=["a failed job", "no NEEDS", "non-JSON NEEDS", "NEEDS not a mapping", "no LANE"],
)
def test_verdict_exits_one_with_one_line(env: dict, capsys: pytest.CaptureFixture[str]) -> None:
    assert ci_lane.main(["verdict"], env=env) == 1
    assert len(capsys.readouterr().out.strip().splitlines()) == 1


def test_a_path_with_a_ref_suffix_still_names_the_ci_workflow() -> None:
    """Review p2-r2: should GitHub report `path` as `<file>@<ref>`, the match still holds."""
    run = {
        "id": 7,
        "path": ".github/workflows/ci.yml@refs/heads/fr-queue/s/slot-1",
        "event": "push",
        "head_branch": "fr-queue/s/slot-1",
        "conclusion": "success",
        "head_sha": SHA,
    }
    assert ci_lane.landed_run({"workflow_runs": [run]}, 8, SHA) == 7


def test_the_script_parses_on_the_runners_older_python() -> None:
    """Review p2-r3: `classify` runs this script on ubuntu-latest's own python3, which is
    older than the repo's 3.14 floor, so it must parse as Python 3.10."""
    import ast
    from pathlib import Path

    for name in ("ci_lane.py", "installable.py"):
        source = (Path(__file__).resolve().parents[2] / "scripts" / name).read_text()
        ast.parse(source, feature_version=(3, 10))


# ── R25: the request label is read where the repo keeps its configuration ──────────────


def _commit_all(repo: Path, msg: str = "c") -> None:
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@e.invalid", "commit", "-q", "-m", msg)


def _quiet_ci(tmp_path: Path, *, config: str | None, fr_branch: bool = True) -> Path:
    """A detached CI checkout of a quiet repo: `origin` has `main` (no `.fr/`), an `fr`
    branch and, when *config* is given, `fr-config` holding the switch and `.fr/ci.yaml`."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / "README.md").write_text("x\n")
    _commit_all(origin, "main")
    if fr_branch:
        _git(origin, "checkout", "-q", "--orphan", "fr")
        _git(origin, "rm", "-rfq", ".")
        (origin / "features").mkdir()
        (origin / "features" / "a").write_text("a\n")
        _commit_all(origin, "fr")
    if config is not None:
        _git(origin, "checkout", "-q", "--orphan", "fr-config")
        _git(origin, "rm", "-rfq", ".")
        (origin / ".fr").mkdir()
        (origin / ".fr" / "settings.yaml").write_text("placement: quiet\n")
        (origin / ".fr" / "ci.yaml").write_text(config)
        _commit_all(origin, "config")
    _git(origin, "checkout", "-q", "main")
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", str(origin), str(clone))
    return clone


def test_request_label_is_read_from_fr_config_when_the_switch_there_says_quiet(
    tmp_path: Path,
) -> None:
    clone = _quiet_ci(tmp_path, config='request_label: "ci:run"\n')
    assert not (clone / ".fr").exists()
    assert ci_lane.request_label(clone) == "ci:run"


def test_a_quiet_repo_ignores_a_configuration_file_the_checkout_itself_holds(
    tmp_path: Path,
) -> None:
    """The pull request's own branch never decides which configuration is trusted."""
    clone = _quiet_ci(tmp_path, config='request_label: "ci:run"\n')
    (clone / ".fr").mkdir()
    (clone / ".fr" / "ci.yaml").write_text('request_label: "pr:chosen"\n')
    assert ci_lane.request_label(clone) == "ci:run"


def test_a_missing_fr_config_ref_exits_2_naming_the_fetch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = _quiet_ci(tmp_path, config=None)  # origin/fr holds artifacts; fr-config unfetched
    with pytest.raises(SystemExit) as exc:
        ci_lane.request_label(clone)
    assert exc.value.code == 2
    assert "git fetch origin fr-config" in capsys.readouterr().err


def test_under_repo_the_checkout_file_is_read(tmp_path: Path) -> None:
    clone = _quiet_ci(tmp_path, config=None, fr_branch=False)
    (clone / ".fr").mkdir()
    (clone / ".fr" / "ci.yaml").write_text('request_label: "ci:run"\n')
    assert ci_lane.request_label(clone) == "ci:run"


def test_a_configuration_branch_naming_repo_leaves_the_checkout_file_in_force(
    tmp_path: Path,
) -> None:
    clone = _quiet_ci(tmp_path, config='request_label: "elsewhere"\n')
    _git(clone, "remote", "set-url", "origin", str(tmp_path / "nowhere"))  # no network use
    origin = tmp_path / "origin"
    _git(origin, "checkout", "-q", "fr-config")
    (origin / ".fr" / "settings.yaml").write_text("placement: repo\n")
    _commit_all(origin, "repo")
    _git(origin, "checkout", "-q", "main")
    _git(clone, "remote", "set-url", "origin", str(origin))
    _git(clone, "fetch", "-q", "origin")
    (clone / ".fr").mkdir()
    (clone / ".fr" / "ci.yaml").write_text('request_label: "here"\n')
    assert ci_lane.request_label(clone) == "here"


# ── R26: five lanes ──────────────────────────────────────────────────────────


def test_there_are_five_lanes_and_no_bookkeeping_one() -> None:
    assert ci_lane.LANES == ("full", "light", "landed", "deferred", "reused")
    assert "bookkeeping" not in ci_lane.LANE_RULES
    assert not hasattr(ci_lane, "BOOKKEEPING")
    assert not hasattr(ci_lane, "bookkeeping_lane")
    assert not hasattr(ci_lane, "bookkeeping_run")
    assert not hasattr(ci_lane, "BOOKKEEPING_REQUIRED")


def test_the_verdict_refuses_a_bookkeeping_lane_as_unknown() -> None:
    ok, reason = ci_lane.verdict("bookkeeping", {"classify": {"result": "success", "outputs": {}}})
    assert ok is False and "bookkeeping" in reason


def test_p7_r7_an_undecodable_config_file_fails_closed_the_same_in_both_scripts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`ci_lane.config_text` and `build-site.py`'s `config_text` read `.fr/<rel>` alike: a
    file that is not UTF-8 is never "absent" (None) and never falls through to the fetch
    check; both refuse, naming the file."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("build_site_p7r7", REPO / "scripts/build-site.py")
    assert spec is not None and spec.loader is not None
    bs = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("build_site_p7r7", bs)
    spec.loader.exec_module(bs)

    _git(tmp_path, "init", "-q")
    (tmp_path / ".fr").mkdir()
    (tmp_path / ".fr" / "ci.yaml").write_bytes(b"request_label: \xff\xfe\n")

    with pytest.raises(SystemExit) as stop:
        ci_lane.config_text(tmp_path, "ci.yaml")
    assert stop.value.code == 2
    assert ".fr/ci.yaml is not UTF-8 text" in capsys.readouterr().err
    with pytest.raises(bs.BuildError, match=r"\.fr/ci\.yaml is not UTF-8 text"):
        bs.config_text(tmp_path, "ci.yaml")
