"""A dispatched debug fix with no plan can enter a train, but cannot waive a gate."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.triage.batch import batch_pr, pr_open_queue
from fr.triage.collect import collect_facts_counted
from fr.triage.cursor import read_cursor
from fr.triage.gitseam import Checkout
from fr.triage.lanes import lane_of
from fr.triage.model import Batch, Facts, Judgements, Scope
from fr.triage.readiness import fact_cursors, snapshot_readiness
from fr.triage.views import drive_snapshot
from fr.triage.wave_queue import QueuePlan, plan_queue
from fr.workflow import resolve

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git
from tests.unit.test_gate_split import _OLD_HOLD, _OP
from tests.unit.test_wave_queue_planner import NOW, REPO, _batch, _kinds, _live, _qs
from tests.unit.triage_fixtures import FakeForge, _issue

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


def _collect(
    product: CleanProduct,
    *,
    previous: Facts | None = None,
    linked: bool = False,
    cutover: str | None = "current",
) -> Facts:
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
    if linked:
        pr["closingIssuesReferences"] = [
            {
                "number": 1,
                "repository": {"owner": {"login": REPO.split("/")[0]}, "name": "super-fr"},
            }
        ]
        forge = FakeForge(
            issues={REPO: [_issue(1)]},
            prs={REPO: [pr]},
            file_bodies={(REPO, ".fr/triage.yaml", "HEAD"): "queue: {ci: push}"},
        )
        forge.list_open_prs = lambda **kw: [
            {
                **pr,
                "labels": [{"name": "gate:ops-pre"}],
                "statusCheckRollup": [
                    {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}
                ],
            }
        ]
    else:
        forge = FakeForge(issues={REPO: []}, prs={REPO: []}, head_prs={(REPO, BRANCH): [pr]})
    branches = [("super-fr", BRANCH, AT)]
    facts, stats = collect_facts_counted(
        forge,
        Scope(kind="repo", target=REPO),
        now=NOW,
        batch_branches=branches,
        ledger_branches=branches,
        cursor_at=lambda p: read_cursor(
            checkout, p, cutover=checkout.view().tip() if cutover == "current" else cutover
        ),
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


def _delivered(product: CleanProduct) -> dict[str, Any]:
    product.feature("a")
    doc = _debug(product.feature_id("a"))
    product.write(
        "a",
        {
            "runs/a/run.yaml": yaml.safe_dump(doc),
            "debug/a.md": (
                "<!-- fr:journal kind=review scope=debug id=review "
                "created=2026-11-20T09:00:00Z -->\n"
            ),
            "runs/a/pr-body.md": "Summary",
        },
    )
    return doc


def test_typed_delivery_needs_reviewed_absence_at_this_head(clean_quiet, tmp_path, monkeypatch):
    from fr.run.code_tree import code_tree
    from fr.run.followup import fingerprint
    from fr.run.model import current_run_schema_version
    from fr.run.ticket_inputs import digest
    from fr.run.tickets import execution, ticket_id
    from fr.workflow.model import parse_manifest

    from tests.unit.test_solo_reshape import _upgrade

    product = clean_quiet
    doc = _delivered(product)
    _, data = _upgrade(tmp_path, monkeypatch)
    contract = execution(parse_manifest(yaml.safe_dump(data)))
    doc.update(
        workflow="fr-debugging@2", schema_version=current_run_schema_version(), execution=contract
    )
    head = Checkout(product.root).rev_parse(f"origin/{BRANCH}")
    declaration = "schema_version: 1\nnone: Copy only\n"
    token = fingerprint(declaration)
    for step, evidence in (
        ("debug", {"followup": token}),
        ("review", {"review": "review", "reviewer": "child", "findings": "none"}),
        ("deliver", {"tester-pre": "none:" + token}),
    ):
        ticket = dict(
            id=ticket_id(
                REPO, doc["run"], doc["run"], step, f"step/{step}", 1, "before", digest(contract)
            ),
            number=1,
            contract=digest(contract),
            space="quiet",
            repo=REPO,
            feature=doc["run"],
            station="reviewer" if step == "review" else "developer",
            terms={"step": step},
            effect="agent",
            product_head=head,
            changes=[],
            references={"followup": "followup:" + doc["run"]} if step != "debug" else {},
            inputs={"followup": token} if step != "debug" else {},
            code_tree=code_tree(product.root, head),
            predecessor="before",
            revision="issued",
            receipt="accepted",
        )
        doc["steps"][step]["units"] = {
            f"step/{step}": {
                "evidence": evidence,
                "attempts": [
                    {
                        "dispatched": AT.isoformat(),
                        "returned": NOW.isoformat(),
                        "outcome": "done",
                        "ticket": ticket,
                    }
                ],
            }
        }
    product.write(
        "a", {"runs/a/run.yaml": yaml.safe_dump(doc), "runs/a/followup.yaml": declaration}
    )
    facts = _collect(product, cutover=None)
    assert _queue(facts).readiness["a"].admits, facts.batch_prs[0].cursor
    assert not _queue(facts, skill="goal").readiness["a"].admits
    assert not _queue(facts, labels=("gate:ops-pre",)).readiness["a"].admits
    product.write("a", {"runs/a/followup.yaml": declaration.replace("Copy", "Amended")})
    assert not _queue(_collect(product, cutover=None)).readiness["a"].admits
    doc["steps"]["review"]["units"]["step/review"]["evidence"].pop("reviewer")
    product.write(
        "a", {"runs/a/run.yaml": yaml.safe_dump(doc), "runs/a/followup.yaml": declaration}
    )
    assert not _queue(_collect(product, cutover=None)).readiness["a"].admits


def test_cutover_requires_the_same_delivery_then_and_now(clean_quiet: CleanProduct) -> None:
    product = clean_quiet
    doc = _delivered(product)
    view = Checkout(product.root).view
    delivered = view().tip()
    doc["steps"]["deliver"]["state"] = "running"
    product.write("a", {"runs/a/run.yaml": yaml.safe_dump(doc)})
    unfinished = view().tip()
    doc["steps"]["deliver"]["state"] = "done"
    doc["steps"]["deliver"]["emitted"]["pr"] = URL + "1"
    product.write("a", {"runs/a/run.yaml": yaml.safe_dump(doc)})
    other_pr = view().tip()
    doc["steps"]["deliver"]["emitted"]["pr"] = URL
    product.write("a", {"runs/a/run.yaml": yaml.safe_dump(doc)})
    assert _queue(_collect(product, cutover=delivered)).readiness["a"].admits
    older = Facts.model_validate(_collect(product, cutover=delivered).to_json())
    for missing in (None, unfinished, other_pr, "0" * 40):
        assert not _queue(_collect(product, cutover=missing)).readiness["a"].admits
        carried = _collect(product, previous=older, cutover=missing)
        assert not _queue(carried).readiness["a"].admits


def test_a_carried_proof_cannot_clear_a_different_plan_verdict(clean_quiet: CleanProduct) -> None:
    _delivered(clean_quiet)
    raw = _collect(clean_quiet).to_json()
    pos = raw["batch_prs"][0]["cursor"]
    for update in (
        {"pre_ops_unread": None},
        {"pre_ops_unread": "the plan could not be parsed"},
        {"pre_ops_unread": "the plan file is missing"},
        {"run": "another-run"},
        {"step": "review"},
        {"unit": "phase/1"},
    ):
        changed = {**raw, "batch_prs": [{**raw["batch_prs"][0], "cursor": {**pos, **update}}]}
        carried = _collect(clean_quiet, previous=Facts.model_validate(changed))
        assert not _queue(carried, labels=(_OLD_HOLD,)).readiness["a"].admits, update


def test_flat_step_history_must_agree_with_delivery(clean_quiet: CleanProduct) -> None:
    doc = _delivered(clean_quiet)
    attempt = {"dispatched": AT.isoformat(), "returned": NOW.isoformat(), "outcome": "done"}

    def admits(units: dict[str, Any]) -> bool:
        doc["steps"]["review"]["units"] = units
        clean_quiet.write("a", {"runs/a/run.yaml": yaml.safe_dump(doc)})
        return _queue(_collect(clean_quiet)).readiness["a"].admits

    assert admits({"step/review": {"attempts": [attempt]}})
    assert not admits({"phase/1": {"state": "manual"}})
    assert not admits({"step/review": {"state": "failed"}})
    assert not admits({"step/debug": {"attempts": [attempt]}})
    assert not admits({"step/review": {"attempts": [{"dispatched": AT.isoformat()}]}})
    assert not admits({"step/review": {"attempts": [{**attempt, "outcome": "failed"}]}})


def test_same_step_names_do_not_establish_the_workflow(
    clean_quiet: CleanProduct,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _delivered(clean_quiet)
    shape = resolve.resolve_workflow("fr-debugging", clean_quiet.root)
    steps = list(shape.steps)
    steps[0] = steps[0].model_copy(update={"emits": ("spec",)})
    steps[-1] = steps[-1].model_copy(update={"emits": ("journal:plan",)})
    changed = shape.model_copy(update={"steps": tuple(steps)})
    monkeypatch.setattr(resolve, "recorded_workflow", lambda name, root: changed)
    assert not _queue(_collect(clean_quiet)).readiness["a"].admits


def test_a_malformed_journal_cannot_prove_delivery(clean_quiet: CleanProduct) -> None:
    _delivered(clean_quiet)
    clean_quiet.write("a", {"debug/a.md": "<!-- fr:journal kind=invalid -->\n"})
    assert not _queue(_collect(clean_quiet)).readiness["a"].admits


def test_another_active_part_could_hold_a_plan(clean_quiet: CleanProduct) -> None:
    _delivered(clean_quiet)
    feature = (clean_quiet.feature_root("a") / "feature.yaml").read_text()
    clean_quiet.write("0", {"feature.yaml": feature, "plans/p/ops.yaml": _OP.format("pre-merge")})
    assert not _queue(_collect(clean_quiet)).readiness["a"].admits


def test_ambiguous_dispatch_is_held_even_if_only_debug_is_selected(
    clean_quiet: CleanProduct,
) -> None:
    _delivered(clean_quiet)
    facts = _collect(clean_quiet)
    debug = _batch_for("debug")
    goal = _batch_for("goal").model_copy(update={"id": "b", "ids": ["super-fr#2"]})
    for batches in ([goal, debug], [debug, goal]):
        entries = [e for e in pr_open_queue(batches, facts, {}) if e.batch.id == debug.id]
        (entry,) = entries
        qs = _qs(
            [debug],
            {"a": "pr-open"},
            live={"a": _live(100, entry.pr.head_oid)},
            cursors=fact_cursors(entries),
        )
        assert plan_queue(qs).readiness["a"].kind == "gate-held"
    assert _queue(facts).readiness["a"].admits


def test_a_linked_pr_keeps_its_explicit_gate_on_the_board(clean_quiet: CleanProduct) -> None:
    _delivered(clean_quiet)
    facts = _collect(clean_quiet, linked=True)
    batch = _batch_for("debug")
    jd = Judgements.model_validate(
        {
            "schema": 17,
            "tiers": [{"n": 1, "title": "top"}],
            "issues": {"super-fr#1": {"tier": 1}},
            "batches": [batch],
        }
    )
    for seen in (facts, _collect(clean_quiet, previous=Facts.model_validate(facts.to_json()))):
        snapshot = drive_snapshot(seen, jd)
        assert snapshot.live["a"].labels == ("gate:ops-pre",)
        assert snapshot_readiness(snapshot, batch).kind == "gate-held"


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
        (f"{ARTIFACT_ROOT}/plans/2026-10-other--p", _OP.format("post-merge")),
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
