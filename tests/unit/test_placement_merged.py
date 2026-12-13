"""Merged status outside `repo` (spec 2026-11-04-repo-feature-settings R17's quiet and
stealth clause; plan 2026-11-12-placement-resolver phase 5, task 1).

Under quiet and stealth a feature is merged when its code branch's head is reachable
from the product's default ref, ordered by the first-parent commit that introduced it;
`merged:` records are a cache, never the truth. Every repo here is a local sandbox with
a bare origin; nothing reaches a network.
"""

from __future__ import annotations

import itertools
import json
import os
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache, effective
from fr.artifacts.paths import KIND_DIRS, ArtifactSpace, space_for
from fr.placement import stealth
from fr.placement.merged import MergedPr, append_record, merged_features

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

REPO = "derio-net/widgets"
ROW = "alpha-spins"
EPOCH = int(time.time()) - 10 * 86400
_CLOCK = itertools.count(1)


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # A clock every commit here ticks (`Product.tick`): merge order and the fr commit a
    # merged feature is frozen at are judged by committer time, never by luck.
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{EPOCH} +0000")
    monkeypatch.setenv("GIT_AUTHOR_DATE", f"{EPOCH} +0000")
    stealth.reset_caches()
    clear_fold_cache()
    yield home
    stealth.reset_caches()
    clear_fold_cache()


def _row(row_id: str, status: str = "not-implemented") -> dict[str, Any]:
    return {
        "id": row_id,
        "capability": "widgets",
        "acceptance": f"{row_id} holds.",
        "origin": ["spec:2026-01-01-alpha#R1"],
        "status": status,
    }


def _amend(row: str, base: int, status: str) -> dict[str, Any]:
    return {"row": row, "op": "set-status", "base": base, "status": status, "notes": status,
            "why": status}  # fmt: skip


def tick() -> None:
    """Move the committer clock one second on: every later commit is strictly newer."""
    when = f"{EPOCH + next(_CLOCK)} +0000"
    os.environ["GIT_COMMITTER_DATE"] = when
    os.environ["GIT_AUTHOR_DATE"] = when


class FakeForge:
    """`MergedPrs` with no network: branch -> its merged PRs."""

    def __init__(self, prs: dict[str, list[MergedPr]] | None = None, *, fail: bool = False):
        self.prs = prs or {}
        self.fail = fail
        self.asked: list[str] = []

    def merged_prs(self, branch: str) -> list[MergedPr]:
        self.asked.append(branch)
        if self.fail:
            raise RuntimeError("HTTP 401")
        return list(self.prs.get(branch, []))


class Product:
    """A product clone with feature roots below *space*'s root, committed and pushed in
    the placement worktree as fr itself would (OWNER and BASE at the claim, HEADS at each
    pushed head)."""

    def __init__(self, root: Path, space: ArtifactSpace, ops: Path | None = None) -> None:
        self.root = root  # the checkout whose view is read
        self.ops = ops or root  # the checkout git operations run in
        self.space = space
        self.home = git(self.ops, "symbolic-ref", "--short", "HEAD").strip()
        if space.placement == "stealth":
            self.wt, self.fr_push = stealth.tracking_root(space), ("origin", "main")
        else:
            self.wt, self.fr_push = space.root, ("origin", "fr")

    def feature_root(self, name: str) -> Path:
        return self.space.root / "features" / f"feat__{name}"

    def fr_commit(self, name: str, message: str = "chore(fr): state", *, push: bool = True):
        """Commit feature *name*'s root in the placement worktree (and push it)."""
        tick()
        git(self.wt, "add", "-A", "--", str(self.feature_root(name).relative_to(self.wt)))
        git(self.wt, "commit", "-q", "--allow-empty", "-m", message)
        if push:
            git(self.wt, "push", "-q", self.fr_push[0], f"HEAD:{self.fr_push[1]}")

    def write_fragment(
        self,
        name: str,
        rows: Sequence[dict[str, Any]] = (),
        amendments: Sequence[dict[str, Any]] = (),
    ) -> Path:
        frag = self.feature_root(name) / KIND_DIRS["acceptance-fragment"] / f"{name}.yaml"
        frag.parent.mkdir(parents=True, exist_ok=True)
        data = {"schema_version": 1, "feature": name, "repo": REPO, "rows": list(rows),
                "amendments": list(amendments)}  # fmt: skip
        frag.write_text(yaml.safe_dump(data, sort_keys=False))
        for slug in (name, "2026-01-01-alpha") if rows else ():  # the specs its rows cite
            spec = self.feature_root(name) / KIND_DIRS["spec"] / f"{slug}-design.md"
            spec.parent.mkdir(parents=True, exist_ok=True)
            if not spec.exists():
                spec.write_text(f"# {slug}\n")
        return frag

    def feature(
        self,
        name: str,
        *,
        rows: Sequence[dict[str, Any]] = (),
        amendments: Sequence[dict[str, Any]] = (),
        push: bool = True,
        code: bool = True,
        start: str = "main",
    ) -> None:
        """Branch `feat/<name>` from *start* with one code commit (none without *code*),
        claim its feature root, and push both as `fr push` would."""
        git(self.ops, "checkout", "-q", "-b", f"feat/{name}", start)
        base = git(self.ops, "merge-base", "HEAD", "origin/main").strip()
        if code:
            tick()
            (self.ops / f"{name}.txt").write_text(f"{name}\n")
            git(self.ops, "add", "-A")
            git(self.ops, "commit", "-qm", f"feat({name}): code")
        head = git(self.ops, "rev-parse", "HEAD").strip()
        if push:
            git(self.ops, "push", "-q", "origin", f"feat/{name}")
        git(self.ops, "checkout", "-q", self.home)
        froot = self.feature_root(name)
        froot.mkdir(parents=True, exist_ok=True)
        (froot / "OWNER").write_text(f"feat/{name}\n")
        (froot / "BASE").write_text(f"{base}\n")
        if push and self.space.placement == "stealth":  # stealth records it per run
            runs = froot / KIND_DIRS["run"]
            runs.mkdir(parents=True, exist_ok=True)
            (runs / f"claim{stealth.PLACEMENT_SUFFIX}").write_text(
                json.dumps({"product_head": head})
            )
        elif push:  # quiet: `fr push` appends it to HEADS
            (froot / "HEADS").write_text(f"{head}\n")
        if rows or amendments:
            self.write_fragment(name, rows, amendments)
        self.fr_commit(name, f"chore(fr): claim {name}")

    def merge(self, name: str, *, ff: bool = False, squash: bool = False) -> str:
        """Merge `feat/<name>` into main (a merge commit unless *ff* or *squash*), push;
        main's tip."""
        tick()
        git(self.ops, "checkout", "-q", "main")
        if squash:
            git(self.ops, "merge", "-q", "--squash", f"feat/{name}")
            git(self.ops, "commit", "-qm", f"feat({name}): squashed (#7)")
        else:
            git(self.ops, "merge", "-q", "--ff-only" if ff else "--no-ff", "-m",
                f"Merge feat/{name}", f"feat/{name}")  # fmt: skip
        git(self.ops, "push", "-q", "origin", "main")
        git(self.ops, "checkout", "-q", self.home)
        return git(self.ops, "rev-parse", "main").strip()

    def main_commit(self, text: str) -> str:
        tick()
        git(self.ops, "checkout", "-q", "main")
        (self.ops / "main.txt").write_text(text)
        git(self.ops, "add", "-A")
        git(self.ops, "commit", "-qm", "main moves")
        git(self.ops, "push", "-q", "origin", "main")
        git(self.ops, "checkout", "-q", self.home)
        return git(self.ops, "rev-parse", "main").strip()

    def delete_branch(self, name: str) -> None:
        git(self.ops, "branch", "-q", "-D", f"feat/{name}")
        git(self.ops, "push", "-q", "origin", "--delete", f"feat/{name}")

    def view(self, forge: FakeForge | None = None):  # type: ignore[no-untyped-def]
        return merged_features(self.space, self.root, forge=forge)


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Product:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    space = space_for(repo)
    assert space.placement == "quiet"
    return Product(repo, space)


# --- merged status and order -------------------------------------------------------


def test_a_feature_is_merged_iff_its_head_is_on_the_default_ref(quiet: Product) -> None:
    quiet.feature("a")
    quiet.feature("b")
    sha = quiet.merge("a")
    view = quiet.view()
    assert [f.feature for f in view.features] == ["feat__a"]
    (a,) = view.features
    assert a.sha == sha and a.branch == "feat/a" and not a.cached
    assert "feat__b" in view.unmerged


def test_merged_features_are_ordered_by_the_commit_that_introduced_them(quiet: Product) -> None:
    quiet.feature("a")
    quiet.feature("b")
    quiet.feature("c")
    quiet.merge("b")
    quiet.main_commit("between\n")
    quiet.merge("a")
    quiet.merge("c")
    assert [f.feature for f in quiet.view().features] == ["feat__b", "feat__a", "feat__c"]


def test_a_fast_forward_merge_is_introduced_by_the_head_itself(quiet: Product) -> None:
    quiet.feature("a")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    quiet.merge("a", ff=True)
    (a,) = quiet.view().features
    assert a.sha == head


def test_a_merged_feature_stays_merged_when_its_branch_moves_on(quiet: Product) -> None:
    """Monotone (review p5-r3): a commit on the branch after its merge, pushed or not,
    never un-merges it; it stays merged at the commit that merged it."""
    quiet.feature("a")
    sha = quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/a")
    (quiet.root / "more.txt").write_text("more\n")
    git(quiet.root, "add", "-A")
    git(quiet.root, "commit", "-qm", "more")
    git(quiet.root, "checkout", "-q", quiet.home)
    assert quiet.view().get("feat__a").sha == sha  # type: ignore[union-attr]
    git(quiet.root, "push", "-q", "origin", "feat/a")
    assert quiet.view().get("feat__a").sha == sha  # type: ignore[union-attr]


def test_a_deleted_branch_stays_merged_through_its_recorded_heads(quiet: Product) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    quiet.delete_branch("a")
    (a,) = quiet.view().features  # HEADS, as `fr push` recorded it, outlives the refs
    assert a.sha == sha and not a.cached
    head = (quiet.feature_root("a") / "HEADS").read_text().strip()
    append_record(quiet.feature_root("a"), sha, (head,))
    (a,) = quiet.view().features
    assert a.cached and a.sha == sha


def test_a_feature_with_no_head_anywhere_is_not_merged(quiet: Product) -> None:
    quiet.feature("a", push=False)
    git(quiet.root, "branch", "-q", "-D", "feat/a")
    view = quiet.view()
    assert view.features == () and view.unmerged == ("feat__a",)


# --- the cache ---------------------------------------------------------------------


def test_an_agreeing_record_is_a_cache_hit(quiet: Product) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    append_record(quiet.feature_root("a"), sha, (head,))
    view = quiet.view()
    (a,) = view.features
    assert a.cached and a.sha == sha and view.notices == ()


def test_a_record_off_the_default_ref_is_ignored_with_a_notice(quiet: Product) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    forged = git(quiet.root, "rev-parse", "feat/a").strip()  # on main, but not first-parent
    append_record(quiet.feature_root("a"), forged, (forged,))
    view = quiet.view()
    (a,) = view.features
    assert not a.cached and a.sha == sha
    assert any("ignored" in n and forged in n for n in view.notices), view.notices


def test_a_record_for_an_unmerged_feature_never_makes_it_merged(quiet: Product) -> None:
    quiet.feature("a")
    tip = quiet.main_commit("x\n")
    append_record(quiet.feature_root("a"), tip, (tip,))  # a forged record naming main
    view = quiet.view()
    assert view.features == () and "feat__a" in view.unmerged
    assert any("never the truth" in n for n in view.notices), view.notices


def test_a_record_naming_a_later_commit_than_the_merge_is_ignored(quiet: Product) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    later = quiet.main_commit("later\n")
    append_record(quiet.feature_root("a"), later, ())
    (a,) = quiet.view().features
    assert a.sha == sha and not a.cached


# --- review p5-r1: only the feature's own commits count ------------------------------


def test_a_branch_fresh_from_the_default_ref_is_not_merged(quiet: Product) -> None:
    """Under quiet no product commit happens during brainstorm, spec and plan: a branch
    with nothing past its claimed base is not merged, however reachable its head is."""
    quiet.feature("fresh", code=False)
    assert "feat__fresh" in quiet.view().unmerged
    quiet.main_commit("main moves on\n")  # now behind the default ref, still nothing own
    view = quiet.view()
    assert view.features == () and "feat__fresh" in view.unmerged


def test_a_feature_root_with_no_base_is_merged_only_by_the_forge(quiet: Product) -> None:
    quiet.feature("a")
    (quiet.feature_root("a") / "BASE").unlink()
    sha = quiet.merge("a")
    view = quiet.view()
    assert "feat__a" in view.unmerged
    assert any("records no BASE" in n for n in view.notices), view.notices
    forge = FakeForge({"feat/a": [MergedPr(3, None, sha)]})
    (a,) = quiet.view(forge).features
    assert a.how == "forge" and a.sha == sha and a.pr == 3


# --- review p5-r2: squash and rebase merges, through the forge ---------------------


def test_a_squash_merge_is_found_only_through_the_forge(quiet: Product) -> None:
    quiet.feature("a")
    quiet.feature("b")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    squashed = quiet.merge("a", squash=True)
    merged_b = quiet.merge("b")
    view = quiet.view()
    assert [f.feature for f in view.features] == ["feat__b"] and "feat__a" in view.unmerged
    assert "squash or rebase merge" in view.no_merge("feat/a")
    assert "not read" in view.no_merge("feat/a")
    forge = FakeForge({"feat/a": [MergedPr(7, head, squashed)]})
    view = quiet.view(forge)
    assert [(f.feature, f.sha) for f in view.features] == [
        ("feat__a", squashed),
        ("feat__b", merged_b),
    ]
    a = view.get("feat__a")
    assert a is not None and a.how == "forge" and a.pr == 7 and a.heads == (head,)
    assert forge.asked == ["feat/a"]  # a git merge never asks the forge


def test_a_forge_merge_commit_off_the_first_parent_line_is_not_a_merge(quiet: Product) -> None:
    quiet.feature("a")
    quiet.merge("a", squash=True)
    side = git(quiet.root, "rev-parse", "feat/a").strip()  # reachable, not first-parent
    view = quiet.view(FakeForge({"feat/a": [MergedPr(7, None, side)]}))
    assert view.features == () and view.forge == "read"


def test_an_earlier_branch_of_the_same_name_is_not_this_feature(quiet: Product) -> None:
    """A PR merged before the feature claimed its root (its merge commit is in BASE)
    belongs to an older branch that bore the name."""
    old = quiet.main_commit("an old feat/a, squashed long ago\n")
    quiet.feature("a")
    view = quiet.view(FakeForge({"feat/a": [MergedPr(1, None, old)]}))
    assert view.features == () and "feat__a" in view.unmerged


def test_an_unreadable_forge_leaves_the_feature_unmerged_and_says_why(quiet: Product) -> None:
    quiet.feature("a")
    quiet.merge("a", squash=True)
    view = quiet.view(FakeForge(fail=True))
    assert "feat__a" in view.unmerged
    assert "unreadable (RuntimeError: HTTP 401)" in view.no_merge("feat/a")


def test_a_forge_merge_record_is_a_cache_on_a_recorded_head(quiet: Product) -> None:
    quiet.feature("a")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    squashed = quiet.merge("a", squash=True)
    append_record(quiet.feature_root("a"), squashed, (head,), pr=7)
    quiet.delete_branch("a")
    (a,) = quiet.view().features  # no forge: the record's head is one fr recorded
    assert a.how == "record" and a.cached and a.sha == squashed and a.pr == 7
    (quiet.feature_root("a") / "HEADS").write_text("")  # no owned head corroborates it
    view = quiet.view()
    assert view.features == () and any("never the truth" in n for n in view.notices)


# --- review p5-r4: a record is a cache, never a source ----------------------------


def test_a_forged_record_for_a_deleted_branch_is_ignored(quiet: Product) -> None:
    quiet.feature("a")  # never merged
    main = git(quiet.root, "rev-parse", "main").strip()
    quiet.delete_branch("a")
    append_record(quiet.feature_root("a"), main, (main,))
    append_record(quiet.feature_root("a"), main, (main,), pr=9)  # base-equal: refused too
    view = quiet.view()
    assert view.features == () and "feat__a" in view.unmerged
    assert any("never the truth" in n for n in view.notices), view.notices


# --- review p5-r6: the branch's remote is the default ref's ----------------------


def test_the_branchs_remote_head_is_read_from_the_default_refs_remote(quiet: Product) -> None:
    origin = git(quiet.root, "remote", "get-url", "origin").strip()
    git(quiet.root, "remote", "add", "up", origin)
    git(quiet.root, "config", "checkout.defaultRemote", "up")
    quiet.feature("a", push=False)
    git(quiet.root, "push", "-q", "up", "feat/a")
    sha = quiet.merge("a")
    git(quiet.root, "fetch", "-q", "up")
    git(quiet.root, "branch", "-q", "-D", "feat/a")
    (a,) = quiet.view().features  # only refs/remotes/up/feat/a holds its head
    assert a.sha == sha and quiet.view().ref == "refs/remotes/up/main"


def test_the_repo_placement_has_no_feature_roots_to_judge(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    view = merged_features(space_for(repo), repo)
    assert view.features == () and view.unmerged == ()


# --- the fold under quiet ----------------------------------------------------------


def _status(root: Path, row: str = ROW) -> str:
    clear_fold_cache()
    rows = {r.id: r for r in effective(root).matrix.rows}
    return rows[row].status


def test_an_unmerged_features_amendments_apply_in_its_own_view_only(
    quiet: Product, tmp_path: Path
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b", amendments=[_amend(ROW, 0, "unwired")])
    assert _status(quiet.root) == "not-implemented"  # feat/view: b's amendment is not merged
    # b's own view adds its pending amendment
    git(quiet.root, "checkout", "-q", "feat/b")
    try:
        assert _status(quiet.root) == "unwired"
    finally:
        git(quiet.root, "checkout", "-q", quiet.home)
    quiet.merge("b")
    assert _status(quiet.root) == "unwired"


@pytest.mark.parametrize(("first", "last", "final"), [("b", "c", "ci"), ("c", "b", "unwired")])
def test_merged_amendments_apply_in_merge_order(
    quiet: Product, first: str, last: str, final: str
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b", amendments=[_amend(ROW, 0, "unwired")])
    quiet.feature("c", amendments=[_amend(ROW, 0, "ci")])
    quiet.merge(first)
    quiet.merge(last)
    clear_fold_cache()
    folded = effective(quiet.root)
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == final
    assert ROW in folded.contested  # the second one was written against base 0


def test_the_fold_reports_an_ignored_record(quiet: Product) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    tip = quiet.main_commit("x\n")
    quiet.feature("b", amendments=[_amend(ROW, 0, "ci")])
    append_record(quiet.feature_root("b"), tip, (tip,))
    clear_fold_cache()
    folded = effective(quiet.root)
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "not-implemented"
    assert any("never the truth" in n for n in folded.notices)


# --- review p5-r5: a merged feature's fragments are frozen at its merge -------------


def test_a_merged_features_frozen_root_edited_after_its_merge_counts_nowhere(
    quiet: Product,
) -> None:
    """R6: a merged feature's own root is frozen at its merge. An amendment written into it
    later is no status change of the merged feature in any view, its own branch's
    included: that change belongs in the ledger root (`set-status --feature`)."""
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.write_fragment("a", [_row(ROW)], [_amend(ROW, 0, "ci")])
    quiet.fr_commit("a", "chore(fr): a amends after its merge")  # pushed, but later
    assert _status(quiet.root) == "not-implemented"
    git(quiet.root, "checkout", "-q", "feat/a")
    try:
        assert _status(quiet.root) == "ci"  # still its own branch's pending entry
    finally:
        git(quiet.root, "checkout", "-q", quiet.home)


def test_an_unpushed_fr_change_of_a_merged_feature_does_not_count(quiet: Product) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.write_fragment("a", [_row(ROW)], [_amend(ROW, 0, "ci")])
    quiet.fr_commit("a", "chore(fr): local only", push=False)
    quiet.merge("a")
    assert _status(quiet.root) == "not-implemented"
    quiet.write_fragment("a", [_row(ROW, "ci")])  # and a working-tree edit, uncommitted
    assert _status(quiet.root) == "not-implemented"


def test_an_in_place_edit_of_a_merged_row_is_refused_under_quiet(quiet: Product) -> None:
    from fr.acceptance.amend import branch_refusals

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/a")
    try:
        assert branch_refusals(quiet.root, fetch=False).errors == []
        quiet.write_fragment("a", [_row(ROW, "ci")])  # the merged row, edited in place
        clear_fold_cache()
        folded = effective(quiet.root)
        assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "not-implemented"
        assert any("differs from the merged one" in n for n in folded.notices)
        errors = branch_refusals(quiet.root, fetch=False).errors
        assert any(f"row {ROW} edited in place" in e for e in errors), errors
    finally:
        git(quiet.root, "checkout", "-q", quiet.home)


def _design_fragment(quiet: Product, name: str, rows: Sequence[dict[str, Any]]) -> Path:
    """Feature *name*'s fragment in its pre-#1451 spelling, `<name>-design.yaml`."""
    frag = quiet.feature_root(name) / KIND_DIRS["acceptance-fragment"] / f"{name}-design.yaml"
    frag.parent.mkdir(parents=True, exist_ok=True)
    data = {"schema_version": 1, "feature": f"{name}-design", "repo": REPO,
            "rows": list(rows), "amendments": []}  # fmt: skip
    frag.write_text(yaml.safe_dump(data, sort_keys=False))
    return frag


@pytest.mark.parametrize("edited", [False, True], ids=["renamed-only", "renamed-and-edited"])
def test_a_merged_design_fragment_renamed_on_the_branch_under_quiet(
    quiet: Product, edited: bool
) -> None:
    """l-tests-r2 (spec 2026-11-17-batch-acceptance-edits R17): under quiet, the merged
    `a-design.yaml` renamed on the branch to `a.yaml` is no edit of the frozen
    fragment; a real in-place edit of its row still is."""
    from fr.acceptance.amend import outside_merged_row_edits

    design = _design_fragment(quiet, "a", [_row(ROW)])
    quiet.feature("a")  # claims the root and commits the -design fragment with it
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/a")
    try:
        assert outside_merged_row_edits(quiet.root) == []
        design.unlink()
        quiet.write_fragment("a", [_row(ROW, "ci" if edited else "not-implemented")])
        clear_fold_cache()
        errors = outside_merged_row_edits(quiet.root)
        if edited:
            assert any(f"row {ROW} edited in place" in e for e in errors), errors
        else:
            assert errors == []
    finally:
        git(quiet.root, "checkout", "-q", quiet.home)


# --- stealth -----------------------------------------------------------------------


@pytest.fixture
def stealthy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Product:
    from fr.isolation.hostworktree import HostWorktreeTarget

    from tests.unit.stealth_repo import make_tracking

    target = make_repo(tmp_path)
    track = make_tracking(tmp_path)
    state = HostWorktreeTarget(target).up(
        profile=None, branch="feat/view", stealth=stealth.parse_ref(f"{track}@main")
    )
    monkeypatch.chdir(state.worktree)
    space = space_for(state.worktree)
    assert space.placement == "stealth"
    return Product(state.worktree, space, ops=target)


def test_stealth_merged_status_comes_from_the_targets_default_ref(stealthy: Product) -> None:
    stealthy.feature("a", rows=[_row(ROW)])
    stealthy.feature("b", amendments=[_amend(ROW, 0, "ci")])
    stealthy.merge("a")
    assert [f.feature for f in stealthy.view().features] == ["feat__a"]
    assert _status(stealthy.root) == "not-implemented"
    stealthy.merge("b")
    assert _status(stealthy.root) == "ci"


def test_stealth_falls_back_on_the_recorded_product_head(stealthy: Product) -> None:
    stealthy.feature("a")
    sha = stealthy.merge("a")
    head = git(stealthy.root, "rev-parse", "feat/a").strip()
    runs = stealthy.feature_root("a") / KIND_DIRS["run"]
    assert json.loads((runs / f"claim{stealth.PLACEMENT_SUFFIX}").read_text()) == {
        "product_head": head
    }
    stealthy.delete_branch("a")
    (a,) = stealthy.view().features
    assert a.sha == sha and a.heads == (head,)


def test_no_test_wrote_outside_its_sandbox(quiet: Product, tmp_path: Path) -> None:
    assert Path(os.getcwd()).resolve().is_relative_to(tmp_path.resolve())


def test_acceptance_status_names_the_merged_features_and_the_ignored_records(
    quiet: Product,
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b", amendments=[_amend(ROW, 0, "ci")])
    sha = quiet.merge("b")
    tip = quiet.main_commit("x\n")
    quiet.feature("c")
    append_record(quiet.feature_root("c"), tip, (tip,))
    clear_fold_cache()
    result = CliRunner().invoke(
        app, ["acceptance", "status"], env={**os.environ, "FR_REPO_ROOT": str(quiet.root)}
    )
    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert "acceptance: ci: 1" in out
    assert "merged: feat__a" in out and f"feat__b at {sha[:12]}" in out
    assert "feat__c" in out and "never the truth" in out


def _fr_ok(root: Path, *argv: str) -> str:
    from fr.cli import app
    from typer.testing import CliRunner

    clear_fold_cache()
    result = CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})
    assert result.exit_code == 0, result.output
    return result.output


@pytest.mark.parametrize("verb", ["amend", "set-status"])
def test_a_feature_amends_a_row_another_merged_feature_owns(quiet: Product, verb: str) -> None:
    """Under quiet a merged feature's row lives in ITS feature path; another feature's
    branch changes it only by an amendment in its own fragment (R16), validated against
    the fold this branch sees (merged features included)."""
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    argv = (
        ["acceptance", "amend", "--id", ROW, "--op", "set-status", "--why", "w"]
        if verb == "amend"
        else ["acceptance", "set-status", "--id", ROW]
    )
    _fr_ok(quiet.root, *argv, "--status", "unwired", "--notes", "n", "--feature", "2026-01-02-v")
    own = quiet.space.root / "features" / "feat__view" / KIND_DIRS["acceptance-fragment"]
    data = yaml.safe_load((own / "2026-01-02-v.yaml").read_text())
    assert not data.get("rows") and data["amendments"][0]["row"] == ROW
    assert data["amendments"][0]["base"] == 0
    # feature a's fragment is untouched, and this branch's view applies the amendment
    a = quiet.feature_root("a") / KIND_DIRS["acceptance-fragment"] / "a.yaml"
    assert "amendments: []" in a.read_text()
    assert _status(quiet.root) == "unwired"


# --- R6: a status change after a merge goes to the feature's ledger root -------------------

WALK = ["--walk", "walk.log", "--harness", "claude-code", "--model", "m", "--strategy", "live"]


def _tree(wt: Path, ref: str, rel: str) -> dict[str, str]:
    """Every file below *rel* at *ref* in *wt*, keyed by path."""
    listed = git(wt, "ls-tree", "-r", "--name-only", ref, "--", rel).split()
    return {name: git(wt, "show", f"{ref}:{name}") for name in listed}


def _fr_run(root: Path, *argv: str):  # type: ignore[no-untyped-def]
    from fr.cli import app
    from typer.testing import CliRunner

    clear_fold_cache()
    return CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})


def _walked(product: Product, feature: str = "a") -> Any:
    return _fr_run(
        product.root, "acceptance", "set-status", "--id", ROW, "--status", "walked", *WALK,
        "--notes", "n", "--feature", feature,
    )  # fmt: skip


def _pushed_ref(product: Product) -> str:
    return f"refs/remotes/{product.fr_push[0]}/{product.fr_push[1]}"


def _rel(product: Product, path: Path) -> str:
    return path.resolve().relative_to(product.wt.resolve()).as_posix()


@pytest.mark.parametrize("fixture", ["quiet", "stealthy"])
def test_a_status_change_for_a_merged_feature_lands_in_its_ledger_root(
    fixture: str, request: pytest.FixtureRequest
) -> None:
    product: Product = request.getfixturevalue(fixture)
    product.feature("a", rows=[_row(ROW)])
    product.merge("a")
    ref = _pushed_ref(product)
    a_rel = _rel(product, product.feature_root("a"))
    before = _tree(product.wt, ref, a_rel)
    result = _walked(product)
    assert result.exit_code == 0, result.output
    git(product.wt, "fetch", "-q", product.fr_push[0])
    ledger = product.space.root / "ledger" / "feat__a"
    frag = f"{_rel(product, ledger)}/{KIND_DIRS['acceptance-fragment']}/a.yaml"
    pushed = yaml.safe_load(git(product.wt, "show", f"{ref}:{frag}"))
    assert pushed["feature"] == "a" and not pushed.get("rows")
    (amendment,) = pushed["amendments"]
    assert amendment["row"] == ROW and amendment["status"] == "walked"
    own = _rel(product, product.space.root / "features" / "feat__view")
    assert _tree(product.wt, ref, f"{own}/{KIND_DIRS['acceptance-fragment']}") == {}
    assert _tree(product.wt, ref, a_rel) == before


def test_a_ledger_root_is_refused_for_a_feature_that_has_not_merged(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.placement.merged

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b", rows=[_row("beta-spins")])  # b's own fragment names it; never merged
    # the forge is read and has no merged PR for b: b has not merged
    monkeypatch.setattr(fr.placement.merged, "forge_for", lambda root: (FakeForge(), ""))
    result = _walked(quiet, "b")
    assert result.exit_code == 2, result.output
    out = " ".join(result.output.split())
    assert "has not merged" in out and "fr acceptance set-status" in out and "feat/b" in out
    assert not (quiet.space.root / "ledger").exists()


def test_a_repo_with_no_forge_reads_git_as_the_whole_answer(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repo whose origin names no forge repository has nothing besides git that could
    record a merge: git finding none is "has not merged", naming the branch, never
    "cannot tell" (the walk's quiet-closeout and placement-stealth regressions of r3)."""
    import fr.placement.merged

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b", rows=[_row("beta-spins")])
    monkeypatch.setattr(
        fr.placement.merged, "forge_for", lambda root: (None, fr.placement.merged.NO_FORGE)
    )
    result = _walked(quiet, "b")
    assert result.exit_code == 2, result.output
    out = " ".join(result.output.split())
    assert "has not merged, so" in out and "on its own branch feat/b" in out, out
    assert "cannot tell" not in out
    assert not (quiet.space.root / "ledger").exists()


def test_a_ledger_write_whose_merge_cannot_be_told_refuses_naming_why(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r3: with git finding no merge and no forge to ask, the refusal said "has not
    merged" (a squash merge is found only through the forge). Unknown is a refusal that
    names the cause, never "not merged"."""
    import fr.placement.merged

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b", rows=[_row("beta-spins")])
    monkeypatch.setattr(
        fr.placement.merged, "forge_for", lambda root: (None, "not read (HTTP 401)")
    )
    result = _walked(quiet, "b")
    assert result.exit_code == 2, result.output
    out = " ".join(result.output.split())
    assert "cannot tell whether feature b (branch feat/b) has merged" in out, out
    assert "HTTP 401" in out
    assert "has not merged, so" not in out  # unknown is never "not merged"
    # the operator can act either way: the branch, and what to run if it has not merged
    assert "If it has not merged, run `fr acceptance set-status" in out
    assert "on its own branch feat/b" in out
    monkeypatch.setattr(fr.placement.merged, "forge_for", lambda root: (FakeForge(fail=True), ""))
    out = " ".join(_walked(quiet, "b").output.split())
    assert "cannot tell whether feature b (branch feat/b) has merged" in out and "HTTP 401" in out
    assert "on its own branch feat/b" in out
    assert not (quiet.space.root / "ledger").exists()


# --- R6: every view folds the ledger root ------------------------------------------------


def _ledger_write(product: Product, name: str, amendments: list[dict[str, Any]], *,
                  push: bool = True) -> None:  # fmt: skip
    """Append *amendments* to feature *name*'s ledger fragment and commit it on the
    placement branch, as `fr acceptance set-status --feature` does."""
    ledger = product.space.root / "ledger" / f"feat__{name}"
    frag = ledger / KIND_DIRS["acceptance-fragment"] / f"{name}.yaml"
    frag.parent.mkdir(parents=True, exist_ok=True)
    old = yaml.safe_load(frag.read_text()) if frag.is_file() else None
    data = old or {"schema_version": 1, "feature": name, "repo": REPO, "amendments": []}
    data["amendments"] = [*data["amendments"], *amendments]
    frag.write_text(yaml.safe_dump(data, sort_keys=False))
    tick()
    git(product.wt, "add", "-A", "--", str(ledger.relative_to(product.wt)))
    git(product.wt, "commit", "-q", "-m", f"chore(fr): ledger {name}")
    if push:
        git(product.wt, "push", "-q", product.fr_push[0], f"HEAD:{product.fr_push[1]}")


def _fold(root: Path, forge: FakeForge | None = None):  # type: ignore[no-untyped-def]
    clear_fold_cache()
    return effective(root, forge=forge)


def _fold_as_written(root: Path, forge: FakeForge | None = None):  # type: ignore[no-untyped-def]
    """The fold over the old quiet layout itself, which only a writer's check still reads. A
    reader reads its conversion (`fr.placement.unconverted`): what that makes of a run's spec,
    or of a file it cannot read, is for `test_placement_join.py`. These go with the old layout
    in phase 5 of plan 2026-12-12-fr-branch-layout."""
    from fr.artifacts.layout import layout_as_written

    clear_fold_cache()
    return effective(root, forge=forge, layout=layout_as_written(root))


def test_a_ledger_status_change_counts_in_every_view(quiet: Product) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b")
    assert _walked(quiet).exit_code == 0
    assert _status(quiet.root) == "walked"  # feat/view
    for branch in ("feat/b", "feat/a", "main"):  # another feature, its own, the base clone
        git(quiet.root, "checkout", "-q", branch)
        try:
            assert _status(quiet.root) == "walked", branch
        finally:
            git(quiet.root, "checkout", "-q", quiet.home)


def test_ledger_amendments_apply_in_the_order_of_their_fr_commits(quiet: Product) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "unwired")])
    _ledger_write(quiet, "a", [_amend(ROW, 1, "ci")])
    folded = _fold(quiet.root)
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "ci"
    assert ROW not in folded.contested and folded.revisions[ROW] == 2


def test_a_ledger_amendment_with_a_passed_base_marks_the_row_contested(quiet: Product) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "unwired")])
    _ledger_write(quiet, "a", [_amend(ROW, 0, "ci")])  # written against base 0, as on repo
    folded = _fold(quiet.root)
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "ci"
    assert ROW in folded.contested


def test_an_unpushed_ledger_commit_does_not_count(quiet: Product) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "ci")], push=False)
    assert _status(quiet.root) == "not-implemented"


def _gated(row_id: str = ROW) -> dict[str, Any]:
    return {**_row(row_id), "verify": "live"}  # `live` is the tester gate's strategy


def _merged_pr(quiet: Product, sha: str, labels: tuple[str, ...] | None) -> FakeForge:
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    return FakeForge({"feat/a": [MergedPr(7, head, sha, labels=labels)]})


def test_a_gated_walk_in_the_ledger_counts_only_with_the_passed_label(quiet: Product) -> None:
    quiet.feature("a", rows=[_gated()])
    sha = quiet.merge("a")
    assert _walked(quiet).exit_code == 0
    passed = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester-passed",)))
    assert {r.id: r.status for r in passed.matrix.rows}[ROW] == "walked"
    held = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester",)))
    assert {r.id: r.status for r in held.matrix.rows}[ROW] == "not-implemented"
    assert any(ROW in n and "gate:tester-passed" in n for n in held.notices), held.notices
    unread = _fold(quiet.root, _merged_pr(quiet, sha, None))
    assert {r.id: r.status for r in unread.matrix.rows}[ROW] == "not-implemented"
    assert any(ROW in n and "could not be read" in n for n in unread.notices), unread.notices


def test_a_gated_walk_in_the_ledger_does_not_count_with_no_forge(quiet: Product) -> None:
    quiet.feature("a", rows=[_gated()])
    quiet.merge("a")
    assert _walked(quiet).exit_code == 0
    folded = _fold(quiet.root)  # no origin names a forge: none is read
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "not-implemented"
    assert any(ROW in n and "could not be read" in n for n in folded.notices), folded.notices


def test_stealth_folds_the_ledger_root_in_every_view(stealthy: Product) -> None:
    stealthy.feature("a", rows=[_row(ROW)])
    stealthy.merge("a")
    assert _walked(stealthy).exit_code == 0
    assert _status(stealthy.root) == "walked"


def test_files_at_refuses_a_commit_it_cannot_read(quiet: Product) -> None:
    """Owed p1-r6: an unreadable placement commit is a refusal, never "no files"."""
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.merged import files_at

    quiet.feature("a", rows=[_row(ROW)])
    with pytest.raises(ViewUnreachable, match="cannot read"):
        files_at(quiet.feature_root("a"), "quiet", "0" * 40, KIND_DIRS["acceptance-fragment"])


class _Client:
    def __init__(self, view: dict[str, Any]) -> None:
        self.view = view

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        return [{"number": 7, "mergedAt": "2026-12-01T00:00:00Z", "headRefName": branch}]

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return self.view


@pytest.mark.parametrize(
    ("labels", "read"), [(["gate:tester-passed"], ("gate:tester-passed",)), (None, None)]
)
def test_the_forge_read_carries_the_merged_prs_labels_or_says_unread(
    labels: list[str] | None, read: tuple[str, ...] | None
) -> None:
    from fr.placement.merged import ClientMergedPrs

    view: dict[str, Any] = {"merge_commit": "c" * 40, "head_oid": "h" * 40}
    if labels is not None:
        view["labels"] = labels
    (pr,) = ClientMergedPrs(_Client(view), "derio-net/widgets").merged_prs("feat/a")  # type: ignore[arg-type]
    assert pr.labels == read and pr.number == 7


# --- T4.S3: a ledger fragment is an acceptance fragment validation reaches --------------


def test_validation_reaches_a_ledger_fragment_and_accepts_it(quiet: Product) -> None:
    from fr.artifacts.registry import artifact_kind, iter_paths_of
    from fr.artifacts.validate import validate_repo

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    assert _walked(quiet).exit_code == 0
    found = [p for p in iter_paths_of(quiet.root, artifact_kind("acceptance-fragment"))
             if "ledger" in p.parts]  # fmt: skip
    assert [p.name for p in found] == ["a.yaml"]
    issues = [i for i in validate_repo(quiet.root).issues if "ledger" in str(i.path)]
    assert issues == [], [str(i) for i in issues]


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        ("rows:\n  - id: x\n", "no rows"),
        ("feature: b\n", "file name"),
    ],
)
def test_a_ledger_fragment_holds_amendments_only_under_its_own_name(
    tmp_path: Path, body: str, problem: str
) -> None:
    from fr.artifacts.structure import validate_fragment

    good = {"schema_version": 2, "feature": "a", "repo": REPO, "amendments": []}
    path = tmp_path / "ledger/feat__a" / KIND_DIRS["acceptance-fragment"] / "a.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(good, sort_keys=False))
    assert validate_fragment(path) == []
    data = {**good, **yaml.safe_load(body)}
    if "rows" in data:
        data["rows"] = [{"id": "x", "capability": "c", "acceptance": "a", "origin": ["spec:a"],
                         "levels": {}, "status": "manual", "notes": "n"}]  # fmt: skip
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    found = validate_fragment(path)
    assert found and problem in "\n".join(found), found


# --- review p4-r1, r2, r3, r6: the gate condition is judged before, by the owner, closed ---


def _set(row: str, base: int, status: str, **extra: Any) -> dict[str, Any]:
    return {**_amend(row, base, status), **extra}


def _prs(quiet: Product, labels: dict[str, tuple[str, ...]], shas: dict[str, str]) -> FakeForge:
    return FakeForge({
        f"feat/{n}": [MergedPr(7 + i, git(quiet.root, "rev-parse", f"feat/{n}").strip(), shas[n],
                               labels=labels[n])]
        for i, n in enumerate(sorted(labels))
    })  # fmt: skip


def _st(folded: Any, row: str = ROW) -> str:
    return {r.id: r.status for r in folded.matrix.rows}[row]


@pytest.mark.parametrize(
    "amendments",
    [
        [_set(ROW, 0, "manual")],  # leaves the debt status, not to walked
        [_set(ROW, 0, "ci")],
        [{"row": ROW, "op": "retire", "base": 0, "notes": "n", "why": "w"}],
    ],
    ids=["manual", "ci", "retire"],
)
def test_p4_r1_every_ledger_change_that_clears_a_gated_row_needs_the_label(
    quiet: Product, amendments: list[dict[str, Any]]
) -> None:
    quiet.feature("a", rows=[_gated()])
    sha = quiet.merge("a")
    _ledger_write(quiet, "a", amendments)
    held = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester",)))
    assert ROW in {r.id for r in held.matrix.rows} and _st(held) == "not-implemented"
    assert any(ROW in n and "gate:tester-passed" in n for n in held.notices), held.notices
    passed = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester-passed",)))
    assert ROW not in {r.id for r in passed.matrix.rows} or _st(passed) != "not-implemented"


def test_p4_r1_a_ledger_amendment_never_moves_a_gated_rows_strategy(quiet: Product) -> None:
    """Two steps: drop the strategy, then clear the row. The first never counts, even with
    the label, so the second is still judged against the gated strategy."""
    quiet.feature("a", rows=[_gated()])
    sha = quiet.merge("a")
    _ledger_write(quiet, "a", [_set(ROW, 0, "walk-owed", verify="none"),
                               _set(ROW, 0, "manual")])  # fmt: skip
    held = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester",)))
    row = {r.id: r for r in held.matrix.rows}[ROW]
    assert (row.verify, row.status) == ("live", "not-implemented")
    assert any("may not change its strategy" in n for n in held.notices), held.notices
    passed = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester-passed",)))
    row = {r.id: r for r in passed.matrix.rows}[ROW]
    assert row.verify == "live", "a passed label does not let the ledger move the strategy"


def test_p4_r2_a_ledger_root_cannot_clear_another_features_row_with_its_own_label(
    quiet: Product,
) -> None:
    quiet.feature("a", rows=[_gated()])
    sha_a = quiet.merge("a")
    quiet.feature("b")
    sha_b = quiet.merge("b")
    _ledger_write(quiet, "b", [_set(ROW, 0, "manual")])
    forge = _prs(quiet, {"a": ("gate:tester",), "b": ("gate:tester-passed",)},
                 {"a": sha_a, "b": sha_b})  # fmt: skip
    held = _fold(quiet.root, forge)
    assert _st(held) == "not-implemented"
    assert any("feat/a" in n and "gate:tester-passed" in n for n in held.notices), held.notices
    owner_passed = _prs(quiet, {"a": ("gate:tester-passed",), "b": ("gate:tester",)},
                        {"a": sha_a, "b": sha_b})  # fmt: skip
    assert _st(_fold(quiet.root, owner_passed)) == "manual"


def test_p4_r3_a_strategy_that_does_not_resolve_fails_closed(quiet: Product) -> None:
    quiet.feature("a", rows=[{**_row(ROW), "verify": "no-such-strategy"}])
    sha = quiet.merge("a")
    _ledger_write(quiet, "a", [_set(ROW, 0, "manual")])
    folded = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester-passed",)))
    assert _st(folded) == "not-implemented"
    assert any("cannot be resolved" in n for n in folded.notices), folded.notices


def test_p4_r6_a_ledger_fragment_that_defines_rows_is_dropped_with_a_notice(
    quiet: Product,
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    ledger = quiet.space.root / "ledger" / "feat__a"
    frag = ledger / KIND_DIRS["acceptance-fragment"] / "a.yaml"
    frag.parent.mkdir(parents=True, exist_ok=True)
    frag.write_text(yaml.safe_dump({
        "schema_version": 1, "feature": "a", "repo": REPO,
        "rows": [_row(ROW), _row("planted")], "amendments": [_set(ROW, 0, "manual")],
    }, sort_keys=False))  # fmt: skip
    git(quiet.wt, "add", "-A", "--", str(ledger.relative_to(quiet.wt)))
    git(quiet.wt, "commit", "-q", "-m", "chore(fr): planted rows")
    git(quiet.wt, "push", "-q", quiet.fr_push[0], f"HEAD:{quiet.fr_push[1]}")
    folded = _fold(quiet.root)  # a duplicate id would raise; the fragment is dropped
    assert {r.id for r in folded.matrix.rows} == {ROW} and _st(folded) == "not-implemented"
    assert any("amendments only" in n and "planted" in n for n in folded.notices)


def test_p4_r8_an_unreadable_placement_ref_refuses_never_writes_to_the_own_root(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.view import ArtifactView, ViewUnreachable
    from fr.placement import ledger

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")

    def unreachable(self: Any, kind: str, **_kw: Any) -> Any:
        raise ViewUnreachable("cannot read origin/fr")

    monkeypatch.setattr(ArtifactView, "every", unreachable)
    with pytest.raises(ledger.LedgerRefused, match="quiet placement's ref"):
        ledger.target(quiet.root, "a")
    result = _walked(quiet)
    assert result.exit_code == 2, result.output
    own = quiet.space.root / "features" / "feat__view" / KIND_DIRS["acceptance-fragment"]
    assert not own.exists() or not list(own.glob("*.yaml"))


def _plant(quiet: Product, name: str, text: str) -> None:
    ledger = quiet.space.root / "ledger" / "feat__a"
    frag = ledger / KIND_DIRS["acceptance-fragment"] / name
    frag.parent.mkdir(parents=True, exist_ok=True)
    frag.write_text(text)
    git(quiet.wt, "add", "-A", "--", str(ledger.relative_to(quiet.wt)))
    git(quiet.wt, "commit", "-q", "-m", "chore(fr): planted")
    git(quiet.wt, "push", "-q", quiet.fr_push[0], f"HEAD:{quiet.fr_push[1]}")


def test_p4_r6_a_ledger_file_that_does_not_parse_is_dropped_with_a_notice(
    quiet: Product,
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _plant(quiet, "a.yaml", "schema_version: 1\nfeature: a\nrepo: [not, a, repo]\n")
    folded = _fold(quiet.root)
    assert _st(folded) == "not-implemented"
    assert any("acceptance.yaml: not read" in n for n in folded.notices), folded.notices


@pytest.mark.parametrize(
    ("name", "feature", "repo"),
    [("a.yaml", "a", "derio-net/other"), ("b.yaml", "b", REPO)],
    ids=["other-repo", "other-feature"],
)
def test_p4_r6_a_ledger_fragment_naming_another_identity_is_dropped_with_a_notice(
    quiet: Product, name: str, feature: str, repo: str
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _plant(quiet, name, yaml.safe_dump({
        "schema_version": 1, "feature": feature, "repo": repo,
        "amendments": [_set(ROW, 0, "manual")]}, sort_keys=False))  # fmt: skip
    # `b.yaml`: rows of a spec that is nowhere have no place in the clean layout, so a reader's
    # conversion refuses it by name (`test_placement_join.py`)
    read = _fold_as_written if name == "b.yaml" else _fold
    folded = read(quiet.root)  # another repo would make the fold refuse every view
    assert _st(folded) == "not-implemented"
    assert any("not read: it names feature" in n for n in folded.notices), folded.notices


def _refs(root: Path) -> str:
    return git(root, "for-each-ref", "--format=%(refname) %(objectname)")


def test_p4_r7_a_move_to_repo_refuses_while_a_feature_has_a_ledger(quiet: Product) -> None:
    """Operator, 2026-12-08: a move back to the repo placement is not supported once a
    ledger exists; it refuses, names the feature, and changes nothing."""
    from fr.placement import move

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _plant(quiet, "a.yaml", yaml.safe_dump({
        "schema_version": 1, "feature": "a", "repo": REPO,
        "amendments": [_set(ROW, 0, "manual")]}, sort_keys=False))  # fmt: skip
    remote = Path(git(quiet.root, "config", "--get", "remote.origin.url").strip())
    before = (_refs(quiet.root), _refs(remote), git(quiet.root, "status", "--porcelain"))
    with pytest.raises(move.MoveError, match="feat__a has a ledger") as info:
        move.move(quiet.root, "repo", emit=lambda _line: None)
    assert "not supported once a ledger exists" in str(info.value)
    assert (_refs(quiet.root), _refs(remote), git(quiet.root, "status", "--porcelain")) == before
    assert not move.state_path(quiet.root).exists()


def test_a_ledger_whose_pushed_ref_cannot_be_read_fails_the_fold(quiet: Product) -> None:
    """l-errors-r10: a feature's ledger was skipped with a notice when its pushed ref named
    no commit, against the module's own contract (a FoldError, never an empty ledger)."""
    from fr.acceptance.fold import FoldError
    from fr.acceptance.ledger_fold import read_ledgers
    from fr.artifacts.paths import MEMORY_REF
    from fr.placement.merged import merged_features

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "ci")])
    view = merged_features(quiet.space, quiet.root)
    assert view.get("feat__a") is not None
    git(quiet.space.root, "update-ref", "-d", MEMORY_REF)
    with pytest.raises(FoldError, match="feat__a's ledger root cannot be read"):
        read_ledgers(quiet.root, quiet.space, view)
