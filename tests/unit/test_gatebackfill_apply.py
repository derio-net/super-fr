"""P2.T2/T3: `apply_plan` against `FakeGhClient` (spec 2026-11-01-gate-backfill §F, §G).
R6-R10 and R15. Names are fictional."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.gatebackfill import trackers as t
from fr.gatebackfill.apply import ApplyRefusedError, ApplyReport, apply_plan
from fr.gatebackfill.model import PlanEntry, PlanFile, PrHit
from fr.ghclient import UnsupportedForgeOperation

from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.gatebackfill_fixtures import REPO, STRANGER

KEY = "plan:2026-04-02-fleet#p3"
MUTATIONS = {
    "ensure_labels", "edit_pr_labels", "edit_issue_labels", "create_issue", "comment_issue",
    "edit_issue_body", "close_issue", "edit_issue_state", "comment_pr", "edit_issue",
}  # fmt: skip


def entry(
    key: str = KEY, *, gate: str | None = "ops-post", pr: int = 41, decision: str = "owed",
    walk_only: bool = False, issue: int | None = None,
) -> PlanEntry:  # fmt: skip
    return PlanEntry(
        key=key, title="fleet: phase 3", gate=gate, computed_gate=gate,
        pr=PrHit(number=pr, basis="commit"), decision=decision, default_decision="owed",
        walk_only=walk_only, issue=issue,
    )  # fmt: skip


def client(*prs: int) -> FakeGhClient:
    c = FakeGhClient()
    for n in prs or (41,):
        c.add_pr(REPO, n, state="MERGED", head_ref=f"feat/{n}")
    return c


def run(
    c: FakeGhClient, *entries: PlanEntry, fresh: list[PlanEntry] | None = None,
    tracking: str = "github", tmp: Path = Path("/nonexistent"), comments: bool = True,
) -> ApplyReport:  # fmt: skip
    plan = PlanFile(repo=REPO, entries=list(entries))
    return apply_plan(tmp, plan, fresh if fresh is not None else list(entries), c,
                      repo=REPO, issues=tracking != "none", comments=comments)  # fmt: skip


def names(c: FakeGhClient) -> list[str]:
    return [n for n, _ in c.calls if n in MUTATIONS]


def tracker(c: FakeGhClient, n: int, body: str, labels: set[str] | None = None) -> None:
    c.add_issue(REPO, n, labels=labels or {"fr:owed"}, body=body)


# --- T2.S1: the owed path -------------------------------------------------------------------


def test_owed_entry_labels_its_pr_and_files_one_tracker_with_labels_ensured_lazily() -> None:
    c = client()
    rep = run(c, entry())
    assert names(c) == ["ensure_labels", "edit_pr_labels", "ensure_labels", "create_issue"]
    ensured = [[x.name for x in kw["labels"]] for n, kw in c.calls if n == "ensure_labels"]
    assert ensured == [["gate:ops-post"], ["fr:owed"]]
    assert c.pr_labels[(REPO, 41)] == {"gate:ops-post"}
    body = c.issues[(REPO, 1)].body
    assert t.fr_gate_marker(body) == ("ops-post", 41) and rep.failed == 0


def test_a_pr_already_holding_the_gate_gets_no_label_write() -> None:
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 5, t.tracker_body(KEY, "x", "ops-post", 41))
    run(c, entry())
    assert names(c) == []


# --- gh#1322: a PR whose gate already passed is tracked only, never re-gated ----------------


def passed(c: FakeGhClient, gate: str, pr: int = 41) -> None:
    """*gate* passed on *pr* as fr passes it: its label and fr's gate-pass comment (R7)."""
    from fr.verification.labels import gate_pass_comment

    c.prs[(REPO, pr)]["labels"] = [f"gate:{gate}-passed"]
    c.issue_comments.setdefault((REPO, pr), []).append(
        {"author": c.trust_adder, "association": "MEMBER", "body": gate_pass_comment(gate, "x")}
    )


@pytest.mark.parametrize("gate", ["tester", "ops-post"])
def test_gh1322_a_passed_gate_is_never_re_added_and_the_item_is_still_tracked(gate: str) -> None:
    c = client()
    passed(c, gate)
    rep = run(c, entry(gate=gate))
    assert "edit_pr_labels" not in names(c)
    assert c.pr_labels.get((REPO, 41), set()) == set()
    assert names(c) == ["ensure_labels", "create_issue"]
    issue = c.issues[(REPO, 1)]
    assert issue.labels == {"fr:owed"}
    assert issue.body == t.passed_tracker_body(
        KEY, "fleet: phase 3", gate, 41, repo_root=Path("/nonexistent")
    )
    assert t.fr_gate_marker(issue.body) is None  # never a held tracker: §H must not close it
    assert t.fr_passed_marker(issue.body) == (gate, 41)
    assert "fr gate pass" not in issue.body
    line = rep.lines()[0]
    assert f"gate:{gate} already passed on PR #{41}; tracked only" in line
    assert "filed tracker example-org/widgets#1" in line
    assert rep.failed == 0 and rep.writes == 1


def test_a_pass_label_that_does_not_count_is_tracked_as_a_held_gate() -> None:
    """only-operator-approves R8: the label with no comment by fr passes nothing."""
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:tester-passed"]
    rep = run(c, entry(gate="tester"))
    assert "edit_pr_labels" not in names(c)  # its pass puts the hold back, not the backfill
    assert t.fr_gate_marker(c.issues[(REPO, 1)].body) is not None
    line = rep.lines()[0]
    assert "does not count" in line and "already passed" not in line


def test_a_pass_label_whose_count_cannot_be_read_fails_the_entry_before_any_write() -> None:
    c = client()
    passed(c, "tester")

    def down(repo: str, number: int) -> list[dict[str, Any]]:
        raise FakeGhError("HTTP 502")

    c.list_issue_comments = down  # type: ignore[method-assign]
    rep = run(c, entry(gate="tester"))
    assert rep.failed == 1 and "HTTP 502" in "\n".join(rep.lines()) and names(c) == []


@pytest.mark.parametrize("gate", ["tester", "ops-post"])
def test_gh1322_a_re_run_on_a_passed_gate_writes_nothing(gate: str) -> None:
    c = client()
    passed(c, gate)
    run(c, entry(gate=gate, walk_only=True))
    before = c.attempted_mutations
    rep = run(c, entry(gate=gate, walk_only=True))
    assert c.attempted_mutations == before and rep.writes == 0
    assert "tracked only" in rep.lines()[0]


def test_gh1322_a_held_tracker_whose_gate_since_passed_becomes_tracked_only() -> None:
    c = client()
    passed(c, "tester")
    tracker(c, 5, t.tracker_body(KEY, "x", "tester", 41))
    run(c, entry(gate="tester"))
    body = c.issues[(REPO, 5)].body
    assert t.fr_gate_marker(body) is None and t.fr_passed_marker(body) == ("tester", 41)
    assert "create_issue" not in names(c) and "edit_pr_labels" not in names(c)


def test_gh1322_adopting_on_a_passed_gate_comments_tracked_only_once() -> None:
    c = client()
    passed(c, "tester")
    foreign(c, 8)
    e = entry(gate="tester", decision=f"adopt {REPO}#8")
    run(c, e)
    assert "edit_pr_labels" not in names(c)
    [comment] = c.issue_comments[(REPO, 8)]
    assert t.fr_adopt_marker(comment["body"]) is None  # §H's step 3 must not list it
    assert t.fr_adopt_passed_marker(comment["body"]) == (KEY, "tester", 41)
    assert c.issues[(REPO, 8)].labels == {"fr:owed"}
    before = c.attempted_mutations
    run(c, e)
    assert c.attempted_mutations == before


@pytest.mark.parametrize("gate", ["tester", "ops-post"])
def test_gh1322_passing_the_gate_again_does_not_close_a_tracked_only_tracker(gate: str) -> None:
    from fr.verification.labels import close_gate_trackers

    from tests.unit.gatebackfill_fixtures import ME

    c = client()
    c.comment_author = ME
    passed(c, gate)
    foreign(c, 8)
    run(c, entry(gate=gate), entry("plan:2026-06-01-a#p2", gate=gate, decision=f"adopt {REPO}#8"))
    assert (REPO, 1) in c.issues
    rep = close_gate_trackers(c, REPO, 41, gate, "retry", root=Path("/nonexistent"))
    assert rep.closed == [] and rep.adopt_commands == [] and rep.errors == []
    assert "close_issue" not in names(c)


@pytest.mark.parametrize(("other", "gate"), [("ops-post", "tester"), ("tester", "ops-post")])
def test_gh1322_another_gate_passed_still_gates_this_one(other: str, gate: str) -> None:
    """The operator's decision on PR #1228 (journal pr1228-other-gate): only THIS gate's
    `-passed` label makes an entry tracked only; another gate's pass does not."""
    c = client()
    passed(c, other)
    rep = run(c, entry(gate=gate))
    assert c.pr_labels[(REPO, 41)] == {f"gate:{gate}"}  # added; the other pass is untouched
    body = c.issues[(REPO, 1)].body
    assert t.fr_gate_marker(body) == (gate, 41) and t.fr_passed_marker(body) is None
    assert "tracked only" not in rep.lines()[0]


@pytest.mark.parametrize("gate", ["tester", "ops-post"])
def test_gh1322_both_labels_present_is_tracked_only_with_no_label_write(gate: str) -> None:
    c = client()
    passed(c, gate)
    c.prs[(REPO, 41)]["labels"] = [f"gate:{gate}", f"gate:{gate}-passed"]
    rep = run(c, entry(gate=gate))
    assert "edit_pr_labels" not in names(c)
    assert t.fr_passed_marker(c.issues[(REPO, 1)].body) == (gate, 41)
    assert "tracked only" in rep.lines()[0]


@pytest.mark.parametrize("gate", ["tester", "ops-post"])
def test_gh1322_passed_removed_later_rewrites_to_held(gate: str) -> None:
    c = client()
    passed(c, gate)
    run(c, entry(gate=gate))
    c.prs[(REPO, 41)]["labels"] = []  # the operator took the pass back
    before = names(c)
    rep = run(c, entry(gate=gate))
    assert c.pr_labels[(REPO, 41)] == {f"gate:{gate}"}
    body = c.issues[(REPO, 1)].body
    assert t.fr_gate_marker(body) == (gate, 41) and t.fr_passed_marker(body) is None
    assert "rewrote tracker example-org/widgets#1" in rep.lines()[0]
    assert "create_issue" not in names(c)[len(before) :]  # reused, not refiled


def test_tracked_only_texts_say_what_closes_them() -> None:
    """R13: fr closes its own tracker once the key is discharged; an adopted issue stays yours."""
    root = Path("/nonexistent")
    body = t.passed_tracker_body(KEY, "x", "tester", 41, repo_root=root)
    comment = t.adopt_passed_comment(KEY, "tester", 41, repo_root=root)
    last = {
        which: [ln for ln in text.splitlines() if ln and not ln.startswith("<!--")][-1]
        for which, text in (("body", body), ("comment", comment))
    }
    assert "the next gate backfill" in last["body"] and "closes this issue" in last["body"]
    assert "never closes this issue" in last["comment"]
    assert "Then close this issue." not in body + comment
    # the markers are still where their readers look: passed second-to-last, owed last
    assert t.fr_passed_marker(body) == ("tester", 41)
    assert body.splitlines()[-1] == f"<!-- fr-owed:{KEY} -->"
    assert t.fr_adopt_passed_marker(comment) == (KEY, "tester", 41)


def _without_close_line(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if "gate backfill" not in ln)


def test_gh1322_a_tracked_only_text_from_before_the_close_line_is_not_rewritten() -> None:
    from tests.unit.gatebackfill_fixtures import ME

    c = client()
    c.comment_author = ME
    passed(c, "tester")
    foreign(c, 8)
    entries = (entry(gate="tester"), entry("plan:2026-06-01-a#p2", gate="tester",
                                           decision=f"adopt {REPO}#8"))  # fmt: skip
    run(c, *entries)
    # age both texts back to the #1324 form, which had no close line
    issue = c.issues[(REPO, 1)]
    issue.body = _without_close_line(issue.body)
    [comment] = c.issue_comments[(REPO, 8)]
    comment["body"] = _without_close_line(comment["body"])
    assert "gate backfill" not in issue.body + comment["body"]
    before = c.attempted_mutations
    run(c, *entries)
    assert c.attempted_mutations == before  # matched by marker: no rewrite, no second comment


def test_gh1322_a_mismatched_tracked_only_tracker_is_named_in_its_passed_form() -> None:
    c = client()
    tracker(c, 5, t.passed_tracker_body(KEY, "x", "ops-post", 41, repo_root=Path("/nonexistent")))
    rep = run(c, entry(gate="tester"))
    why = rep.results[0].skipped or ""
    assert "names gate:ops-post-passed pr:41 (tracked only), not gate:tester pr:41" in why
    assert c.attempted_mutations == 0


def test_a_walk_only_tracker_is_filed_with_awaiting_live() -> None:
    c = client()
    run(c, entry(gate="tester", walk_only=True))
    assert c.issues[(REPO, 1)].labels == {"fr:owed", "fr:awaiting-live"}


def test_a_reused_tracker_gains_awaiting_live_and_is_not_refiled() -> None:
    c = client()
    tracker(c, 5, t.tracker_body(KEY, "x", "tester", 41))
    run(c, entry(gate="tester", walk_only=True))
    assert c.issues[(REPO, 5)].labels == {"fr:owed", "fr:awaiting-live"}
    assert "create_issue" not in names(c)


def test_a_closed_issue_is_linked_once_and_never_reopened() -> None:
    c = client()
    c.add_issue(REPO, 9, state="CLOSED")
    e = entry("issue:example-org/widgets#9", issue=9)
    run(c, e)
    comments = [kw for n, kw in c.calls if n == "comment_issue"]
    assert len(comments) == 1 and comments[0]["number"] == 9
    assert comments[0]["body"].splitlines()[-1] == (
        "<!-- fr-gate-link:issue:example-org/widgets#9 tracker:example-org/widgets#1 -->"
    )
    assert "edit_issue_state" not in names(c)
    before = c.attempted_mutations
    run(c, e)
    assert c.attempted_mutations == before


def test_a_marker_less_owned_tracker_is_rewritten_and_another_prs_is_skipped() -> None:
    c = client(41, 42)
    tracker(c, 5, "old body\n\n<!-- fr-owed:plan:2026-04-02-fleet#p3 -->")
    run(c, entry())
    assert c.issues[(REPO, 5)].body == t.tracker_body(KEY, "fleet: phase 3", "ops-post", 41)
    fresh = client(41, 42)
    other = "plan:2026-05-01-other#p1"
    tracker(fresh, 6, t.tracker_body(other, "x", "ops-post", 42))
    rep = run(fresh, entry(other, pr=41))
    why = rep.results[0].skipped or ""
    assert "names gate:ops-post pr:42" in why and "not gate:ops-post pr:41" in why
    assert "fix the plan entry's gate" in why and "close the tracker" not in why
    assert fresh.attempted_mutations == 0


def test_tracking_none_writes_only_the_pr_label() -> None:
    c = client()
    run(c, entry(walk_only=True), tracking="none")
    assert names(c) == ["ensure_labels", "edit_pr_labels"]
    assert "list_issues" not in [n for n, _ in c.calls]


@pytest.mark.parametrize("decision", ["review", "tick", "na", "park"])
def test_other_decisions_write_nothing(decision: str) -> None:
    c = client()
    rep = run(c, entry(decision=decision))
    assert names(c) == [] and rep.results == []


def test_an_entry_without_a_gate_writes_nothing() -> None:
    c = client()
    rep = run(c, entry(gate=None))
    assert names(c) == [] and "no gate" in (rep.results[0].skipped or "")


def test_a_forge_error_is_recorded_and_the_rest_proceed() -> None:
    c = client(41, 42)
    c.fail_on_mutation = 0
    rep = run(c, entry(), entry("plan:2026-05-01-other#p1", pr=42))
    assert rep.failed == 1 and rep.results[1].error is None and rep.results[0].error
    assert (REPO, 1) in c.issues


def test_an_unsupported_operation_is_recorded_per_entry() -> None:
    class NoLabels(FakeGhClient):
        def edit_pr_labels(self, *a: Any, **k: Any) -> None:
            raise UnsupportedForgeOperation("edit_pr_labels", "gitea")

    c = NoLabels()
    c.add_pr(REPO, 41, state="MERGED")
    rep = run(c, entry())
    assert rep.failed == 1 and "not supported" in (rep.results[0].error or "")


def test_a_second_apply_makes_no_write() -> None:
    c = client(41, 42, 43)
    c.add_issue(REPO, 9, state="CLOSED")
    c.add_issue(REPO, 8, labels=set())
    c.issue_authors[(REPO, 8)] = STRANGER
    es = [
        entry(),
        entry("plan:2026-05-01-w#p1", gate="tester", pr=42, walk_only=True),
        entry("issue:example-org/widgets#9", pr=43, issue=9),
        entry("plan:2026-06-01-a#p2", pr=41, decision=f"adopt {REPO}#8"),
    ]
    run(c, *es)
    assert c.attempted_mutations > 0
    before = c.attempted_mutations
    rep = run(c, *es)
    assert c.attempted_mutations == before and rep.writes == 0


# --- T2.S2: R15 -----------------------------------------------------------------------------


def test_no_plan_file_refuses_before_any_write() -> None:
    c = client()
    with pytest.raises(ApplyRefusedError):
        apply_plan(Path("/x"), None, [entry()], c, repo=REPO, issues=True)
    assert c.attempted_mutations == 0


def test_a_plan_for_another_repo_refuses() -> None:
    c = client()
    plan = PlanFile(repo="example-org/gadgets", entries=[entry()])
    with pytest.raises(ApplyRefusedError, match="gadgets"):
        apply_plan(Path("/x"), plan, [entry()], c, repo=REPO, issues=True)
    assert c.attempted_mutations == 0


def test_an_entry_whose_pr_or_gate_re_resolves_differently_is_skipped() -> None:
    c = client(41, 42)
    rep = run(c, entry(), fresh=[entry(pr=42)])
    assert "re-resolves to #42" in (rep.results[0].skipped or "")
    rep = run(c, entry(), fresh=[entry(gate="tester")])
    assert "gate re-resolves" in (rep.results[0].skipped or "")
    assert c.attempted_mutations == 0


def test_an_operator_set_gate_applies_while_the_computed_one_still_matches() -> None:
    c = client()
    e = entry(gate="tester").model_copy(update={"computed_gate": "ops-post"})
    run(c, e, fresh=[entry(gate="ops-post")])
    assert c.pr_labels[(REPO, 41)] == {"gate:tester"}


def test_a_new_candidate_missing_from_the_plan_is_reported_not_applied() -> None:
    c = client()
    rep = run(c, entry(), fresh=[entry(), entry("plan:2026-07-01-new#p1")])
    assert any("plan:2026-07-01-new#p1" in ln and "not in the plan" in ln for ln in rep.lines())
    assert len([n for n in names(c) if n == "create_issue"]) == 1


def test_a_plan_entry_no_longer_a_candidate_is_skipped() -> None:
    c = client()
    rep = run(c, entry(), fresh=[])
    assert "no longer owed" in (rep.results[0].skipped or "") and c.attempted_mutations == 0


# --- T3.S1: adopt, foreign issues, duplicates -----------------------------------------------


def foreign(
    c: FakeGhClient, n: int, body: str = "please do it", labels: set[str] | None = None
) -> None:
    c.add_issue(REPO, n, body=body, labels=labels or set())
    c.issue_authors[(REPO, n)] = STRANGER


def kinds(c: FakeGhClient) -> list[str]:
    return [n for n, _ in c.calls if n in MUTATIONS]


def test_adopt_comments_and_labels_a_foreign_issue_and_never_edits_or_closes_it() -> None:
    c = client()
    foreign(c, 8)
    run(c, entry(decision=f"adopt {REPO}#8", walk_only=True))
    assert c.issues[(REPO, 8)].labels == {"fr:owed", "fr:awaiting-live"}
    assert c.issues[(REPO, 8)].body == "please do it"
    assert "edit_issue_body" not in kinds(c) and "close_issue" not in kinds(c)
    body = c.issue_comments[(REPO, 8)][0]["body"]
    assert t.fr_adopt_marker(body) == (KEY, "ops-post", 41)
    n = c.attempted_mutations
    run(c, entry(decision=f"adopt {REPO}#8", walk_only=True))
    assert c.attempted_mutations == n


def test_duplicate_parent_blocks_adoption_before_any_write() -> None:
    from fr.issue_relations import QualifiedIssue

    c = client()
    foreign(c, 8)
    tracker(c, 5, t.tracker_body(KEY, "x", "ops-post", 41))
    c.add_issue(REPO, 1191, parent=QualifiedIssue(REPO, 5))
    run(c, entry(decision=f"adopt {REPO}#8"))
    assert not kinds(c)


def test_adopting_closes_the_fr_owned_duplicate() -> None:
    c = client()
    foreign(c, 8)
    tracker(c, 5, t.tracker_body(KEY, "x", "ops-post", 41))
    run(c, entry(decision=f"adopt {REPO}#8"))
    assert c.issues[(REPO, 5)].state == "CLOSED"
    closing = [kw for n, kw in c.calls if n == "close_issue"][0]
    assert closing["comment"] == f"Duplicate of {REPO}#8; tracking moved there."
    assert not [kw for n, kw in c.calls if n == "close_issue" and kw["number"] == 8]


@pytest.mark.parametrize(
    ("ref", "why"),
    [
        ("example-org/other#8", "not in example-org/widgets"),
        (f"{REPO}#99", "does not exist"),
        (f"{REPO}#7", "is closed"),
        (f"{REPO}#5", "fr-owned tracker"),
    ],
)
def test_an_unusable_adopt_target_is_skipped_with_its_reason(ref: str, why: str) -> None:
    c = client()
    c.add_issue(REPO, 7, state="CLOSED")
    tracker(c, 5, t.tracker_body("plan:2026-01-01-z#p1", "x", "ops-post", 41))
    rep = run(c, entry(decision=f"adopt {ref}"))
    assert why in (rep.results[0].skipped or "")
    assert c.attempted_mutations == 0


def test_an_issue_whose_marker_someone_else_wrote_is_never_reused() -> None:
    c = client()
    foreign(c, 8, body="text\n\n<!-- fr-owed:plan:2026-04-02-fleet#p3 -->", labels={"fr:owed"})
    run(c, entry())
    assert c.issues[(REPO, 8)].body.startswith("text") and (REPO, 1) in c.issues
    assert not [kw for n, kw in c.calls if n in ("edit_issue_body", "close_issue")]


# --- the review fixes (p2-r2 .. r8) --------------------------------------------------------


def test_p2_r2_a_bare_owed_on_an_open_issue_key_writes_nothing_and_says_how_to_adopt() -> None:
    c = client()
    foreign(c, 8)
    e = entry(f"issue:{REPO}#8", issue=8)
    rep = run(c, e)
    assert c.attempted_mutations == 0 and rep.writes == 0
    assert "adopt it (decision: adopt" in (rep.results[0].skipped or "")
    assert "give the manifest entry an issue:" in (rep.results[0].skipped or "")


def test_p2_r2_notes_are_not_writes() -> None:
    from fr.gatebackfill.apply import EntryResult

    rep = ApplyReport(results=[EntryResult("k", actions=["a"], notes=["n1", "n2"])])
    assert rep.writes == 1 and "n1" in rep.lines()[0]


@pytest.mark.parametrize("case", ["leaf", "parent", "failed"])
def test_passed_backfill_checks_the_key_before_suggesting_manual_closure(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.issue_relations import QualifiedIssue

    c = client()
    passed(c, "tester")
    foreign(c, 8)
    if case == "parent":
        c.add_issue(REPO, 9, parent=QualifiedIssue(REPO, 8))
    elif case == "failed":

        def unavailable(*_args: object) -> None:
            raise FakeGhError("HTTP 403")

        monkeypatch.setattr(c, "list_sub_issues", unavailable)
    e = entry(f"issue:{REPO}#8", gate="tester", issue=8, decision=f"adopt {REPO}#8")
    result = run(c, e)
    assert result.failed == 0
    [message] = c.issue_comments[REPO, 8]
    assert f"Refs {REPO}#8" in message["body"] and f"close {REPO}#8" not in message["body"]
    out = "\n".join(result.lines())
    assert (f"close {REPO}#8 by hand" in out) == (case == "leaf")
    assert (f"Refs {REPO}#8" in out) == (case != "leaf")
    if case != "leaf":
        reason = "access denied" if case == "failed" else f"{REPO}#9"
        assert reason in out and reason not in message["body"]
    assert "close_issue" not in names(c)


def test_p2_r2_adopting_the_open_issue_key_is_the_idempotent_route() -> None:
    c = client()
    foreign(c, 8)
    e = entry(f"issue:{REPO}#8", issue=8, decision=f"adopt {REPO}#8")
    run(c, e)
    assert c.attempted_mutations > 0
    before = c.attempted_mutations
    assert run(c, e).writes == 0 and c.attempted_mutations == before


def test_p2_r4_only_a_not_found_reads_as_does_not_exist() -> None:
    class Flaky(FakeGhClient):
        def view_issue(self, repo: str, number: int) -> dict[str, Any]:
            raise FakeGhError("HTTP 500: server error")

    c = Flaky()
    c.add_pr(REPO, 41, state="MERGED")
    rep = run(c, entry(decision=f"adopt {REPO}#99"))
    assert rep.failed == 1 and "500" in (rep.results[0].error or "")
    assert rep.results[0].skipped is None


def test_p2_r5_every_fr_owned_duplicate_is_closed_in_one_run() -> None:
    c = client()
    foreign(c, 8)
    tracker(c, 5, t.tracker_body(KEY, "x", "ops-post", 41))
    tracker(c, 6, t.tracker_body(KEY, "x", "ops-post", 41))
    run(c, entry(decision=f"adopt {REPO}#8"))
    assert c.issues[(REPO, 5)].state == "CLOSED" and c.issues[(REPO, 6)].state == "CLOSED"
    before = c.attempted_mutations
    assert run(c, entry(decision=f"adopt {REPO}#8")).writes == 0
    assert c.attempted_mutations == before


def test_p2_r7_a_foreign_comment_with_a_valid_adopt_marker_is_not_trusted() -> None:
    c = client()
    foreign(c, 8)
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment(KEY, "ops-post", 41), "author": STRANGER}
    ]
    run(c, entry(decision=f"adopt {REPO}#8"))
    mine = [kw for n, kw in c.calls if n == "comment_issue"]
    assert len(mine) == 1 and t.fr_adopt_marker(mine[0]["body"]) == (KEY, "ops-post", 41)


def test_p2_r7_the_same_holds_for_an_open_issue_key_adopted() -> None:
    c = client()
    foreign(c, 8)
    ikey = f"issue:{REPO}#8"
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment(ikey, "ops-post", 41), "author": STRANGER}
    ]
    run(c, entry(ikey, issue=8, decision=f"adopt {REPO}#8"))
    assert len([1 for n, _ in c.calls if n == "comment_issue"]) == 1


def test_p2_r8_the_cursors_are_read_once_per_apply(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import fr.run.cursors as cursors

    calls: list[Path] = []

    def counting(root: Path) -> list[Path]:
        calls.append(root)
        return []

    monkeypatch.setattr(cursors, "all_cursors", counting)
    c = client(41, 42, 43)
    run(
        c, entry(), entry("plan:2026-05-01-w#p1", pr=42), entry("plan:2026-06-01-a#p2", pr=43),
        tmp=tmp_path,
    )  # fmt: skip
    assert len(calls) == 1


def test_r9_comments_off_adopts_links_and_dedupes_without_a_single_comment() -> None:
    """spec 2026-11-04-repo-feature-settings R9: under `forge.comments: off` the backfill
    still labels and files, but writes no comment anywhere — each skip is noted."""
    c = client()
    foreign(c, 8)
    tracker(c, 5, t.tracker_body(KEY, "x", "ops-post", 41))
    report = run(c, entry(decision=f"adopt {REPO}#8"), comments=False)
    c.add_issue(REPO, 9, state="CLOSED")
    linked = run(c, entry("issue:example-org/widgets#9", issue=9), comments=False)
    assert "comment_issue" not in kinds(c) and "close_issue" not in kinds(c)
    assert c.issues[(REPO, 8)].labels >= {"fr:owed"}
    notes = [n for r in (*report.results, *linked.results) for n in r.notes]
    assert any("forge.comments: off" in n and "adopted" in n for n in notes), notes
    assert any("duplicate" in n for n in notes) and any("not linked" in n for n in notes)


# --- 2026-12-batch-forge-writes R7: another pr_authors login's trackers and comments ---

OTHER = "fr-two"


def run2(c: FakeGhClient, *entries: PlanEntry, authors: frozenset[str]) -> ApplyReport:
    plan = PlanFile(repo=REPO, entries=list(entries))
    return apply_plan(Path("/nonexistent"), plan, list(entries), c, repo=REPO, issues=True,
                      authors=authors)  # fmt: skip


@pytest.mark.parametrize(("author", "reused"), [(OTHER, True), (STRANGER, False)])
def test_a_tracker_by_another_pr_authors_login_is_reused_never_filed_twice(
    author: str, reused: bool
) -> None:
    c = client()
    tracker(c, 5, t.tracker_body(KEY, "fleet: phase 3", "ops-post", 41))
    c.issue_authors[(REPO, 5)] = author
    run2(c, entry(), authors=frozenset({OTHER}))
    assert ("create_issue" in names(c)) is not reused


@pytest.mark.parametrize(("author", "posted"), [(OTHER, 0), (STRANGER, 1)])
def test_an_adopt_comment_by_another_pr_authors_login_is_not_posted_twice(
    author: str, posted: int
) -> None:
    c = client()
    foreign(c, 8)
    c.issue_comments[(REPO, 8)] = [{"body": t.adopt_comment(KEY, "ops-post", 41), "author": author}]
    run2(c, entry(decision=f"adopt {REPO}#8"), authors=frozenset({OTHER}))
    assert len([1 for n, _ in c.calls if n == "comment_issue"]) == posted


def _filed_elsewhere(held: bool) -> str:
    from fr.archive_followups import owed_marker

    if held:
        return t.tracker_body(KEY, "x", "ops-post", 41)
    return f"Owed: x\n\n{owed_marker(KEY)}"


@pytest.mark.parametrize("held", [True, False])
@pytest.mark.parametrize("decision", [f"adopt {REPO}#8", "owed"])
def test_an_issue_adopted_before_its_author_was_listed_is_never_rewritten(
    decision: str, held: bool
) -> None:
    """p1-r14: with no earlier plan file the entry is a plain `owed`; the adopted issue still
    tracks it, so nothing is filed, rewritten or closed."""
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 8, _filed_elsewhere(held))
    c.issue_authors[(REPO, 8)] = OTHER
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment(KEY, "ops-post", 41), "author": c.comment_author}
    ]
    rep = run2(c, entry(decision=decision), authors=frozenset({OTHER}))
    assert names(c) == [] and rep.failed == 0


@pytest.mark.parametrize("held", [True, False])
def test_an_issue_adopted_for_another_key_still_tracks_its_own(held: bool) -> None:
    """p1-r15: no second tracker is filed for the key in its body; that key is adopted too,
    once."""
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 8, _filed_elsewhere(held))
    c.issue_authors[(REPO, 8)] = OTHER
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment("row:r-one", "tester", 99), "author": c.comment_author}
    ]
    run2(c, entry(), authors=frozenset({OTHER}))
    assert names(c) == ["comment_issue"]
    assert t.fr_adopt_marker(c.issue_comments[(REPO, 8)][-1]["body"]) == (KEY, "ops-post", 41)
    run2(c, entry(), authors=frozenset({OTHER}))
    assert names(c) == ["comment_issue"]


@pytest.mark.parametrize(("pr", "skipped"), [(41, False), (77, True)])
def test_an_owed_entry_reuses_fr_s_own_tracker_beside_an_adopted_one(
    pr: int, skipped: bool
) -> None:
    """p1-r16: `owed` never closes fr's own tracker in favour of the adopted issue, and a
    tracker that names another PR still skips the entry."""
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 5, t.tracker_body(KEY, "x", "ops-post", pr))
    tracker(c, 8, _filed_elsewhere(True))
    c.issue_authors[(REPO, 8)] = OTHER
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment(KEY, "ops-post", 41), "author": c.comment_author}
    ]
    rep = run2(c, entry(), authors=frozenset({OTHER}))
    assert names(c) == []
    assert ("fix the plan entry's gate" in rep.lines()[0]) is skipped, rep.lines()


def test_adopting_an_issue_closes_no_adopted_one_as_its_duplicate() -> None:
    c = client()
    foreign(c, 9)
    tracker(c, 8, _filed_elsewhere(True))
    c.issue_authors[(REPO, 8)] = OTHER
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment(KEY, "ops-post", 41), "author": c.comment_author}
    ]
    run2(c, entry(decision=f"adopt {REPO}#9"), authors=frozenset({OTHER}))
    assert "close_issue" not in names(c)


@pytest.mark.parametrize("held", [True, False])
@pytest.mark.parametrize("adopted", [True, False])
def test_an_adopt_decision_from_before_its_author_was_listed_still_applies(
    adopted: bool, held: bool
) -> None:
    """p1-r13: the plan file keeps `adopt o/r#8`; the issue is fr's own now, and an adoption
    already on it is no reason to skip the entry. Without one it is an fr-owned tracker."""
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 8, _filed_elsewhere(held))
    c.issue_authors[(REPO, 8)] = OTHER
    text = t.adopt_comment(KEY, "ops-post", 41) if adopted else "hello"
    c.issue_comments[(REPO, 8)] = [{"body": text, "author": c.comment_author}]
    rep = run2(c, entry(decision=f"adopt {REPO}#8"), authors=frozenset({OTHER}))
    assert names(c) == []
    assert ("is an fr-owned tracker" in rep.lines()[0]) is not adopted, rep.lines()


def test_an_owed_entry_whose_tracker_s_comments_fail_writes_nothing() -> None:
    """Read as "no comments", the body of an issue that may be adopted would be rewritten."""
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 8, _filed_elsewhere(False))
    c.issue_authors[(REPO, 8)] = OTHER

    def down(repo: str, number: int) -> list[dict[str, Any]]:
        raise FakeGhError("HTTP 502: bad gateway")

    c.list_issue_comments = down  # type: ignore[method-assign]
    rep = run2(c, entry(), authors=frozenset({OTHER}))
    assert names(c) == [] and rep.failed == 1
    assert "502" in "\n".join(rep.lines())


def test_an_adopt_decision_for_the_comment_s_key_still_applies() -> None:
    """l-tests-r6: the body holds another key than the one the plan adopts the issue for."""
    other = "row:r-one"
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 8, _filed_elsewhere(True))
    c.issue_authors[(REPO, 8)] = OTHER
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment(other, "ops-post", 41), "author": c.comment_author}
    ]
    rep = run2(c, entry(other, decision=f"adopt {REPO}#8"), authors=frozenset({OTHER}))
    assert names(c) == [] and rep.failed == 0
    assert "is an fr-owned tracker" not in rep.lines()[0], rep.lines()


def test_an_adopt_decision_for_the_body_s_key_applies_beside_another_adoption() -> None:
    """The body names KEY and no gate, the comment adopts another key: KEY is adopted too."""
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 8, _filed_elsewhere(False))
    c.issue_authors[(REPO, 8)] = OTHER
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment("row:r-one", "tester", 99), "author": c.comment_author}
    ]
    run2(c, entry(decision=f"adopt {REPO}#8"), authors=frozenset({OTHER}))
    assert names(c) == ["comment_issue"]
    assert t.fr_adopt_marker(c.issue_comments[(REPO, 8)][-1]["body"]) == (KEY, "ops-post", 41)


def test_an_adopt_decision_for_a_key_the_issue_does_not_hold_is_refused() -> None:
    c = client()
    c.prs[(REPO, 41)]["labels"] = ["gate:ops-post"]
    tracker(c, 8, _filed_elsewhere(True))
    c.issue_authors[(REPO, 8)] = OTHER
    c.issue_comments[(REPO, 8)] = [
        {"body": t.adopt_comment("row:r-one", "ops-post", 41), "author": c.comment_author}
    ]
    e = entry("row:r-two", decision=f"adopt {REPO}#8")
    rep = run2(c, e, authors=frozenset({OTHER}))
    assert names(c) == []
    assert "is an fr-owned tracker" in rep.lines()[0], rep.lines()


@pytest.mark.parametrize(("author", "posted"), [(OTHER, 0), (STRANGER, 1)])
def test_a_link_comment_by_another_pr_authors_login_is_not_posted_twice(
    author: str, posted: int
) -> None:
    c = client()
    c.add_issue(REPO, 9, state="CLOSED")
    ikey = f"issue:{REPO}#9"
    tracker(c, 5, t.tracker_body(ikey, "x", "ops-post", 41))
    c.issue_authors[(REPO, 5)] = OTHER
    c.issue_comments[(REPO, 9)] = [{"body": t.link_comment(ikey, f"{REPO}#5"), "author": author}]
    run2(c, entry(ikey, issue=9), authors=frozenset({OTHER}))
    assert len([1 for n, kw in c.calls if n == "comment_issue" and kw["number"] == 9]) == posted
