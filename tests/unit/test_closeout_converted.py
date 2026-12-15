"""The quiet close-out of a feature whose placement branch was CONVERTED from the old layout
(spec 2026-12-12-fr-branch-layout, #2000), not born in the clean one.

A converted feature keeps its old names wherever fr wrote them before the conversion: its run
cursor names the spec and the plan by their old paths, so a reader asks for the spec journal
`2026-12-02-s` and the plan journal `2026-12-01-p`. The clean layout serves those journals by
the names it gives them (`<feature id>` and `<feature id>--<plan>`), the part recorded after the
merge (`after-merge/spec-journal.md`, `after-merge/plan-journal-<folder>.md`) among them. A read
that looks an old name up among the served ones finds nothing: the outcome a gate recorded after
the merge is missed and the close-out holds for ever (the DevOps gate's stage 8 on the first run
converted, #1934), and a finding already deferred after the merge is filed again.

The branch here is written in the old layout and converted by `fr.placement.convert.build`, the
conversion `fr placement convert` pushes, so the names are the ones a real conversion leaves.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT as FR
from fr.journal.model import JournalEntry, append_journal_entry, resolution_entry
from fr.placement import refhistory, unconverted
from fr.placement.convert import build

from tests.unit.old_branch import DAY, T0, bookkeeping, commits, git, product
from tests.unit.placement_product import _home
from tests.unit.test_closeout_quiet import QUIET_FILING, FakeForge
from tests.unit.test_placement_quiet import push_config_branch

__all__ = ["_home"]

X = "features/feat__x"
SPEC = "2026-12-02-s"
PLAN = "2026-12-01-p"
RUN = "2026-12-01-feat-x"
CREATED = "2026-12-01T10:00:00+00:00"
LATER = "2026-12-08T10:00:00+00:00"
TRACKER = "https://example.com/derio-net/widgets/issues/7"


@pytest.fixture(autouse=True)
def _fresh() -> Any:
    refhistory.clear()
    unconverted.clear()
    yield
    unconverted.clear()


def _entry(eid: str, title: str, *, scope: str, kind: str = "discovery", body: str = "x",
           created: str = CREATED) -> JournalEntry:  # fmt: skip
    return JournalEntry(
        kind=kind,  # type: ignore[arg-type]
        scope=scope,  # type: ignore[arg-type]
        id=eid,
        created=created,
        title=title,
        body=body,
        state="open" if kind == "finding" else None,
    )


def _text(tmp: Path, slug: str, entries: list[JournalEntry]) -> str:
    """A journal file holding *entries*, as fr writes one."""
    path = tmp / f"{slug}-{len(list(tmp.iterdir()))}.md"
    for e in entries:
        append_journal_entry(path, slug, e)
    return path.read_text()


SPEC_TEXT = (
    "# S\n\n## Requirements\n\n| ID | Requirement |\n|---|---|\n| R1 | It spins. |\n\n"
    "## Test Plan\n\n1. Run the widget and see it spin.\n\n## Implementation Plans\n"
)


def _cursor() -> str:
    return (
        f"run: {RUN}\nworkflow: fr-goal@1\nbranch: feat/x\n"
        "started: '2026-12-01T09:00:00Z'\ncursor: deliver\nsteps:\n"
        f"  brainstorm:\n    state: done\n    emitted: {{spec: {FR}/specs/{SPEC}-design.md}}\n"
        f"  plan:\n    state: done\n    emitted: {{plan: {FR}/plans/{PLAN}}}\n"
        "  deliver: {state: done}\n"
    )


def _converted_product(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, outcome_after: bool | None = True
) -> Path:
    """A quiet product whose `main` merged `feat/x` on day 5 and whose placement branch, written
    in the old layout, was converted and pushed: feature `feat/x`'s spec journal holds no
    outcome, its plan journal an out-of-scope finding, and what was recorded after the merge
    (`ledger/feat__x/`) the Test Plan's outcome and that finding's deferral. Without
    *outcome_after* the outcome is in the feature's own spec journal instead, and with None
    nowhere."""
    repo = tmp_path / "work"
    facts = product(repo, {"feat/x": T0 + 5 * DAY})["feat/x"]
    git(repo, "config", "user.name", "t")
    git(repo, "config", "user.email", "t@example.invalid")
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "checkout", "-q", "main")
    git(repo, "push", "-q", "-u", "origin", "main")
    git(repo, "remote", "set-head", "origin", "main")
    push_config_branch(repo, QUIET_FILING)

    tmp = tmp_path / "journals"
    tmp.mkdir()
    finding = _entry("f1", "the widget log is noisy", scope="plan", kind="finding")
    moved = resolution_entry(
        target=finding, scope="plan", taken={"f1"}, created=CREATED,
        state="out-of-scope", body="true, but not this change's",
    )  # fmt: skip
    deferred = resolution_entry(
        target=finding, scope="plan", taken={"f1", moved.id}, created=LATER,
        state="deferred", body=f"Filed at archive as {TRACKER}.", tracked_by=TRACKER,
    )  # fmt: skip
    outcome = _entry("test-plan-step-1", "Test Plan step 1: ran", scope="spec",
                     body="Step: s\n\nEvidence: it ran", created=LATER)  # fmt: skip
    own = f"{X}/{FR}"
    tip = commits(repo, "refs/heads/fr", [
        (T0, {**bookkeeping(X, "feat/x", facts),
              f"{own}/specs/{SPEC}-design.md": SPEC_TEXT,
              f"{own}/journals/specs/{SPEC}.md":
                  _text(tmp, SPEC, [_entry("seed", "seed", scope="spec"),
                                    *((outcome,) if outcome_after is False else ())]),
              f"{own}/runs/{RUN}.yaml": _cursor(),
              f"{own}/plans/{PLAN}/_meta.yaml": f"spec: {FR}/specs/{SPEC}-design.md\n",
              f"{own}/journals/plans/{PLAN}.md": _text(tmp, PLAN, [finding, moved])}),
        (T0 + 6 * DAY, {f"{X}/merged.yaml": f"- merged: {facts[2]}\n  head: {facts[1]}\n"}),
        (T0 + 7 * DAY, {**({f"ledger/feat__x/{FR}/journals/specs/{SPEC}.md":
                               _text(tmp, SPEC, [outcome])} if outcome_after else {}),
                        f"ledger/feat__x/{FR}/journals/plans/{PLAN}.md":
                            _text(tmp, PLAN, [deferred])}),
    ])  # fmt: skip
    clean = build(repo, tip, default_branch="main").sha
    git(repo, "push", "-q", "origin", f"{clean}:refs/heads/fr")
    git(repo, "update-ref", "-d", "refs/heads/fr")
    git(repo, "fetch", "-q", "origin")
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    return repo


def _feature_id(repo: Path) -> str:
    from fr.placement.view import placement_view

    found = placement_view(repo).layout().feature_of_branch("feat/x")
    assert found is not None
    return found


def test_the_conversion_serves_the_journals_by_the_feature_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fixture is what the bug needs: the converted feature's after-merge journals are
    served under the clean names, not the old ones its cursor names."""
    from fr.placement.view import placement_view

    repo = _converted_product(tmp_path, monkeypatch)
    view = placement_view(repo)
    fid = _feature_id(repo)
    assert fid != SPEC
    assert set(view.ledger("journal-specs", feature=fid)) == {f"{fid}.md"}
    assert f"{SPEC}.md" not in view.ledger("journal-specs", feature=fid)


def test_a_converted_feature_whose_outcome_was_recorded_after_its_merge_closes_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Test Plan outcome sits in `after-merge/spec-journal.md`, read by the spec's old name
    that the converted cursor gives: the close-out reads it and closes, and the finding the
    plan journal's after-merge part already deferred is not filed again."""
    from fr.closeout import close_out

    repo = _converted_product(tmp_path, monkeypatch)
    forge = FakeForge()

    out = close_out(repo, feature="feat/x", forge=forge)

    assert out.state == "closed", [h.reason for h in out.holds]
    assert out.filed == (), out.filed
    assert not [c for c in forge.gh.writes() if c[0] == "create_issue"], forge.gh.writes()


def test_a_converted_features_finding_deferred_after_its_merge_is_not_filed_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The plan journal's after-merge part (`after-merge/plan-journal-<folder>.md`) holds the
    deferral of its out-of-scope finding, read by the plan's old name: the close-out sees the
    finding settled, files no second issue and writes no second deferral."""
    from fr.closeout import close_out

    repo = _converted_product(tmp_path, monkeypatch, outcome_after=False)
    forge = FakeForge()

    out = close_out(repo, feature="feat/x", forge=forge)

    assert out.state == "closed", [h.reason for h in out.holds]
    assert out.filed == (), out.filed
    assert forge.gh.writes() == [], forge.gh.writes()


def test_a_converted_features_hold_names_its_spec_as_the_branch_has_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A step with no outcome holds, naming the spec as the converted branch has it
    (`spec.md`, as for a feature born in the clean layout), never the old file name it no
    longer has; the command it prints names the run by the id its cursor keeps, which `fr
    closeout outcome` takes."""
    from fr.closeout import close_out

    repo = _converted_product(tmp_path, monkeypatch, outcome_after=None)

    out = close_out(repo, feature="feat/x", forge=FakeForge())

    assert out.state == "held"
    (hold,) = out.holds
    assert hold.reason.startswith("spec.md: Test Plan step 1 has no recorded outcome"), hold
    assert f"{SPEC}-design.md" not in hold.reason
    assert all(f"--run {RUN} --step 1" in c for c in hold.commands), hold.commands
