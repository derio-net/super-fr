"""`fr.triage.approved_fragment`: the digest of a PR's change fragment on `fr`, now and just
before a time (spec 2026-12-batch-release-fragment-pin R6, R8 to R10), over a quiet sandbox
whose push log is recorded as it is pushed."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ghclient import HeadChange
from fr.placement.pushlog import PushLog, PushLogCutError
from fr.triage.approved_fragment import (
    NONE,
    FragmentReader,
    NoFragments,
    PassFragments,
    Unread,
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

    def reader(self, log: list[HeadChange] | None = None) -> FragmentReader:
        moves = self.moves if log is None else log
        return FragmentReader(Checkout(self.product.root).view(), lambda: PushLog(list(moves)))


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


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
    got = fr.reader().now(HEAD)
    assert isinstance(got, str)
    assert set(got.split(",")) == {_digest(fragment()), _digest(fragment("minor", "old"))}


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


def test_the_fragment_answers_of_a_pass_are_given_again_and_nothing_else(quiet: Product) -> None:
    """Review p1-r13, p1-r14: a page asks fr nothing, knows the PRs that were asked about, and
    what was not asked of one is unread. A pass replaces what an earlier one left of a PR."""
    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    noted: list[object] = []
    kept: dict[int, dict[str | None, str | Unread]] = {7: {"an earlier pass": "old"}, 5: {}}
    answers = PassFragments(fr.reader(), lambda pr, got: noted.append((pr, got)), kept)
    when = "2026-12-20T10:30:00Z"
    now, then = answers.now(7, HEAD), answers.at(7, HEAD, when)
    page = answers.answered()
    anyone = Unread("a page names no head")
    assert (
        (page.now(7, anyone), page.at(7, anyone, when)) == (now, then) == (_digest(fragment()),) * 2
    )
    for unasked in (page.now(8, HEAD), page.at(7, HEAD, "2026-12-20T10:31:00Z")):
        assert isinstance(unasked, Unread)
    assert [page.known(n) for n in (5, 7, 8)] == [True, True, False]
    assert isinstance(page.at(7, HEAD, "an earlier pass"), Unread)
    assert noted == []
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
        text = git(quiet.root, "show", f"{sha}:{rel}")
        assert _digest(text) in got.split(","), (tree, rel, got)


@pytest.mark.parametrize("tree", sorted(TREES))
@pytest.mark.parametrize("fork", [None, "alice"])
def test_the_copy_of_the_releases_reader_finds_what_the_script_does(
    quiet: Product, tree: str, fork: str | None, monkeypatch: pytest.MonkeyPatch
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
    several: list[str] = []
    monkeypatch.setattr(changes, "newest_of", lambda r, c, paths: several.extend(paths) or paths[0])
    rel = changes.fragment_path_at(quiet.root, sha, f"{fork}:feat/a" if fork else "feat/a")
    got = ReleaseReader(quiet.root).candidates(sha, "feat/a", fork)
    if rel is not None and rel.startswith("features/feat__a") or tree == "both layouts":
        assert rel in got  # the old path wins there; the clean one is a candidate too
    else:
        assert set(got) == set(several or ([rel] if rel else [])), (tree, rel)


CLAIMS = [
    "branch: feat/a\n", "branch: 'feat/a'\n", 'branch: "feat/a" # x\n', "branch: feat/a # x\n",
    'branch: "feat/a" x\n', 'branch: "feat/a\n', "branch: 'it''s'\n", 'branch: "a\\"b"\n',
    "branch:\n", "branch: #x\n", " branch: feat/a\n", "branch : feat/a\n", "branch:feat/a\n",
    "branch: a\nbranch: b\n", "branch: a\nheads: 1\nheads: 2\n", "x\x0cbranch: feat/a\n",
    "x\u2028branch: feat/a\nfork: alice\n", "branch: feat/a\nfork: ''\n", "", "[\n",
]  # fmt: skip


@pytest.mark.parametrize("text", CLAIMS)
def test_the_copy_of_the_line_reader_is_the_scripts(text: str) -> None:
    from fr.placement import release_reader

    assert release_reader.feature_claim(text) == _changes().feature_claim(text)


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

    of.fragments = PassFragments(fr.reader(), lambda *a: None, {})  # type: ignore[attr-defined]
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


def test_a_byte_that_is_not_utf8_never_ends_the_pass(quiet: Product) -> None:
    from fr.triage.approval import Approved, Unlabelled

    from tests.unit.test_triage_approval import _fapproval

    fr = Fr(quiet)
    fr.push("2026-12-20T10:00:00Z", _feature(A))
    text = fragment("patch", "caf\udce9")
    fr.push("2026-12-20T11:00:00Z", {f"{A}/change.yaml": text})
    exact = hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()
    verdict, written, _ = _settled(fr, [_fapproval(exact)])
    assert isinstance(verdict, Approved) and written == []  # the exact bytes are bound
    verdict, written, _ = _settled(fr, [_fapproval(_digest(fragment()))])
    assert isinstance(verdict, Unlabelled)
    assert written[-1].voided_by == "fragment"  # type: ignore[attr-defined]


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
