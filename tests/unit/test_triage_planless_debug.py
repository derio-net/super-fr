"""A dispatched debug fix with no plan can enter a train, but cannot waive a gate."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.triage.batch import batch_pr, pr_open_queue
from fr.triage.collect import collect_facts_counted
from fr.triage.cursor import read_cursor
from fr.triage.gitseam import Checkout, GitError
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


DECLARATION = "schema_version: 1\nnone: Copy only\n"


def accept(
    doc: dict[str, Any], root: Path, declaration: str, contract: dict[str, str], *, space: str
) -> None:
    """Make *doc* a schema-2 run whose three steps were accepted at the pushed head of its branch
    in *root*, the fix's *declaration* pinned and reviewed."""
    from fr.run.code_tree import code_tree
    from fr.run.followup import followup_digest
    from fr.run.model import current_run_schema_version
    from fr.run.ticket_inputs import digest
    from fr.run.tickets import ticket_id

    doc.update(
        workflow="fr-debugging@2", schema_version=current_run_schema_version(), execution=contract
    )
    head = Checkout(root).rev_parse(f"origin/{doc['branch']}")
    token = followup_digest(declaration)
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
            space=space,
            repo=REPO,
            feature=doc["run"],
            station="reviewer" if step == "review" else "developer",
            terms={"step": step},
            effect="agent",
            product_head=head,
            changes=[],
            references={"followup": "followup:" + doc["run"]} if step != "debug" else {},
            inputs={"followup": token} if step != "debug" else {},
            code_tree=code_tree(root, head),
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


def _type(product: CleanProduct, doc: dict[str, Any], contract: dict[str, str]) -> None:
    """`accept` for the run of feature `a`, written with its declaration."""
    accept(doc, product.root, DECLARATION, contract, space="quiet")
    product.write(
        "a", {"runs/a/run.yaml": yaml.safe_dump(doc), "runs/a/followup.yaml": DECLARATION}
    )


def _typed(product: CleanProduct, tmp_path: Any, monkeypatch: Any) -> dict[str, Any]:
    """A delivered schema-2 debug run whose followup declares `none`."""
    from fr.run.tickets import execution
    from fr.workflow.model import parse_manifest

    from tests.unit.test_solo_reshape import _upgrade

    doc = _delivered(product)
    _, data = _upgrade(tmp_path, monkeypatch)
    _type(product, doc, execution(parse_manifest(yaml.safe_dump(data))))
    return doc


def _merge_main(product: CleanProduct, files: dict[str, str], *, resolve: str = "") -> None:
    """Land *files* on main and merge it into the branch, *resolve* being the text a person
    gives `a.txt`; push with plain git, which records no head (review d-r1)."""
    root = product.root
    git(root, "checkout", "-q", "main")
    for name, text in files.items():
        (root / name).write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "main moves")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", BRANCH)
    git(root, "merge", "-q", "--no-commit", "--no-ff", *(["-X", "ours"] if resolve else []), "main")
    if resolve:
        (root / "a.txt").write_text(resolve)
        git(root, "add", "-A")
    git(root, "commit", "-qm", "Merge main")
    git(root, "push", "-q", "origin", BRANCH)
    git(root, "checkout", "-q", product.home)


def test_typed_delivery_needs_reviewed_absence_at_this_head(clean_quiet, tmp_path, monkeypatch):
    product = clean_quiet
    doc = _typed(product, tmp_path, monkeypatch)
    facts = _collect(product, cutover=None)
    assert _queue(facts).readiness["a"].admits, facts.batch_prs[0].cursor
    assert not _queue(facts, skill="goal").readiness["a"].admits
    assert not _queue(facts, labels=("gate:ops-pre",)).readiness["a"].admits
    product.write("a", {"runs/a/followup.yaml": DECLARATION.replace("Copy", "Amended")})
    assert not _queue(_collect(product, cutover=None)).readiness["a"].admits
    doc["steps"]["review"]["units"]["step/review"]["evidence"].pop("reviewer")
    product.write(
        "a", {"runs/a/run.yaml": yaml.safe_dump(doc), "runs/a/followup.yaml": DECLARATION}
    )
    assert not _queue(_collect(product, cutover=None)).readiness["a"].admits


@pytest.mark.parametrize("failed", ["code tree", "settings", "workflow shape", "override"])
def test_a_failed_read_behind_the_proof_is_unread_and_never_no_plan(
    clean_quiet, tmp_path, monkeypatch, failed
):
    """Git failing while the fix is judged says nothing about the fix: the hold must not name
    `fr ops gate`, which cannot pass one, and the next pass reads it again."""
    from fr.config.space import ConfigSpace
    from fr.git import GitUnavailableError
    from fr.run import code_tree
    from fr.settings import SettingsError
    from fr.workflow import resolve

    product = clean_quiet
    _typed(product, tmp_path, monkeypatch)
    error = {"settings": SettingsError, "workflow shape": OSError}.get(failed, GitUnavailableError)

    def broken(*_a: object, **_k: object) -> str:
        raise error("ls-tree timed out")

    if failed == "workflow shape":
        monkeypatch.setattr(resolve, "recorded_workflow", broken)
    elif failed == "override":
        monkeypatch.setattr(ConfigSpace, "at_default", broken)
    else:
        monkeypatch.setattr(code_tree, "code_tree", broken)
    facts = _collect(product, cutover=None)
    assert facts.batch_prs[0].cursor_read == "unread", facts.batch_prs[0].cursor
    held = _queue(facts).readiness["a"]
    assert not held.admits and "ls-tree timed out" in str(facts.batch_prs[0].cursor_detail)
    assert "ops gate" not in held.reason


def test_a_clean_merge_of_main_keeps_the_proof(clean_quiet, tmp_path, monkeypatch):
    """gh#2174: a merge that brings in only main, and that git makes alone, leaves the reviewed
    diff as it was. A changed declaration still holds."""
    product = clean_quiet
    _typed(product, tmp_path, monkeypatch)
    _merge_main(product, {"other.txt": "main\n"})
    facts = _collect(product, cutover=None)
    assert _queue(facts).readiness["a"].admits, facts.batch_prs[0].cursor
    assert not _queue(facts, skill="goal").readiness["a"].admits
    assert not _queue(facts, labels=("gate:ops-pre",)).readiness["a"].admits
    product.write("a", {"runs/a/followup.yaml": DECLARATION.replace("Copy", "Amended")})
    assert not _queue(_collect(product, cutover=None)).readiness["a"].admits


def test_a_stale_or_unread_default_branch_is_no_unreviewed_change(
    clean_quiet, tmp_path, monkeypatch
):
    """Review d-r5: the default branch is refreshed before a moved head is judged, and a head
    git cannot judge is held as unknown, with no call for a needless review."""
    product = clean_quiet
    _typed(product, tmp_path, monkeypatch)
    before = git(product.root, "rev-parse", "origin/main").strip()
    _merge_main(product, {"other.txt": "main\n"})
    git(product.root, "update-ref", "refs/remotes/origin/main", before)
    assert _queue(_collect(product, cutover=None)).readiness["a"].admits

    def broken(*_a: object, **_k: object) -> bool:
        raise GitError("no git")

    monkeypatch.setattr(Checkout, "clean_succession", broken)
    held = _queue(_collect(product, cutover=None)).readiness["a"]
    assert held.kind == "gate-held" and "git could not tell" in held.reason, held.reason
    assert "reopen-debug" not in held.reason


def test_a_resolved_conflict_holds_until_the_reopened_fix_is_reviewed(
    clean_quiet, tmp_path, monkeypatch
):
    """gh#2174: a person wrote the resolution, so no review covers it. The hold names the
    command that reopens the delivered run, and a review at the new head lifts it."""
    from fr.run.model import RunState
    from fr.run.reshape import reshape
    from fr.workflow.resolve import recorded_workflow

    product = clean_quiet
    doc = _typed(product, tmp_path, monkeypatch)
    _merge_main(product, {"a.txt": "theirs\n"}, resolve="both\n")
    held = _queue(_collect(product, cutover=None)).readiness["a"]
    assert held.kind == "gate-held"
    assert "fr run reshape <id> --reopen-debug" in held.reason, held.reason
    assert "fr ops gate" not in held.reason, held.reason
    lane = lane_of(_batch_for("debug"), _collect(product, cutover=None))  # the board, d-r8
    assert lane and lane.lane == "needs-developer" and "--reopen-debug" in lane.reason, lane

    before = RunState.model_validate(doc)
    shape = recorded_workflow("fr-debugging@2", product.root)
    opened = reshape(before, shape, source=shape, reopen_debug=True)
    product.write("a", {"runs/a/run.yaml": yaml.safe_dump(opened.model_dump(
        mode="json", exclude_none=True))})  # fmt: skip
    assert not _queue(_collect(product, cutover=None)).readiness["a"].admits

    renewed = opened.model_dump(mode="json", exclude_none=True)
    renewed.update(cursor="deliver", steps=_debug(doc["run"])["steps"])
    _type(product, renewed, doc["execution"])
    facts = _collect(product, cutover=None)
    assert _queue(facts).readiness["a"].admits, facts.batch_prs[0].cursor


def test_a_merge_between_review_and_delivery_that_keeps_the_branchs_side_holds(
    clean_quiet, tmp_path, monkeypatch
):
    """Review d-r14: the code tree is the reviewed one, but the PR now reverts main's change."""
    product = clean_quiet
    doc = _typed(product, tmp_path, monkeypatch)
    _merge_main(product, {"a.txt": "a security fix\n"}, resolve="a\n")
    _type(product, doc, doc["execution"])  # delivered at the merge ...
    assert _queue(_collect(product, cutover=None)).readiness["a"].admits
    ticket = doc["steps"]["review"]["units"]["step/review"]["attempts"][0]["ticket"]
    reviewed = Checkout(product.root).rev_parse(f"origin/{BRANCH}^1")
    ticket["product_head"] = reviewed  # ... and reviewed before it
    from fr.run.code_tree import code_tree

    assert code_tree(product.root, reviewed) == ticket["code_tree"]
    product.write("a", {"runs/a/run.yaml": yaml.safe_dump(doc)})
    held = _queue(_collect(product, cutover=None)).readiness["a"]
    assert held.kind == "gate-held" and "--reopen-debug" in held.reason, held.reason


def _commit(product: CleanProduct, *how: str, text: str | None = None) -> str:
    """Commit (`how`: git's own arguments) *text* as `fix.py` on the branch, push; the head."""
    root = product.root
    git(root, "checkout", "-q", BRANCH)
    if text is not None:
        (root / "fix.py").write_text(text)
        git(root, "add", "-A")
    git(root, *how)
    git(root, "push", "-qf", "origin", BRANCH)
    head = git(root, "rev-parse", "HEAD").strip()
    git(root, "checkout", "-q", product.home)
    return head


@pytest.mark.parametrize("since", ["nothing", "a change and its revert", "a change"])
@pytest.mark.parametrize("amended", [False, True])
def test_a_checked_fix_is_covered_from_its_checked_commit_by_its_code(
    clean_quiet, tmp_path, monkeypatch, since: str, amended: bool
):
    """Spec 2026-12-batch-review-convergence R1, R8: the review covers the commit its last fix
    check ended at, and fr itself says to take a change after that back with `git revert`. The
    fix may also amend the commit the review was issued over, which no head then follows."""
    from fr.run.code_tree import code_tree

    product = clean_quiet
    doc = _typed(product, tmp_path, monkeypatch)
    issued = Checkout(product.root).rev_parse(f"origin/{BRANCH}")
    how = ["commit", "-q", *(["--amend"] if amended else []), "-m", "fix: checked"]
    checked = _commit(product, *how, text="fix = 1\n")
    tree = code_tree(product.root, checked)
    head = checked
    if since != "nothing":
        head = _commit(product, "commit", "-qm", "fix: a fourth", text="fix = 2\n")
    if since == "a change and its revert":
        head = _commit(product, "revert", "--no-edit", "HEAD")
    steps = doc["steps"]
    review = steps["review"]["units"]["step/review"]["attempts"][0]["ticket"]
    opened = {"round": "1", "from": issued, "to": checked, "tree": tree, "findings": "d-r1",
              "opened": AT.isoformat(), "session": "s"}  # fmt: skip
    answered = {"round": "1", "checker": "c", "answers": "d-r1=open"}
    review["transitions"] = [
        {"predecessor": "issued", "event": "fix-check", "results": opened},
        {"predecessor": "opened", "event": "fix-checked", "results": answered},
    ]
    delivery = steps["deliver"]["units"]["step/deliver"]["attempts"][0]["ticket"]
    delivery.update(product_head=head, code_tree=code_tree(product.root, head))
    product.write(
        "a", {"runs/a/run.yaml": yaml.safe_dump(doc), "runs/a/followup.yaml": DECLARATION}
    )
    facts = _collect(product, cutover=None)
    found = _queue(facts).readiness["a"]
    if since == "a change":
        assert found.kind == "gate-held" and "--reopen-debug" in found.reason, found.reason
    else:
        assert found.admits, (found, facts.batch_prs[0].cursor)


def test_a_reviewed_commit_the_clone_does_not_hold_sends_the_run_back_to_its_debug_step(
    clean_quiet, tmp_path, monkeypatch
):
    """The reviewed commit was amended away before delivery and this clone never held it: no
    later pass can bring it back, so the queue says what leads on and not "read again"."""
    from fr.run.code_tree import code_tree

    product = clean_quiet
    doc = _typed(product, tmp_path, monkeypatch)
    head = _commit(product, "commit", "-q", "--amend", "-m", "fix: better words")
    steps = doc["steps"]
    steps["review"]["units"]["step/review"]["attempts"][0]["ticket"]["product_head"] = "12" * 20
    delivery = steps["deliver"]["units"]["step/deliver"]["attempts"][0]["ticket"]
    delivery.update(product_head=head, code_tree=code_tree(product.root, head))
    product.write(
        "a", {"runs/a/run.yaml": yaml.safe_dump(doc), "runs/a/followup.yaml": DECLARATION}
    )
    found = _queue(_collect(product, cutover=None)).readiness["a"]
    assert found.kind == "gate-held" and "--reopen-debug" in found.reason, found.reason


def test_a_commit_after_delivery_holds_naming_the_reopening(clean_quiet, tmp_path, monkeypatch):
    product = clean_quiet
    _typed(product, tmp_path, monkeypatch)
    root = product.root
    git(root, "checkout", "-q", BRANCH)
    (root / "a.txt").write_text("another fix\n")
    git(root, "commit", "-qam", "fix: more")
    git(root, "push", "-q", "origin", BRANCH)
    git(root, "checkout", "-q", product.home)
    held = _queue(_collect(product, cutover=None)).readiness["a"]
    assert held.kind == "gate-held" and "--reopen-debug" in held.reason, held.reason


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


def test_a_carried_proof_that_cannot_be_read_again_never_names_ops_gate(
    clean_quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """super-fr#2254: the failed re-read said nothing about a plan, and `fr ops gate` cannot
    pass a planless fix."""
    _delivered(clean_quiet)
    before = _collect(clean_quiet)
    monkeypatch.setattr(Checkout, "reach_failure", lambda *a: "could not resolve host")
    held = _queue(_collect(clean_quiet, previous=before)).readiness["a"]
    assert not held.admits and "ops gate" not in held.reason, held
    assert "read again" in held.reason


def test_a_carried_proof_whose_run_names_a_plan_now_claims_no_op(
    clean_quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r12: the plan read now has no pre-merge op, so the hold never names one."""
    _delivered(clean_quiet)
    before = _collect(clean_quiet)
    real = read_cursor

    def planned(*args: Any, **kwargs: Any) -> Any:
        got = real(*args, **kwargs)
        plan = {"pre_ops": False, "pre_ops_unread": None, "planless_debug": None}
        return got._replace(position=got.position.model_copy(update=plan))

    monkeypatch.setattr(f"{__name__}.read_cursor", planned)
    held = _queue(_collect(clean_quiet, previous=before)).readiness["a"]
    assert not held.admits and "pre-merge op" not in held.reason, held
    assert "names a plan" in held.reason and "ops gate" not in held.reason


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


@pytest.mark.parametrize(
    "text", [b"workflow: fr-debugging\nschema: 1\nunit: run\nsteps: []\n", b"workflow: \xff\n"]
)
def test_a_same_named_workflow_override_is_not_the_shipped_debug_shape(
    clean_quiet: CleanProduct, text: bytes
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
    override.write_bytes(text)  # one that is no UTF-8 is an override too (super-fr#2254)
    git(product.root, "add", ".fr")
    git(product.root, "commit", "-qm", "override")
    git(product.root, "push", "-q", "origin", "HEAD:fr-config")
    git(product.root, "checkout", "-q", product.home)
    assert not _queue(_collect(product)).readiness["a"].admits
