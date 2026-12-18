"""A dispatched debug fix with no plan can enter a train, but cannot waive a gate."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
import yaml
from fr.triage.batch import batch_pr, pr_open_queue
from fr.triage.collect import collect_facts_counted
from fr.triage.cursor import read_cursor
from fr.triage.gitseam import Checkout
from fr.triage.lanes import lane_of
from fr.triage.model import Batch, Facts, Scope
from fr.triage.readiness import fact_cursors
from fr.triage.wave_queue import QueuePlan, plan_queue

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git
from tests.unit.test_gate_split import _OLD_HOLD, _OP
from tests.unit.test_wave_queue_planner import NOW, REPO, _batch, _kinds, _live, _qs
from tests.unit.triage_fixtures import FakeForge

__all__ = ["_home", "clean_quiet"]
BRANCH = "feat/a"  # an adopted branch; never infer the workflow from its spelling
URL = f"https://github.com/{REPO}/pull/100"
AT = datetime(2026, 11, 20, 9, tzinfo=UTC)


def _batch_for(skill: str) -> Batch:
    return _batch(
        "a",
        1,
        skill=skill,
        events=[{"kind": "dispatch", "at": AT, "runner": "fake", "handle": "h", "branch": BRANCH}],
    )


def _debug(run: str) -> dict[str, Any]:
    return {
        "run": run,
        "branch": BRANCH,
        "workflow": "fr-debugging@1",
        "cursor": "deliver",
        "started": AT.isoformat(),
        "steps": {
            "debug": {"state": "done", "emitted": {"debug": "debug/a.md"}},
            "review": {"state": "done"},
            "deliver": {"state": "done", "emitted": {"pr": URL}},
        },
    }


def _collect(product: CleanProduct, *, previous: Facts | None = None) -> Facts:
    checkout = Checkout(product.root)
    pr = {
        "number": 100,
        "title": "fix",
        "state": "OPEN",
        "isDraft": True,
        "url": URL,
        "headRefName": BRANCH,
        "headRefOid": checkout.rev_parse(f"origin/{BRANCH}"),
        "author": {"login": "operator"},
        "isCrossRepository": False,
        "createdAt": NOW.isoformat(),
        "closingIssuesReferences": [],
    }
    forge = FakeForge(issues={REPO: []}, prs={REPO: []}, head_prs={(REPO, BRANCH): [pr]})
    branches = [("super-fr", BRANCH, AT)]
    facts, stats = collect_facts_counted(
        forge,
        Scope(kind="repo", target=REPO),
        now=NOW,
        batch_branches=branches,
        ledger_branches=branches,
        cursor_at=lambda p: read_cursor(checkout, p),
        only=[] if previous else None,
        previous=previous,
    )
    assert (REPO in stats.carried_repos) == (previous is not None)
    return facts


def _queue(facts: Facts, *, skill: str = "debug", labels: tuple[str, ...] = ()) -> QueuePlan:
    batch = _batch_for(skill)
    entries = pr_open_queue([batch], facts, {})
    (entry,) = entries
    live = _live(100, entry.pr.head_oid, draft=True, labels=labels, head_ref=BRANCH)
    qs = _qs([batch], {"a": "pr-open"}, live={"a": live}, cursors=fact_cursors(entries))
    return plan_queue(qs)


def test_delivered_debug_enters_the_train(clean_quiet: CleanProduct) -> None:
    product = clean_quiet
    product.feature("a")
    product.write(
        "a",
        {
            "runs/a/run.yaml": yaml.safe_dump(_debug(product.feature_id("a"))),
            "debug/a.md": "# Debug journal\n",
        },
    )
    facts = _collect(product)
    plan = _queue(facts)
    assert plan.readiness["a"].admits, plan.readiness["a"]
    assert _kinds(plan) == ["queue-train", "queue-build"]
    saved = Facts.model_validate(facts.to_json())
    carried = _collect(product, previous=saved)
    for seen in (facts, carried):
        raw = seen.batch_prs[0]
        assert raw.cursor and raw.cursor.pre_ops  # a placement claim alone never clears it
        batch = _batch_for("debug")
        pr = batch_pr(batch, seen)
        assert pr and pr.cursor and not pr.cursor.pre_ops and pr.cursor.pre_ops_unread is None
        assert _queue(seen).readiness["a"].admits
        assert _queue(seen, labels=(_OLD_HOLD,)).readiness["a"].admits
        assert _queue(seen, labels=("gate:ops-pre",)).readiness["a"].kind == "gate-held"
        assert _queue(seen, skill="goal").readiness["a"].kind == "gate-held"
        lane = lane_of(batch, seen)
        assert lane and lane.lane == "needs-reviewer"
        for change in ({"head_oid": "c" * 40}, {"url": URL + "1"}, {"cursor_read": "unread"}):
            stale = seen.model_copy(update={"batch_prs": [raw.model_copy(update=change)]})
            assert not _queue(stale).readiness["a"].admits
        for change in ({"author": "outside"}, {"cross_repo": True}, {"head_ref": "fix/other"}):
            foreign = seen.model_copy(update={"batch_prs": [raw.model_copy(update=change)]})
            assert batch_pr(batch, foreign) is None

    old = facts.to_json()
    old["schema"] = 24
    with pytest.raises(ValueError, match="schema 25"):
        Facts.model_validate(old)
    cursor = old["batch_prs"][0]["cursor"]
    del cursor["planless_debug"]
    for why in ("a run emitted no plan", "fr-debugging@1", None):
        cursor["pre_ops_unread"] = why
        prior = Facts.model_validate(old)
        assert not _queue(_collect(product, previous=prior)).readiness["a"].admits


def test_unproven_debug_never_clears_the_hold(clean_quiet: CleanProduct) -> None:
    product = clean_quiet
    product.feature("a")
    run = product.feature_id("a")
    doc = _debug(run)
    steps = doc["steps"]
    missing = dict(doc)
    del missing["workflow"]
    bad = {
        "absent": missing,
        "unknown": {**doc, "workflow": "custom@1"},
        "wrong schema": {**doc, "workflow": "fr-debugging@2"},
        "malformed": {**doc, "workflow": ["fr-debugging@1"]},
        "wrong cursor": {**doc, "cursor": "debug"},
        "misnamed": {**doc, "run": "other"},
        "no review": {**doc, "steps": {k: v for k, v in steps.items() if k != "review"}},
        "incomplete": {**doc, "steps": {**steps, "review": {"state": "running"}}},
        "undelivered": {**doc, "steps": {**steps, "deliver": {"state": "running"}}},
        "plan step": {**doc, "steps": {**steps, "plan": {"state": "done"}}},
        "wrong PR": {
            **doc,
            "steps": {**steps, "deliver": {"state": "done", "emitted": {"pr": URL + "1"}}},
        },
        "malformed plan": {
            **doc,
            "steps": {**steps, "review": {"state": "done", "emitted": {"plan": None}}},
        },
    }
    product.write("a", {"debug/a.md": "debug"})
    for case, cursor in bad.items():
        product.write("a", {"runs/a/run.yaml": yaml.safe_dump(cursor)})
        assert not _queue(_collect(product)).readiness["a"].admits, case

    product.write("a", {"runs/a/run.yaml": "workflow: fr-goal@1\n" + yaml.safe_dump(doc)})
    assert _collect(product).batch_prs[0].cursor_read == "unread"
    product.write("a", {"runs/a/run.yaml": yaml.safe_dump(doc), "debug/a.md": ""})
    assert not _queue(_collect(product)).readiness["a"].admits
    product.write(
        "a",
        {"debug/a.md": "debug", "runs/a--run-2/run.yaml": yaml.safe_dump(_debug(run + "--run-2"))},
    )
    assert not _queue(_collect(product)).readiness["a"].admits


def test_a_debug_claim_never_hides_a_plan(clean_quiet: CleanProduct) -> None:
    product = clean_quiet
    product.feature("a")
    run = product.feature_id("a")
    debug = _debug(run)
    product.write(
        "a",
        {
            "runs/a/run.yaml": yaml.safe_dump(debug),
            "debug/a.md": "debug",
            "plans/p/ops.yaml": _OP.format("pre-merge"),
        },
    )
    assert not _queue(_collect(product)).readiness["a"].admits  # unreported plan
    for plan, text in (
        ("plans/p", _OP.format("pre-merge")),
        ("plans/p", "ops: [broken"),
        ("plans/gone", _OP.format("post-merge")),
        ("docs/fr/plans/2026-10-other--p", _OP.format("post-merge")),
    ):
        debug["steps"]["review"]["emitted"] = {"plan": plan}
        product.write("a", {"runs/a/run.yaml": yaml.safe_dump(debug), "plans/p/ops.yaml": text})
        facts = _collect(product)
        assert _queue(facts).readiness["a"].kind == "gate-held", plan
        assert not _queue(facts, labels=(_OLD_HOLD,)).readiness["a"].admits

    planned = _debug(run + "--run-2")
    planned["workflow"] = "fr-goal@1"
    planned["steps"]["plan"] = {"state": "done", "emitted": {"plan": "plans/p"}}
    product.write(
        "a",
        {
            "runs/a/run.yaml": yaml.safe_dump(_debug(run)),
            "runs/a--run-2/run.yaml": yaml.safe_dump(planned),
        },
    )
    assert not _queue(_collect(product)).readiness["a"].admits


def test_a_same_named_workflow_override_is_not_the_shipped_debug_shape(
    clean_quiet: CleanProduct,
) -> None:
    product = clean_quiet
    product.feature("a")
    product.write(
        "a",
        {"runs/a/run.yaml": yaml.safe_dump(_debug(product.feature_id("a"))), "debug/a.md": "debug"},
    )
    git(product.root, "checkout", "-q", "-b", "local-config", "origin/fr-config")
    override = product.root / ".fr/workflows/fr-debugging.yaml"
    override.parent.mkdir()
    override.write_text("workflow: fr-debugging\nschema: 1\nunit: run\nsteps: []\n")
    git(product.root, "add", ".fr")
    git(product.root, "commit", "-qm", "override")
    git(product.root, "push", "-q", "origin", "HEAD:fr-config")
    git(product.root, "checkout", "-q", product.home)
    assert not _queue(_collect(product)).readiness["a"].admits
