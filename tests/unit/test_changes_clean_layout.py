"""scripts/changes.py finds a fragment in both layouts of the `fr` branch (spec
2026-12-12-fr-branch-layout R25): the old tree for a PR merged before the conversion, and
`features/<month>/<name>/change.yaml` by `branch` and `fork` after it."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import layout
from fr.artifacts.feature_kind import FeatureFile, render_feature

pytestmark = pytest.mark.own_artifacts

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _load():  # type: ignore[no-untyped-def]
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("changes_under_test", SCRIPTS / "changes.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["changes_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


changes = _load()


def _git(repo: Path, *args: str, when: str | None = None) -> str:
    env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else {}
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo, capture_output=True, text=True, check=True, env={**os.environ, **env},
    )  # fmt: skip
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "fr")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    return tmp_path


def _commit(repo: Path, files: dict[str, str], when: str) -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "x", when=when)
    return _git(repo, "rev-parse", "HEAD")


def _feature(branch: str, fork: str | None = None) -> str:
    return render_feature(FeatureFile(fr_schema=1, branch=branch, fork=fork))


FRAG = "schema_version: 1\nbump: patch\nsummary: s\n"


def test_the_copies_agree_with_the_layout_module() -> None:
    assert changes.FEATURE_FILE == layout.FEATURE_FILE
    assert changes.FEATURES_DIR == "features"
    assert changes.CHANGE_FILE == "change.yaml"


@pytest.mark.parametrize(
    ("branch", "fork"), [("feat/a", None), ("feat/it's-#1", None), ("fix/b", "alice")]
)
def test_the_small_reader_reads_what_fr_writes(branch: str, fork: str | None) -> None:
    assert changes.feature_claim(_feature(branch, fork)) == (branch, fork)


def test_an_old_tree_fragment_is_found(repo: Path) -> None:
    rel = changes.fr_fragment_path("feat/a")
    sha = _commit(repo, {rel: FRAG}, "2026-01-01T00:00:00Z")
    assert changes.fragment_path_at(repo, sha, "feat/a") == rel


def test_a_clean_tree_fragment_is_found_by_branch_and_fork(repo: Path) -> None:
    sha = _commit(
        repo,
        {
            "features/2026-12/a/feature.yaml": _feature("feat/a"),
            "features/2026-12/a/change.yaml": FRAG,
            "features/2026-12/alice-a/feature.yaml": _feature("feat/a", "alice"),
            "features/2026-12/alice-a/change.yaml": FRAG,
            "features/2026-12/b/feature.yaml": _feature("feat/b"),
        },
        "2026-12-01T00:00:00Z",
    )
    assert changes.fragment_path_at(repo, sha, "feat/a") == "features/2026-12/a/change.yaml"
    assert (
        changes.fragment_path_at(repo, sha, "alice:feat/a")
        == "features/2026-12/alice-a/change.yaml"
    )
    assert changes.fragment_path_at(repo, sha, "bob:feat/a") is None
    assert changes.fragment_path_at(repo, sha, "feat/b") is None  # no change.yaml


def test_a_fork_never_gets_this_repositorys_fragment(repo: Path) -> None:
    sha = _commit(
        repo,
        {
            "features/2026-12/a/feature.yaml": _feature("feat/a"),
            "features/2026-12/a/change.yaml": FRAG,
        },
        "2026-12-01T00:00:00Z",
    )
    assert changes.fragment_path_at(repo, sha, "alice:feat/a") is None


def test_a_reused_branch_name_takes_the_newest_fragment(repo: Path) -> None:
    _commit(
        repo,
        {
            "features/2026-11/a/feature.yaml": _feature("feat/a"),
            "features/2026-11/a/change.yaml": FRAG,
        },
        "2026-11-01T00:00:00Z",
    )
    sha = _commit(
        repo,
        {
            "features/2026-12/a/feature.yaml": _feature("feat/a"),
            "features/2026-12/a/change.yaml": FRAG,
        },
        "2026-12-01T00:00:00Z",
    )
    assert changes.fragment_path_at(repo, sha, "feat/a") == "features/2026-12/a/change.yaml"


def test_commit_before_follows_first_parents(repo: Path) -> None:
    base = _commit(repo, {"f": "1"}, "2026-01-01T00:00:00Z")
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, {"g": "1"}, "2026-01-02T00:00:00Z")
    _git(repo, "checkout", "-q", "fr")
    _commit(repo, {"h": "1"}, "2026-01-03T00:00:00Z")
    _git(repo, "merge", "-q", "--no-ff", "side", "-m", "m", when="2026-01-04T00:00:00Z")
    tip = _git(repo, "rev-parse", "HEAD")
    side = _git(repo, "rev-parse", "side")
    got = changes._commit_before(repo, tip, "2026-01-02T12:00:00Z")
    assert got == base or got != side  # the side branch's commit is no first-parent answer
    assert got != side


def test_load_released_reads_both_layouts_at_the_merge(repo: Path) -> None:
    old = changes.fr_fragment_path("feat/old")
    _commit(repo, {old: FRAG}, "2026-01-01T00:00:00Z")
    tip = _commit(
        repo,
        {
            "features/2026-12/new/feature.yaml": _feature("feat/new"),
            "features/2026-12/new/change.yaml": FRAG.replace("patch", "minor"),
        },
        "2026-12-01T00:00:00Z",
    )
    prs = [
        {"number": 1, "headRefName": "feat/old", "isCrossRepository": False,
         "mergedAt": "2026-01-02T00:00:00Z"},
        {"number": 2, "headRefName": "feat/new", "isCrossRepository": False,
         "mergedAt": "2026-12-02T00:00:00Z"},
    ]  # fmt: skip
    found, missing = changes.load_released(repo, prs, tip)
    assert missing == []
    assert sorted(f.bump for f in found) == ["minor", "patch"]


def test_a_key_written_twice_makes_the_file_no_claim() -> None:
    """fr's strict loader refuses a repeated key, so the feature is nobody's, never the last
    line's."""
    twice = "fr_schema: 1\nbranch: feat/a\nbranch: feat/b\n"
    assert changes.feature_claim(twice) == (None, None)
    assert changes.feature_claim("fr_schema: 1\nbranch: feat/a\nfork: x\nfork: y\n") == (None, None)
    assert changes.feature_claim("fr_schema: 1\nbranch: feat/a\n") == ("feat/a", None)


def test_a_feature_written_twice_is_not_found(repo: Path) -> None:
    sha = _commit(
        repo,
        {
            "features/2026-12/a/feature.yaml": "fr_schema: 1\nbranch: feat/a\nbranch: feat/b\n",
            "features/2026-12/a/change.yaml": FRAG,
        },
        "2026-12-01T00:00:00Z",
    )
    assert changes.fragment_path_at(repo, sha, "feat/a") is None
    assert changes.fragment_path_at(repo, sha, "feat/b") is None


def _git_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    real = subprocess.run
    calls: list[list[str]] = []

    def counting(argv, *a, **kw):  # type: ignore[no-untyped-def]
        if argv and argv[0] == "git":
            calls.append([x for x in argv if x != "-c" and x != "commit.gpgsign=false"])
        return real(argv, *a, **kw)

    monkeypatch.setattr(subprocess, "run", counting)
    return calls


def _released(repo: Path, features: int, prs: int) -> list[str]:
    files = {}
    for i in range(features):
        files[f"features/2026-12/f{i}/feature.yaml"] = _feature(f"feat/f{i}")
        files[f"features/2026-12/f{i}/change.yaml"] = FRAG
    _commit(repo, files, "2026-12-01T00:00:00Z")
    tip = ""
    for n in range(prs):  # each PR's merge is a later commit of `fr`, as a release reads them
        tip = _commit(repo, {f"other{n}": "x"}, f"2026-12-0{n + 2}T00:00:00Z")
    return [tip]


@pytest.mark.parametrize("features", [5, 40])
def test_the_git_work_per_pr_does_not_grow_with_the_features(
    repo: Path, monkeypatch: pytest.MonkeyPatch, features: int
) -> None:
    changes._CLAIMS.clear()
    (tip,) = _released(repo, features, 4)
    calls = _git_calls(monkeypatch)
    prs = [
        {"number": n, "headRefName": f"feat/f{n}", "isCrossRepository": False,
         "mergedAt": f"2026-12-0{n + 2}T12:00:00Z"}
        for n in range(4)
    ]  # fmt: skip
    found, missing = changes.load_released(repo, prs, tip)
    assert len(found) == 4 and not missing
    reads = [c for c in calls if "cat-file" in c]
    assert len(reads) == 1, "every feature.yaml is read once, not once for each PR"
    # a fixed number of git processes for each PR, whatever the number of features
    assert len(calls) <= 4 * 6 + 1, [c[:3] for c in calls]


# --- a git failure is no missing fragment (lens l-errors-r3) ---------------------------------


def _failing(monkeypatch: pytest.MonkeyPatch, command: str) -> None:
    real = subprocess.run

    def run(argv: list[str], *args: object, **kw: object) -> object:
        if argv[:2] == ["git", command]:
            raw = isinstance(kw.get("input"), bytes)
            said = b"fatal: broken" if raw else "fatal: broken"
            return subprocess.CompletedProcess(argv, 128, b"" if raw else "", said)
        return real(argv, *args, **kw)  # type: ignore[call-overload]

    monkeypatch.setattr(subprocess, "run", run)


@pytest.mark.parametrize("command", ["ls-tree", "cat-file"])
def test_a_listing_git_cannot_give_is_said_not_missed(
    repo: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    changes._CLAIMS.clear()
    files = {"features/2026-12/a/feature.yaml": _feature("feat/a"),
             "features/2026-12/a/change.yaml": FRAG}  # fmt: skip
    tip = _commit(repo, files, "2026-12-01T00:00:00Z")
    _failing(monkeypatch, command)
    with pytest.raises(changes.GitReadError, match=f"git {command}.*fatal: broken"):
        changes.clean_fragment_path(repo, tip, "feat/a")
    prs = [{"number": 7, "headRefName": "feat/a", "isCrossRepository": False,
            "mergedAt": "2026-12-02T00:00:00Z"}]  # fmt: skip
    with pytest.raises(changes.GitReadError, match=f"git {command}"):
        changes.load_released(repo, prs, tip)  # refused, never "this PR has none"


def test_a_blob_the_batch_does_not_give_is_an_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    changes._CLAIMS.clear()
    real = subprocess.run

    def short(argv: list[str], *args: object, **kw: object) -> object:
        if argv[:2] == ["git", "cat-file"]:
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        return real(argv, *args, **kw)  # type: ignore[call-overload]

    monkeypatch.setattr(subprocess, "run", short)
    with pytest.raises(changes.GitReadError, match="cat-file"):
        changes._claims_of(repo, {"a" * 40})


def test_the_fragment_git_reads_carry_no_forge_credential(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2109: a release reads its fragments with git alone, so git never sees the token."""
    tree = {f"features/2026-{m}/a/{name}": text for m in ("11", "12")
            for name, text in (("feature.yaml", _feature("feat/a")),
                               ("change.yaml", FRAG))}  # fmt: skip
    sha = _commit(repo, tree, "2026-12-01T00:00:00Z")
    pr = {"number": 1, "headRefName": "feat/a", "isCrossRepository": False,
          "mergedAt": "2026-12-02T00:00:00Z"}  # fmt: skip
    changes._CLAIMS.clear()
    monkeypatch.setenv("GH_TOKEN", "secret")
    seen: list[tuple[str, bool]] = []
    real = subprocess.run

    def spy(cmd: list[str], **kw: Any) -> Any:
        env = kw.get("env")
        seen.append((cmd[0], "GH_TOKEN" in (os.environ if env is None else env)))
        return real(cmd, **kw)

    monkeypatch.setattr(subprocess, "run", spy)
    found, missing = changes.load_released(repo, [pr], sha)
    assert [f.bump for f in found] == ["patch"] and missing == []
    assert not changes.is_quiet(repo)
    assert seen and set(seen) == {("git", False)}
