"""What the "changed" mark compares (spec 2026-12-batch-triage-shell R8): each fold's
`data-rev` differs when the identity of one item differs, and is equal when only its text does.
Every page here is built twice from in-memory fixtures that differ in one thing."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from functools import partial
from typing import Any

import pytest
from fr.triage.fragments import Entry, Resolved
from fr.triage.history import GENERATED, render_history
from fr.triage.lifecycle import workstreams
from fr.triage.origins import (
    CATEGORIES,
    ForgeGap,
    Origin,
    OriginIssue,
    Origins,
    OriginsFacts,
    render_origins,
)
from fr.triage.render import _needs_section, render_issues, render_overview
from fr.triage.roadmap import initiatives
from fr.triage.roadmap_links import dependencies
from fr.triage.roadmap_render import render_roadmap
from fr.triage.snapshot import SnapshotDiff, Transition
from fr.triage.views import Need
from fr.triage.wave_report import PrReport, WaveReport

from tests.unit.triage_board_fixtures import batch, dispatch, facts, issue, j, judgements, pr


def _overview(
    *,
    active: int = 2,
    other: int = 3,
    running: str = "running",
    third: str = "third",
    title: str = "a title",
    issues: Mapping[int, dict[str, Any]] | None = None,
) -> str:
    """Wave *active* with the dispatched batch *running*, and wave *other* with *third* and
    `fourth`, neither dispatched."""
    edits = issues or {}
    return render_overview(
        facts([issue(n, **edits.get(n, {})) for n in (1, 2, 3)]),
        judgements(
            {f"widgets#{n}": j() for n in (1, 2, 3)},
            [
                batch(running, [1], wave=active, events=[dispatch("running")], title=title),
                batch(third, [2], wave=other, title=title),
                batch("fourth", [3], wave=other, title=title),
            ],
        ),
    )


PR_OPEN = {1: {"prs": [pr(10, "feat/batch-running")]}}  # `running`: dispatched, then pr-open
CLOSED = {2: {"state": "closed"}}  # `third`: proposed, then obsolete


def _since(
    change: str = "filed", item: str = "x", before: str = "b", after: str = "a", **kw: Any
) -> str:
    diff = SnapshotDiff(
        [], [], [], [], [], transitions=[Transition(change, item, before, after, **kw)]
    )
    return render_overview(facts([issue(1)]), judgements({"widgets#1": j()}), diff)


def _needs(kind: str = "unplaced", ref: str = "widgets#5", text: str = "t") -> str:
    return _needs_section([Need(kind, ref, text, None)])


def _next(*, feature: bool) -> str:
    """One Next up row called `x`: a batch, or a ranked feature."""
    if feature:
        rows = {"features": [{"rank": 1, "title": "x", "ids": ["widgets#1"], "why": "w"}]}
        return render_overview(facts([issue(1)]), judgements({"widgets#1": j()}, **rows))
    return render_overview(facts([issue(1)]), judgements({"widgets#1": j()}, [batch("x", [1])]))


def _roadmap(*, feature: str = "a feature", rank: int = 1, text: str = "alpha") -> str:
    """One ranked initiative, whose *text* is its reason: no identity."""
    f = facts([issue(6, title="six")])
    jd = judgements(
        {"widgets#6": j(2)},
        features=[{"rank": rank, "title": feature, "ids": ["widgets#6"], "why": text}],
    )
    return render_roadmap(
        f,
        jd,
        found := initiatives(f, jd, {}),
        {},
        lifecycles=(lc := workstreams(found, f, {})),
        links=dependencies(found, f, {}, lc),
    )


def _issues(
    *,
    tiered: int = 1,
    unranked: int = 2,
    parked: int = 3,
    live: int = 4,
    twin: int = 5,
    pull: int = 20,
    stale: int = 30,
    pattern: str = "a pattern",
    text: str = "alpha",
) -> str:
    """One item in every section of the Issues page but Debt; issue 6 and *twin* look alike.
    *text* is in every title and prose that is no identity."""
    f = facts(
        [
            issue(tiered, title=f"{text} ranked"),
            issue(unranked, title=f"{text} new"),
            issue(parked, title=f"{text} later"),
            issue(live, title=f"{text} walk", labels=["fr:awaiting-live"]),
            issue(6, title=f"{text} deliver gate refuses widgets"),
            issue(twin, title=f"{text} deliver gate refuses widgets"),
        ],
        prs=[pr(pull, "feat/other", title=text)],
        stale_in_progress=[{"key": f"widgets#{stale}", "title": text, "state": "stale",
                            "url": "https://github.com/example-org/widgets/issues/30"}],
    )  # fmt: skip
    jd = judgements(
        {
            f"widgets#{tiered}": j(1),
            f"widgets#{parked}": j(2, kind="parked"),
            "widgets#6": j(2),
            f"widgets#{twin}": j(2),
        },
        patterns=[{"title": pattern, "ids": ["widgets#6"], "body": text}],
    )
    return render_issues(f, jd)


def _origins(category: str, number: int = 1, title: str = "t") -> str:
    key = f"widgets#{number}"
    held = OriginIssue(
        key=key, repo="example-org/widgets", number=number, title=title,
        url=f"https://github.com/example-org/widgets/issues/{number}",
        created_at="2026-09-01T00:00:00Z", state="open",
    )  # fmt: skip
    judged = {"category": category, "source": "hand", "severity": "low", "reason": "r"}
    if category == "regression":
        judged["pr"] = "example-org/widgets#9"
    return render_origins(
        OriginsFacts(
            scope="example-org/widgets", since="2026-09-01", collected_at="2026-09-02T00:00:00Z",
            issues=[held],
        ),
        Origins(issues={} if category == "unclassified" else {key: Origin.model_validate(judged)}),
        scope="example-org--widgets", forge=ForgeGap("missing"), scope_args=["--repo", "x/y"],
    )  # fmt: skip


def _reports(repo: str = "a/one", key: str = "early", detail: str = "") -> str:
    """Two reports of *repo*: "Earlier queue reports" holds the first."""
    cancel = {"kind": "cancel", "at": "2026-10-01T12:00:00Z"}
    return render_history(
        facts([issue(1)]),
        judgements({"widgets#1": j()}, [batch("a", [1], wave=1, events=[dispatch("a"), cancel])]),
        snapshots=[],
        resolved=Resolved(order=[Entry(g) for g in GENERATED]),
        reports=[
            WaveReport(repo, (PrReport(key, "landed", detail=detail),)),
            WaveReport(repo, (PrReport("late", "landed"),)),
        ],
    )


def _rev(page: str, fold: str) -> str:
    found = re.search(rf'<details id="{re.escape(fold)}" class="fold" data-rev="([^"]+)"', page)
    assert found is not None, f"no {fold} with a set"
    return found[1]


Page = Callable[[], str]
GROUPS = (*CATEGORIES, "unclassified")

NEWS: dict[str, tuple[str, Page, Page]] = {
    "needs: kind": ("needs-you-now", _needs, lambda: _needs(kind="failing-ci")),
    "needs: ref": ("needs-you-now", _needs, lambda: _needs(ref="widgets#6")),
    "next: kind": ("next-up", lambda: _next(feature=False), lambda: _next(feature=True)),
    "next: ref": ("next-up", _overview, lambda: _overview(third="renamed")),
    "active waves: stage": ("waves", _overview, lambda: _overview(issues=PR_OPEN)),
    "active waves: batch": ("waves", _overview, lambda: _overview(running="renamed")),
    "active waves: wave": ("waves", _overview, lambda: _overview(active=7)),
    "other waves: stage": ("other-waves", _overview, lambda: _overview(issues=CLOSED)),
    "other waves: batch": ("other-waves", _overview, lambda: _overview(third="renamed")),
    "other waves: wave": ("other-waves", _overview, lambda: _overview(other=7)),
    "batches: stage": ("batches", _overview, lambda: _overview(issues=PR_OPEN)),
    "batches: batch": ("batches", _overview, lambda: _overview(third="renamed")),
    "since: change": ("since-last-report", _since, lambda: _since(change="figure")),
    "since: item": ("since-last-report", _since, lambda: _since(item="y")),
    "since: before": ("since-last-report", _since, lambda: _since(before="c")),
    "since: after": ("since-last-report", _since, lambda: _since(after="c")),
    "backlog: ranked": ("backlog-by-tier", _issues, lambda: _issues(tiered=11)),
    "backlog: unranked": ("backlog-by-tier", _issues, lambda: _issues(unranked=12)),
    "tier": ("backlog-tier-1", _issues, lambda: _issues(tiered=11)),
    "unranked": ("backlog-tier-unranked", _issues, lambda: _issues(unranked=12)),
    "parked": ("parked", _issues, lambda: _issues(parked=13)),
    "awaiting live": ("awaiting-live", _issues, lambda: _issues(live=14)),
    "duplicates": ("possible-duplicates", _issues, lambda: _issues(twin=15)),
    "PRs": ("prs", _issues, lambda: _issues(pull=21)),
    "closed in progress": ("closed-in-progress", _issues, lambda: _issues(stale=31)),
    "roadmap: title": ("ranked", _roadmap, lambda: _roadmap(feature="another")),
    "roadmap: rank": ("ranked", _roadmap, lambda: _roadmap(rank=2)),
    "patterns": ("patterns", _issues, lambda: _issues(pattern="another")),
    "reports: repo": ("between-waves", _reports, lambda: _reports(repo="b/two")),
    "reports: batch": ("between-waves", _reports, lambda: _reports(key="other")),
    **{
        f"origins: {c}": (f"issue-group-{c}", partial(_origins, c), partial(_origins, c, 2))
        for c in GROUPS
    },
}

TEXT_ONLY: dict[str, tuple[str, Page, Page]] = {
    "needs": ("needs-you-now", _needs, lambda: _needs(text="other words")),
    "since": ("since-last-report", _since, lambda: _since(batch="a-link")),
    "reports": ("between-waves", _reports, lambda: _reports(detail="other words")),
    "roadmap": ("ranked", _roadmap, lambda: _roadmap(text="beta")),
    **{
        fold: (fold, _overview, lambda: _overview(title="other words"))
        for fold in ("next-up", "waves", "other-waves", "batches")
    },
    **{
        fold: (fold, _issues, lambda: _issues(text="beta"))
        for fold in ("backlog-by-tier", "backlog-tier-1", "backlog-tier-unranked", "parked",
                     "awaiting-live", "possible-duplicates", "prs", "closed-in-progress",
                     "patterns")
    },
    **{
        f"origins: {c}": (
            f"issue-group-{c}",
            partial(_origins, c),
            partial(_origins, c, title="other words"),
        )
        for c in GROUPS
    },
}  # fmt: skip


@pytest.mark.parametrize("case", NEWS)
def test_a_changed_identity_changes_the_folds_set(case: str) -> None:
    fold, before, after = NEWS[case]
    assert _rev(before(), fold) != _rev(after(), fold)


@pytest.mark.parametrize("case", TEXT_ONLY)
def test_a_changed_text_leaves_the_folds_set_alone(case: str) -> None:
    fold, before, after = TEXT_ONLY[case]
    assert before() != after(), "the page itself did change"
    assert _rev(before(), fold) == _rev(after(), fold)
