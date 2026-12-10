"""`scripts/ci_lane.py`'s deferred lane: a same-repo draft PR without the request label
runs no CI (spec 2026-11-29-run-state-ci-cost R3, R6, R14, R16).

The PR payload is a capture (`tests/fixtures/ci_lane/README.md`); the fixture repos live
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

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import ci_lane  # noqa: E402

BASE_REPO = "derio-net/super-fr"
LABEL = "ci:run"
CAPTURED: dict[str, Any] = json.loads(
    (REPO / "tests" / "fixtures" / "ci_lane" / "pull_request_draft.json").read_text("utf-8")
)


def _pr(**changes: Any) -> dict[str, Any]:
    pr = copy.deepcopy(CAPTURED)
    if "labels" in changes:
        pr["labels"] = [{"name": n} for n in changes["labels"]]
    if "head_repo" in changes:
        pr["head"]["repo"] = {"full_name": changes["head_repo"]}
    if "draft" in changes:
        pr["draft"] = changes["draft"]
    return pr


# ── request_label (R6) ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('request_label: "ci:run"\n', "ci:run"),
        ("request_label: 'ci:run'\n", "ci:run"),
        ("request_label: ci:run\n", "ci:run"),
        ('tests: ci\nrequest_label: "ci:run"  # the label\n', "ci:run"),
        ("request_label: ci:run # the label\n", "ci:run"),
        ("# request_label: ci:run\n", None),
        ("tests: ci\n", None),
        ("request_label:\n", None),
        ('request_label: ""\n', None),
        ("request_label: [ci:run]\n", None),
        ("request_label: {a: b}\n", None),
        ("  request_label: ci:run\n", None),
    ],
)
def test_request_label_reads_one_plain_top_level_scalar(
    tmp_path: Path, text: str, expected: str | None
) -> None:
    (tmp_path / ".fr").mkdir()
    (tmp_path / ".fr" / "ci.yaml").write_text(text, "utf-8")
    assert ci_lane.request_label(tmp_path) == expected


def test_request_label_is_none_without_the_file(tmp_path: Path) -> None:
    assert ci_lane.request_label(tmp_path) is None


def test_this_repo_declares_ci_run_as_its_request_label(own_config_root: Path) -> None:
    assert 'request_label: "ci:run"' in (own_config_root / ".fr" / "ci.yaml").read_text("utf-8")
    assert ci_lane.request_label(REPO) == "ci:run"


# ── deferred_lane (R3) ────────────────────────────────────────────────────


def test_a_same_repo_draft_without_the_label_defers() -> None:
    assert ci_lane.deferred_lane(_pr(), LABEL, BASE_REPO) is True


@pytest.mark.parametrize(
    ("pr", "label"),
    [
        (_pr(head_repo="someone/super-fr"), LABEL),  # a fork
        (_pr(head_repo=None), LABEL),  # a deleted fork
        (_pr(labels=["gate:tester", LABEL]), LABEL),  # CI requested
        (_pr(labels=["CI:Run"]), LABEL),  # GitHub compares names case-insensitively (p3-r4)
        (_pr(labels=[LABEL]), "CI:RUN"),
        (_pr(draft=False), LABEL),  # ready for review
        (_pr(), None),  # no request label declared
        (_pr(), ""),
        ({}, LABEL),
        ([], LABEL),
        ("not json", LABEL),
        (None, LABEL),
        ({**_pr(), "labels": "ci:run"}, LABEL),
        ({**_pr(), "draft": "true"}, LABEL),
    ],
)
def test_anything_else_does_not_defer(pr: object, label: str | None) -> None:
    assert ci_lane.deferred_lane(pr, label, BASE_REPO) is False


# ── classify --pr/--repo (R3, R16) ────────────────────────────────────────


class _Gh:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.stdout, self.returncode = stdout, returncode
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        self.calls.append(argv)
        if argv[0] == "gh":
            return subprocess.CompletedProcess(argv, self.returncode, self.stdout, "err")
        return subprocess.run(argv, capture_output=True, text=True, check=False)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def docs_pr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout whose PR changes one doc (the light lane) and declares the label."""
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / ".fr").mkdir()
    (origin / ".fr" / "ci.yaml").write_text(f'request_label: "{LABEL}"\n')
    _git(origin, "add", "-A")
    _git(origin, "commit", "-q", "-m", "base")
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", str(origin), str(clone))
    (clone / "docs").mkdir()
    (clone / "docs" / "guide.md").write_text("guide\n")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-q", "-m", "pr change")
    return clone


def _classify(clone: Path, gh: _Gh, *extra: str) -> dict[str, str]:
    out = clone.parent / "github_output"
    out.write_text("")
    code = ci_lane.main(
        ["classify", "--base", "main", *extra],
        cwd=clone,
        env={"GITHUB_OUTPUT": str(out)},
        runner=gh,
    )
    assert code == 0
    return dict(line.split("=", 1) for line in out.read_text().splitlines() if line)


PR_ARGS = ("--pr", "1807", "--repo", BASE_REPO)


def test_classify_defers_a_same_repo_draft_read_live(docs_pr: Path) -> None:
    gh = _Gh(json.dumps(_pr()))
    assert _classify(docs_pr, gh, *PR_ARGS) == {"lane": "deferred"}
    assert gh.calls == [["gh", "api", f"repos/{BASE_REPO}/pulls/1807"]]


@pytest.mark.parametrize(
    "gh",
    [
        _Gh(returncode=1),
        _Gh(stdout="not json"),
        _Gh(stdout=json.dumps(_pr(labels=[LABEL]))),
        _Gh(stdout=json.dumps(_pr(draft=False))),
    ],
)
def test_classify_falls_through_when_the_read_fails_or_ci_is_wanted(docs_pr: Path, gh: _Gh) -> None:
    assert _classify(docs_pr, gh, *PR_ARGS) == {"lane": "light"}


def test_classify_without_pr_reads_no_forge(docs_pr: Path) -> None:
    gh = _Gh(json.dumps(_pr()))
    assert _classify(docs_pr, gh) == {"lane": "light"}
    assert gh.calls == []


def test_classify_without_a_request_label_reads_no_forge(docs_pr: Path) -> None:
    (docs_pr / ".fr" / "ci.yaml").write_text("tests: ci\n")
    gh = _Gh(json.dumps(_pr()))
    assert _classify(docs_pr, gh, *PR_ARGS) == {"lane": "light"}
    assert gh.calls == []


# ── verdict (R14) ─────────────────────────────────────────────────────────

JOBS = ("classify", "defer", "validate-artifacts", "lint", "collect", "test", "scoped-tests")


@pytest.mark.parametrize("result", ["success", "skipped"])
def test_verdict_never_passes_deferred(result: str) -> None:
    needs = {job: {"result": result} for job in JOBS}
    ok, reason = ci_lane.verdict("deferred", needs)
    assert ok is False
    assert "deferred lane" in reason


@pytest.mark.parametrize("lane", ["full", "light", "landed", "deferred"])
def test_a_needed_job_cancelled_fails_every_lane(lane: str) -> None:
    needs = {job: {"result": "success"} for job in JOBS}
    needs["lint"] = {"result": "cancelled"}
    ok, _ = ci_lane.verdict(lane, needs)
    assert ok is False
