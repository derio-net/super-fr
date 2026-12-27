"""scripts/changes.py finds a fragment in both layouts of the `fr` branch (spec
2026-12-12-fr-branch-layout R25): the old tree for a PR merged before the conversion, and
`features/<month>/<name>/change.yaml` by `branch` and `fork` after it."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import layout
from fr.artifacts.feature_kind import FeatureFile, render_feature
from fr.placement.pushlog import PushLog, PushLogCutError
from fr.release_fragments import place

from tests.unit.release_fragments_support import Sandbox, feature, fragment, merged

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


def test_load_released_reads_both_layouts_at_the_merge(repo: Path) -> None:
    old = changes.fr_fragment_path("feat/old")
    first = _commit(repo, {old: FRAG}, "2026-01-01T00:00:00Z")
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
         "mergedAt": "2026-01-02T00:00:00Z", "frCommit": first},
        {"number": 2, "headRefName": "feat/new", "isCrossRepository": False,
         "mergedAt": "2026-12-02T00:00:00Z", "frCommit": tip},
    ]  # fmt: skip
    found, missing, _ = changes.load_released(repo, prs, tip)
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
         "mergedAt": f"2026-12-0{n + 2}T12:00:00Z", "frCommit": tip}
        for n in range(4)
    ]  # fmt: skip
    found, missing, _ = changes.load_released(repo, prs, tip)
    assert len(found) == 4 and not missing
    reads = [c for c in calls if c[-2:] == ["cat-file", "--batch"]]
    assert len(reads) == 1, "every feature.yaml is read once, not once for each PR"
    # a fixed number of git processes for each PR, whatever the number of features
    assert len(calls) <= 4 * 6 + 1, [c[:3] for c in calls]


# --- a git failure is no missing fragment (lens l-errors-r3) ---------------------------------


def _failing(monkeypatch: pytest.MonkeyPatch, command: str) -> None:
    real = subprocess.run

    def run(argv: list[str], *args: object, **kw: object) -> object:
        if argv[:2] == ["git", command]:
            return subprocess.CompletedProcess(argv, 128, b"", b"fatal: broken")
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
        changes.fragment_path_at(repo, tip, "feat/a")
    prs = [{"number": 7, "headRefName": "feat/a", "isCrossRepository": False,
            "mergedAt": "2026-12-02T00:00:00Z", "frCommit": tip}]  # fmt: skip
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
        changes._claims_of(repo, "b" * 40, {"features/2026-12/a/feature.yaml": "a" * 40})


def _commit_raw(repo: Path, files: dict[str, tuple[str, bytes]]) -> str:
    """A commit of *files* (path -> git mode and content) made in the index, for names and modes
    this file system may refuse; a `160000` entry's content is the commit it names."""
    index = b""
    for rel, (mode, data) in files.items():
        oid = data if mode == "160000" else subprocess.run(
            ["git", "hash-object", "-w", "--stdin"], cwd=repo, input=data, check=True,
            capture_output=True).stdout.strip()  # fmt: skip
        index += mode.encode() + b" " + oid + b"\t" + os.fsencode(rel) + b"\0"
    subprocess.run(["git", "update-index", "-z", "--index-info"], cwd=repo, input=index,
                   check=True)  # fmt: skip
    _git(repo, "commit", "-q", "-m", "x")
    return _git(repo, "rev-parse", "HEAD")


def test_a_path_that_is_not_utf8_elsewhere_harms_no_release(repo: Path) -> None:
    """Lens l-security-r3: any writer of `fr` pushes one, and the commit stays in the history."""
    changes._CLAIMS.clear()
    odd = "features/2026-12/x\udce9"
    sha = _commit_raw(repo, {
        "features/2026-11/a/feature.yaml": ("100644", _feature("feat/a").encode()),
        "features/2026-11/a/change.yaml": ("100644", FRAG.encode()),
        "features/2026-12/a/feature.yaml": ("100644", _feature("feat/a").encode()),
        "features/2026-12/a/change.yaml": ("100644", FRAG.encode()),
        f"{odd}/feature.yaml": ("100644", _feature("feat/b").encode()),
        f"{odd}/change.yaml": ("100644", FRAG.replace("patch", "minor").encode()),
    })  # fmt: skip
    assert changes.fragment_path_at(repo, sha, "feat/a") == "features/2026-12/a/change.yaml"
    prs = [merged(1, "2026-12-02T00:00:00Z", frCommit=sha),
           merged(2, "2026-12-02T00:00:00Z", head="feat/b", frCommit=sha)]  # fmt: skip
    found, missing, _ = changes.load_released(repo, prs, sha)
    assert [f.bump for f in found] == ["patch", "minor"] and not missing


def test_a_message_shows_a_file_name_of_fr_as_text(repo: Path) -> None:
    """Lens l-tests-r10: any writer of `fr` picks the name, and the driver and the check's issue
    print the message."""
    changes._CLAIMS.clear()
    odd = "features/2026-12/x\x1b]0;\udce9\u0430"
    sha = _commit_raw(repo, {
        f"{odd}/feature.yaml": ("100644", _feature("feat/a").encode()),
        f"{odd}/change.yaml": ("100644", FRAG.replace("patch", "huge").encode()),
    })  # fmt: skip
    with pytest.raises(changes.FragmentError, match="change.yaml") as refused:
        changes.load_released(repo, [merged(1, "2026-12-02T00:00:00Z", frCommit=sha)], sha)
    assert str(refused.value).isprintable() and str(refused.value).isascii()


@pytest.mark.parametrize("name", ["change.yaml", "feature.yaml"])
def test_a_listed_file_git_cannot_show_is_said_not_missed(repo: Path, name: str) -> None:
    """Lens l-errors-r2: the listing names it, so it is there: a release without it is wrong."""
    changes._CLAIMS.clear()
    files = {"features/2026-12/a/feature.yaml": _feature("feat/a"),
             "features/2026-12/a/change.yaml": FRAG}  # fmt: skip
    tip = _commit(repo, files, "2026-12-01T00:00:00Z")
    path = f"features/2026-12/a/{name}"
    blob = _git(repo, "rev-parse", f"{tip}:{path}")
    (repo / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
    pr = merged(7, "2026-12-02T00:00:00Z", frCommit=tip)
    with pytest.raises(changes.GitReadError) as caught:
        changes.load_released(repo, [pr], tip)
    for said in ("#7 (feat/a)", tip[:12], path):
        assert said in str(caught.value)


def test_a_commit_listed_in_place_of_a_file_is_no_file(repo: Path) -> None:
    """A submodule's entry names a commit this clone does not hold: any writer of `fr` pushes
    one, and it is no fragment and no claim, never a read that fails."""
    from fr.placement.release_reader import ReleaseReader

    changes._CLAIMS.clear()
    link = ("160000", b"a" * 40)
    sha = _commit_raw(repo, {
        "features/2026-12/a/feature.yaml": ("100644", _feature("feat/a").encode()),
        "features/2026-12/a/change.yaml": link,
        "features/2026-12/b/feature.yaml": link,
        "features/2026-12/b/change.yaml": ("100644", FRAG.encode()),
    })  # fmt: skip
    found, missing, _ = changes.load_released(repo, [merged(7, "x", frCommit=sha)], sha)
    assert not found and missing == ["#7 (feat/a)"]
    assert ReleaseReader(repo).candidates(sha, "feat/a", None) == {}


def test_the_fragment_git_reads_carry_no_forge_credential(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2109: a release reads its fragments with git alone, so git never sees the token."""
    tree = {f"features/2026-{m}/a/{name}": text for m in ("11", "12")
            for name, text in (("feature.yaml", _feature("feat/a")),
                               ("change.yaml", FRAG))}  # fmt: skip
    sha = _commit(repo, tree, "2026-12-01T00:00:00Z")
    pr = {"number": 1, "headRefName": "feat/a", "isCrossRepository": False,
          "mergedAt": "2026-12-02T00:00:00Z", "frCommit": sha, "frPrevious": None}  # fmt: skip
    changes._CLAIMS.clear()
    monkeypatch.setenv("GH_TOKEN", "secret")
    seen: list[tuple[str, bool]] = []
    real = subprocess.run

    def spy(cmd: list[str], **kw: Any) -> Any:
        env = kw.get("env")
        seen.append((cmd[0], "GH_TOKEN" in (os.environ if env is None else env)))
        return real(cmd, **kw)

    monkeypatch.setattr(subprocess, "run", spy)
    found, missing, _ = changes.load_released(repo, [pr], sha)
    assert [f.bump for f in found] == ["patch"] and missing == []
    assert not changes.is_quiet(repo)
    assert seen and set(seen) == {("git", False)}


# --- the fragment that was reviewed (spec 2026-12-batch-release-fragment-pin R1, R3, R4) --------


def _box(tmp_path: Path) -> Sandbox:
    changes._CLAIMS.clear()
    return Sandbox(tmp_path / "box")


A = "features/2026-12/a"


def _feat(root: str, bump: str = "patch", summary: str = "s") -> dict[str, str | None]:
    return {
        f"{root}/feature.yaml": feature("feat/a"),
        f"{root}/change.yaml": fragment(bump, summary),
    }


def _read(box: Sandbox, prs: list[dict[str, Any]], cap: str, **kw: Any) -> Any:
    """*prs* placed by the push log, as the driver and the check place them, then read."""
    earlier = kw.pop("earlier", {p["headRefName"]: [] for p in prs})
    placed = place(prs, earlier, cap, kw.pop("log", None) or box.log(), box.git())
    return changes.load_released(box.root, placed, cap)


@pytest.mark.parametrize(
    "after",
    [
        {f"{A}/change.yaml": fragment("major", "edited")},
        {f"{A}/change.yaml": None},
    ],
)  # fmt: skip
def test_the_fragment_at_the_merge_is_read_whatever_came_after(
    tmp_path: Path, after: dict[str, str | None]
) -> None:
    box = _box(tmp_path)
    box.fr("2026-12-20T10:00:00Z", _feat(A))
    # pushed after the merge, and the second time dated before it
    box.fr("2026-12-20T12:00:00Z", after)
    tip = box.fr("2026-12-20T13:00:00Z", {f"{A}/change.yaml": fragment("major", "forged")},
                 dated="2026-12-20T10:30:00Z")  # fmt: skip
    found, missing, stale = _read(box, [merged(1, "2026-12-20T11:00:00Z")], tip)
    assert [(f.bump, f.summary) for f in found] == [("patch", "s")]
    assert not missing and not stale


def test_a_pr_merged_before_fr_existed_contributes_none(tmp_path: Path) -> None:
    box = _box(tmp_path)
    tip = box.fr("2026-12-20T10:00:00Z", _feat(A))
    found, missing, _ = _read(box, [merged(1, "2026-12-20T09:00:00Z")], tip)
    assert not found and missing == ["#1 (feat/a)"]


def test_a_reused_branch_counts_a_fragment_only_once_changed(tmp_path: Path) -> None:
    box = _box(tmp_path)
    old = "features/2026-11/a"
    box.fr("2026-12-20T10:00:00Z", _feat(old))
    # pushed after the first merge but dated long after the second: no date counts
    box.fr("2026-12-20T11:30:00Z", {"other": "x"}, dated="2026-12-21T00:00:00Z")
    tip = box.fr("2026-12-20T13:00:00Z", {"other": "y"})
    earlier = {"feat/a": [merged(1, "2026-12-20T11:00:00Z")]}
    found, _, stale = _read(box, [merged(2, "2026-12-20T12:00:00Z")], tip, earlier=earlier)
    assert not found and stale == [f"#2 (feat/a), {changes.STALE}"]
    # a new fragment pushed after the first merge, dated before it, counts
    box2 = _box(tmp_path / "2")
    box2.fr("2026-12-20T10:00:00Z", _feat(old))
    box2.fr("2026-12-20T11:30:00Z", _feat(A, "minor", "new"), dated="2026-12-19T00:00:00Z")
    tip = box2.fr("2026-12-20T13:00:00Z")
    found, _, stale = _read(box2, [merged(2, "2026-12-20T12:00:00Z")], tip, earlier=earlier)
    assert [f.summary for f in found] == ["new"] and not stale


def _cut(moves: list[Any]) -> Iterator[Any]:
    yield from moves
    raise PushLogCutError("cut")


def test_a_previous_merge_older_than_the_log_counts_only_a_changed_fragment(
    tmp_path: Path,
) -> None:
    earlier = {"feat/a": [merged(1, "2026-12-20T09:30:00Z")]}
    for changed in (False, True):
        box = _box(tmp_path / str(changed))
        box.fr("2026-12-20T09:00:00Z", _feat(A))
        box.fr("2026-12-20T10:00:00Z", {"other": "x"})
        box.fr("2026-12-20T11:00:00Z", _feat(A, "minor", "new") if changed else {"other": "y"})
        tip = box.fr("2026-12-20T13:00:00Z")
        cut = PushLog(_cut(box.moves[:3]))  # it reaches 10:00 only
        found, _, stale = _read(box, [merged(2, "2026-12-20T12:00:00Z")], tip,
                                earlier=earlier, log=cut)  # fmt: skip
        assert [f.summary for f in found] == (["new"] if changed else [])
        # lens l-errors-r1: that merge was not read, so its fragment is not named
        assert stale == ([] if changed else [f"#2 (feat/a), {changes.STALE_CUT}"])
        assert "does not reach the earlier merge" in changes.STALE_CUT


def test_two_features_of_one_head_take_the_one_changed_last_in_history(tmp_path: Path) -> None:
    box = _box(tmp_path)
    old = "features/2026-11/a"
    box.fr("2026-12-20T10:00:00Z", _feat(A, "minor", "first"), dated="2026-12-25T00:00:00Z")
    box.fr("2026-12-20T11:00:00Z", _feat(old, "major", "last"), dated="2026-12-01T00:00:00Z")
    # a later push to another file of the first feature changes nothing
    tip = box.fr("2026-12-20T12:00:00Z", {f"{A}/spec.md": "x"}, dated="2026-12-26T00:00:00Z")
    assert changes.fragment_path_at(box.root, tip, "feat/a") == f"{old}/change.yaml"
    found, _, _ = _read(box, [merged(1, "2026-12-20T12:30:00Z")], tip)
    assert [f.summary for f in found] == ["last"]


def test_facts_with_no_fr_commit_are_read_at_the_release_commit(tmp_path: Path) -> None:
    box = _box(tmp_path)
    box.fr("2026-12-20T10:00:00Z", _feat(A))
    tip = box.fr("2026-12-20T12:00:00Z", {f"{A}/change.yaml": fragment("major", "edited")})
    found, _, stale = changes.load_released(box.root, [merged(1, "2026-12-20T11:00:00Z")], tip)
    assert [f.summary for f in found] == ["edited"] and not stale
