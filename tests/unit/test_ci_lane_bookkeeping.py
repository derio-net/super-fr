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
import urllib.parse
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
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
HEAD_TREE = "d" * 64
MERGE_TREE = "e" * 40
OTHER_MERGE_TREE = "f" * 40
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
        f"{ARTIFACT_ROOT}/runs/r1.yaml": "run: r1\n",
        f"{ARTIFACT_ROOT}/plans/p/_meta.yaml": "plan: p\n",
        "docs/acceptance/features/f.yaml": "rows: []\n",
        "docs/acceptance/README.md": "acceptance\n",
        f"{ARTIFACT_ROOT}x/code.md": "a sibling, not the prefix\n",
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
        f"{ARTIFACT_ROOT}/runs/r1.yaml",
        f"{ARTIFACT_ROOT}/journals/plans/new.md",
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
        f"{ARTIFACT_ROOT}x/code.md",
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


def _commit_raw_path(root: Path, path: bytes) -> str:
    """A commit adding *path* (raw bytes, which the file system may refuse) beside HEAD's tree."""
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"],
        cwd=root,
        input=b"x\n",
        check=True,
        capture_output=True,
    ).stdout.strip()
    entry = b"100644 blob " + blob + b"\t" + path + b"\0"
    subprocess.run(
        ["git", "update-index", "-z", "--index-info"],
        cwd=root,
        input=entry,
        check=True,
        capture_output=True,
    )
    tree = _git(root, "write-tree")
    _git(root, "reset", "-q")
    return _git(root, "commit-tree", tree, "-p", "HEAD", "-m", "raw path")


# Review p2-r5: fr reads `ls-tree` as text, which translates `\r` and refuses a path that is
# not UTF-8. ci_lane hashes no tree fr would read differently: it has none for such a commit.
@pytest.mark.parametrize(
    "path",
    [b"docs/carriage\rreturn.md", b"docs/latin1-\xe9.md", b"docs/superpowers/\xff.yaml"],
    ids=["a carriage return", "not UTF-8", "not UTF-8 under an artifact prefix"],
)
def test_code_tree_has_no_tree_for_a_path_fr_reads_differently(repo: Path, path: bytes) -> None:
    rev = _commit_raw_path(repo, path)
    assert ci_lane.code_tree(rev, repo) is None


# ── parse_notice (R12) ────────────────────────────────────────────────────


@pytest.mark.parametrize("lane", ["full", "light", "landed", "bookkeeping", "deferred"])
def test_parse_notice_reads_a_lane_and_a_tree(lane: str) -> None:
    assert ci_lane.parse_notice(f"{lane} {TREE}") == (lane, TREE, None)


# R12 (amendment 2026-11-30): a third token, the merge commit's full tree, for R23.
@pytest.mark.parametrize("merge_tree", [MERGE_TREE, "c" * 64], ids=["sha1", "sha256"])
@pytest.mark.parametrize("lane", ["full", "light", "bookkeeping", "reused"])
def test_parse_notice_reads_the_merge_tree(lane: str, merge_tree: str) -> None:
    assert ci_lane.parse_notice(f"{lane} {TREE} {merge_tree}") == (lane, TREE, merge_tree)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "full",
        TREE,
        f"full {TREE} extra",
        f"full {TREE} {MERGE_TREE} {MERGE_TREE}",
        f"full {TREE} {MERGE_TREE[:-1]}",
        f"full {TREE} {MERGE_TREE.upper()}",
        f"full {TREE}  {MERGE_TREE}",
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


def _find(
    runs: object,
    notices: dict[int, Any],
    *,
    this_run: int = THIS_RUN,
    head_tree_of: Any = lambda sha: HEAD_TREE,
) -> int | None:
    return ci_lane.bookkeeping_run(
        runs, notices, PR, TREE, BASE_REPO, this_run, HEAD_TREE, head_tree_of
    )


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


# Review p2-r1: the notice is the candidate's own code speaking. Its tree is believed only
# when the candidate's PR head (a sha GitHub reports) has this run's head code tree, so the
# candidate ran this same ci.yml and ci_lane.py.
@pytest.mark.parametrize(
    ("head_trees", "why"),
    [
        ({}, "a candidate head that cannot be read"),
        ({"other": OTHER_TREE}, "a candidate head with another code tree"),
    ],
)
def test_never_trusts_a_notice_whose_run_had_another_head_code_tree(
    head_trees: dict[str, str], why: str
) -> None:
    notices = _notices(**{f"r{NEWEST_CI}": (f"full {TREE}", "success")})
    runs = _runs(**{f"r{OLDER_CI}": {"conclusion": "failure"}})
    asked: list[str] = []

    def head_tree_of(sha: str) -> str | None:
        asked.append(sha)
        return head_trees.get("other")

    assert _find(runs, notices, head_tree_of=head_tree_of) is None, why
    assert asked == ["46e547b8928c78cc49336415de07dc31123cf87e"]


def test_a_notice_from_a_doctored_interim_commit_is_not_trusted() -> None:
    """The newest run's notice names this run's tree, but its head held other code (say a
    ci_lane.py that prints any tree): the older honest run with an equal head tree wins."""
    notices = _notices(
        **{
            f"r{NEWEST_CI}": (f"full {TREE}", "success"),
            f"r{OLDER_CI}": (f"full {TREE}", "success"),
        }
    )
    trees = {
        "46e547b8928c78cc49336415de07dc31123cf87e": OTHER_TREE,
        "d18aaa176898a40ec845c21049e7cbc6dac873b4": HEAD_TREE,
    }
    assert _find(_runs(), notices, head_tree_of=trees.get) == OLDER_CI


@pytest.mark.parametrize("head_sha", [None, "", "HEAD", "0" * 39, "g" * 40, 7])
def test_never_trusts_a_run_whose_head_sha_is_no_sha(head_sha: object) -> None:
    notices = _notices(**{f"r{NEWEST_CI}": (f"full {TREE}", "success")})
    runs = _runs(
        **{f"r{NEWEST_CI}": {"head_sha": head_sha}, f"r{OLDER_CI}": {"conclusion": "failure"}}
    )
    asked: list[object] = []
    assert _find(runs, notices, head_tree_of=lambda s: asked.append(s) or HEAD_TREE) is None
    assert asked == []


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


def _runs_path(head_ref: str) -> str:
    # Review p2-r3, p2-r4: ci.yml's own runs, the branch percent-encoded.
    branch = urllib.parse.quote(head_ref, safe="")
    return (
        f"repos/{BASE_REPO}/actions/workflows/ci.yml/runs"
        f"?event=pull_request&branch={branch}&per_page=50"
    )


RUNS_PATH = _runs_path(HEAD_REF)


def _jobs_path(run: int) -> str:
    return f"repos/{BASE_REPO}/actions/runs/{run}/jobs?filter=latest&per_page=100"


def _annotations_path(check_run: int) -> str:
    return f"repos/{BASE_REPO}/check-runs/{check_run}/annotations?per_page=100"


def _lane(forge: _Forge, repo: Path, *, head_ref: str = HEAD_REF) -> dict[str, str]:
    merge = _git(repo, "rev-parse", "HEAD")
    return ci_lane.bookkeeping_lane(
        BASE_REPO,
        str(PR),
        head_ref,
        merge,
        str(THIS_RUN),
        runner=forge,
        cwd=repo,
        head_sha=merge,
    )


def _runs_headed(head: str, **edits: dict[str, Any]) -> dict[str, Any]:
    """The captured list, every CI run's `head_sha` set to *head* (a commit in the fixture
    repo, so its code tree can be read), then *edits* applied."""
    runs = copy.deepcopy(RUNS)
    for run in runs["workflow_runs"]:
        run["head_sha"] = head
        run.update(edits.get(f"r{run['id']}", {}))
    return runs


def _hit_replies(tree: str, head: str, **override: Any) -> dict[str, Any]:
    """The forge for a hit: every candidate's head is *head*, a commit of the test's repo."""
    runs = _runs_headed(head)
    replies: dict[str, Any] = {
        RUNS_PATH: runs,
        _jobs_path(NEWEST_CI): JOBS_PAYLOAD,
        _annotations_path(_ci_ok_check_run()): [*ANNOTATIONS, _notice_annotation(f"full {tree}")],
    }
    # Every candidate's ci-ok record is readable, as on a real forge: the reused walk reads
    # older runs on this head too, and an unreadable one blocks both lanes (review p1-r2).
    for run in runs["workflow_runs"]:
        replies.setdefault(_jobs_path(run["id"]), JOBS_PAYLOAD)
    replies.update(override)
    return replies


def _tree_and_head(repo: Path) -> tuple[str, str]:
    head = _git(repo, "rev-parse", "HEAD")
    tree = ci_lane.code_tree(head, repo)
    assert tree is not None
    return tree, head


def test_bookkeeping_lane_trusts_a_recorded_equal_tree(repo: Path) -> None:
    forge = _Forge(_hit_replies(*_tree_and_head(repo)))
    assert _lane(forge, repo) == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}
    assert forge.calls == [RUNS_PATH, _jobs_path(NEWEST_CI), _annotations_path(_ci_ok_check_run())]


# Review p2-r3, p2-r4: the list is ci.yml's own runs, and the branch is one query value.
def test_the_run_list_names_ci_yml_and_encodes_the_branch(repo: Path) -> None:
    head_ref = "a+b&x#y"
    tree, head = _tree_and_head(repo)
    path = _runs_path(head_ref)
    assert path.endswith("?event=pull_request&branch=a%2Bb%26x%23y&per_page=50")
    forge = _Forge(_hit_replies(tree, head, **{path: _runs_headed(head)}))
    assert _lane(forge, repo, head_ref=head_ref) == {
        "lane": "bookkeeping",
        "trusted_run": str(NEWEST_CI),
    }
    assert forge.calls[0] == path


# Review p2-r1: the trusted tree is bound to the heads GitHub reports, not to the notice alone.
def test_a_candidate_head_with_other_code_gives_no_lane(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tree, honest = _tree_and_head(repo)
    # The candidate ran on a head whose code differs (a doctored scripts/ci_lane.py, say),
    # yet its notice names this run's tree.
    doctored = _commit(repo, "scripts/ci_lane.py", "print('any tree you like')\n")
    _git(repo, "reset", "-q", "--hard", honest)
    forge = _Forge(_hit_replies(tree, doctored))
    assert _lane(forge, repo) == {}
    assert "no earlier full or light run" in capsys.readouterr().err


def test_a_candidate_head_with_an_equal_code_tree_is_trusted(repo: Path) -> None:
    """Heads differ as commits but not as code: an artifact-only step push between them."""
    tree, earlier = _tree_and_head(repo)
    later = _commit(repo, f"{ARTIFACT_ROOT}/runs/r1.yaml", "run: r1\nstep: done\n")
    assert later != earlier
    forge = _Forge(_hit_replies(tree, earlier))
    assert _lane(forge, repo) == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}


def test_a_candidate_head_missing_locally_is_fetched_by_sha(repo: Path) -> None:
    """A force-pushed-over head is in no ref the checkout fetched; classify asks for it."""
    tree, head = _tree_and_head(repo)
    origin = repo.parent / "origin"
    _git(repo.parent, "clone", "-q", "--bare", str(repo), str(origin))
    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    unreachable = _git(
        origin, "commit-tree", _git(origin, "rev-parse", "HEAD^{tree}"), "-m", "gone"
    )
    _git(repo, "remote", "add", "origin", str(origin))
    with pytest.raises(subprocess.CalledProcessError):
        _git(repo, "cat-file", "-e", f"{unreachable}^{{commit}}")
    forge = _Forge(_hit_replies(tree, unreachable))
    assert _lane(forge, repo) == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}


def test_a_candidate_head_that_cannot_be_fetched_gives_no_lane(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tree, _ = _tree_and_head(repo)
    forge = _Forge(_hit_replies(tree, "e" * 40))
    assert _lane(forge, repo) == {}
    assert f"candidate head {'e' * 40} could not be read" in capsys.readouterr().err


def test_an_unreadable_head_of_this_run_gives_no_lane(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tree, head = _tree_and_head(repo)
    forge = _Forge(_hit_replies(tree, head))
    # One parent: no merge^2 and no --head-sha, so this run has no head to compare.
    assert (
        ci_lane.bookkeeping_lane(
            BASE_REPO, str(PR), HEAD_REF, head, str(THIS_RUN), runner=forge, cwd=repo
        )
        == {}
    )
    assert forge.calls == []
    assert "no bookkeeping lane" in capsys.readouterr().err


def test_this_runs_head_defaults_to_the_merge_commits_second_parent(repo: Path) -> None:
    tree_before, base = _tree_and_head(repo)
    _git(repo, "checkout", "-q", "-b", "topic")
    head = _commit(repo, f"{ARTIFACT_ROOT}/runs/r1.yaml", "run: r1\nstep: done\n")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "docs/acceptance/README.md", "moved on\n")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge", "topic")
    merge = _git(repo, "rev-parse", "HEAD")
    tree = ci_lane.code_tree(merge, repo)
    assert tree == tree_before and base != head
    forge = _Forge(_hit_replies(tree, head))
    assert ci_lane.bookkeeping_lane(
        BASE_REPO, str(PR), HEAD_REF, merge, str(THIS_RUN), runner=forge, cwd=repo
    ) == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}


def test_a_failed_list_gives_no_lane(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    forge = _Forge(_hit_replies(*_tree_and_head(repo), **{RUNS_PATH: None}))
    assert _lane(forge, repo) == {}
    assert "no bookkeeping lane" in capsys.readouterr().err


def test_a_list_that_is_no_json_gives_no_lane(repo: Path) -> None:
    assert _lane(_Forge(_hit_replies(*_tree_and_head(repo), **{RUNS_PATH: "not json"})), repo) == {}


def test_a_failed_annotation_read_on_the_only_candidate_gives_no_lane(repo: Path) -> None:
    tree, head = _tree_and_head(repo)
    runs = _runs_headed(head, **{f"r{OLDER_CI}": {"conclusion": "failure"}})
    forge = _Forge(
        _hit_replies(tree, head, **{RUNS_PATH: runs, _annotations_path(_ci_ok_check_run()): None})
    )
    assert _lane(forge, repo) == {}


def test_a_failed_jobs_read_makes_that_candidate_untrusted_only(repo: Path) -> None:
    tree, head = _tree_and_head(repo)
    older_jobs = copy.deepcopy(JOBS_PAYLOAD)
    older_ci_ok = 141500000001
    ci_ok = next(j for j in older_jobs["jobs"] if j["name"] == "ci-ok")
    ci_ok["check_run_url"] = f"https://api.github.com/repos/{BASE_REPO}/check-runs/{older_ci_ok}"
    forge = _Forge(
        {
            RUNS_PATH: _runs_headed(head),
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
    tree, head = _tree_and_head(repo)
    if isinstance(annotations, list):
        annotations = [
            dict(a, message=a["message"].replace("full x", f"full {tree}")) for a in annotations
        ]
    runs = _runs_headed(head, **{f"r{OLDER_CI}": {"conclusion": "failure"}})
    forge = _Forge(
        _hit_replies(
            tree, head, **{RUNS_PATH: runs, _annotations_path(_ci_ok_check_run()): annotations}
        )
    )
    assert _lane(forge, repo) == {}


def test_a_ci_ok_that_did_not_succeed_is_not_trusted(repo: Path) -> None:
    tree, head = _tree_and_head(repo)
    jobs = copy.deepcopy(JOBS_PAYLOAD)
    next(j for j in jobs["jobs"] if j["name"] == "ci-ok")["conclusion"] = "failure"
    runs = _runs_headed(head, **{f"r{OLDER_CI}": {"conclusion": "failure"}})
    forge = _Forge(_hit_replies(tree, head, **{RUNS_PATH: runs, _jobs_path(NEWEST_CI): jobs}))
    assert _lane(forge, repo) == {}
    assert _annotations_path(_ci_ok_check_run()) not in forge.calls


def test_an_unreadable_merge_commit_gives_no_lane(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    forge = _Forge(_hit_replies("a" * 64, head))
    assert (
        ci_lane.bookkeeping_lane(
            BASE_REPO,
            str(PR),
            HEAD_REF,
            "0" * 40,
            str(THIS_RUN),
            runner=forge,
            cwd=repo,
            head_sha=head,
        )
        == {}
    )
    assert forge.calls == []


@pytest.mark.parametrize(
    "path", [b"docs/carriage\rreturn.md", b"docs/latin1-\xe9.md"], ids=["cr", "not utf-8"]
)
def test_a_merge_commit_fr_reads_differently_gives_no_lane(
    repo: Path, path: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    merge = _commit_raw_path(repo, path)
    forge = _Forge(_hit_replies("a" * 64, head))
    assert (
        ci_lane.bookkeeping_lane(
            BASE_REPO,
            str(PR),
            HEAD_REF,
            merge,
            str(THIS_RUN),
            runner=forge,
            cwd=repo,
            head_sha=head,
        )
        == {}
    )
    assert forge.calls == []
    assert "no bookkeeping lane" in capsys.readouterr().err


def test_gh_that_cannot_run_gives_no_lane(repo: Path) -> None:
    def broken(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        raise OSError("no gh")

    merge = _git(repo, "rev-parse", "HEAD")
    assert (
        ci_lane.bookkeeping_lane(
            BASE_REPO,
            str(PR),
            HEAD_REF,
            merge,
            str(THIS_RUN),
            runner=broken,
            cwd=repo,
            head_sha=merge,
        )
        == {}
    )


# ── classify wires it in after deferred, before the diff lane (R11, R16) ──


def _classify(
    clone: Path, forge: Any, *extra: str, env: dict[str, str] | None = None
) -> dict[str, str]:
    out = clone.parent / "github_output"
    out.write_text("")
    code = ci_lane.main(
        ["classify", "--base", "main", *extra],
        cwd=clone,
        env={"GITHUB_OUTPUT": str(out), "GITHUB_RUN_ID": str(THIS_RUN), **(env or {})},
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
    _commit(clone, f"{ARTIFACT_ROOT}/runs/r1.yaml", "run: r1\nstep: deliver\n")
    return clone


PR_ARGS = ("--pr", str(PR), "--repo", BASE_REPO, "--head-ref", HEAD_REF)


def _clone_hit(clone: Path, tree: str | None = None) -> tuple[str, _ForgeWithPr]:
    """The clone's HEAD as both the merge commit and the PR head (one parent), and a forge
    whose candidates ran on that same head and recorded *tree* (default: its own)."""
    merge = _git(clone, "rev-parse", "HEAD")
    own = ci_lane.code_tree(merge, clone)
    assert own is not None
    return merge, _ForgeWithPr(_hit_replies(tree or own, merge))


def test_classify_emits_bookkeeping_and_the_trusted_run(pr_clone: Path) -> None:
    merge, forge = _clone_hit(pr_clone)
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}


def test_classify_reads_the_merge_sha_from_github_sha(pr_clone: Path) -> None:
    merge, forge = _clone_hit(pr_clone)
    out = pr_clone.parent / "github_output"
    out.write_text("")
    env = {"GITHUB_OUTPUT": str(out), "GITHUB_RUN_ID": str(THIS_RUN), "GITHUB_SHA": merge}
    argv = ["classify", "--base", "main", *PR_ARGS, "--head-sha", merge]
    assert ci_lane.main(argv, cwd=pr_clone, env=env, runner=forge) == 0
    assert "lane=bookkeeping" in out.read_text()


def test_classify_falls_through_to_the_diff_lane_without_a_trusted_run(pr_clone: Path) -> None:
    merge, forge = _clone_hit(pr_clone, "c" * 64)
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "light"}


# Review p2-r1, end to end: the notice names this run's tree, but the run that wrote it had
# another head code tree, so classify takes the diff lane.
def test_classify_does_not_trust_a_notice_from_other_head_code(pr_clone: Path) -> None:
    merge, forge = _clone_hit(pr_clone)
    doctored = _commit(pr_clone, "scripts/ci_lane.py", "print('lies')\n")
    _git(pr_clone, "reset", "-q", "--hard", merge)
    forge.replies[RUNS_PATH] = _runs_headed(doctored)
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "light"}


def test_classify_defers_before_looking_for_a_trusted_run(pr_clone: Path) -> None:
    merge, forge = _clone_hit(pr_clone)
    forge.replies[f"repos/{BASE_REPO}/pulls/{PR}"]["draft"] = True
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "deferred"}
    assert RUNS_PATH not in forge.calls


def test_classify_without_a_head_ref_looks_for_no_trusted_run(pr_clone: Path) -> None:
    merge, forge = _clone_hit(pr_clone)
    lane = _classify(pr_clone, forge, "--pr", str(PR), "--repo", BASE_REPO, "--merge-sha", merge)
    assert lane == {"lane": "light"}
    assert RUNS_PATH not in forge.calls


# ── record (R12) ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("lane", ["full", "light", "bookkeeping", "reused"])
def test_record_prints_the_notice_ci_ok_carries(
    repo: Path, lane: str, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    assert ci_lane.main(["record", "--lane", lane, "--rev", head], cwd=repo, env={}) == 0
    out = capsys.readouterr().out
    tree = fr_code_tree.code_tree(repo, head)
    merge_tree = _git(repo, "rev-parse", f"{head}^{{tree}}")
    assert out == f"::notice title=ci-lane::{lane} {tree} {merge_tree}\n"
    assert ci_lane.parse_notice(out.split("::", 2)[2].strip()) == (lane, tree, merge_tree)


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


# Review p2-r5: a commit whose code tree fr would read differently records no tree.
@pytest.mark.parametrize(
    "path", [b"docs/carriage\rreturn.md", b"docs/latin1-\xe9.md"], ids=["cr", "not utf-8"]
)
def test_record_records_no_tree_for_a_path_fr_reads_differently(
    repo: Path, path: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    rev = _commit_raw_path(repo, path)
    assert ci_lane.main(["record", "--lane", "full", "--rev", rev], cwd=repo, env={}) == 0
    out = capsys.readouterr().out
    assert "::notice" not in out
    assert out == (
        "::warning title=ci-lane::no lane recorded: a path in the tree is not UTF-8 "
        "or holds a carriage return\n"
    )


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


LIVE_NOTICE: list[dict[str, Any]] = json.loads(
    (FIXTURES / "annotations_ci_ok_notice.json").read_text("utf-8")
)


def test_the_live_ci_lane_notice_reads_as_the_lane_and_tree() -> None:
    # Review p2-r6: GitHub returns a `::notice title=ci-lane::` line printed in ci-ok as an
    # annotation on ci-ok's check run, title and message untouched. The capture is that
    # run's real annotation list; only the job list's ci-ok conclusion is set to success.
    jobs = json.loads(json.dumps(JOBS_PAYLOAD))
    ci_ok = next(j for j in jobs["jobs"] if j["name"] == "ci-ok")
    ci_ok["conclusion"] = "success"
    ci_ok["check_run_url"] = (
        "https://api.github.com/repos/derio-net/super-fr/check-runs/141695978448"
    )

    def runner(argv: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        path = argv[-1]
        body = LIVE_NOTICE if "/annotations" in path else jobs
        return subprocess.CompletedProcess(argv, 0, json.dumps(body), "")

    text, conclusion = ci_lane._ci_ok_record(runner, BASE_REPO, 46372706345)
    assert conclusion == "success"
    parsed = ci_lane.parse_notice(text)
    assert parsed is not None
    lane, tree, merge_tree = parsed
    assert merge_tree is None  # captured before the amendment: a two-token notice
    assert lane == "full"
    assert len(tree) == 64 and all(c in "0123456789abcdef" for c in tree)


# ── reused_run: the sixth lane (R23) ──────────────────────────────────────

# The captured newest CI run's head: the sha a reused run must equal.
HEAD_SHA = next(r["head_sha"] for r in RUNS["workflow_runs"] if r["id"] == NEWEST_CI)
GREEN = (f"full {TREE} {MERGE_TREE}", "success")


def _reuse(
    runs: object,
    records: dict[int, Any],
    *,
    this_run: int = THIS_RUN,
    head_sha: str = HEAD_SHA,
    merge_tree: str = MERGE_TREE,
) -> int | None:
    return ci_lane.reused_run(runs, records, PR, TREE, merge_tree, BASE_REPO, this_run, head_sha)


def _older_on_this_head(**newest: Any) -> dict[str, Any]:
    """The captured list with the older CI run moved onto the newest one's head and *newest*
    applied to the newest CI run."""
    return _runs(**{f"r{OLDER_CI}": {"head_sha": HEAD_SHA}, f"r{NEWEST_CI}": newest})


@pytest.mark.parametrize("lane", ["full", "light"])
def test_reuses_a_green_run_of_the_same_head_sha_and_merge_tree(lane: str) -> None:
    notice = (f"{lane} {TREE} {MERGE_TREE}", "success")
    assert _reuse(RUNS, _notices(**{f"r{NEWEST_CI}": notice})) == NEWEST_CI


def test_does_not_reuse_a_run_of_another_head_sha() -> None:
    assert _reuse(RUNS, _notices(**{f"r{NEWEST_CI}": GREEN}), head_sha="0" * 40) is None


def test_does_not_reuse_when_only_the_code_tree_is_equal() -> None:
    # The base moved by records alone: the code tree is equal, the merge tree is not.
    records = _notices(**{f"r{NEWEST_CI}": GREEN})
    assert _reuse(RUNS, records, merge_tree=OTHER_MERGE_TREE) is None


def test_a_two_token_notice_is_never_reused_but_still_trusted_for_bookkeeping() -> None:
    records = _notices(**{f"r{NEWEST_CI}": (f"full {TREE}", "success")})
    assert _reuse(RUNS, records) is None
    assert _find(RUNS, records) == NEWEST_CI


def test_a_newer_red_run_on_identical_inputs_blocks_reuse() -> None:
    runs = _older_on_this_head(conclusion="failure")
    records = _notices(
        **{
            f"r{NEWEST_CI}": (f"full {TREE} {MERGE_TREE}", "failure"),
            f"r{OLDER_CI}": GREEN,
        }
    )
    assert _reuse(runs, records) is None


@pytest.mark.parametrize("conclusion", ["failure", "timed_out", "action_required"])
def test_a_newer_red_run_whose_inputs_cannot_be_read_blocks_reuse(conclusion: str) -> None:
    runs = _older_on_this_head(conclusion=conclusion)
    records = _notices(**{f"r{NEWEST_CI}": (None, None), f"r{OLDER_CI}": GREEN})
    with pytest.raises(ci_lane.RecordUnreadableError):
        _reuse(runs, records)


def test_a_newer_red_run_on_another_merge_tree_does_not_block() -> None:
    runs = _older_on_this_head(conclusion="failure")
    records = _notices(
        **{
            f"r{NEWEST_CI}": (f"full {TREE} {OTHER_MERGE_TREE}", "failure"),
            f"r{OLDER_CI}": GREEN,
        }
    )
    assert _reuse(runs, records) == OLDER_CI


@pytest.mark.parametrize(
    "newest",
    [
        {"conclusion": "cancelled"},
        {"conclusion": "skipped"},
        {"status": "in_progress", "conclusion": None},
    ],
    ids=["cancelled", "skipped", "in progress"],
)
def test_a_newer_cancelled_skipped_or_unfinished_run_is_passed_over(newest: dict) -> None:
    runs = _older_on_this_head(**newest)
    assert _reuse(runs, _notices(**{f"r{OLDER_CI}": GREEN})) == OLDER_CI


@pytest.mark.parametrize("lane", ["bookkeeping", "reused", "landed", "deferred"])
def test_never_reuses_a_run_that_trusted_another(lane: str) -> None:
    records = _notices(**{f"r{NEWEST_CI}": (f"{lane} {TREE} {MERGE_TREE}", "success")})
    assert _reuse(RUNS, records) is None


def test_never_reuses_a_notice_of_another_code_tree() -> None:
    records = _notices(**{f"r{NEWEST_CI}": (f"full {OTHER_TREE} {MERGE_TREE}", "success")})
    assert _reuse(RUNS, records) is None


def test_never_reuses_a_run_whose_ci_ok_did_not_succeed() -> None:
    records = _notices(**{f"r{NEWEST_CI}": (f"full {TREE} {MERGE_TREE}", "failure")})
    assert _reuse(RUNS, records) is None


@pytest.mark.parametrize(
    ("edit", "why"),
    [
        ({"path": ".github/workflows/acceptance-report.yml"}, "another workflow"),
        ({"pull_requests": [{"number": PR + 1}]}, "another PR"),
        ({"head_repository": {"full_name": "fork/super-fr"}}, "a fork"),
    ],
)
def test_never_reuses_a_run_that_does_not_qualify(edit: dict[str, Any], why: str) -> None:
    runs = _runs(**{f"r{NEWEST_CI}": edit})
    assert _reuse(runs, _notices(**{f"r{NEWEST_CI}": GREEN})) is None, why


def test_never_reuses_this_run() -> None:
    assert _reuse(RUNS, _notices(**{f"r{NEWEST_CI}": GREEN}), this_run=NEWEST_CI) is None


@pytest.mark.parametrize("payload", [None, [], {"workflow_runs": "x"}])
def test_a_runs_payload_of_another_shape_reuses_nothing(payload: object) -> None:
    assert _reuse(payload, _notices(**{f"r{NEWEST_CI}": GREEN})) is None


def test_an_unreadable_green_record_on_this_head_reuses_nothing() -> None:
    runs = _older_on_this_head()
    records = _notices(**{f"r{NEWEST_CI}": (None, None), f"r{OLDER_CI}": GREEN})
    with pytest.raises(ci_lane.RecordUnreadableError):
        _reuse(runs, records)


@pytest.mark.parametrize("lane", ["bookkeeping", "reused"])
def test_a_newer_green_run_that_rested_on_another_is_passed_over(lane: str) -> None:
    # Review p1-r1: marked ready (reused), then reopened: the reopened run still reuses
    # the full run the reused one rested on.
    runs = _older_on_this_head()
    records = _notices(
        **{f"r{NEWEST_CI}": (f"{lane} {TREE} {MERGE_TREE}", "success"), f"r{OLDER_CI}": GREEN}
    )
    assert _reuse(runs, records) == OLDER_CI


@pytest.mark.parametrize("how", ["no jobs reply", "no ci-lane annotation"])
def test_an_unreadable_candidate_gives_neither_reused_nor_bookkeeping(
    pr_clone: Path, how: str
) -> None:
    # Review p1-r2, lens l-tests-r3: R23, "on any failed read neither is chosen", even when
    # an older green run would qualify for bookkeeping. A real forge, no mocked lane: the
    # newest candidate's record cannot be read while the older one is a green full run.
    merge, forge = _clone_reuse(pr_clone)
    runs = forge.replies[RUNS_PATH]
    older = [r["id"] for r in runs["workflow_runs"] if r["id"] == OLDER_CI]
    assert older, "the fixture's older green CI run is a candidate"
    if how == "no jobs reply":
        del forge.replies[_jobs_path(NEWEST_CI)]
    else:
        jobs, check_run = _jobs_with_ci_ok("success", 900000000001)
        forge.replies[_jobs_path(NEWEST_CI)] = jobs
        forge.replies[_annotations_path(check_run)] = list(ANNOTATIONS)
    # Without the newest run's record, bookkeeping alone would trust the older run.
    assert (
        ci_lane.bookkeeping_run(
            runs,
            ci_lane._LazyRecords(forge, BASE_REPO),
            PR,
            str(ci_lane.code_tree(merge, pr_clone)),
            BASE_REPO,
            THIS_RUN,
            str(ci_lane.code_tree(merge, pr_clone)),
            ci_lane._HeadTrees(pr_clone),
        )
        == OLDER_CI
    )
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "light"}


def _jobs_with_ci_ok(conclusion: str, check_run: int) -> tuple[dict[str, Any], int]:
    """The captured jobs payload with ci-ok's conclusion and check run replaced."""
    jobs = copy.deepcopy(JOBS_PAYLOAD)
    for job in jobs["jobs"]:
        if job["name"] == "ci-ok":
            job["conclusion"] = conclusion
            job["check_run_url"] = (
                f"https://api.github.com/repos/{BASE_REPO}/check-runs/{check_run}"
            )
    return jobs, check_run


# ── classify: reused before bookkeeping (R23) ─────────────────────────────


def _merge_tree(root: Path, rev: str) -> str:
    return _git(root, "rev-parse", f"{rev}^{{tree}}")


def _clone_reuse(clone: Path, merge_tree: str | None = None) -> tuple[str, _ForgeWithPr]:
    """A forge whose newest candidate ran on the clone's HEAD and recorded its code tree and
    *merge_tree* (default: the HEAD's own)."""
    merge = _git(clone, "rev-parse", "HEAD")
    own = ci_lane.code_tree(merge, clone)
    assert own is not None
    notice = f"full {own} {merge_tree or _merge_tree(clone, merge)}"
    forge = _ForgeWithPr(
        _hit_replies(
            own,
            merge,
            **{_annotations_path(_ci_ok_check_run()): [*ANNOTATIONS, _notice_annotation(notice)]},
        )
    )
    return merge, forge


def test_classify_emits_reused_and_the_run_it_reuses(pr_clone: Path) -> None:
    merge, forge = _clone_reuse(pr_clone)
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "reused", "trusted_run": str(NEWEST_CI)}
    assert forge.calls.count(RUNS_PATH) == 1


def test_classify_takes_bookkeeping_when_the_base_moved_by_records(pr_clone: Path) -> None:
    merge, forge = _clone_reuse(pr_clone, OTHER_MERGE_TREE)
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}
    assert forge.calls.count(RUNS_PATH) == 1


def test_classify_reuses_with_the_head_read_from_the_merge_commit(pr_clone: Path) -> None:
    head = _git(pr_clone, "rev-parse", "HEAD")
    _git(pr_clone, "checkout", "-q", "-b", "merge", "HEAD~1")
    _git(pr_clone, "merge", "-q", "--no-ff", "-m", "merge", head)
    merge = _git(pr_clone, "rev-parse", "HEAD")
    own = ci_lane.code_tree(merge, pr_clone)
    notice = f"full {own} {_merge_tree(pr_clone, merge)}"
    forge = _ForgeWithPr(
        _hit_replies(
            str(own),
            head,
            **{_annotations_path(_ci_ok_check_run()): [*ANNOTATIONS, _notice_annotation(notice)]},
        )
    )
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge)
    assert lane == {"lane": "reused", "trusted_run": str(NEWEST_CI)}


def test_classify_defers_before_reuse(pr_clone: Path) -> None:
    merge, forge = _clone_reuse(pr_clone)
    forge.replies[f"repos/{BASE_REPO}/pulls/{PR}"]["draft"] = True
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "deferred"}


def test_a_failed_runs_read_gives_neither_reused_nor_bookkeeping(pr_clone: Path) -> None:
    merge, forge = _clone_reuse(pr_clone)
    del forge.replies[RUNS_PATH]
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane == {"lane": "light"}


# ── verdict: the reused lane (R14, R23) ───────────────────────────────────


def _reused(**results: str) -> dict[str, dict[str, object]]:
    needs = {
        job: {"result": "success" if job == "classify" else "skipped", "outputs": {}}
        for job in _ci_ok_needs()
    }
    for job, result in results.items():
        needs[job.replace("_", "-")]["result"] = result
    return needs


def test_reused_passes_on_classify_alone() -> None:
    ok, reason = ci_lane.verdict("reused", _reused())
    assert ok, reason
    assert "reused" in ci_lane.LANES and "reused" not in ci_lane.TRUSTED_LANES


@pytest.mark.parametrize("bad", ["skipped", "failure", "cancelled"])
def test_reused_needs_classify(bad: str) -> None:
    ok, reason = ci_lane.verdict("reused", _reused(classify=bad))
    assert not ok
    assert "classify" in reason


@pytest.mark.parametrize("job", ["validate-artifacts", "lint", "test"])
@pytest.mark.parametrize("bad", ["failure", "cancelled"])
def test_reused_fails_on_any_failed_or_cancelled_job(job: str, bad: str) -> None:
    ok, reason = ci_lane.verdict("reused", _reused(**{job: bad}))
    assert not ok
    assert job in reason


def test_the_verdict_names_the_run_reused(capsys: pytest.CaptureFixture[str]) -> None:
    env = {"LANE": "reused", "NEEDS": json.dumps(_reused()), "TRUSTED_RUN": "46318842489"}
    assert ci_lane.main(["verdict"], env=env) == 0
    line = capsys.readouterr().out.strip()
    assert len(line.splitlines()) == 1
    assert "reused" in line and "reuses run 46318842489" in line


# ── lens review: the reused lane's reads and re-runs (R23) ────────────────


def test_a_head_git_cannot_read_as_a_commit_gives_neither_lane(
    pr_clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Lens l-docs-accuracy-r1: a failed git read in the reused walk is a failed read, so
    # bookkeeping is not chosen either. The head given is the commit's TREE: its code tree
    # reads (ls-tree takes a tree), its `^{commit}` does not.
    merge, forge = _clone_reuse(pr_clone)
    tree_id = _merge_tree(pr_clone, merge)
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", tree_id)
    assert lane == {"lane": "light"}
    err = capsys.readouterr().err
    assert "git rev-parse" in err and "neither reused nor bookkeeping" in err


def test_ci_ok_record_reads_a_red_runs_notice_with_any_conclusion() -> None:
    # Lens l-tests-r2.
    notice = f"full {TREE} {MERGE_TREE}"
    jobs, check_run = _jobs_with_ci_ok("failure", 900000000002)
    forge = _Forge(
        {
            _jobs_path(NEWEST_CI): jobs,
            _annotations_path(check_run): [*ANNOTATIONS, _notice_annotation(notice)],
        }
    )
    assert ci_lane._ci_ok_record(forge, BASE_REPO, NEWEST_CI, any_conclusion=True) == (
        notice,
        "failure",
    )
    assert ci_lane._ci_ok_record(forge, BASE_REPO, NEWEST_CI) == (None, "failure")


def test_classify_does_not_reuse_past_a_newer_red_run_of_this_merge_tree(
    pr_clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Lens l-tests-r2: the newest run on this head is red and its readable notice names
    # this merge tree; an older green full run on the same inputs exists. No reused, and
    # no error: the red run's record was read.
    merge, forge = _clone_reuse(pr_clone)
    own = ci_lane.code_tree(merge, pr_clone)
    notice = f"full {own} {_merge_tree(pr_clone, merge)}"
    for run in forge.replies[RUNS_PATH]["workflow_runs"]:
        if run["id"] == NEWEST_CI:
            run["conclusion"] = "failure"
    jobs, check_run = _jobs_with_ci_ok("failure", 900000000003)
    forge.replies[_jobs_path(NEWEST_CI)] = jobs
    forge.replies[_annotations_path(check_run)] = [*ANNOTATIONS, _notice_annotation(notice)]
    lane = _classify(pr_clone, forge, *PR_ARGS, "--merge-sha", merge, "--head-sha", merge)
    assert lane.get("lane") != "reused"
    assert lane == {"lane": "bookkeeping", "trusted_run": str(OLDER_CI)}
    assert "neither reused nor bookkeeping" not in capsys.readouterr().err


@pytest.mark.parametrize(
    ("replies", "cause"),
    [
        ({}, "the jobs read failed"),
        ({"jobs": []}, "no ci-ok job"),
        ("two", "2 ci-ok jobs"),
        ("no-notice", "0 ci-lane notices"),
        ("two-notices", "2 ci-lane notices"),
        ("garbage", "a ci-lane notice that does not parse"),
    ],
    ids=["read failed", "no ci-ok", "two ci-oks", "no notice", "two notices", "garbage"],
)
def test_an_unreadable_record_says_its_cause(
    replies: Any, cause: str, capsys: pytest.CaptureFixture[str]
) -> None:
    # Lens l-errors-r3: each unreadable case is named on stderr and in the refusal.
    jobs, check_run = _jobs_with_ci_ok("success", 900000000004)
    forge_replies: dict[str, Any] = {}
    if replies == "two":
        jobs["jobs"].append(next(j for j in jobs["jobs"] if j["name"] == "ci-ok"))
        forge_replies[_jobs_path(NEWEST_CI)] = jobs
    elif replies == "no-notice":
        forge_replies[_jobs_path(NEWEST_CI)] = jobs
        forge_replies[_annotations_path(check_run)] = list(ANNOTATIONS)
    elif replies == "two-notices":
        forge_replies[_jobs_path(NEWEST_CI)] = jobs
        forge_replies[_annotations_path(check_run)] = [
            _notice_annotation(f"full {TREE} {MERGE_TREE}"),
            _notice_annotation(f"full {TREE} {MERGE_TREE}"),
        ]
    elif replies == "garbage":
        forge_replies[_jobs_path(NEWEST_CI)] = jobs
        forge_replies[_annotations_path(check_run)] = [_notice_annotation("not a notice")]
    elif replies:
        forge_replies[_jobs_path(NEWEST_CI)] = replies
    records = ci_lane._LazyRecords(_Forge(forge_replies), BASE_REPO, any_conclusion=True)
    with pytest.raises(ci_lane.RecordUnreadableError) as caught:
        _reuse(RUNS, records)
    assert f"run {NEWEST_CI}: {cause}" in str(caught.value)
    assert f"run {NEWEST_CI}: {cause}" in capsys.readouterr().err


def test_a_re_run_attempt_never_reuses(pr_clone: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Lens l-security-r1: "Re-run all jobs" on a red run keeps its id, so the walk drops it
    # and would reach an older green run on the same inputs. A run attempt above 1 reuses
    # nothing; bookkeeping still applies.
    merge, forge = _clone_reuse(pr_clone)
    lane = _classify(
        pr_clone,
        forge,
        *PR_ARGS,
        "--merge-sha",
        merge,
        "--head-sha",
        merge,
        env={"GITHUB_RUN_ATTEMPT": "2"},
    )
    assert lane == {"lane": "bookkeeping", "trusted_run": str(NEWEST_CI)}
    assert "attempt 2" in capsys.readouterr().err


def test_the_first_attempt_still_reuses(pr_clone: Path) -> None:
    merge, forge = _clone_reuse(pr_clone)
    lane = _classify(
        pr_clone,
        forge,
        *PR_ARGS,
        "--merge-sha",
        merge,
        "--head-sha",
        merge,
        env={"GITHUB_RUN_ATTEMPT": "1"},
    )
    assert lane == {"lane": "reused", "trusted_run": str(NEWEST_CI)}


@pytest.mark.parametrize("conclusion", ["cancelled", "skipped"])
def test_a_cancelled_re_run_blocks_reuse(conclusion: str) -> None:
    # Lens l-security-r1: a re-run that was cancelled hides its earlier attempt, which may
    # have been red; only a first attempt's cancelled or skipped conclusion is passed over.
    runs = _older_on_this_head(conclusion=conclusion, run_attempt=2)
    assert _reuse(runs, _notices(**{f"r{OLDER_CI}": GREEN})) is None
    runs = _older_on_this_head(conclusion=conclusion, run_attempt=1)
    assert _reuse(runs, _notices(**{f"r{OLDER_CI}": GREEN})) == OLDER_CI
