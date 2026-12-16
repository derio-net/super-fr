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

from pathlib import Path, PurePosixPath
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


def _cursor(name: str, run: str, spec: str, plan: str) -> str:
    return (
        f"run: {run}\nworkflow: fr-goal@1\nbranch: feat/{name}\n"
        "started: '2026-12-01T09:00:00Z'\ncursor: deliver\nsteps:\n"
        f"  brainstorm:\n    state: done\n    emitted: {{spec: {FR}/specs/{spec}-design.md}}\n"
        f"  plan:\n    state: done\n    emitted: {{plan: {FR}/plans/{plan}}}\n"
        "  deliver: {state: done}\n"
    )


SPEC_Y, PLAN_Y, RUN_Y = "2026-12-03-t", "2026-12-01-q", "2026-12-01-feat-y"


def _converted_product(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    outcome_after: bool | None = True,
    names: tuple[str, str] = (SPEC, PLAN),
    x_run: str = RUN,
    stray_plan: str | None = None,
    x_has: frozenset[str] = frozenset({"cursor", "plan journal"}),
    x_spec: str = SPEC_TEXT,
) -> Path:
    """A quiet product whose `main` merged `feat/x` on day 5 (and `feat/y` on day 6) and whose
    placement branch, written in the old layout, was converted and pushed: feature `feat/x`'s
    spec journal holds no outcome, its plan journal an out-of-scope finding, and what was
    recorded after the merge (`ledger/feat__x/`) the Test Plan's outcome and that finding's
    deferral. Without *outcome_after* x's outcome is in its own spec journal instead, and
    with None nowhere. Feature `feat/y` has its own spec and plan (`SPEC_Y`, `PLAN_Y`), its
    outcome and deferral recorded after its merge. *names* are the spec and plan x's cursor
    emits: another feature's names make it claim y's. *x_run* is the `run:` x's cursor carries:
    y's id makes it name y's run (#2045). With *stray_plan*, x also holds that plan, which no
    run names, and the deferral of x's finding is recorded after the merge in ITS journal
    instead of the plan's x's cursor names (#2048). *x_has* drops x's run cursor or its own
    plan journal, the after-merge part kept (review d-r1)."""
    repo = tmp_path / "work"
    facts = product(repo, {"feat/x": T0 + 5 * DAY, "feat/y": T0 + 6 * DAY})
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

    def feature(name: str, spec: str, plan: str, run: str, emits: tuple[str, str],
                own_outcome: bool, field: str) -> dict[str, str]:  # fmt: skip
        top = f"features/feat__{name}"
        own = f"{top}/{FR}"
        out = {
            **bookkeeping(top, f"feat/{name}", facts[f"feat/{name}"]),
            f"{own}/specs/{spec}-design.md": x_spec if name == "x" else SPEC_TEXT,
            f"{own}/journals/specs/{spec}.md": _text(
                tmp, spec, [_entry("seed", "seed", scope="spec"), *((outcome,) * own_outcome)]
            ),
            f"{own}/runs/{run}.yaml": _cursor(name, field, *emits),
            f"{own}/plans/{plan}/_meta.yaml": f"spec: {FR}/specs/{spec}-design.md\n",
            f"{own}/journals/plans/{plan}.md": _text(tmp, plan, [finding, moved]),
        }
        if name == "x":
            if "cursor" not in x_has:
                del out[f"{own}/runs/{run}.yaml"]
            if "plan journal" not in x_has:
                del out[f"{own}/journals/plans/{plan}.md"]
        return out

    def recorded(name: str, spec: str, plan: str, with_outcome: bool) -> dict[str, str]:
        led = f"ledger/feat__{name}/{FR}/journals"
        out = {f"{led}/plans/{plan}.md": _text(tmp, plan, [deferred])}
        if stray_plan is not None and name == "x":
            out = {f"{led}/plans/{stray_plan}.md": _text(tmp, stray_plan, [deferred])}
        if with_outcome:
            out[f"{led}/specs/{spec}.md"] = _text(tmp, spec, [outcome])
        return out

    def merged(name: str) -> dict[str, str]:
        f = facts[f"feat/{name}"]
        return {f"features/feat__{name}/merged.yaml": f"- merged: {f[2]}\n  head: {f[1]}\n"}

    stray: dict[str, str] = {}
    if stray_plan is not None:
        own = f"features/feat__x/{FR}"
        stray = {
            f"{own}/plans/{stray_plan}/_meta.yaml": f"spec: {FR}/specs/{SPEC}-design.md\n",
            f"{own}/journals/plans/{stray_plan}.md": _text(
                tmp, stray_plan, [_entry("seed", "seed", scope="plan")]
            ),
        }
    tip = commits(repo, "refs/heads/fr", [
        (T0, {**feature("x", SPEC, PLAN, RUN, names, outcome_after is False, x_run),
              **feature("y", SPEC_Y, PLAN_Y, RUN_Y, (SPEC_Y, PLAN_Y), False, RUN_Y), **stray}),
        (T0 + 7 * DAY, {**merged("x"), **merged("y")}),
        (T0 + 8 * DAY, {**recorded("x", SPEC, PLAN, bool(outcome_after)),
                        **recorded("y", SPEC_Y, PLAN_Y, True)}),
    ])  # fmt: skip
    clean = build(repo, tip, default_branch="main").sha
    git(repo, "push", "-q", "origin", f"{clean}:refs/heads/fr")
    git(repo, "update-ref", "-d", "refs/heads/fr")
    git(repo, "fetch", "-q", "origin")
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    return repo


def _feature_id(repo: Path, branch: str = "feat/x") -> str:
    from fr.placement.view import placement_view

    found = placement_view(repo).layout().feature_of_branch(branch)
    assert found is not None
    return found


def _feature_dir(repo: Path) -> str:
    """`<YYYY-MM>/<name>` of feat/x, read from the converted branch's tree, not from fr."""
    listed = git(repo, "ls-tree", "-r", "--name-only", "origin/fr", "--", "features")
    (found,) = {
        PurePosixPath(p).parent.relative_to("features").as_posix()
        for p in listed.splitlines() if p.endswith("/feature.yaml")
        and "branch: feat/x\n" in git(repo, "show", f"origin/fr:{p}")
    }  # fmt: skip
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
    """A step with no outcome holds, naming the spec by its path on the converted branch
    (`features/<YYYY-MM>/<name>/spec.md`, as for a feature born in the clean layout): which
    feature it means, never the old file name it no longer has, nor a bare `spec.md` every
    feature shares. The command it prints names the run by the id its cursor keeps, which `fr
    closeout outcome` takes."""
    from fr.closeout import close_out

    repo = _converted_product(tmp_path, monkeypatch, outcome_after=None)

    out = close_out(repo, feature="feat/x", forge=FakeForge())

    assert out.state == "held"
    (hold,) = out.holds
    placed = f"features/{_feature_dir(repo)}/spec.md"
    assert hold.reason.startswith(f"{placed}: Test Plan step 1 has no recorded outcome"), hold
    assert f"{SPEC}-design.md" not in hold.reason
    assert all(f"--run {RUN} --step 1" in c for c in hold.commands), hold.commands


def test_a_feature_reads_no_other_features_after_merge_journal_by_its_old_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The old names `ledger_of` resolves are this feature's own: asked in feature x for y's
    old spec or plan name, it reads nothing, though y's after-merge part holds both."""
    from fr.placement.view import placement_view

    repo = _converted_product(tmp_path, monkeypatch)
    view = placement_view(repo)
    x, y = _feature_id(repo), _feature_id(repo, "feat/y")

    assert view.ledger_of("journal-specs", f"{SPEC_Y}.md", feature=y) is not None
    assert view.ledger_of("journal-plans", f"{PLAN_Y}.md", feature=y) is not None
    assert view.ledger_of("journal-specs", f"{SPEC_Y}.md", feature=x) is None
    assert view.ledger_of("journal-plans", f"{PLAN_Y}.md", feature=x) is None


def test_a_converted_cursor_naming_another_features_spec_does_not_close_on_its_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The branch is unreviewed: x's cursor names y's old spec and plan, whose outcome and
    deferral y recorded after its merge. x's close-out never reads them: it holds."""
    from fr.closeout import close_out

    repo = _converted_product(tmp_path, monkeypatch, outcome_after=None, names=(SPEC_Y, PLAN_Y))
    forge = FakeForge()

    out = close_out(repo, feature="feat/x", forge=forge)

    assert out.state == "held", out
    assert forge.gh.writes() == [], forge.gh.writes()


def test_a_spec_name_the_branch_cannot_place_is_shown_as_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`shown_name` is for a message: a name the layout refuses, or finds in more than one
    feature, is shown as it was asked, never raised."""
    from fr.artifacts import paths
    from fr.placement.view import PlacementView, placement_view

    repo = _converted_product(tmp_path, monkeypatch)
    view = placement_view(repo)
    fid = _feature_id(repo)
    placed = f"features/{_feature_dir(repo)}/spec.md"
    assert view.shown_name("spec", f"{SPEC}-design.md", feature=fid) == placed

    def ambiguous(*_a: object, **_k: object) -> str:
        raise paths.AmbiguousArtifactError("two features hold it")

    monkeypatch.setattr(PlacementView, "place", ambiguous)
    assert view.shown_name("spec", f"{SPEC}-design.md", feature=fid) == f"{SPEC}-design.md"


STRAY = "2026-12-01-r"


def test_the_stray_fixture_serves_an_after_merge_plan_journal_no_run_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fixture is what #2048 needs: x's after-merge part holds a plan journal, and it is
    not the one x's cursor names, so the name the cursor gives resolves no after-merge part."""
    from fr.placement.view import placement_view

    repo = _converted_product(tmp_path, monkeypatch, outcome_after=False, stray_plan=STRAY)
    view = placement_view(repo)
    fid = _feature_id(repo)
    assert len(view.ledger("journal-plans", feature=fid)) == 1
    assert view.ledger_of("journal-plans", f"{PLAN}.md", feature=fid) is None
    assert view.ledger_of("journal-plans", f"{STRAY}.md", feature=fid) is not None


def test_an_after_merge_journal_no_run_reads_holds_and_files_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The deferral of x's out-of-scope finding was recorded after the merge in a plan journal
    no run of x names (#2048). The close-out reads only the journals its runs name, so it sees
    the finding unsettled: before the fix it filed it as a second issue. It holds, naming the
    file it did not read, and writes nothing."""
    from fr.closeout import close_out

    repo = _converted_product(tmp_path, monkeypatch, outcome_after=False, stray_plan=STRAY)
    forge = FakeForge()

    out = close_out(repo, feature="feat/x", forge=forge)

    assert out.state == "held", out
    assert out.filed == (), out.filed
    assert forge.gh.writes() == [], forge.gh.writes()
    reasons = [h.reason for h in out.holds]
    assert any("after-merge/plan-journal-" in r and "no run" in r for r in reasons), reasons


@pytest.mark.parametrize(
    ("dropped", "said"),
    [
        ("cursor", "has no run cursor"),
        ("plan journal", "names that journal, but the plan journal it continues is not in"),
    ],
)
def test_an_after_merge_journal_unread_for_another_reason_holds_saying_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dropped: str, said: str
) -> None:
    """Review d-r1: the after-merge plan journal is unread because x has no run cursor, or
    because the journal x's run names is not in x. It holds, saying which, and writes nothing."""
    from fr.closeout import close_out

    repo = _converted_product(
        tmp_path, monkeypatch, outcome_after=None,
        x_has=frozenset({"cursor", "plan journal"} - {dropped}),
    )  # fmt: skip
    forge = FakeForge()

    out = close_out(repo, feature="feat/x", forge=forge)

    assert out.state == "held", out
    assert forge.gh.writes() == [], forge.gh.writes()
    (hold,) = [h.reason for h in out.holds if "after-merge/plan-journal-" in h.reason]
    assert said in hold, hold
    assert "no run of" not in hold, hold


def test_a_plan_journal_a_held_run_names_is_not_said_to_be_named_by_no_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """t8's review, item 2: x's run holds at its spec (a near-miss Test Plan heading) before its
    plan journal is read. The after-merge plan journal it names is then unread, and the hold
    must say so, never that no run names it."""
    from fr.closeout import close_out

    near_miss = SPEC_TEXT.replace("## Test Plan", "## Test plan")
    repo = _converted_product(tmp_path, monkeypatch, outcome_after=False, x_spec=near_miss)
    forge = FakeForge()

    out = close_out(repo, feature="feat/x", forge=forge)

    assert out.state == "held", out
    assert forge.gh.writes() == [], forge.gh.writes()
    unread = [h.reason for h in out.holds if "after-merge/plan-journal-" in h.reason]
    assert len(unread) == 1, [h.reason for h in out.holds]
    assert "no run of" not in unread[0], unread[0]
    assert f"run {RUN} names that journal" in unread[0], unread[0]


def test_an_unread_after_merge_journals_hold_names_where_its_entries_belong(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """t8's review, item 3: no fr command edits a cursor's `emitted`, and a merged feature's
    cursor is frozen. The hold names the after-merge journal x's run does name, the one place
    its entries can go, and tells no one to name it from the run."""
    from fr.closeout import close_out

    repo = _converted_product(tmp_path, monkeypatch, outcome_after=False, stray_plan=STRAY)

    out = close_out(repo, feature="feat/x", forge=FakeForge())

    (hold,) = [h.reason for h in out.holds if "after-merge/plan-journal-r.md" in h.reason]
    assert "name it from the run" not in hold, hold
    assert "after-merge/plan-journal-p.md" in hold, hold
