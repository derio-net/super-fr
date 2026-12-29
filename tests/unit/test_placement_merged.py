"""Merged status outside `repo` (spec 2026-11-04-repo-feature-settings R17's quiet and
stealth clause; plan 2026-11-12-placement-resolver phase 5, task 1).

Under quiet and stealth a feature is merged when its code branch's head is reachable
from the product's default ref, ordered by the first-parent commit that introduced it;
`merged:` records are a cache, never the truth. Every repo here is a local sandbox with
a bare origin; nothing reaches a network.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache, effective
from fr.artifacts.paths import KIND_DIRS, space_for
from fr.placement.merged import (
    MergedPr,
    append_record,
    merged_features,
    parse_cache,
    record_text,
    recorded_heads,
)

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import (
    REPO,
    ROW,
    FakeForge,
    _amend,
    _fold,
    _fr_run,
    _gated,
    _home,
    _ledger_write,
    _merged_pr,
    _row,
    _set,
    _st,
    _status,
    _walked,
    tick,
)
from tests.unit.placement_product import quiet as old_quiet
from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo

__all__ = ["_home", "old_quiet", "quiet", "stealthy"]

A, B, C = feature_id_of("a"), feature_id_of("b"), feature_id_of("c")
VIEW = feature_path("view")


def _tree(wt: Path, ref: str, rel: str) -> dict[str, str]:
    """Every file below *rel* at *ref* in *wt*, keyed by path."""
    listed = git(wt, "ls-tree", "-r", "--name-only", ref, "--", rel).split()
    return {name: git(wt, "show", f"{ref}:{name}") for name in listed}


def _pushed_ref(product: CleanProduct) -> str:
    return f"refs/remotes/{product.fr_push[0]}/{product.fr_push[1]}"


def _rel(product: CleanProduct, path: Path) -> str:
    return path.resolve().relative_to(product.wt.resolve()).as_posix()


def _fr_ok(root: Path, *argv: str) -> str:
    from fr.cli import app
    from typer.testing import CliRunner

    clear_fold_cache()
    result = CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})
    assert result.exit_code == 0, result.output
    return result.output


def _plant(quiet: CleanProduct, text: str) -> None:
    """*text* as what feature `a` recorded of its rows after its merge, pushed."""
    frag = quiet.after_merge_fragment("a")
    frag.parent.mkdir(parents=True, exist_ok=True)
    frag.write_text(text)
    quiet.wt_commit(frag.parent, "chore(fr): planted")


def test_a_feature_is_merged_iff_its_head_is_on_the_default_ref(quiet: CleanProduct) -> None:
    quiet.feature("a")
    quiet.feature("b")
    sha = quiet.merge("a")
    view = quiet.view()
    assert [f.feature for f in view.features] == [A]
    (a,) = view.features
    assert a.sha == sha and a.branch == "feat/a" and not a.cached
    assert B in view.unmerged


def test_merged_features_are_ordered_by_the_commit_that_introduced_them(
    quiet: CleanProduct,
) -> None:
    quiet.feature("a")
    quiet.feature("b")
    quiet.feature("c")
    quiet.merge("b")
    quiet.main_commit("between\n")
    quiet.merge("a")
    quiet.merge("c")
    assert [f.feature for f in quiet.view().features] == [B, A, C]


def test_a_fast_forward_merge_is_introduced_by_the_head_itself(quiet: CleanProduct) -> None:
    quiet.feature("a")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    quiet.merge("a", ff=True)
    (a,) = quiet.view().features
    assert a.sha == head


def test_a_merged_feature_stays_merged_when_its_branch_moves_on(quiet: CleanProduct) -> None:
    """Monotone (review p5-r3): a commit on the branch after its merge, pushed or not,
    never un-merges it; it stays merged at the commit that merged it."""
    quiet.feature("a")
    sha = quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/a")
    (quiet.root / "more.txt").write_text("more\n")
    git(quiet.root, "add", "-A")
    git(quiet.root, "commit", "-qm", "more")
    git(quiet.root, "checkout", "-q", quiet.home)
    assert quiet.view().get(A).sha == sha  # type: ignore[union-attr]
    git(quiet.root, "push", "-q", "origin", "feat/a")
    assert quiet.view().get(A).sha == sha  # type: ignore[union-attr]


def test_a_deleted_branch_stays_merged_through_its_recorded_heads(quiet: CleanProduct) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    quiet.delete_branch("a")
    (a,) = quiet.view().features  # `heads`, as `fr push` recorded it, outlives the refs
    assert a.sha == sha and not a.cached
    (head,) = recorded_heads(quiet.feature_root("a"))
    append_record(quiet.feature_root("a"), sha, head=head)
    (a,) = quiet.view().features
    assert a.cached and a.sha == sha


def test_a_feature_with_no_head_anywhere_is_not_merged(quiet: CleanProduct) -> None:
    quiet.feature("a", push=False)
    git(quiet.root, "branch", "-q", "-D", "feat/a")
    view = quiet.view()
    assert view.features == () and view.unmerged == (A,)


# --- the head that landed (spec 2026-12-batch-quiet-closeout-handoff R1, R2) ----------------


def _commit(root: Path, name: str) -> str:
    tick()
    (root / f"{name}.txt").write_text(f"{name}\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", name)
    return git(root, "rev-parse", "HEAD").strip()


def _landed(product: CleanProduct, forge: FakeForge | None = None) -> str | None:
    (found,) = product.view(forge).features
    return found.landed_head


def test_the_landed_head_is_the_merged_one_whatever_order_the_heads_come_in(
    quiet: CleanProduct,
) -> None:
    first, second, third = quiet.three_heads("a")
    sha = quiet.merge("a")
    (a,) = quiet.view().features
    assert a.landed_head == third
    assert set(a.heads) == {first, second, third}
    assert (a.sha, a.how, a.position) == (sha, "git", quiet.view().index[sha])


def test_the_landed_head_is_told_from_a_fresh_clone_with_no_branch_ref(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    *_, third = quiet.three_heads("a")
    sha = quiet.merge("a")
    quiet.delete_branch("a")
    clone = tmp_path / "fresh"
    git(tmp_path, "clone", "-q", git(quiet.root, "remote", "get-url", "origin").strip(), str(clone))
    (a,) = merged_features(quiet.layout(), clone).features
    assert (a.sha, a.landed_head) == (sha, third)


def test_the_landed_head_stays_when_the_branch_moves_on(quiet: CleanProduct) -> None:
    *_, third = quiet.three_heads("a")
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/a")
    _commit(quiet.root, "local")
    git(quiet.root, "checkout", "-q", quiet.home)
    assert _landed(quiet) == third
    quiet.push_more("a", "later")
    assert _landed(quiet) == third


def test_a_fast_forward_names_no_landed_head(quiet: CleanProduct) -> None:
    quiet.three_heads("a")
    quiet.merge("a", ff=True)
    assert _landed(quiet) is None


@pytest.mark.parametrize("recorded", [True, False], ids=["recorded tip", "live tip"])
def test_a_fast_forward_to_the_branchs_own_merge_commit_names_no_landed_head(
    quiet: CleanProduct, recorded: bool
) -> None:
    """The tip is a merge the branch made itself: its second parent is an earlier head."""
    quiet.feature("a", push=False)
    git(quiet.root, "checkout", "-q", "-b", "side", "main")
    side = _commit(quiet.root, "side")
    git(quiet.root, "checkout", "-q", "feat/a")
    git(quiet.root, "merge", "-q", "--no-ff", "-m", "Merge side", "side")
    tip = git(quiet.root, "rev-parse", "HEAD").strip()
    git(quiet.root, "push", "-q", "origin", "feat/a")
    git(quiet.root, "checkout", "-q", quiet.home)
    quiet.record("a", side)
    if recorded:
        quiet.record("a", tip)
        quiet.merge("a", ff=True)
        quiet.delete_branch("a")
    else:
        quiet.merge("a", ff=True)
    (a,) = quiet.view().features
    assert a.sha == tip and side in a.heads and a.landed_head is None


@pytest.mark.parametrize("recorded", [True, False], ids=["recorded tip", "live tip"])
def test_a_fast_forward_over_a_merge_nobody_pushed_names_no_landed_head(
    quiet: CleanProduct, recorded: bool
) -> None:
    """`git pull` merged the pushed head into local work, and one more commit went on top: the
    head that landed is that one, not the pulled head which the inner merge brought in."""
    quiet.feature("a")
    pulled = git(quiet.root, "rev-parse", "feat/a").strip()
    git(quiet.root, "checkout", "-q", "-B", "feat/a", "main")
    _commit(quiet.root, "local")
    git(quiet.root, "merge", "-q", "--no-ff", "-m", "pull", pulled)
    inner = git(quiet.root, "rev-parse", "HEAD").strip()
    git(quiet.root, "checkout", "-q", quiet.home)
    tip = quiet.push_more("a", "on top", record=recorded)
    quiet.merge("a", ff=True)
    if recorded:
        quiet.delete_branch("a")
    (a,) = quiet.view().features
    assert a.sha == inner and {pulled, tip} == set(a.heads) and a.landed_head is None


def test_a_branch_brought_up_to_main_after_its_merge_names_no_landed_head(
    quiet: CleanProduct,
) -> None:
    """Its tip on the default branch's own line reads as a fast-forward while the ref is there."""
    *_, third = quiet.three_heads("a")
    sha = quiet.merge("a")
    quiet.main_commit("main moves on\n")
    git(quiet.root, "branch", "-q", "-f", "feat/a", "main")
    git(quiet.root, "push", "-q", "origin", "feat/a")
    (a,) = quiet.view().features
    assert a.sha == sha and a.landed_head is None
    quiet.delete_branch("a")
    assert _landed(quiet) == third


def test_an_octopus_merge_names_no_landed_head(quiet: CleanProduct) -> None:
    quiet.feature("a")
    git(quiet.root, "checkout", "-q", "-b", "other", "main")
    _commit(quiet.root, "other")
    git(quiet.root, "checkout", "-q", "main")
    git(quiet.root, "merge", "-q", "--no-ff", "-m", "octopus", "feat/a", "other")
    git(quiet.root, "push", "-q", "origin", "main")
    git(quiet.root, "checkout", "-q", quiet.home)
    assert _landed(quiet) is None


def test_a_feature_that_came_in_through_another_branch_names_no_landed_head(
    quiet: CleanProduct,
) -> None:
    quiet.feature("a")
    git(quiet.root, "checkout", "-q", "-b", "carrier", "main")
    git(quiet.root, "merge", "-q", "--no-ff", "-m", "take a", "feat/a")
    git(quiet.root, "checkout", "-q", "main")
    git(quiet.root, "merge", "-q", "--no-ff", "-m", "Merge carrier", "carrier")
    git(quiet.root, "push", "-q", "origin", "main")
    git(quiet.root, "checkout", "-q", quiet.home)
    assert _landed(quiet) is None


def test_a_merged_tip_fr_never_recorded_is_no_landed_head(quiet: CleanProduct) -> None:
    quiet.feature("a")
    tip = quiet.push_more("a", "outside fr", record=False)
    quiet.merge("a")
    (a,) = quiet.view().features
    assert tip in a.heads and a.landed_head is None


def test_another_features_merge_of_a_reused_branch_name_names_no_landed_head(
    quiet: CleanProduct,
) -> None:
    quiet.feature("a")
    squashed = quiet.merge("a", squash=True)
    git(quiet.root, "branch", "-q", "-D", "feat/a")
    git(quiet.root, "checkout", "-q", "-b", "feat/a", "main")
    tip = _commit(quiet.root, "again")
    git(quiet.root, "push", "-qf", "origin", "feat/a")
    git(quiet.root, "checkout", "-q", quiet.home)
    quiet.merge("a")
    assert _landed(quiet) is None  # the live ref is another feature's
    append_record(quiet.feature_root("a"), squashed)
    quiet.record("a", tip)  # and so is a head recorded after the merge record
    (a,) = quiet.view().features
    assert tip in a.heads and a.landed_head is None


def test_a_squash_merge_landed_the_head_of_its_pull_request(quiet: CleanProduct) -> None:
    *_, third = quiet.three_heads("a")
    squashed = quiet.merge("a", squash=True)
    forge = FakeForge({"feat/a": [MergedPr(7, third, squashed)]})
    assert _landed(quiet, forge) == third
    append_record(quiet.feature_root("a"), squashed, head=third, pr=7)
    (a,) = quiet.view().features  # its record, with no forge to ask
    assert a.how == "record" and a.landed_head == third


# --- the cache ---------------------------------------------------------------------


def test_a_record_says_whether_its_head_is_proven() -> None:
    proven = record_text("f" * 40, head="a" * 40, landed=True, closeout=True)
    assert yaml.safe_load(proven) == [
        {"merged": "f" * 40, "head": "a" * 40, "landed": True, "closeout": True}
    ]
    ((read,), _) = parse_cache(proven)
    assert (read.landed_head, read.known, read.closeout) == ("a" * 40, ("a" * 40,), True)
    unproven = record_text("f" * 40, evidence=("a" * 40, "b" * 40))
    assert yaml.safe_load(unproven) == [{"merged": "f" * 40, "evidence": ["a" * 40, "b" * 40]}]
    ((read,), _) = parse_cache(unproven)
    assert (read.head, read.landed_head, read.known) == (None, None, ("a" * 40, "b" * 40))


@pytest.mark.parametrize(("pr", "landed"), [("", None), ("  pr: 7\n", "a" * 40)])
def test_an_older_records_head_landed_only_beside_its_pull_request(
    pr: str, landed: str | None
) -> None:
    ((read,), notice) = parse_cache(f"- merged: {'f' * 40}\n  head: {'a' * 40}\n{pr}")
    assert notice is None and read.head == "a" * 40 and not read.landed
    assert read.landed_head == landed


@pytest.mark.parametrize(
    ("keys", "head", "landed_head", "known"),
    [
        ("head: 7\n  landed: true", None, None, ()),
        ("head: a\n  landed: 'true'", "a", None, ("a",)),
        ("head: a\n  landed: 1", "a", None, ("a",)),
        ("evidence: a", None, None, ()),
        ("evidence: [a, 7, null, '', [b], c]", None, None, ("a", "c")),
        ("head: a\n  landed: true\n  evidence: {b: c}", "a", "a", ("a",)),
    ],
)
def test_a_record_value_of_another_type_is_ignored(
    keys: str, head: str | None, landed_head: str | None, known: tuple[str, ...]
) -> None:
    ((read,), notice) = parse_cache(f"- merged: {'f' * 40}\n  {keys}\n")
    assert notice is None
    assert (read.head, read.landed_head, read.known) == (head, landed_head, known)


def test_an_agreeing_record_is_a_cache_hit(quiet: CleanProduct) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    append_record(quiet.feature_root("a"), sha, head=head)
    view = quiet.view()
    (a,) = view.features
    assert a.cached and a.sha == sha and view.notices == ()


def test_a_record_off_the_default_ref_is_ignored_with_a_notice(quiet: CleanProduct) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    forged = git(quiet.root, "rev-parse", "feat/a").strip()  # on main, but not first-parent
    append_record(quiet.feature_root("a"), forged, head=forged)
    view = quiet.view()
    (a,) = view.features
    assert not a.cached and a.sha == sha
    assert any("ignored" in n and forged in n for n in view.notices), view.notices


def test_a_record_for_an_unmerged_feature_never_makes_it_merged(quiet: CleanProduct) -> None:
    quiet.feature("a")
    tip = quiet.main_commit("x\n")
    append_record(quiet.feature_root("a"), tip, head=tip)  # a forged record naming main
    view = quiet.view()
    assert view.features == () and A in view.unmerged
    assert any("never the truth" in n for n in view.notices), view.notices


def test_a_record_naming_a_later_commit_than_the_merge_is_ignored(quiet: CleanProduct) -> None:
    quiet.feature("a")
    sha = quiet.merge("a")
    later = quiet.main_commit("later\n")
    append_record(quiet.feature_root("a"), later)
    (a,) = quiet.view().features
    assert a.sha == sha and not a.cached


# --- review p5-r1: only the feature's own commits count ------------------------------


def test_a_branch_fresh_from_the_default_ref_is_not_merged(quiet: CleanProduct) -> None:
    """Under quiet no product commit happens during brainstorm, spec and plan: a branch
    with nothing past its claimed base is not merged, however reachable its head is."""
    quiet.feature("fresh", code=False)
    assert feature_id_of("fresh") in quiet.view().unmerged
    quiet.main_commit("main moves on\n")  # now behind the default ref, still nothing own
    view = quiet.view()
    assert view.features == () and feature_id_of("fresh") in view.unmerged


def test_a_feature_root_with_no_base_is_merged_only_by_the_forge(quiet: CleanProduct) -> None:
    quiet.feature("a")
    claim = quiet.feature_root("a") / "feature.yaml"
    data = yaml.safe_load(claim.read_text())
    claim.write_text(yaml.safe_dump({k: v for k, v in data.items() if k != "base"}))
    sha = quiet.merge("a")
    view = quiet.view()
    assert A in view.unmerged
    assert any("records no base" in n for n in view.notices), view.notices
    forge = FakeForge({"feat/a": [MergedPr(3, None, sha)]})
    (a,) = quiet.view(forge).features
    assert a.how == "forge" and a.sha == sha and a.pr == 3


# --- review p5-r2: squash and rebase merges, through the forge ---------------------


def test_a_squash_merge_is_found_only_through_the_forge(quiet: CleanProduct) -> None:
    quiet.feature("a")
    quiet.feature("b")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    squashed = quiet.merge("a", squash=True)
    merged_b = quiet.merge("b")
    view = quiet.view()
    assert [f.feature for f in view.features] == [B] and A in view.unmerged
    assert "squash or rebase merge" in view.no_merge("feat/a")
    assert "not read" in view.no_merge("feat/a")
    forge = FakeForge({"feat/a": [MergedPr(7, head, squashed)]})
    view = quiet.view(forge)
    assert [(f.feature, f.sha) for f in view.features] == [
        (A, squashed),
        (B, merged_b),
    ]
    a = view.get(A)
    assert a is not None and a.how == "forge" and a.pr == 7 and a.heads == (head,)
    assert forge.asked == ["feat/a"]  # a git merge never asks the forge


def test_a_forge_merge_commit_off_the_first_parent_line_is_not_a_merge(quiet: CleanProduct) -> None:
    quiet.feature("a")
    quiet.merge("a", squash=True)
    side = git(quiet.root, "rev-parse", "feat/a").strip()  # reachable, not first-parent
    view = quiet.view(FakeForge({"feat/a": [MergedPr(7, None, side)]}))
    assert view.features == () and view.forge == "read"


def test_an_earlier_branch_of_the_same_name_is_not_this_feature(quiet: CleanProduct) -> None:
    """A PR merged before the feature claimed its root (its merge commit is in BASE)
    belongs to an older branch that bore the name."""
    old = quiet.main_commit("an old feat/a, squashed long ago\n")
    quiet.feature("a")
    view = quiet.view(FakeForge({"feat/a": [MergedPr(1, None, old)]}))
    assert view.features == () and A in view.unmerged


def test_an_unreadable_forge_leaves_the_feature_unmerged_and_says_why(quiet: CleanProduct) -> None:
    quiet.feature("a")
    quiet.merge("a", squash=True)
    view = quiet.view(FakeForge(fail=True))
    assert A in view.unmerged
    assert "unreadable (RuntimeError: HTTP 401)" in view.no_merge("feat/a")


def test_a_forge_merge_record_is_a_cache_on_a_recorded_head(quiet: CleanProduct) -> None:
    quiet.feature("a")
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    squashed = quiet.merge("a", squash=True)
    append_record(quiet.feature_root("a"), squashed, head=head, pr=7)
    quiet.delete_branch("a")
    (a,) = quiet.view().features  # no forge: the record's head is one fr recorded
    assert a.how == "record" and a.cached and a.sha == squashed and a.pr == 7
    claim = quiet.feature_root("a") / "feature.yaml"
    claim.write_text(
        yaml.safe_dump({**yaml.safe_load(claim.read_text()), "heads": []})
    )  # no owned head corroborates it
    view = quiet.view()
    assert view.features == () and any("never the truth" in n for n in view.notices)


# --- review p5-r4: a record is a cache, never a source ----------------------------


def test_a_forged_record_for_a_deleted_branch_is_ignored(quiet: CleanProduct) -> None:
    quiet.feature("a")  # never merged
    main = git(quiet.root, "rev-parse", "main").strip()
    quiet.delete_branch("a")
    append_record(quiet.feature_root("a"), main, head=main)
    append_record(quiet.feature_root("a"), main, head=main, pr=9)  # base-equal: refused too
    view = quiet.view()
    assert view.features == () and A in view.unmerged
    assert any("never the truth" in n for n in view.notices), view.notices


# --- review p5-r6: the branch's remote is the default ref's ----------------------


def test_the_branchs_remote_head_is_read_from_the_default_refs_remote(quiet: CleanProduct) -> None:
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


def test_an_unmerged_features_amendments_apply_in_its_own_view_only(
    quiet: CleanProduct, tmp_path: Path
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
    quiet: CleanProduct, first: str, last: str, final: str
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


def test_the_fold_reports_an_ignored_record(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    tip = quiet.main_commit("x\n")
    quiet.feature("b", amendments=[_amend(ROW, 0, "ci")])
    append_record(quiet.feature_root("b"), tip, head=tip)
    clear_fold_cache()
    folded = effective(quiet.root)
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "not-implemented"
    assert any("never the truth" in n for n in folded.notices)


# --- review p5-r5: a merged feature's fragments are frozen at its merge -------------


def test_a_merged_features_frozen_root_edited_after_its_merge_counts_nowhere(
    quiet: CleanProduct,
) -> None:
    """R6: a merged feature's own root is frozen at its merge. An amendment written into it
    later is no status change of the merged feature in any view, its own branch's
    included: that change belongs in the `after-merge/` directory (`set-status --feature`)."""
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


def test_an_unpushed_fr_change_of_a_merged_feature_does_not_count(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.write_fragment("a", [_row(ROW)], [_amend(ROW, 0, "ci")])
    quiet.fr_commit("a", "chore(fr): local only", push=False)
    quiet.merge("a")
    assert _status(quiet.root) == "not-implemented"
    quiet.write_fragment("a", [_row(ROW, "ci")])  # and a working-tree edit, uncommitted
    assert _status(quiet.root) == "not-implemented"


def test_an_in_place_edit_of_a_merged_row_is_refused_under_quiet(quiet: CleanProduct) -> None:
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


# --- stealth -----------------------------------------------------------------------


def test_stealth_merged_status_comes_from_the_targets_default_ref(stealthy: CleanProduct) -> None:
    stealthy.feature("a", rows=[_row(ROW)])
    stealthy.feature("b", amendments=[_amend(ROW, 0, "ci")])
    stealthy.merge("a")
    assert [f.feature for f in stealthy.view().features] == [A]
    assert _status(stealthy.root) == "not-implemented"
    stealthy.merge("b")
    assert _status(stealthy.root) == "ci"


def test_stealth_falls_back_on_the_recorded_product_head(stealthy: CleanProduct) -> None:
    stealthy.feature("a")
    sha = stealthy.merge("a")
    head = git(stealthy.root, "rev-parse", "feat/a").strip()
    assert recorded_heads(stealthy.feature_root("a")) == [head]
    stealthy.delete_branch("a")
    (a,) = stealthy.view().features
    assert a.sha == sha and a.heads == (head,)


def test_no_test_wrote_outside_its_sandbox(quiet: CleanProduct, tmp_path: Path) -> None:
    assert Path(os.getcwd()).resolve().is_relative_to(tmp_path.resolve())


def test_acceptance_status_names_the_merged_features_and_the_ignored_records(
    quiet: CleanProduct,
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    quiet.feature("b", amendments=[_amend(ROW, 0, "ci")])
    sha = quiet.merge("b")
    tip = quiet.main_commit("x\n")
    quiet.feature("c")
    append_record(quiet.feature_root("c"), tip, head=tip)
    clear_fold_cache()
    result = CliRunner().invoke(
        app, ["acceptance", "status"], env={**os.environ, "FR_REPO_ROOT": str(quiet.root)}
    )
    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert "acceptance: ci: 1" in out
    assert f"merged: {A}" in out and f"{B} at {sha[:12]}" in out
    assert C in out and "never the truth" in out


@pytest.mark.parametrize("verb", ["amend", "set-status"])
def test_a_feature_amends_a_row_another_merged_feature_owns(quiet: CleanProduct, verb: str) -> None:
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
    _fr_ok(
        quiet.root, *argv, "--status", "unwired", "--notes", "n", "--feature", feature_id_of("view")
    )
    data = yaml.safe_load((quiet.space.root / VIEW / "acceptance.yaml").read_text())
    assert not data.get("rows") and data["amendments"][0]["row"] == ROW
    assert data["amendments"][0]["base"] == 0
    # feature a's fragment is untouched, and this branch's view applies the amendment
    a = quiet.feature_root("a") / "acceptance.yaml"
    assert "amendments: []" in a.read_text()
    assert _status(quiet.root) == "unwired"


# --- R6: a status change after a merge goes to the feature's `after-merge/` directory


@pytest.mark.parametrize("fixture", ["quiet", "stealthy"])
def test_a_status_change_for_a_merged_feature_lands_in_its_ledger_root(
    fixture: str, request: pytest.FixtureRequest
) -> None:
    product: CleanProduct = request.getfixturevalue(fixture)
    product.feature("a", rows=[_row(ROW)])
    product.merge("a")
    ref = _pushed_ref(product)
    a_rel = _rel(product, product.feature_root("a"))
    before = _tree(product.wt, ref, a_rel)
    result = _walked(product)
    assert result.exit_code == 0, result.output
    git(product.wt, "fetch", "-q", product.fr_push[0])
    frag = f"{a_rel}/after-merge/acceptance.yaml"
    pushed = yaml.safe_load(git(product.wt, "show", f"{ref}:{frag}"))
    assert pushed["feature"] == A and not pushed.get("rows")
    (amendment,) = pushed["amendments"]
    assert amendment["row"] == ROW and amendment["status"] == "walked"
    assert _tree(product.wt, ref, _rel(product, product.space.root / VIEW)) == {}
    after = _tree(product.wt, ref, a_rel)
    assert after.pop(frag) and after == before


def test_a_ledger_root_is_refused_for_a_feature_that_has_not_merged(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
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
    assert not quiet.after_merge_fragment("b").exists()


def test_a_repo_with_no_forge_reads_git_as_the_whole_answer(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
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
    assert not quiet.after_merge_fragment("b").exists()


def test_a_ledger_write_whose_merge_cannot_be_told_refuses_naming_why(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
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
    assert f"cannot tell whether feature {B} (branch feat/b) has merged" in out, out
    assert "HTTP 401" in out
    assert "has not merged, so" not in out  # unknown is never "not merged"
    # the operator can act either way: the branch, and what to run if it has not merged
    assert "If it has not merged, run `fr acceptance set-status" in out
    assert "on its own branch feat/b" in out
    monkeypatch.setattr(fr.placement.merged, "forge_for", lambda root: (FakeForge(fail=True), ""))
    out = " ".join(_walked(quiet, "b").output.split())
    assert (
        f"cannot tell whether feature {B} (branch feat/b) has merged" in out and "HTTP 401" in out
    )
    assert "on its own branch feat/b" in out
    assert not quiet.after_merge_fragment("b").exists()


# --- R6: every view folds the `after-merge/` directory


def test_a_ledger_status_change_counts_in_every_view(quiet: CleanProduct) -> None:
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


def test_ledger_amendments_apply_in_the_order_of_their_fr_commits(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "unwired")])
    _ledger_write(quiet, "a", [_amend(ROW, 1, "ci")])
    folded = _fold(quiet.root)
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "ci"
    assert ROW not in folded.contested and folded.revisions[ROW] == 2


def test_a_ledger_amendment_with_a_passed_base_marks_the_row_contested(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "unwired")])
    _ledger_write(quiet, "a", [_amend(ROW, 0, "ci")])  # written against base 0, as on repo
    folded = _fold(quiet.root)
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "ci"
    assert ROW in folded.contested


def test_an_unpushed_ledger_commit_does_not_count(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "ci")], push=False)
    assert _status(quiet.root) == "not-implemented"


def test_a_gated_walk_in_the_ledger_counts_only_with_the_passed_label(quiet: CleanProduct) -> None:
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


@pytest.mark.parametrize("label", ["gate:tester-passed", "gate:tester@prod-passed"])
def test_a_pass_label_that_does_not_count_withholds_the_walk_and_the_notice_says_so(
    quiet: CleanProduct, label: str
) -> None:
    """only-operator-approves R8: the label is on the PR, so "does not carry" would be false.
    The notice names the label and the pass that would count; a count that could not be read
    carries its reason."""
    from fr.placement.merged import ClientMergedPrs

    quiet.feature("a", rows=[_gated()])
    sha = quiet.merge("a")
    assert _walked(quiet).exit_code == 0
    client = _Client({"merge_commit": sha, "head_oid": None, "labels": [label]})
    client.list_issue_comments = lambda repo, number: []  # type: ignore[method-assign]

    earlier = {"number": 6, "mergedAt": "2026-11-01T00:00:00Z", "headRefName": "feat/a"}
    rows = client.list_prs_by_head(REPO, "feat/a")
    views = {6: {**client.view, "merge_commit": "0" * 40}, 7: client.view}
    client.list_prs_by_head = lambda repo, branch: [earlier, *rows]  # type: ignore[method-assign]
    client.pr_view = lambda repo, number: views[number]  # type: ignore[method-assign]
    asked: list[int] = []
    events = client.label_events
    client.label_events = lambda repo, n: (asked.append(n), events(repo, n))[1]  # type: ignore[method-assign,func-returns-value]

    def fold() -> str:
        folded = _fold(quiet.root, ClientMergedPrs(client, "derio-net/widgets"))  # type: ignore[arg-type]
        assert _st(folded) == "not-implemented"
        (notice,) = [n for n in folded.notices if ROW in n]
        return notice

    notice, instance = fold(), label.removeprefix("gate:").removesuffix("-passed")
    assert f"carries {label}, but it does not count" in notice and "does not carry" not in notice
    assert f"fr gate pass --gate {instance}`" in notice
    assert set(asked) == {7}  # the branch's other merged PR is never counted

    def down(repo: str, number: int) -> list[dict[str, Any]]:
        raise RuntimeError("HTTP 502: bad gateway")

    client.list_issue_comments = down  # type: ignore[method-assign]
    notice = fold()
    assert "PR #7's pass labels count was not read" in notice and "HTTP 502" in notice


def test_a_gated_walk_in_the_ledger_does_not_count_with_no_forge(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_gated()])
    quiet.merge("a")
    assert _walked(quiet).exit_code == 0
    folded = _fold(quiet.root)  # no origin names a forge: none is read
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "not-implemented"
    assert any(ROW in n and "could not be read" in n for n in folded.notices), folded.notices


def test_stealth_folds_the_ledger_root_in_every_view(stealthy: CleanProduct) -> None:
    stealthy.feature("a", rows=[_row(ROW)])
    stealthy.merge("a")
    assert _walked(stealthy).exit_code == 0
    assert _status(stealthy.root) == "walked"


def test_files_at_refuses_a_commit_it_cannot_read(quiet: CleanProduct) -> None:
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

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        return [{"event": "labeled", "label": n, "actor": "op", "created_at": "x"}
                for n in self.view.get("labels") or []]  # fmt: skip

    def repo_permission(self, repo: str, login: str) -> str:
        return "write"

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        """fr passed the tester gate (only-operator-approves R7)."""
        return [{"body": "<!-- fr:gate-pass tester -->", "author": "op", "association": "MEMBER"}]

    def read_file(self, repo: str, path: str) -> str:
        raise RuntimeError("HTTP 404: Not Found")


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


_STRICT_ROW = {
    "number": 7,
    "mergedAt": "2026-12-01T00:00:00Z",
    "headRefName": "feat/a",
    "isCrossRepository": False,
    "state": "MERGED",
}


class _StrictClient:
    def __init__(self, rows: list[dict[str, Any]], view: dict[str, Any]) -> None:
        self.rows, self.view = rows, view

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        return self.rows

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return self.view


@pytest.mark.parametrize(
    ("rows", "view", "match"),
    [
        ([_STRICT_ROW] * 100, {"state": "MERGED", "merge_commit": "c" * 40}, "incomplete"),
        ([_STRICT_ROW], {"state": "CLOSED", "merge_commit": "c" * 40}, "unconfirmed merge"),
        ([_STRICT_ROW], {"state": "MERGED", "merge_commit": ""}, "no merge commit"),
    ],
)
def test_a_strict_merged_read_refuses_what_it_cannot_prove(
    rows: list[dict[str, Any]], view: dict[str, Any], match: str
) -> None:
    """l-tests-r6: dispatch's strict read is fail-closed: a listing at the 100-row cap, a
    merge the PR view does not confirm, or a merge with no commit is never "not merged"."""
    from fr.placement.merged import ClientMergedPrs

    forge = ClientMergedPrs(_StrictClient(rows, view), "derio-net/widgets")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=match):
        forge.merged_prs("feat/a", strict=True)


# --- T4.S3: a ledger fragment is an acceptance fragment validation reaches --------------


def test_validation_reaches_a_ledger_fragment_and_accepts_it(quiet: CleanProduct) -> None:
    from fr.artifacts.registry import artifact_kind, iter_paths_of
    from fr.artifacts.validate import validate_repo

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    assert _walked(quiet).exit_code == 0
    found = [p for p in iter_paths_of(quiet.root, artifact_kind("acceptance-fragment"))
             if "after-merge" in p.parts]  # fmt: skip
    assert found == [quiet.after_merge_fragment("a")]
    issues = [i for i in validate_repo(quiet.root).issues if "after-merge" in str(i.path)]
    assert issues == [], [str(i) for i in issues]


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        ("rows:\n  - id: x\n", "no rows"),
        ("feature: b\n", "is in the directory of"),
    ],
)
def test_a_ledger_fragment_holds_amendments_only_under_its_own_name(
    tmp_path: Path, body: str, problem: str
) -> None:
    from fr.artifacts.structure import validate_fragment

    good = {"schema_version": 2, "feature": A, "repo": REPO, "amendments": []}
    path = tmp_path / feature_path("a") / "after-merge/acceptance.yaml"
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


def _prs(
    quiet: CleanProduct, labels: dict[str, tuple[str, ...]], shas: dict[str, str]
) -> FakeForge:
    return FakeForge({
        f"feat/{n}": [MergedPr(7 + i, git(quiet.root, "rev-parse", f"feat/{n}").strip(), shas[n],
                               labels=labels[n])]
        for i, n in enumerate(sorted(labels))
    })  # fmt: skip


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
    quiet: CleanProduct, amendments: list[dict[str, Any]]
) -> None:
    quiet.feature("a", rows=[_gated()])
    sha = quiet.merge("a")
    _ledger_write(quiet, "a", amendments)
    held = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester",)))
    assert ROW in {r.id for r in held.matrix.rows} and _st(held) == "not-implemented"
    assert any(ROW in n and "gate:tester-passed" in n for n in held.notices), held.notices
    passed = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester-passed",)))
    assert ROW not in {r.id for r in passed.matrix.rows} or _st(passed) != "not-implemented"


def test_p4_r1_a_ledger_amendment_never_moves_a_gated_rows_strategy(quiet: CleanProduct) -> None:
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
    quiet: CleanProduct,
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


def test_p4_r3_a_strategy_that_does_not_resolve_fails_closed(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[{**_row(ROW), "verify": "no-such-strategy"}])
    sha = quiet.merge("a")
    _ledger_write(quiet, "a", [_set(ROW, 0, "manual")])
    folded = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester-passed",)))
    assert _st(folded) == "not-implemented"
    assert any("cannot be resolved" in n for n in folded.notices), folded.notices


def test_p4_r6_a_ledger_fragment_that_defines_rows_is_dropped_with_a_notice(
    quiet: CleanProduct,
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _plant(quiet, yaml.safe_dump({
        "schema_version": 1, "feature": A, "repo": REPO,
        "rows": [_row(ROW), _row("planted")], "amendments": [_set(ROW, 0, "manual")],
    }, sort_keys=False))  # fmt: skip
    folded = _fold(quiet.root)  # a duplicate id would raise; the fragment is dropped
    assert {r.id for r in folded.matrix.rows} == {ROW} and _st(folded) == "not-implemented"
    assert any("amendments only" in n and "planted" in n for n in folded.notices)


def test_p4_r8_an_unreadable_placement_ref_refuses_never_writes_to_the_own_root(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.view import ViewUnreachable
    from fr.placement import ledger
    from fr.placement.view import PlacementView

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")

    def unreachable(self: Any, *_args: Any, **_kw: Any) -> Any:
        raise ViewUnreachable("cannot read origin/fr")

    monkeypatch.setattr(PlacementView, "find", unreachable)
    with pytest.raises(ledger.LedgerRefused, match="quiet placement's ref"):
        ledger.target(quiet.root, "a")
    result = _walked(quiet)
    assert result.exit_code == 2, result.output
    assert not (quiet.space.root / VIEW / "acceptance.yaml").exists()


def test_p4_r6_a_ledger_file_that_does_not_parse_is_dropped_with_a_notice(
    quiet: CleanProduct,
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _plant(quiet, f"schema_version: 1\nfeature: {A}\nrepo: [not, a, repo]\n")
    folded = _fold(quiet.root)
    assert _st(folded) == "not-implemented"
    assert any("acceptance.yaml: not read" in n for n in folded.notices), folded.notices


@pytest.mark.parametrize(
    ("feature", "repo"),
    [(A, "derio-net/other"), (B, REPO)],
    ids=["other-repo", "other-feature"],
)
def test_p4_r6_a_ledger_fragment_naming_another_identity_is_dropped_with_a_notice(
    quiet: CleanProduct, feature: str, repo: str
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _plant(quiet, yaml.safe_dump({
        "schema_version": 1, "feature": feature, "repo": repo,
        "amendments": [_set(ROW, 0, "manual")]}, sort_keys=False))  # fmt: skip
    folded = _fold(quiet.root)  # another repo would make the fold refuse every view
    assert _st(folded) == "not-implemented"
    assert any("not read: it names feature" in n for n in folded.notices), folded.notices


@pytest.mark.parametrize("given", ["a", "2026-01-02-v", "nothing-like-it"])
def test_an_amendment_for_a_feature_nobody_has_is_refused(quiet: CleanProduct, given: str) -> None:
    """It was made a pending amendment of the branch that typed it."""
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    result = _fr_run(
        quiet.root, "acceptance", "set-status", "--id", ROW, "--status", "unwired",
        "--notes", "n", "--feature", given,
    )  # fmt: skip
    assert result.exit_code == 2 and f"--feature {given}" in " ".join(result.output.split())
    assert not (quiet.space.root / VIEW).exists()


def _refs(root: Path) -> str:
    return git(root, "for-each-ref", "--format=%(refname) %(objectname)")


def test_p4_r7_a_move_to_repo_refuses_while_a_feature_has_a_ledger(quiet: CleanProduct) -> None:
    """Operator, 2026-12-08: a move back to the repo placement is not supported once a
    ledger exists; it refuses, names the feature, and changes nothing."""
    from fr.placement import move

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "manual")])
    remote = Path(git(quiet.root, "config", "--get", "remote.origin.url").strip())
    before = (_refs(quiet.root), _refs(remote), git(quiet.root, "status", "--porcelain"))
    with pytest.raises(move.MoveError, match="records made after its merge") as info:
        move.move(quiet.root, "repo", emit=lambda _line: None)
    assert quiet.feature_id("a") in str(info.value)
    assert "not supported once there are any" in str(info.value)
    assert (
        _refs(quiet.root),
        _refs(remote),
        git(quiet.root, "status", "--porcelain"),
    ) == before
    assert not move.state_path(quiet.root).exists()


def test_a_ledger_whose_pushed_ref_cannot_be_read_fails_the_fold(quiet: CleanProduct) -> None:
    """l-errors-r10: a feature's ledger was skipped with a notice when its pushed ref named
    no commit, against the module's own contract (a FoldError, never an empty ledger)."""
    from fr.acceptance.fold import FoldError
    from fr.acceptance.ledger_fold import read_ledgers
    from fr.artifacts.paths import MEMORY_REF

    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "ci")])
    view = quiet.view()
    assert view.get(A) is not None
    git(quiet.space.root, "update-ref", "-d", MEMORY_REF)
    with pytest.raises(FoldError, match="names no commit"):
        read_ledgers(quiet.root, quiet.space, view)
