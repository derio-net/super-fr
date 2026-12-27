"""`fr.triage.approved_fragment`: the digest of a PR's change fragment on `fr`, now and just
before a time (spec 2026-12-batch-release-fragment-pin R6, R8 to R10), over a quiet sandbox
whose push log is recorded as it is pushed."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest
from fr.ghclient import HeadChange
from fr.placement.pushlog import PushLog, PushLogCutError
from fr.triage.approved_fragment import NONE, FragmentReader, NoFragments, Unread, head_of
from fr.triage.gitseam import Checkout

from tests.unit.placement_product import Product, _home, quiet
from tests.unit.release_fragments_support import feature, fragment
from tests.unit.settings_repo import git

__all__ = ["_home", "quiet"]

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
                (wt / rel).write_text(text)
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


OLD = "features/feat__a/docs/fr/changes/feat__a.yaml"
TREES = {
    "one feature": _feature(A),
    "two features": {**_feature(A), **_feature(B, "minor", "old")},
    "another head's": _feature(A, branch="feat/b"),
    "an invalid feature file": {f"{A}/feature.yaml": "fr_schema: 1\nbranch: feat/a\nbranch: x\n",
                                f"{A}/change.yaml": fragment()},
    "a feature file only the script reads": {
        f"{A}/feature.yaml": "branch: feat/a\nfr_schema: one\n", f"{A}/change.yaml": fragment()},
    "both layouts": {**_feature(A), OLD: fragment("major", "old layout")},
}  # fmt: skip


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
    if tree in ("one feature", "two features"):
        assert rel is not None and not isinstance(got, Unread), (rel, got)
    if tree in ("both layouts", "an invalid feature file"):
        assert isinstance(got, Unread), got
    if rel is not None and not isinstance(got, Unread):
        text = git(quiet.root, "show", f"{sha}:{rel}")
        assert _digest(text) in got.split(","), (tree, rel, got)
