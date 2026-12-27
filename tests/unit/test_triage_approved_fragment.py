"""`fr.triage.approved_fragment`: the digest of a PR's change fragment on `fr`, now and just
before a time (spec 2026-12-batch-release-fragment-pin R6, R8 to R10), over a quiet sandbox
whose push log is recorded as it is pushed."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ghclient import HeadChange
from fr.placement.pushlog import PushLog, PushLogCutError
from fr.settings import SettingsError
from fr.triage.approved_fragment import (
    NONE,
    FragmentReader,
    NoFragments,
    PassFragments,
    Unread,
    _content_digest,
    head_of,
)
from fr.triage.gitseam import Checkout

from tests.unit.placement_product import Product, _home, quiet
from tests.unit.release_fragments_support import feature, fragment
from tests.unit.settings_repo import git

__all__ = ["_home", "quiet"]

pytestmark = pytest.mark.own_artifacts

A, B = "features/2026-12/a", "features/2026-11/a"
HEAD = ("feat/a", None)
SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


class Fr:
    """The quiet product's `fr`, pushed commit by commit, and its push log."""

    def __init__(self, product: Product) -> None:
        self.product = product
        tip = git(product.wt, "rev-parse", "HEAD").strip()  # fr was made at 09:00
        self.moves = [HeadChange("2026-12-20T09:00:00Z", "0" * 40, tip, False)]

    def push(self, at: str, files: dict[str, str | None]) -> str:
        wt = Path(self.product.wt)
        for rel, text in files.items():
            if text is None:
                (wt / rel).unlink()
            else:
                (wt / rel).parent.mkdir(parents=True, exist_ok=True)
                (wt / rel).write_bytes(text.encode("utf-8", "surrogateescape"))
        git(wt, "add", "-A")
        git(wt, "commit", "-q", "--allow-empty", "-m", "fr")
        git(wt, "push", "-q", "origin", "HEAD:fr")
        git(self.product.root, "fetch", "-q", "origin")
        sha = git(wt, "rev-parse", "HEAD").strip()
        self.moves.insert(0, HeadChange(at, self.moves[0].after, sha, False))
        return sha

    def push_raw(self, at: str, files: dict[str, str]) -> str:
        """`push` of names this file system may refuse: the commit is made in git's index."""
        wt = Path(self.product.wt)
        index = b""
        for rel, text in files.items():
            blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=wt, check=True,
                                  input=text.encode("utf-8", "surrogateescape"),
                                  capture_output=True).stdout.strip()  # fmt: skip
            index += b"100644 blob " + blob + b"\t" + os.fsencode(rel) + b"\0"
        subprocess.run(["git", "update-index", "-z", "--add", "--index-info"], cwd=wt, check=True,
                       input=index)  # fmt: skip
        git(wt, "commit", "-q", "-m", "fr")
        git(wt, "push", "-q", "origin", "HEAD:fr")
        git(self.product.root, "fetch", "-q", "origin")
        sha = git(wt, "rev-parse", "HEAD").strip()
        self.moves.insert(0, HeadChange(at, self.moves[0].after, sha, False))
        return sha

    def reader(self, log: list[HeadChange] | None = None) -> FragmentReader:
        moves = self.moves if log is None else log
        return FragmentReader(Checkout(self.product.root).view(), lambda: PushLog(list(moves)))


def _digest(text: str, path: str = f"{A}/change.yaml", *more: tuple[str, str]) -> str:
    """The digest of the fragment *text* at *path*, and of the ones the release would pick after
    it (path, text)."""
    said = "".join(
        f"{at}\0{hashlib.sha256(one.encode('utf-8', 'surrogateescape')).hexdigest()}\n"
        for at, one in ((path, text), *more)
    )
    return hashlib.sha256(said.encode()).hexdigest()


def _feature(
    root: str, bump: str = "patch", summary: str = "s", branch: str = "feat/a"
) -> dict[str, str | None]:
    return {f"{root}/feature.yaml": feature(branch), f"{root}/change.yaml": fragment(bump, summary)}


def test_the_digest_now_and_just_before_a_time(quiet: Product) -> None:
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    fr.push("2026-12-20T11:00:00Z", {f"{A}/change.yaml": fragment("minor", "edited")})
    reader = fr.reader()
    assert reader.now(HEAD) == _digest(fragment("minor", "edited"))
    assert reader.at(HEAD, "2026-12-20T10:30:00Z") == _digest(fragment())
    # a push in that very second is after it
    assert reader.at(HEAD, "2026-12-20T11:00:00Z") == _digest(fragment())
    assert reader.at(HEAD, "2026-12-20T08:00:00Z") == NONE  # fr did not exist yet


def test_the_reader_that_holds_a_slot_reads_fr_at_the_releases_commit(quiet: Product) -> None:
    """R11 (l-tests-r1): the one `release_inputs` compares a slot's PR with."""
    from fr.triage.release_facts import fragment_reader

    fr = Fr(quiet)
    first = fr.push("2026-12-20T10:00:00Z", _feature(A))
    tip = fr.push("2026-12-20T11:00:00Z", {f"{A}/change.yaml": fragment("minor", "edited")})
    reader = fragment_reader(Checkout(quiet.root))
    assert reader.at_commit(HEAD, first) == _digest(fragment())
    assert reader.at_commit(HEAD, tip) == _digest(fragment("minor", "edited"))


def test_a_log_whose_page_came_twice_may_tell_it_on_a_later_pass(quiet: Product) -> None:
    """Lens l-errors-r1."""
    from fr.ghclient import branch_moves_of

    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    entry = {"id": 1, "activity_type": "push", "timestamp": fr.moves[0].at,
             "before": fr.moves[0].before, "after": fr.moves[0].after}  # fmt: skip
    cursors = iter("ab")
    log = PushLog(branch_moves_of(lambda _c: ([entry], next(cursors))))
    got = FragmentReader(fr.reader()._view, lambda: log).at(HEAD, "2026-12-20T09:30:00Z")
    assert isinstance(got, Unread) and not got.lasting and "page twice" in got.why


def test_no_feature_and_a_feature_with_no_fragment_are_none(quiet: Product) -> None:
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", {f"{A}/feature.yaml": feature("feat/a")})
    reader = fr.reader()
    assert reader.now(HEAD) == NONE
    assert reader.now(("feat/b", None)) == NONE
    assert reader.now(("feat/a", "alice")) == NONE  # a fork's is another head


def test_an_edit_a_removal_and_a_re_add_change_it_and_a_push_elsewhere_does_not(
    quiet: Product,
) -> None:
    fr = Fr(quiet)
    seen = []
    for n, files in enumerate([
        _feature(A),
        {"features/2026-12/b/feature.yaml": feature("feat/b")},  # elsewhere on fr
        {f"{A}/spec.md": "# another file of the feature\n"},
        {f"{A}/change.yaml": fragment("major", "edited")},
        {f"{A}/change.yaml": None},
        {f"{A}/change.yaml": fragment()},
    ]):  # fmt: skip
        fr.push(f"2026-12-20T1{n}:00:00Z", files)
        seen.append(fr.reader().now(HEAD))
    assert seen[0] == seen[1] == seen[2] == seen[5] == _digest(fragment())
    assert seen[3] == _digest(fragment("major", "edited")) and seen[4] == NONE


def test_two_features_of_one_head_are_both_bound(quiet: Product) -> None:
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", {**_feature(A), **_feature(B, "minor", "old")})
    old = (f"{B}/change.yaml", fragment("minor", "old"))
    assert fr.reader().now(HEAD) == _digest(fragment(), f"{A}/change.yaml", old)


def test_what_cannot_be_read_is_unread_never_none(quiet: Product) -> None:
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    # a feature file fr refuses, which may name the head
    twice = "fr_schema: 1\nbranch: feat/a\nbranch: x\n"
    fr.push("2026-12-20T11:00:00Z", {f"{B}/feature.yaml": twice, f"{B}/change.yaml": fragment()})
    assert isinstance(fr.reader().now(HEAD), Unread)
    fr.push("2026-12-20T12:00:00Z", {f"{B}/feature.yaml": None, f"{B}/change.yaml": None})
    assert not isinstance(fr.reader().now(HEAD), Unread)
    # a log that cannot say where fr stood
    cut = iter(fr.moves[:1])

    def moves() -> object:
        yield from cut
        raise PushLogCutError("cut")

    reader = FragmentReader(Checkout(quiet.root).view(), lambda: PushLog(moves()))  # type: ignore[arg-type]
    assert isinstance(reader.at(HEAD, "2026-12-20T10:30:00Z"), Unread)
    # an fr that was never fetched
    git(quiet.root, "update-ref", "-d", "refs/remotes/origin/fr")
    assert isinstance(FragmentReader(Checkout(quiet.root).view()).now(HEAD), Unread)
    assert NoFragments("the clone cannot be read").now(HEAD) == Unread("the clone cannot be read")


def test_a_log_that_lags_behind_the_fetched_tip_tells_nothing(quiet: Product) -> None:
    """Review p1-r3: its newest move answers, and the push it lacks may be before the time."""
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    fr.push("2026-12-20T11:00:00Z", {f"{A}/change.yaml": fragment("minor", "edited")})
    lagging = fr.reader(fr.moves[1:])
    got = lagging.at(HEAD, "2026-12-20T11:30:00Z")
    assert isinstance(got, Unread) and "a later push may be missing" in got.why
    # an older move is an answer whatever came after it, and so is the tip itself
    assert lagging.at(HEAD, "2026-12-20T09:30:00Z") == NONE
    assert fr.reader().at(HEAD, "2026-12-20T11:30:00Z") == _digest(fragment("minor", "edited"))


def test_an_unread_answer_says_whether_a_later_read_may_tell_it(quiet: Product) -> None:
    """Review p1-r12: a lagging log and a planted file may be read later; a log that is cut
    before the time, and a fork that is gone, never tell more."""
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    fr.push("2026-12-20T11:00:00Z", {f"{A}/change.yaml": fragment("minor", "edited")})
    lagging = fr.reader(fr.moves[1:]).at(HEAD, "2026-12-20T11:30:00Z")

    def cut() -> object:
        yield fr.moves[0]
        raise PushLogCutError("30 pages")

    view = Checkout(quiet.root).view()
    gone = FragmentReader(view, lambda: PushLog(cut())).at(HEAD, "2026-12-20T10:30:00Z")  # type: ignore[arg-type]
    fork = head_of({"head_ref": "feat/a", "head_repo": ""}, "o/r")
    fr.push("2026-12-20T12:00:00Z", BYPASSES["a directory named a--b"])
    planted = fr.reader().now(HEAD)
    got = [x.lasting for x in (lagging, planted, gone, fork) if isinstance(x, Unread)]
    assert got == [False, False, True, True]
    # its cause does not change with a push elsewhere on fr
    fr.push("2026-12-20T13:00:00Z", {"features/2026-12/z/spec.md": "z"})
    assert fr.reader().now(HEAD) == planted


def test_an_unread_answer_is_noted_with_its_pr(quiet: Product) -> None:
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    noted: list[object] = []
    answers = PassFragments(fr.reader(), lambda pr, got: noted.append((pr, got)))
    now, then = answers.now(7, HEAD), answers.at(7, HEAD, "2026-12-20T10:30:00Z")
    assert now == then == _digest(fragment()) and noted == []
    gone = Unread("gone", lasting=True)
    assert answers.now(9, gone) == gone and noted == [(9, gone)]


def test_a_head_is_read_from_the_pr() -> None:
    assert head_of({"head_ref": "feat/a", "head_repo": "o/r"}, "O/R") == ("feat/a", None)
    assert head_of({"head_ref": "feat/a", "head_repo": "alice/r"}, "o/r") == ("feat/a", "alice")
    assert isinstance(head_of({"head_ref": "feat/a", "head_repo": ""}, "o/r"), Unread)


def _changes():  # type: ignore[no-untyped-def]
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("changes_for_digest", SCRIPTS / "changes.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["changes_for_digest"] = mod
    spec.loader.exec_module(mod)
    return mod


OLD = f"features/feat__a/{ARTIFACT_ROOT}/changes/feat__a.yaml"
TREES = {
    "one feature": _feature(A),
    "two features": {**_feature(A), **_feature(B, "minor", "old")},
    "another head's": _feature(A, branch="feat/b"),
    "an invalid feature file": {f"{A}/feature.yaml": "fr_schema: 1\nbranch: feat/a\nbranch: x\n",
                                f"{A}/change.yaml": fragment()},
    "a feature file only the script reads": {
        f"{A}/feature.yaml": "branch: feat/a\nfr_schema: one\n", f"{A}/change.yaml": fragment()},
    "both layouts": {**_feature(A), OLD: fragment("major", "old layout")},
    "the old layout alone": {OLD: fragment("major", "old layout"),
                             "features/feat__a/OWNER": "feat/a\n"},
}  # fmt: skip
PLANTED = "features/2026-12/other"  # a name `feat/a` does not give
"""Files the release's reader takes and fr's index does not: each once let a writer change the
release after the approval (review p1-r1)."""
BYPASSES: dict[str, dict[str, str | None]] = {
    "a directory named a--b": _feature("features/2026-12/a--b", "major", "evil"),
    "a directory named a b": _feature("features/2026-12/a b", "major", "evil"),
    "a directory named @x": _feature("features/2026-12/@x", "major", "evil"),
    **{
        name: {f"{PLANTED}/feature.yaml": text, f"{PLANTED}/change.yaml": fragment("major")}
        for name, text in {
            "broken YAML after the branch": "fr_schema: 1\nbranch: feat/a\nheads: [\n",
            "a byte that is not UTF-8": "fr_schema: 1\nbranch: feat/a\n# caf\udce9\n",
            "a NUL": "fr_schema: 1\nbranch: feat/a\n# \0\n",
            "a quoted branch key": 'fr_schema: 1\n"branch": feat/b\nbranch: feat/a\n',
            "a form feed": "fr_schema: 1\n# x\x0cbranch: feat/a\n",
        }.items()
    },
}
TREES |= {name: {**_feature(A), **files} for name, files in BYPASSES.items()}


@pytest.mark.parametrize("tree", sorted(TREES))
def test_whatever_the_release_reads_the_digest_covers_or_is_unread(
    quiet: Product, tree: str
) -> None:
    fr = Fr(quiet)
    sha = fr.push("2026-12-20T10:00:00Z", TREES[tree])
    changes = _changes()
    changes._CLAIMS.clear()
    rel = changes.fragment_path_at(quiet.root, sha, "feat/a")
    got = fr.reader().now(HEAD)
    if tree in ("one feature", "two features", "the old layout alone"):
        assert rel is not None and not isinstance(got, Unread), (rel, got)
    if tree in ("both layouts", "an invalid feature file", *BYPASSES):
        assert isinstance(got, Unread), got
    if tree in BYPASSES:  # and it names the file, for whoever must remove it
        assert next(p for p in BYPASSES[tree] if p.endswith("change.yaml")) in got.why
    if rel is not None and not isinstance(got, Unread):
        texts = {p: git(quiet.root, "show", f"{sha}:{p}")
                 for p in changes.candidates(quiet.root, sha, "feat/a")}  # fmt: skip
        others = sorted((p, t) for p, t in texts.items() if p != rel)
        assert got == _digest(texts[rel], rel, *others), (tree, rel, got)


@pytest.mark.parametrize("tree", sorted(TREES))
@pytest.mark.parametrize("fork", [None, "alice"])
def test_the_copy_of_the_releases_reader_finds_what_the_script_does(
    quiet: Product, tree: str, fork: str | None
) -> None:
    from fr.placement.release_reader import ReleaseReader

    files = dict(TREES[tree])
    if fork is not None:  # the same tree, of a fork's head
        files = {
            p.replace("feat__a", f"{fork}..feat__a"):
            t.replace("branch: feat/a", f"branch: feat/a\nfork: {fork}", 1) if t else t
            for p, t in files.items()
        }  # fmt: skip
    sha = Fr(quiet).push("2026-12-20T10:00:00Z", files)
    changes = _changes()
    changes._CLAIMS.clear()
    want = changes.candidates(quiet.root, sha, f"{fork}:feat/a" if fork else "feat/a")
    got = ReleaseReader(quiet.root).candidates(sha, "feat/a", fork)
    assert list(got.items()) == list(want.items())


def test_the_copy_of_the_releases_order_is_the_scripts(quiet: Product) -> None:
    """The history decides: a chmod, one commit over several files, a merge, a file removed and
    put back, one that never was."""
    from fr.placement.release_reader import ReleaseReader

    fr, wt = Fr(quiet), quiet.wt
    names = ["a", "b", "c\u00e9 x", "d", "e"]
    paths = [f"features/2026-12/{n}/change.yaml" for n in names]
    fr.push("2026-12-20T10:00:00Z", dict.fromkeys(paths[:3], "1"))
    fr.push("2026-12-20T10:10:00Z", {paths[3]: "1"})
    git(wt, "checkout", "-q", "-b", "side")
    fr.push("2026-12-20T10:20:00Z", {paths[1]: "2"})
    git(wt, "checkout", "-q", "-")
    _chmod(fr, paths[0])
    git(wt, "commit", "-qam", "chmod")
    git(wt, "merge", "-q", "--no-ff", "-m", "merge", "side")
    sha = fr.push("2026-12-20T10:30:00Z", {"other": "x"})
    want = [paths[1], paths[0], paths[3], paths[2], paths[4]]
    assert _changes().pick_order(quiet.root, sha, paths) == want
    assert ReleaseReader(quiet.root).pick_order(sha, paths) == want


CLAIMS = [
    "branch: feat/a\n", "branch: 'feat/a'\n", 'branch: "feat/a" # x\n', "branch: feat/a # x\n",
    'branch: "feat/a" x\n', 'branch: "feat/a\n', "branch: 'it''s'\n", 'branch: "a\\"b"\n',
    "branch:\n", "branch: #x\n", " branch: feat/a\n", "branch : feat/a\n", "branch:feat/a\n",
    "branch: a\nbranch: b\n", "branch: a\nheads: 1\nheads: 2\n", "x\x0cbranch: feat/a\n",
    "x\u2028branch: feat/a\nfork: alice\n", "branch: feat/a\nfork: ''\n", "", "[\n",
    "branch: a \t # x\n", "branch: a#b\t#c #d\n", "branch: a# b\n", "branch: a  b\n",
]  # fmt: skip


@pytest.mark.parametrize("text", CLAIMS)
def test_the_copy_of_the_line_reader_is_the_scripts(text: str) -> None:
    from fr.placement import release_reader

    assert release_reader.feature_claim(text) == _changes().feature_claim(text)


@pytest.mark.parametrize("copy", ["fr", "script"])
def test_a_long_line_is_read_in_no_time(copy: str) -> None:
    """Lens l-security-r2: any writer of `fr` pushes such a file, and the driver's pass reads it."""
    from fr.placement import release_reader

    reader = release_reader if copy == "fr" else _changes()
    text = "branch: a" + " " * (release_reader.MAX_FEATURE_FILE - 10) + "b"
    start = time.monotonic()
    branch, _ = reader.feature_claim(text)
    assert time.monotonic() - start < 2  # 85 s when it grows with the square of the length
    assert branch is not None and branch.startswith("a ")


@pytest.mark.parametrize("copy", ["fr", "script"])
def test_a_feature_file_over_the_limit_is_never_loaded(
    quiet: Product, monkeypatch: pytest.MonkeyPatch, copy: str
) -> None:
    """Lens l-security-r2: its size is asked first."""
    from fr.placement import release_reader

    big = feature("feat/a") + "#" * release_reader.MAX_FEATURE_FILE
    sha = Fr(quiet).push("2026-12-20T10:00:00Z", {
        **_feature(B), f"{A}/feature.yaml": big, f"{A}/change.yaml": fragment()})  # fmt: skip
    changes = _changes()
    changes._CLAIMS.clear()
    small, large = (
        git(quiet.root, "rev-parse", f"{sha}:{root}/feature.yaml").strip() for root in (B, A)
    )
    loaded: list[str] = []
    real, objects = subprocess.run, release_reader._objects

    def run(argv: list[str], *a: object, **kw: object) -> object:
        if argv[-2:] == ["cat-file", "--batch"]:
            asked = kw["input"]
            assert isinstance(asked, bytes)
            loaded.extend(asked.decode().split())
        return real(argv, *a, **kw)  # type: ignore[call-overload]

    if copy == "fr":
        monkeypatch.setattr(
            release_reader, "_objects", lambda r, names: loaded.extend(names) or objects(r, names)
        )
        found = release_reader.ReleaseReader(quiet.root).candidates(sha, "feat/a", None)
    else:
        monkeypatch.setattr(subprocess, "run", run)
        found = changes.candidates(quiet.root, sha, "feat/a")
    assert list(found) == [f"{B}/change.yaml"]
    assert small in loaded and large not in loaded


@pytest.mark.parametrize("branch", ["feat/a", "feat/it's-#1", "a..b", ".."])
@pytest.mark.parametrize("fork", [None, "alice", "-bad"])
def test_a_head_the_script_reads_nothing_for_has_no_candidate(
    branch: str, fork: str | None
) -> None:
    from fr.placement import release_reader

    changes = _changes()
    try:
        want = changes.fr_fragment_path(f"{fork}:{branch}" if fork else branch)
    except changes.FragmentError:
        want = None
    assert release_reader.old_path(branch, fork) == want


def test_the_copys_names_are_the_scripts() -> None:
    from fr.placement import release_reader

    changes = _changes()
    assert (release_reader.CHANGE_FILE, release_reader.MAX_FEATURE_FILE) == (
        changes.CHANGE_FILE, changes._MAX_FEATURE_FILE,
    )  # fmt: skip


def test_a_feature_file_git_cannot_show_is_unread_never_no_claim(quiet: Product) -> None:
    """Lens l-errors-r2, in the copy: a digest of `none` would void the approval. One reader
    serves every PR of a pass, so the failed read is not remembered as no claim."""
    from fr.placement.release_reader import ReleaseReader

    sha = Fr(quiet).push("2026-12-20T10:00:00Z", _feature(A))
    blob = git(quiet.root, "rev-parse", f"{sha}:{A}/feature.yaml").strip()
    held = Path(
        git(quiet.root, "rev-parse", "--git-path", f"objects/{blob[:2]}/{blob[2:]}").strip()
    )
    (quiet.root / held).unlink()
    reader = ReleaseReader(quiet.root)
    for branch in ("feat/b", "feat/a"):
        with pytest.raises(SettingsError, match=f"{sha[:12]}.*{A}/feature.yaml"):
            reader.candidates(sha, branch, None)


def test_the_releases_files_are_read_once_a_commit(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import release_reader

    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", {**_feature(A), **_feature(B, branch="feat/b")})
    calls: list[str] = []
    git_, objects = release_reader._git, release_reader._objects
    monkeypatch.setattr(
        release_reader, "_git", lambda r, a, *k, **kw: calls.append(a[0]) or git_(r, a, *k, **kw)
    )
    monkeypatch.setattr(
        release_reader, "_objects", lambda r, n: calls.append("batch") or objects(r, n)
    )
    reader = fr.reader()
    for branch in ("feat/a", "feat/b", "feat/c"):
        assert isinstance(reader.now((branch, None)), str)
    assert calls == ["ls-tree", "batch"]


# -- through the settle: what a writer pushes after the approval (review p1-r1, p1-r2) ----------


def _settled(fr: Fr, events: list[object]) -> tuple[object, list[object], list[str]]:
    from fr.triage.approval import settle_approvals

    from tests.unit.test_triage_approval import NOW, REPO, _batch, _fview, _Lifecycle

    def of(pr: int, head: str, *, fresh: bool = False) -> str | None:
        return "p1"

    of.fragments = PassFragments(fr.reader(), lambda *a: None)  # type: ignore[attr-defined]
    forge = _Lifecycle({**_fview(), "head_ref": "feat/a"})
    written: list[object] = []
    said: list[str] = []
    got = settle_approvals(
        forge, lambda b, e: written.append(e), REPO, [(_batch(*events), 7)],  # type: ignore[arg-type]
        said.append, now=NOW, patch_id_of=of,
    )  # fmt: skip
    return got["a"], written, said


def test_a_file_planted_after_the_approval_holds_it_and_builds_no_slot(quiet: Product) -> None:
    from fr.triage.approval import Held
    from fr.triage.model import QueueEntryRef
    from fr.triage.queue_exec import EntryInput
    from fr.triage.queue_release import ReleaseProgramError
    from fr.triage.release_facts import approved_fragments

    from tests.unit.test_triage_approval import _fapproval

    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    approved = _digest(fragment())
    sha = fr.push("2026-12-20T11:00:00Z", BYPASSES["a directory named a--b"])
    changes = _changes()
    changes._CLAIMS.clear()
    pr = {"number": 7, "headRefName": "feat/a", "isCrossRepository": False, "frCommit": sha}
    assert [f.bump for f in changes.load_released(quiet.root, [pr], sha).fragments] == ["major"]

    verdict, written, said = _settled(fr, [_fapproval(approved)])
    assert isinstance(verdict, Held) and "a--b/change.yaml" in verdict.why
    assert written == [] and any("held this pass" in s for s in said)
    entry = EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=7, title="t", head="h1",
                       head_ref="feat/a", fragment=approved)  # fmt: skip
    with pytest.raises(ReleaseProgramError, match="PR #7.*a--b/change.yaml"):
        approved_fragments(fr.reader(), sha, [entry])


@pytest.mark.parametrize(
    ("odd", "shown"),
    [
        ("\x01", "\\x01"),
        ("\u2066", "\\u2066"),
        ("\u200b", "\\u200b"),
        ("\udce9", "\\udce9"),
        ("\ufe0f", "\\ufe0f"),
        ("\u3164", "\\u3164"),
        ("\u0430", "\\u0430"),
    ],
)
def test_a_planted_name_is_never_shown_as_the_approved_one(
    quiet: Product, odd: str, shown: str
) -> None:
    """Lens l-security-r4: the operator is told to remove the file the reason names."""
    from fr.placement.release_reader import ReleaseReader

    fr, planted = Fr(quiet), f"features/2026-12/a{odd}"
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    sha = fr.push_raw("2026-12-20T11:00:00Z", {
        f"{planted}/feature.yaml": feature("feat/a"),
        f"{planted}/change.yaml": fragment("major", "evil"),
    })  # fmt: skip
    got = fr.reader().now(HEAD)
    assert isinstance(got, Unread)
    assert f"{A}{shown}/change.yaml" in got.why and f"{A}/change.yaml" not in got.why
    with pytest.raises(ValueError) as caught:
        _content_digest(f"{planted}/change.yaml", b"\xe9")
    assert f"{A}{shown}/change.yaml is not UTF-8" in str(caught.value)
    lost = {f"{planted}/feature.yaml": "a" * 40}
    with pytest.raises(SettingsError) as unread:
        ReleaseReader(quiet.root)._read(sha, lost)
    assert f"{A}{shown}/feature.yaml" in str(unread.value)


def test_a_fragment_that_is_not_utf8_is_never_approved(quiet: Product) -> None:
    """Lens l-errors-r5: no release can read it, and the pass goes on."""
    from fr.triage.approval import Held, Unlabelled

    from tests.unit.test_triage_approval import _fapproval

    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    text = fragment("patch", "caf\udce9")
    fr.push("2026-12-20T11:00:00Z", {f"{A}/change.yaml": text})
    why = f"{A}/change.yaml is not UTF-8"
    verdict, written, said = _settled(fr, [])
    assert isinstance(verdict, Unlabelled) and why in verdict.why and written == []
    assert any("not recorded" in s and why in s for s in said)
    for approved in (text, fragment()):
        verdict, written, _ = _settled(fr, [_fapproval(_digest(approved))])
        assert isinstance(verdict, Held) and why in verdict.why and written == []


def test_a_read_that_fails_in_any_way_holds(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R9: what a writer pushed is read here, so no failure of it may end the pass."""
    from fr.placement.view import PlacementView
    from fr.triage.approval import Held

    from tests.unit.test_triage_approval import _fapproval

    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))

    def deep(*_a: object, **_k: object) -> object:
        raise RecursionError("too deep")

    monkeypatch.setattr(PlacementView, "layout", deep)
    verdict, written, _ = _settled(fr, [_fapproval(_digest(fragment()))])
    assert isinstance(verdict, Held) and "too deep" in verdict.why and written == []


# -- the pick is bound too (review p1-r27) ------------------------------------------------------


def _chmod(fr: Fr, rel: str) -> None:
    path = Path(fr.product.wt) / rel
    path.chmod(path.stat().st_mode ^ 0o111)


def _touch(fr: Fr, how: str, at: str) -> str:
    """What a writer pushes after the approval, none of it an edit of the reviewed file alone."""
    old, new = f"{B}/change.yaml", f"{A}/change.yaml"
    if how == "chmod":
        _chmod(fr, old)
        return fr.push(at, {})
    if how == "edit and revert":  # two commits, one push
        text = (Path(fr.product.wt) / old).read_text()
        fr.push("2026-12-20T11:59:00Z", {old: fragment("minor", "x")})
        del fr.moves[0]
        return fr.push(at, {old: text})
    return fr.push(at, {old: fragment("patch", "PR 7 reviewed"),
                        new: fragment("major", "PR 1 old")})  # fmt: skip


@pytest.mark.parametrize("how", ["chmod", "edit and revert", "swap"])
@pytest.mark.parametrize("kind", ["batch", "entry"])
@pytest.mark.parametrize("before", ["reused branch", "planted"])
def test_a_push_that_could_change_the_releases_pick_voids(
    quiet: Product, how: str, kind: str, before: str
) -> None:
    """Two features name the head: an earlier PR's, or one a writer pushed before the reviewed
    fragment's last edit. A touch of it makes no edit of the reviewed text."""
    from fr.triage.approval import Approved, Unlabelled
    from fr.triage.model import QueueEntryRef
    from fr.triage.queue_exec import EntryInput
    from fr.triage.queue_release import ReleaseMovedError
    from fr.triage.release_facts import approved_fragments

    from tests.unit.test_triage_approval import _batch_settle, _entry_settle, _fapproval, _fview

    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(B, "major", "PR 1 old"))
    sha = fr.push("2026-12-20T11:00:00Z", _feature(A, "patch", "PR 7 reviewed"))
    earlier = ["2026-12-20T10:30:00Z"] if before == "reused branch" else []
    assert _released(fr, sha, earlier) == ["PR 7 reviewed"]
    digest = fr.reader().now(HEAD)
    assert isinstance(digest, str)
    settle = _batch_settle if kind == "batch" else _entry_settle
    view = {**_fview(), "head_ref": "feat/a"}

    def settled() -> tuple[object, list[object]]:
        fragments: object = PassFragments(fr.reader(), lambda *a: None)
        verdict, written, _, _ = settle([_fapproval(digest)], fragments, view)  # type: ignore[arg-type]
        return verdict, list(written)

    assert isinstance(settled()[0], Approved)
    sha = _touch(fr, how, "2026-12-20T12:00:00Z")
    verdict, written = settled()
    assert isinstance(verdict, Unlabelled) and written[-1].voided_by == "fragment"  # type: ignore[attr-defined]
    entry = EntryInput(key="k", ref=QueueEntryRef(batch="k"), pr=7, title="t", head="h1",
                       head_ref="feat/a", fragment=digest)  # fmt: skip
    with pytest.raises(ReleaseMovedError, match="PR #7"):
        approved_fragments(fr.reader(), sha, [entry])


def test_the_order_of_every_candidate_is_bound(quiet: Product) -> None:
    """The release drops the ones that are an earlier PR's before it picks: which of the others
    changed last must be bound though the last of all stays the same."""
    c = "features/2026-10/a"
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(c, "major", "PR 1 old"))
    fr.push("2026-12-20T11:00:00Z", _feature(B, "minor", "planted"))
    fr.push("2026-12-20T12:00:00Z", _feature(A, "patch", "PR 7 reviewed"))
    _chmod(fr, f"{c}/change.yaml")
    sha = fr.push("2026-12-20T12:30:00Z", {})
    earlier = ["2026-12-20T10:30:00Z"]
    digest = fr.reader().now(HEAD)
    assert _released(fr, sha, earlier) == ["PR 7 reviewed"]
    for rel in (B, c):  # the old one stays the last of all
        _chmod(fr, f"{rel}/change.yaml")
        sha = fr.push(f"2026-12-20T13:0{int(rel == c)}:00Z", {})
    assert _released(fr, sha, earlier) == ["planted"]
    assert fr.reader().now(HEAD) != digest


@pytest.mark.parametrize("how", ["chmod", "edit and revert"])
def test_a_touch_of_a_reused_branchs_old_fragment_makes_it_no_newer(
    quiet: Product, how: str
) -> None:
    """One fragment, whose text is the earlier PR's: it is left out before and after."""
    fr = Fr(quiet)
    sha = fr.push("2026-12-20T10:00:00Z", _feature(B, "major", "PR 1 old"))
    earlier, digest = ["2026-12-20T10:30:00Z"], fr.reader().now(HEAD)
    assert _released(fr, sha, earlier) == []
    sha = _touch(fr, how, "2026-12-20T12:00:00Z")
    assert _released(fr, sha, earlier) == [] and fr.reader().now(HEAD) == digest
    fr.push("2026-12-20T13:00:00Z", {"features/2026-12/z/spec.md": "z"})
    assert fr.reader().now(HEAD) == digest  # a push elsewhere voids nothing


def _released(fr: Fr, cap: str, earlier: list[str]) -> list[str]:
    """The summaries a release at `fr` *cap* reads for the slot's PR #7, placed as the driver
    does after the PRs merged from its head at *earlier*."""
    from fr.release_fragments import RepoGit, place

    from tests.unit.release_fragments_support import merged

    changes = _changes()
    changes._CLAIMS.clear()
    root = fr.product.root
    slot = merged(7, "2026-12-20T14:00:00Z")
    before = [merged(n, at) for n, at in enumerate(earlier, 1)]
    placed = place([slot], {"feat/a": before}, cap, PushLog(list(fr.moves)), RepoGit(root, "main"),
                   unlanded={7})  # fmt: skip
    return [f.summary for f in changes.load_released(root, placed, cap).fragments]
