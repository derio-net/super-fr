"""A planless fix's close-out waits for its post-merge tester steps (spec
2026-12-batch-workflow-solo R13, §D): `fr closeout feature` holds, one `Hold` per step, while a
declared post-merge tester step of a merged schema-2 debug run has no latest outcome `ran` or
`na` bound to the head its PR merged at, and while that head, the declaration or its journal
cannot be read.

The feature is a real quiet one (`test_closeout_quiet`), merged into main; its run cursor is a
schema-2 debug run with no plan. The reviewed declaration's pin is `fr.tester.post._declared`'s
(covered by `test_planless_post_merge`), stood in here so the outcomes are read from a journal
this test writes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fr.journal.model import JournalEntry, append_journal_entry
from fr.placement.merged import MergedPr
from fr.run.followup import parse_followup

from tests.unit.clean_product import CleanProduct
from tests.unit.settings_repo import git
from tests.unit.test_closeout_quiet import CREATED, A, FakeForge, Side, merged, quiet

__all__ = ["quiet"]

LAND = "c" * 40
DIGEST = "e" * 64
DECLARATION = parse_followup(
    "schema_version: 1\ntester:\n"
    "  - {id: inspect, phase: post-merge, action: Inspect the rollout, expect: All ready}\n"
)


@dataclass(frozen=True)
class _Source:
    """The pinned source's two reads `fr.tester.post` makes: the digest and the journals."""

    digest: str
    journal: Path

    def journals(self) -> list[Path]:
        return [self.journal]


class _MergedForge(FakeForge):
    """The forge's merged PR #5 of the feature's branch, merged at main's tip from `LAND`."""

    def __init__(self, product: CleanProduct) -> None:
        super().__init__()
        self.sha = git(product.root, "rev-parse", "origin/main").strip()

    def merged_prs(self, branch: str) -> list[MergedPr]:
        return [MergedPr(5, LAND, self.sha)]


_CURSOR = (
    f"run: {A}\nworkflow: fr-debugging@2\nbranch: feat/a\n"
    "started: '2026-12-01T09:00:00Z'\ncursor: deliver\nsteps:\n  debug:\n"
    "    state: done\n    emitted: {debug: journal-debug.md}\n  deliver: {state: done}\n"
)


def _planless(product: CleanProduct) -> Path:
    """Feature `a`, whose one run is a delivered schema-2 debug run with no plan, merged by a
    fast-forward: git proves no landed head, so the forge is asked for it."""
    froot = merged(product, merge=False)
    Side(froot, "a").run.write_text(_CURSOR)
    product.fr_commit("a", "chore(fr): a planless run")
    product.merge("a", ff=True)
    git(product.root, "fetch", "-q", "origin")
    return froot


@pytest.fixture
def journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Where the run's outcomes are read from, through the stood-in pinned source."""
    path = tmp_path / "outcomes" / "journal-debug.md"
    monkeypatch.setattr(
        "fr.tester.post._declared", lambda root, state: (_Source(DIGEST, path), DECLARATION)
    )
    return path


def _outcome(
    journal: Path, landing: str, outcome: str = "ran", eid: str = "tester-inspect"
) -> None:
    from fr.tester.post import Outcome, binding_line

    line = binding_line(Outcome(A, "tester", "inspect", landing, DIGEST, outcome))
    append_journal_entry(journal, "bug", JournalEntry(
        kind="discovery", scope="debug", id=eid, created=CREATED,
        title=f"tester step inspect: {outcome}", body=f"{line}\nwalked",
    ))  # fmt: skip


def _close(product: CleanProduct, forge: Any) -> Any:
    from fr.closeout import close_out

    return close_out(product.root, feature=A, forge=forge)


def test_a_planless_post_merge_step_holds_the_close_out_until_its_outcome_is_bound(
    quiet: CleanProduct, journal: Path
) -> None:
    _planless(quiet)
    forge = _MergedForge(quiet)
    held = _close(quiet, forge)
    assert held.state == "held", held
    (hold,) = held.holds
    assert "tester step inspect (tester)" in hold.reason, hold
    assert f"the landing {LAND[:12]}" in hold.reason, hold
    assert hold.commands == (f"fr tester gate --run {A} --yes",)
    _outcome(journal, LAND)
    assert _close(quiet, forge).state == "closed"


@pytest.mark.parametrize(
    ("landing", "outcome"),
    [("d" * 40, "ran"), (LAND, "owed"), (LAND, "fail")],
    ids=["another-landing", "owed", "failed"],
)
def test_an_outcome_for_another_landing_or_one_that_does_not_discharge_still_holds(
    quiet: CleanProduct, journal: Path, landing: str, outcome: str
) -> None:
    _planless(quiet)
    _outcome(journal, landing, outcome)
    held = _close(quiet, _MergedForge(quiet))
    assert held.state == "held", held
    assert [h for h in held.holds if "tester step inspect" in h.reason], held


def test_a_later_outcome_that_does_not_discharge_overrides_an_earlier_ran(
    quiet: CleanProduct, journal: Path
) -> None:
    _planless(quiet)
    _outcome(journal, LAND)
    _outcome(journal, LAND, "fail", eid="tester-inspect-2")
    assert _close(quiet, _MergedForge(quiet)).state == "held"


def test_a_merged_head_that_cannot_be_told_holds_even_with_an_outcome(
    quiet: CleanProduct, journal: Path
) -> None:
    _planless(quiet)
    _outcome(journal, LAND)
    held = _close(quiet, FakeForge())  # a fast-forward, and the forge names no PR
    assert held.state == "held", held
    (hold,) = held.holds
    assert "tester step inspect" in hold.reason and "cannot be told" in hold.reason, hold


class _Asked(FakeForge):
    """A forge that fails the test when its merged PRs are read."""

    def merged_prs(self, branch: str) -> list[MergedPr]:
        raise AssertionError("the forge was asked for a head git proves")


@pytest.mark.parametrize("forge", [_Asked(), None], ids=["a forge", "no forge"])
def test_a_proven_landed_head_is_the_landing_and_no_forge_is_asked(
    quiet: CleanProduct, forge: FakeForge | None
) -> None:
    from fr.closeout import _merged_landing

    *_, third = quiet.three_heads("a")
    quiet.merge("a")
    (feature,) = quiet.view().features
    assert _merged_landing(feature, forge, "feat/a", "why") == (third, "")


def test_a_fast_forward_asks_the_forge_and_without_one_cannot_be_told(
    quiet: CleanProduct,
) -> None:
    from fr.closeout import _merged_landing
    from fr.tester.post import UNLANDED

    quiet.feature("a")  # its one head is merely known
    quiet.merge("a", ff=True)
    git(quiet.root, "fetch", "-q", "origin")
    (feature,) = quiet.view().features
    assert _merged_landing(feature, _MergedForge(quiet), "feat/a", "") == (LAND, "")
    said, why = _merged_landing(feature, None, "feat/a", "gh is not logged in")
    assert said == UNLANDED
    assert why == (
        "the head feat/a's PR merged at cannot be told (no forge to ask: gh is not logged in)"
    )


def test_a_squash_merge_landed_its_pull_requests_head(quiet: CleanProduct) -> None:
    from fr.closeout import _merged_landing
    from fr.placement.merged import append_record

    from tests.unit.placement_product import FakeForge as Prs

    *_, third = quiet.three_heads("a")
    squashed = quiet.merge("a", squash=True)
    (feature,) = quiet.view(Prs({"feat/a": [MergedPr(7, third, squashed)]})).features
    assert _merged_landing(feature, None, "feat/a", "") == (third, "")
    append_record(quiet.feature_root("a"), squashed, head=third, pr=7)
    (feature,) = quiet.view().features
    assert feature.how == "record"
    assert _merged_landing(feature, None, "feat/a", "") == (third, "")


def test_an_unreadable_declaration_holds(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.tester.post import PostWalkError

    def unreadable(root: Path, state: Any) -> Any:
        raise PostWalkError("its reviewed declaration cannot be read: gone")

    _planless(quiet)
    monkeypatch.setattr("fr.tester.post._declared", unreadable)
    held = _close(quiet, _MergedForge(quiet))
    assert held.state == "held", held
    (hold,) = held.holds
    assert "post-merge tester steps cannot be read" in hold.reason, hold


def test_a_journal_that_does_not_parse_holds_even_with_a_bound_outcome(
    quiet: CleanProduct, journal: Path
) -> None:
    _planless(quiet)
    _outcome(journal, LAND)
    text = journal.read_text()
    journal.write_text(f"{text}\n{text}")  # the outcome's id twice: it does not parse
    held = _close(quiet, _MergedForge(quiet))
    assert held.state == "held", held
    (hold,) = held.holds
    assert "post-merge tester steps cannot be read" in hold.reason, hold


def test_a_known_open_defect_of_a_debug_review_is_filed_at_close_out(
    quiet: CleanProduct, journal: Path
) -> None:
    """Spec 2026-12-batch-review-convergence R8: `deliver` let it pass unfiled, because
    close-out files it; a planless run's only journal is its debug journal."""
    froot = merged(quiet, merge=False)
    Side(froot, "a").run.write_text(_CURSOR.replace("journal-debug.md", "debug/bug.md"))
    _outcome(journal, LAND)
    own = froot / "debug" / "bug.md"
    for entry in (
        JournalEntry(kind="finding", scope="debug", id="d-r1", created=CREATED,
                     title="the retry is lost", state="open", review_scope="in"),
        JournalEntry(kind="decision", scope="debug", id="review-rounds-b-0123456789ab",
                     created=CREATED, title="marked", body="Marked:\n\n- d-r1",
                     decided_by="operator"),
        JournalEntry(kind="finding", scope="debug", id="d-r1-resolved", created=CREATED,
                     title="resolves d-r1", state="open", resolves="d-r1", out_of_scope=True,
                     answered_by="operator"),
    ):  # fmt: skip
        append_journal_entry(own, "bug", entry)
    quiet.fr_commit("a", "chore(fr): a planless run and its journal")
    quiet.merge("a", ff=True)
    git(quiet.root, "fetch", "-q", "origin")
    forge = _MergedForge(quiet)
    closed = _close(quiet, forge)
    assert closed.state == "closed", closed
    titles = [c[1][1] for c in forge.gh.calls if c[0] == "create_issue"]
    assert titles == ["the retry is lost"]
