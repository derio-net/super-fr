"""`scripts/ci_lane.py`'s bookkeeping lane: a pull request run whose tested code tree equals
one an earlier full or light run of the same PR recorded runs only what an artifact change
can break (spec 2026-11-29-run-state-ci-cost R11-R14).

The forge payloads are captures (`tests/fixtures/ci_lane/README.md`); the fixture repos live
under `tmp_path`, and nothing here reads this checkout's git state.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fr.run import code_tree as fr_code_tree

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import ci_lane  # noqa: E402

FIXTURES = REPO / "tests" / "fixtures" / "ci_lane"
BASE_REPO = "derio-net/super-fr"
PR = 1811
HEAD_REF = "feat/batch-ci-evidence-truth"
RUNS: dict[str, Any] = json.loads((FIXTURES / "runs_pull_request.json").read_text("utf-8"))
JOBS_PAYLOAD: dict[str, Any] = json.loads((FIXTURES / "jobs_pull_request.json").read_text("utf-8"))
ANNOTATIONS: list[dict[str, Any]] = json.loads(
    (FIXTURES / "annotations_ci_ok.json").read_text("utf-8")
)
TREE = "a" * 64
OTHER_TREE = "b" * 64
# The captured CI runs of PR 1811, newest first: 46318842489 and 46317733446 succeeded,
# 46315444041 failed. The acceptance-report runs between them are another workflow.
NEWEST_CI = 46318842489
OLDER_CI = 46317733446
THIS_RUN = 46399999999


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo with code, fr artifacts, an acceptance fragment and the isolation marker."""
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    files = {
        "scripts/ci_lane.py": "print('x')\n",
        ".github/workflows/ci.yml": "name: CI\n",
        "docs/guide.md": "guide\n",
        "docs/ü-page.md": "non-ascii path\n",
        "docs/superpowers/runs/r1.yaml": "run: r1\n",
        "docs/superpowers/plans/p/_meta.yaml": "plan: p\n",
        "docs/acceptance/features/f.yaml": "rows: []\n",
        "docs/acceptance/README.md": "acceptance\n",
        "docs/superpowersx/code.md": "a sibling, not the prefix\n",
        ".fr-isolation": "mode: worktree\n",
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
    _git(root, "add", "-A", "-f")
    _git(root, "commit", "-q", "-m", "base")
    # Committed, then gone from the working tree: fr reads a marker it finds there for the
    # placement, and this one is no real workspace's.
    (root / ".fr-isolation").unlink()
    return root


def _commit(root: Path, rel: str, text: str) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    _git(root, "add", "-f", "--", rel)
    _git(root, "commit", "-q", "-m", f"edit {rel}")
    if rel == ".fr-isolation":
        path.unlink()
    return _git(root, "rev-parse", "HEAD")


# ── code_tree agrees with fr's (R11) ──────────────────────────────────────


def test_the_artifact_prefixes_are_frs() -> None:
    assert ci_lane.ARTIFACT_PREFIXES == fr_code_tree.FR_ARTIFACT_PREFIXES
    assert ci_lane.ISOLATION_MARKER == fr_code_tree.ISOLATION_MARKER


def test_code_tree_equals_frs_on_the_same_commit(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    ours = ci_lane.code_tree(head, repo)
    assert ours == fr_code_tree.code_tree(repo, head)
    assert ci_lane.code_tree("HEAD", repo) == ours
    assert len(ours) == 64 and int(ours, 16) >= 0


@pytest.mark.parametrize(
    "rel",
    [
        "docs/superpowers/runs/r1.yaml",
        "docs/superpowers/journals/plans/new.md",
        "docs/acceptance/features/f.yaml",
        "docs/acceptance/README.md",
        ".fr-isolation",
    ],
)
def test_an_artifact_only_change_keeps_the_tree(repo: Path, rel: str) -> None:
    before = _git(repo, "rev-parse", "HEAD")
    after = _commit(repo, rel, "changed\n")
    assert ci_lane.code_tree(after, repo) == ci_lane.code_tree(before, repo)
    assert ci_lane.code_tree(after, repo) == fr_code_tree.code_tree(repo, after)


@pytest.mark.parametrize(
    "rel",
    [
        "scripts/ci_lane.py",
        ".github/workflows/ci.yml",
        "docs/guide.md",
        "docs/ü-page.md",
        "docs/superpowersx/code.md",
        "docs/new.md",
    ],
)
def test_a_code_change_moves_the_tree(repo: Path, rel: str) -> None:
    before = _git(repo, "rev-parse", "HEAD")
    after = _commit(repo, rel, "changed\n")
    assert ci_lane.code_tree(after, repo) != ci_lane.code_tree(before, repo)
    assert ci_lane.code_tree(after, repo) == fr_code_tree.code_tree(repo, after)


def test_a_mode_change_moves_the_tree(repo: Path) -> None:
    before = _git(repo, "rev-parse", "HEAD")
    (repo / "scripts" / "ci_lane.py").chmod(0o755)
    _git(repo, "add", "--", "scripts/ci_lane.py")
    _git(repo, "commit", "-q", "-m", "chmod")
    after = _git(repo, "rev-parse", "HEAD")
    assert ci_lane.code_tree(after, repo) != ci_lane.code_tree(before, repo)
    assert ci_lane.code_tree(after, repo) == fr_code_tree.code_tree(repo, after)


def test_code_tree_raises_on_an_unknown_rev(repo: Path) -> None:
    with pytest.raises(subprocess.CalledProcessError):
        ci_lane.code_tree("0" * 40, repo)


# ── parse_notice (R12) ────────────────────────────────────────────────────


@pytest.mark.parametrize("lane", ["full", "light", "landed", "bookkeeping", "deferred"])
def test_parse_notice_reads_a_lane_and_a_tree(lane: str) -> None:
    assert ci_lane.parse_notice(f"{lane} {TREE}") == (lane, TREE)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "full",
        TREE,
        f"full {TREE} extra",
        f"fast {TREE}",
        "full xyz",
        f"full {TREE[:-1]}",
        f"full {TREE.upper()}",
        f"full  {TREE}",
        f" full {TREE}",
        f"full {TREE}\n",
        None,
        7,
    ],
)
def test_parse_notice_refuses_anything_else(text: object) -> None:
    assert ci_lane.parse_notice(text) is None


# ── bookkeeping_run (R11) ─────────────────────────────────────────────────


def _runs(**edits: dict[str, Any]) -> dict[str, Any]:
    """The captured list with the runs named by id (`r<id>`) edited."""
    runs = copy.deepcopy(RUNS)
    for run in runs["workflow_runs"]:
        run.update(edits.get(f"r{run['id']}", {}))
    return runs


def _notices(**by_run: tuple[str | None, str | None]) -> dict[int, tuple[str | None, str | None]]:
    return {int(key[1:]): value for key, value in by_run.items()}


def _find(runs: object, notices: dict[int, Any], *, this_run: int = THIS_RUN) -> int | None:
    return ci_lane.bookkeeping_run(runs, notices, PR, TREE, BASE_REPO, this_run)


def test_trusts_the_newest_full_or_light_run_with_an_equal_tree() -> None:
    notices = _notices(
        **{
            f"r{NEWEST_CI}": (f"full {TREE}", "success"),
            f"r{OLDER_CI}": (f"light {TREE}", "success"),
        }
    )
    assert _find(_runs(), notices) == NEWEST_CI


def test_trusts_a_light_run() -> None:
    notices = _notices(
        **{
            f"r{NEWEST_CI}": (f"full {OTHER_TREE}", "success"),
            f"r{OLDER_CI}": (f"light {TREE}", "success"),
        }
    )
    assert _find(_runs(), notices) == OLDER_CI


@pytest.mark.parametrize("lane", ["bookkeeping", "landed", "deferred"])
def test_never_trusts_another_lane(lane: str) -> None:
    notices = _notices(**{f"r{NEWEST_CI}": (f"{lane} {TREE}", "success")})
    assert _find(_runs(), notices) is None


@pytest.mark.parametrize(
    ("edit", "why"),
    [
        ({"pull_requests": [{"number": 1807}]}, "another PR's run"),
        ({"pull_requests": []}, "a run with no PR"),
        ({"pull_requests": None}, "a run with no PR list"),
        ({"head_repository": {"full_name": "someone/super-fr"}}, "a fork's run"),
        ({"head_repository": None}, "a deleted fork's run"),
        ({"path": ".github/workflows/acceptance-report.yml"}, "another workflow"),
        ({"conclusion": "failure"}, "a failed run"),
        ({"conclusion": "cancelled"}, "a cancelled run"),
        ({"id": "46318842489"}, "an id that is no integer"),
    ],
)
def test_never_trusts_a_run_that_does_not_qualify(edit: dict[str, Any], why: str) -> None:
    notices = _notices(**{f"r{NEWEST_CI}": (f"full {TREE}", "success")})
    assert _find(_runs(**{f"r{NEWEST_CI}": edit}), notices) is None, why


def test_never_trusts_this_run() -> None:
    notices = _notices(**{f"r{NEWEST_CI}": (f"full {TREE}", "success")})
    assert _find(_runs(), notices, this_run=NEWEST_CI) is None


@pytest.mark.parametrize(
    ("notice", "why"),
    [
        ((None, "success"), "an unreadable annotation"),
        ((f"full {TREE}", "failure"), "a failed ci-ok"),
        ((f"full {TREE}", None), "an unreadable ci-ok"),
        ((f"full {OTHER_TREE}", "success"), "an unequal tree"),
        (("full", "success"), "a malformed annotation"),
    ],
)
def test_never_trusts_an_unreadable_or_unequal_record(notice: tuple, why: str) -> None:
    assert _find(_runs(), _notices(**{f"r{NEWEST_CI}": notice})) is None, why


def test_a_run_missing_from_the_notices_is_not_trusted() -> None:
    assert _find(_runs(), {}) is None


def test_considers_at_most_fifty_runs() -> None:
    template = next(r for r in RUNS["workflow_runs"] if r["id"] == NEWEST_CI)
    runs = [dict(template, id=1000 + i, conclusion="failure") for i in range(50)]
    runs.append(dict(template, id=2000))
    notices = {2000: (f"full {TREE}", "success")}
    assert _find({"workflow_runs": runs}, notices) is None
    assert _find({"workflow_runs": runs[1:]}, notices) == 2000


@pytest.mark.parametrize("payload", [None, [], "x", {}, {"workflow_runs": "x"}])
def test_a_payload_of_another_shape_trusts_nothing(payload: object) -> None:
    assert _find(payload, {NEWEST_CI: (f"full {TREE}", "success")}) is None


def test_reads_the_notices_lazily_newest_first() -> None:
    asked: list[int] = []

    class Lazy(dict):  # type: ignore[type-arg]
        def get(self, key: Any, default: Any = None) -> Any:
            asked.append(key)
            return (f"full {TREE}", "success")

    assert _find(_runs(), Lazy()) == NEWEST_CI
    assert asked == [NEWEST_CI]


# ── bookkeeping_lane: the forge reads (R11) ───────────────────────────────


def _ci_ok_check_run() -> int:
    job = next(j for j in JOBS_PAYLOAD["jobs"] if j["name"] == "ci-ok")
    return int(job["check_run_url"].rsplit("/", 1)[1])


def _notice_annotation(message: str) -> dict[str, Any]:
    """The captured ci-ok annotation, as `ci_lane.py record`'s notice would read."""
    return dict(ANNOTATIONS[0], annotation_level="notice", title="ci-lane", message=message)


class _Forge:
    """A fake `gh` keyed by the api path; an unknown path fails like a 404."""

    def __init__(self, replies: dict[str, Any]) -> None:
        self.replies = replies
        self.calls: list[str] = []

    def __call__(self, argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert argv[:2] == ["gh", "api"]
        path = argv[2]
        self.calls.append(path)
        reply = self.replies.get(path)
        if reply is None:
            return subprocess.CompletedProcess(argv, 1, "", "gh: Not Found (HTTP 404)")
        if isinstance(reply, str):
            return subprocess.CompletedProcess(argv, 0, reply, "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(reply), "")


RUNS_PATH = f"repos/{BASE_REPO}/actions/runs?event=pull_request&branch={HEAD_REF}&per_page=50"


def _jobs_path(run: int) -> str:
    return f"repos/{BASE_REPO}/actions/runs/{run}/jobs?filter=latest&per_page=100"


def _annotations_path(check_run: int) -> str:
    return f"repos/{BASE_REPO}/check-runs/{check_run}/annotations?per_page=100"


def _lane(forge: _Forge, repo: Path) -> dict[str, str]:
    merge = _git(repo, "rev-parse", "HEAD")
    return ci_lane.bookkeeping_lane(
        BASE_REPO, str(PR), HEAD_REF, merge, str(THIS_RUN), runner=forge, cwd=repo
    )


def _hit_replies(tree: str, **override: Any) -> dict[str, Any]:
    replies: dict[str, Any] = {
        RUNS_PATH: RUNS,
        _jobs_path(NEWEST_CI): JOBS_PAYLOAD,
        _annotations_path(_ci_ok_check_run()): [*ANNOTATIONS, _notice_annotation(f"full {tree}")],
    }
    replies.update(override)
    return replies


def test_bookkeeping_lane_trusts_a_recorded_equal_tree(repo: Path) -> None:
    tree = ci_lane.code_tree("HEAD", repo)
    forge = _Forge(_hit_replies(tree))
    assert _lane(forge, repo) == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}
    assert forge.calls == [RUNS_PATH, _jobs_path(NEWEST_CI), _annotations_path(_ci_ok_check_run())]


def test_a_failed_list_gives_no_lane(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tree = ci_lane.code_tree("HEAD", repo)
    forge = _Forge(_hit_replies(tree, **{RUNS_PATH: None}))
    assert _lane(forge, repo) == {}
    assert "no bookkeeping lane" in capsys.readouterr().err


def test_a_list_that_is_no_json_gives_no_lane(repo: Path) -> None:
    tree = ci_lane.code_tree("HEAD", repo)
    assert _lane(_Forge(_hit_replies(tree, **{RUNS_PATH: "not json"})), repo) == {}


def test_a_failed_annotation_read_on_the_only_candidate_gives_no_lane(repo: Path) -> None:
    tree = ci_lane.code_tree("HEAD", repo)
    runs = _runs(**{f"r{OLDER_CI}": {"conclusion": "failure"}})
    forge = _Forge(
        _hit_replies(tree, **{RUNS_PATH: runs, _annotations_path(_ci_ok_check_run()): None})
    )
    assert _lane(forge, repo) == {}


def test_a_failed_jobs_read_makes_that_candidate_untrusted_only(repo: Path) -> None:
    tree = ci_lane.code_tree("HEAD", repo)
    older_jobs = copy.deepcopy(JOBS_PAYLOAD)
    older_ci_ok = 141500000001
    ci_ok = next(j for j in older_jobs["jobs"] if j["name"] == "ci-ok")
    ci_ok["check_run_url"] = f"https://api.github.com/repos/{BASE_REPO}/check-runs/{older_ci_ok}"
    forge = _Forge(
        {
            RUNS_PATH: RUNS,
            _jobs_path(NEWEST_CI): None,
            _jobs_path(OLDER_CI): older_jobs,
            _annotations_path(older_ci_ok): [_notice_annotation(f"light {tree}")],
        }
    )
    assert _lane(forge, repo) == {"lane": "bookkeeping", "trusted_run": str(OLDER_CI)}


@pytest.mark.parametrize(
    "annotations",
    [
        [],
        ANNOTATIONS,
        [_notice_annotation(f"full {'c' * 64}")],
        [_notice_annotation("full x"), _notice_annotation("full x")],
        [dict(_notice_annotation("full x"), annotation_level="warning")],
        {"message": "not a list"},
    ],
    ids=["none", "only another annotation", "unequal tree", "two notices", "a warning", "shape"],
)
def test_no_readable_equal_record_gives_no_lane(repo: Path, annotations: object) -> None:
    tree = ci_lane.code_tree("HEAD", repo)
    if isinstance(annotations, list):
        annotations = [
            dict(a, message=a["message"].replace("full x", f"full {tree}")) for a in annotations
        ]
    runs = _runs(**{f"r{OLDER_CI}": {"conclusion": "failure"}})
    forge = _Forge(
        _hit_replies(tree, **{RUNS_PATH: runs, _annotations_path(_ci_ok_check_run()): annotations})
    )
    assert _lane(forge, repo) == {}


def test_a_ci_ok_that_did_not_succeed_is_not_trusted(repo: Path) -> None:
    tree = ci_lane.code_tree("HEAD", repo)
    jobs = copy.deepcopy(JOBS_PAYLOAD)
    next(j for j in jobs["jobs"] if j["name"] == "ci-ok")["conclusion"] = "failure"
    runs = _runs(**{f"r{OLDER_CI}": {"conclusion": "failure"}})
    forge = _Forge(_hit_replies(tree, **{RUNS_PATH: runs, _jobs_path(NEWEST_CI): jobs}))
    assert _lane(forge, repo) == {}
    assert _annotations_path(_ci_ok_check_run()) not in forge.calls


def test_an_unreadable_merge_commit_gives_no_lane(repo: Path) -> None:
    forge = _Forge(_hit_replies("a" * 64))
    assert (
        ci_lane.bookkeeping_lane(
            BASE_REPO, str(PR), HEAD_REF, "0" * 40, str(THIS_RUN), runner=forge, cwd=repo
        )
        == {}
    )
    assert forge.calls == []


def test_gh_that_cannot_run_gives_no_lane(repo: Path) -> None:
    def broken(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise OSError("no gh")

    merge = _git(repo, "rev-parse", "HEAD")
    assert (
        ci_lane.bookkeeping_lane(
            BASE_REPO, str(PR), HEAD_REF, merge, str(THIS_RUN), runner=broken, cwd=repo
        )
        == {}
    )


# ── classify wires it in after deferred, before the diff lane (R11, R16) ──


def _classify(clone: Path, forge: Any, *extra: str) -> dict[str, str]:
    out = clone.parent / "github_output"
    out.write_text("")
    code = ci_lane.main(
        ["classify", "--base", "main", *extra],
        cwd=clone,
        env={"GITHUB_OUTPUT": str(out), "GITHUB_RUN_ID": str(THIS_RUN)},
        runner=forge,
    )
    assert code == 0
    return dict(line.split("=", 1) for line in out.read_text().splitlines() if line)


class _ForgeWithPr(_Forge):
    """The bookkeeping forge, plus a ready PR (so deferred never applies)."""

    def __init__(self, replies: dict[str, Any]) -> None:
        pr = json.loads((FIXTURES / "pull_request_draft.json").read_text("utf-8"))
        pr["draft"] = False
        super().__init__({f"repos/{BASE_REPO}/pulls/{PR}": pr, **replies})


@pytest.fixture
def pr_clone(repo: Path) -> Path:
    """`repo` as origin, a clone whose PR changes one fr artifact only."""
    (repo / ".fr").mkdir()
    (repo / ".fr" / "ci.yaml").write_text('request_label: "ci:run"\n')
    _git(repo, "add", "--", ".fr/ci.yaml")
    _git(repo, "commit", "-q", "-m", "ci config")
    clone = repo.parent / "clone"
    _git(repo.parent, "clone", "-q", str(repo), str(clone))
    _commit(clone, "docs/superpowers/runs/r1.yaml", "run: r1\nstep: deliver\n")
    return clone


PR_ARGS = ("--pr", str(PR), "--repo", BASE_REPO, "--head-ref", HEAD_REF)


def test_classify_emits_bookkeeping_and_the_trusted_run(pr_clone: Path) -> None:
    merge = _git(pr_clone, "rev-parse", "HEAD")
    forge = _ForgeWithPr(_hit_replies(ci_lane.code_tree(merge, pr_clone)))
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge)
    assert lane == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}


def test_classify_reads_the_merge_sha_from_github_sha(pr_clone: Path) -> None:
    merge = _git(pr_clone, "rev-parse", "HEAD")
    forge = _ForgeWithPr(_hit_replies(ci_lane.code_tree(merge, pr_clone)))
    out = pr_clone.parent / "github_output"
    out.write_text("")
    env = {"GITHUB_OUTPUT": str(out), "GITHUB_RUN_ID": str(THIS_RUN), "GITHUB_SHA": merge}
    assert (
        ci_lane.main(["classify", "--base", "main", *PR_ARGS], cwd=pr_clone, env=env, runner=forge)
        == 0
    )
    assert "lane=bookkeeping" in out.read_text()


def test_classify_falls_through_to_the_diff_lane_without_a_trusted_run(pr_clone: Path) -> None:
    merge = _git(pr_clone, "rev-parse", "HEAD")
    forge = _ForgeWithPr(_hit_replies("c" * 64))
    assert _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge) == {"lane": "light"}


def test_classify_defers_before_looking_for_a_trusted_run(pr_clone: Path) -> None:
    merge = _git(pr_clone, "rev-parse", "HEAD")
    forge = _ForgeWithPr(_hit_replies(ci_lane.code_tree(merge, pr_clone)))
    forge.replies[f"repos/{BASE_REPO}/pulls/{PR}"]["draft"] = True
    assert _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge) == {"lane": "deferred"}
    assert RUNS_PATH not in forge.calls


def test_classify_without_a_head_ref_looks_for_no_trusted_run(pr_clone: Path) -> None:
    merge = _git(pr_clone, "rev-parse", "HEAD")
    forge = _ForgeWithPr(_hit_replies(ci_lane.code_tree(merge, pr_clone)))
    lane = _classify(pr_clone, forge, "--pr", str(PR), "--repo", BASE_REPO, "--merge-sha", merge)
    assert lane == {"lane": "light"}
    assert RUNS_PATH not in forge.calls


# ── record (R12) ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("lane", ["full", "light", "bookkeeping"])
def test_record_prints_the_notice_ci_ok_carries(
    repo: Path, lane: str, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    assert ci_lane.main(["record", "--lane", lane, "--rev", head], cwd=repo, env={}) == 0
    out = capsys.readouterr().out
    tree = fr_code_tree.code_tree(repo, head)
    assert out == f"::notice title=ci-lane::{lane} {tree}\n"
    assert ci_lane.parse_notice(out.split("::", 2)[2].strip()) == (lane, tree)


@pytest.mark.parametrize(
    ("args", "why"),
    [
        (["--lane", "", "--rev", "HEAD"], "no lane"),
        (["--lane", "fast", "--rev", "HEAD"], "an unknown lane"),
        (["--lane", "full", "--rev", "0" * 40], "an unreadable commit"),
    ],
)
def test_record_warns_and_records_nothing_it_cannot_vouch_for(
    repo: Path, args: list[str], why: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ci_lane.main(["record", *args], cwd=repo, env={}) == 0, why
    out = capsys.readouterr().out
    assert "::notice" not in out
    assert out.startswith("::warning title=ci-lane::")


# ── verdict: the bookkeeping lane (R14) ───────────────────────────────────

BOOKKEEPING_RUN = ("classify", "validate-artifacts", "docs-check", "site-build", "artifact-tests")


def _ci_ok_needs() -> list[str]:
    import yaml

    workflow = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text("utf-8"))
    return list(workflow["jobs"]["ci-ok"]["needs"])


def _bookkeeping(**results: str) -> dict[str, dict[str, object]]:
    needs = {
        job: {"result": "success" if job in BOOKKEEPING_RUN else "skipped", "outputs": {}}
        for job in _ci_ok_needs()
    }
    for job, result in results.items():
        needs[job.replace("_", "-")]["result"] = result
    return needs


def test_bookkeeping_passes_when_its_five_jobs_succeeded() -> None:
    ok, reason = ci_lane.verdict("bookkeeping", _bookkeeping())
    assert ok, reason
    assert ci_lane.BOOKKEEPING_REQUIRED == BOOKKEEPING_RUN[1:]


@pytest.mark.parametrize("job", BOOKKEEPING_RUN)
@pytest.mark.parametrize("bad", ["skipped", "failure", "cancelled"])
def test_bookkeeping_needs_each_of_its_jobs(job: str, bad: str) -> None:
    ok, reason = ci_lane.verdict("bookkeeping", _bookkeeping(**{job: bad}))
    assert not ok
    assert job in reason


@pytest.mark.parametrize("bad", ["failure", "cancelled"])
def test_bookkeeping_fails_on_any_other_failed_job(bad: str) -> None:
    ok, reason = ci_lane.verdict("bookkeeping", _bookkeeping(lint=bad))
    assert not ok
    assert "lint" in reason


@pytest.mark.parametrize("result", ["success", "skipped"])
@pytest.mark.parametrize("lane", ["full", "landed"])
def test_artifact_tests_skipped_or_run_leaves_full_and_landed_alone(lane: str, result: str) -> None:
    needs = {job: {"result": "success", "outputs": {}} for job in _ci_ok_needs()}
    needs["defer"]["result"] = "skipped"
    needs["scoped-tests"]["result"] = "skipped"
    if lane == "landed":
        for job in needs:
            if job not in ("classify", "validate-artifacts"):
                needs[job]["result"] = "skipped"
    needs["artifact-tests"]["result"] = result
    ok, reason = ci_lane.verdict(lane, needs)
    assert ok, reason


def test_artifact_tests_skipped_leaves_light_alone() -> None:
    needs = {job: {"result": "success", "outputs": {}} for job in _ci_ok_needs()}
    for job in ("defer", "plan", "collect", "test", "split-check", "coverage", "artifact-tests"):
        needs[job]["result"] = "skipped"
    ok, reason = ci_lane.verdict("light", needs)
    assert ok, reason


@pytest.mark.parametrize("result", ["success", "skipped"])
def test_deferred_still_never_passes_with_artifact_tests(result: str) -> None:
    needs = {job: {"result": "skipped", "outputs": {}} for job in _ci_ok_needs()}
    needs["classify"]["result"] = "success"
    needs["artifact-tests"]["result"] = result
    ok, _ = ci_lane.verdict("deferred", needs)
    assert not ok


def test_the_verdict_names_the_run_bookkeeping_trusts(capsys: pytest.CaptureFixture[str]) -> None:
    env = {"LANE": "bookkeeping", "NEEDS": json.dumps(_bookkeeping()), "TRUSTED_RUN": "46318842489"}
    assert ci_lane.main(["verdict"], env=env) == 0
    line = capsys.readouterr().out.strip()
    assert len(line.splitlines()) == 1
    assert "bookkeeping" in line and "trusts run 46318842489" in line
