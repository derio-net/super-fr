"""Every reader of the gates holds a pass label that does not count (spec
2026-12-batch-only-operator-approves R8): a session swapped a PR's hold label for its pass
label, with no `fr:gate-pass` comment. Each reader is shown that PR, and the same PR with the
comment, where today's answer stays. `fr release status` and the train's release facts are
`test_release_status.py`'s and `test_release_facts.py`'s; the rule itself is
`test_ops_pre_pass.py`'s."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.triage.batch import dependency_state
from fr.triage.batch_drive import fact_ledger_unknown, fact_ledgers
from fr.triage.collect import _gated_prs, _ledger_reads
from fr.triage.gated_merged import PASSED_CUT, gated_reads
from fr.triage.lanes import lane_of
from fr.triage.model import Batch, Facts, PullRequest, Truncation

from tests.unit.gate_pass_table import ROWS, marker
from tests.unit.test_ops_pre_pass import PassClient
from tests.unit.triage_board_fixtures import REPO, dispatch, facts, issue, j, judgements, pr
from tests.unit.triage_board_fixtures import batch as mk_batch

WAITER = Batch.model_validate({"id": "waiter", "title": "w", "ids": ["widgets#99"]})
"""The batch whose `after` is asked about: it waives nothing (dependency_state's dependent)."""
WINDOW = "2026-10-01T00:00:00+00:00"


def _landed(labels: list[str] | None, counted: list[str] | None) -> tuple[Facts, Any]:
    """A batch whose merged PR carries *labels*, *counted* the passes collect counted."""
    p = pr(10, "feat/batch-a", state="MERGED", merged_at="2026-10-01T09:00:00Z", labels=labels,
           passes_counted=counted)  # fmt: skip
    f = facts([issue(1, state="closed", prs=[p])], schema=27)
    return f, judgements({"widgets#1": j(1)}, [mk_batch("a", [1], events=[dispatch("a")])])


# -- close-out, `after` and the board's lanes: one helper over what collect judged ------------


@pytest.mark.parametrize("held", [True, False])
def test_an_uncounted_pass_holds_the_close_out_and_the_board_lane(held: bool) -> None:
    labels = ["gate:tester", "gate:tester-passed"] if held else ["gate:tester-passed"]
    f, jd = _landed(labels, [])
    ledger = fact_ledgers(jd.batches, f, {"a": "merged"})["a"]
    assert "gate:tester" in ledger.labels and "gate:tester-passed" not in ledger.labels
    lane = lane_of(jd.batches[0], f)
    assert lane is not None and lane.lane == "needs-tester"
    f, jd = _landed(labels, ["gate:tester-passed"])  # with fr's comment: as today
    assert lane_of(jd.batches[0], f) is None
    assert "gate:tester-passed" in fact_ledgers(jd.batches, f, {"a": "merged"})["a"].labels


def test_a_pass_whose_count_was_not_read_is_unknown_never_passed() -> None:
    f, jd = _landed(["gate:tester-passed"], None)
    assert fact_ledgers(jd.batches, f, {"a": "merged"}) == {}
    assert fact_ledger_unknown(jd.batches, f, {"a": "merged"}) == {"a"}
    assert dependency_state(WAITER, "a", jd.batches, f) == "waiting"


def test_an_after_on_a_batch_with_an_uncounted_ops_post_pass_waits() -> None:
    f, jd = _landed(["gate:ops-post-passed"], [])
    assert dependency_state(WAITER, "a", jd.batches, f) == "waiting"
    f, jd = _landed(["gate:ops-post-passed"], ["gate:ops-post-passed"])
    assert dependency_state(WAITER, "a", jd.batches, f) == "satisfied"


# -- collect: what it reads, and how often ----------------------------------------------------


class LedgerForge:
    """`collect`'s forge for the gate ledger: each PR's labels, and who counts its passes."""

    def __init__(self, labels: dict[int, list[str]]) -> None:
        self.labels = labels
        self.vouched: list[int] = []

    def pr_labels(self, *, repo: str, number: int) -> list[str]:
        return self.labels[number]

    def vouched_passes(self, *, repo: str, number: int, labels: Any) -> list[str]:
        self.vouched.append(number)
        return []


def _merged_pr(number: int) -> PullRequest:
    return PullRequest.model_validate(
        pr(number, f"feat/b{number}", state="MERGED", created_at="2026-10-01T00:00:00Z")
    )


def _ledger(forge: LedgerForge) -> Any:
    from datetime import UTC, datetime

    since = datetime(2026, 9, 1, tzinfo=UTC)
    branches = [("widgets", "feat/b7", since), ("widgets", "feat/b8", since)]
    return _ledger_reads(forge, [_merged_pr(7), _merged_pr(8)], branches, [REPO], None,
                         {}, frozenset())  # type: ignore[arg-type]  # fmt: skip


def test_collect_counts_the_passes_of_a_batch_pr_and_reads_none_without_one() -> None:
    forge = LedgerForge({7: ["gate:tester-passed"], 8: ["gate:tester"]})
    got = _ledger(forge)
    assert forge.vouched == [7]  # #8 carries no pass label: no read
    assert got[(REPO, 7)].passes_counted == [] and got[(REPO, 7)].gate_labels() == ["gate:tester"]
    assert got[(REPO, 8)].passes_counted is None and got[(REPO, 8)].gate_labels() == ["gate:tester"]


def test_known_settled_labels_read_a_swapped_or_unjudged_pass_again() -> None:
    from fr.commands.triage_cmd import known_settled_labels

    def merged(number: int, counted: list[str] | None) -> dict[str, Any]:
        return pr(number, f"feat/b{number}", state="MERGED", labels=["gate:tester-passed"],
                  passes_counted=counted)  # fmt: skip

    prs = [merged(7, ["gate:tester-passed"]), merged(8, []), merged(9, None)]
    f = facts([issue(1, state="closed", prs=prs)])
    assert set(known_settled_labels(f)) == {(REPO, 7)}


class LabelForge:
    """`collect`'s gate-labelled merged PR lists, cut at *limit*: a hold label's as given, a
    pass label's newest update first, as the forge sorts it when asked (`by_update`)."""

    def __init__(self, by_label: dict[str, list[dict[str, Any]]]) -> None:
        self.by_label = by_label
        self.ordered: list[str] = []

    def vouched_passes(self, *, repo: str, number: int, labels: Any) -> list[str]:
        return []

    def list_label_names(self, *, repo: str, prefix: str) -> list[str]:
        return ["gate:tester", "gate:tester-passed", "gate:ops-post@prod-passed", "gate:ops-pre"]

    def list_merged_prs_by_label(
        self, *, repo: str, label: str, limit: int, by_update: bool = False
    ) -> list[dict[str, Any]]:
        records = self.by_label.get(label, [])
        if by_update:
            self.ordered.append(label)
            records = sorted(records, key=lambda r: r["updatedAt"], reverse=True)
        return records[:limit]


def _record(number: int, labels: list[str], created: str, updated: str = "") -> dict[str, Any]:
    return {"number": number, "title": "t", "state": "MERGED", "isDraft": False,
            "createdAt": created, "mergedAt": updated or created, "url": "", "headRefName": "",
            "closingIssuesReferences": [], "author": {"login": "op"},
            "isCrossRepository": False, "labels": [{"name": n} for n in labels],
            "updatedAt": updated or created}  # fmt: skip


def test_collect_lists_a_pr_by_its_pass_label_and_says_how_far_back_a_cut_list_reached() -> None:
    swapped = [_record(n, ["gate:tester-passed"], f"2026-10-0{n}T00:00:00Z") for n in (3, 2)]
    forge = LabelForge({"gate:tester-passed": swapped})
    warnings: list[Truncation] = []
    held, unread, passed, cut = _gated_prs(forge, REPO, 5, warnings, {})  # type: ignore[arg-type]
    assert (held, unread, cut) == ([], [], None)
    assert [p.number for p in passed] == [2, 3]
    _, _, _, cut = _gated_prs(forge, REPO, 2, warnings, {})  # type: ignore[arg-type]
    assert cut == "2026-10-02T00:00:00Z" and warnings == []
    assert set(forge.ordered) == {"gate:tester-passed", "gate:ops-post@prod-passed"}


# -- the waiting list ---------------------------------------------------------------------------


def _waiting_facts(counted: list[str] | None = None, **kw: Any) -> Facts:
    swapped = pr(5, "feat/x", state="MERGED", merged_at="2026-10-02T00:00:00Z",
                 labels=["gate:tester-passed"], passes_counted=counted)  # fmt: skip
    return facts([], schema=27, passed_prs=[swapped], **kw)


def test_the_waiting_list_holds_a_swapped_pass_and_releases_a_counted_one() -> None:
    """p2a-r5: the waiting list reads collect's stored answer; it makes no forge read."""
    found, unread = gated_reads(_waiting_facts([]), [], since={REPO: WINDOW})
    assert unread == {} and [(m.pr, m.gates) for m in found[REPO]] == [(5, ("tester",))]
    found, unread = gated_reads(_waiting_facts(["gate:tester-passed"]), [], since={REPO: WINDOW})
    assert (found, unread) == ({}, {})
    _, unread = gated_reads(_waiting_facts(None), [], since={REPO: WINDOW})
    assert "#5" in unread[REPO] and "not read" in unread[REPO]


@pytest.mark.parametrize(
    ("cut", "since", "is_unread"),
    [
        ("2026-09-30T00:00:00Z", WINDOW, False),  # reached back before the last final
        ("2026-10-01T06:00:00Z", WINDOW, True),  # stopped short of it
        ("unknown", WINDOW, True),
        ("2026-10-01T06:00:00Z", None, False),  # no final yet: a cut holds nothing back
    ],
)
def test_a_pass_label_list_cut_before_the_last_final_leaves_the_repo_unread(
    cut: str, since: str | None, is_unread: bool
) -> None:
    facts_ = _waiting_facts(["gate:tester-passed"], passed_cut={REPO: cut})
    _, unread = gated_reads(facts_, [], since={REPO: since})
    assert unread == ({REPO: PASSED_CUT} if is_unread else {})


@pytest.mark.parametrize("fails", ["gate:tester-passed", "gate:ops-post@prod-passed"])
def test_a_failed_pass_label_list_keeps_the_held_prs_already_read(fails: str) -> None:
    from fr.triage.collect import ForgeError

    class Broken(LabelForge):
        def list_merged_prs_by_label(self, *, label: str, **kw: Any) -> list[dict[str, Any]]:
            if label == fails:
                raise ForgeError("HTTP 502")
            return super().list_merged_prs_by_label(label=label, **kw)

    forge = Broken({"gate:tester": [_record(12, ["gate:tester"], "2026-10-01T00:00:00Z")]})
    held, unread, passed, cut = _gated_prs(forge, REPO, 5, [], {})  # type: ignore[arg-type]
    assert [p.number for p in held] == [12] and (passed, cut) == ([], None)
    (miss,) = unread
    assert miss.repo == REPO and "HTTP 502" in miss.why
    facts_ = _waiting_facts([], gated_unread=[miss.model_dump()])
    assert "HTTP 502" in gated_reads(facts_, [], since={REPO: WINDOW})[1][REPO]  # still unknown


def test_two_cut_pass_lists_reached_back_only_as_far_as_the_shorter_one() -> None:
    """p2c-r6: a swapped pass older than the shorter list's end may be missing."""

    def listed(label: str, first: int, days: tuple[int, int]) -> list[dict[str, Any]]:
        return [_record(first + i, [label], f"2026-10-{d:02d}T00:00:00Z")
                for i, d in enumerate(days)]  # fmt: skip

    forge = LabelForge({
        "gate:tester-passed": listed("gate:tester-passed", 1, (9, 8)),
        "gate:ops-post@prod-passed": listed("gate:ops-post@prod-passed", 5, (7, 2)),
    })  # fmt: skip
    _, _, _, cut = _gated_prs(forge, REPO, 2, [], {})  # type: ignore[arg-type]
    assert cut == "2026-10-08T00:00:00Z"


def test_a_pr_opened_before_the_last_final_and_merged_after_it_is_never_missed() -> None:
    """A creation-ordered cut would stop at #1 (created before the final, so "reached") and
    miss #3, opened before the final too but merged after it and created later than #1. Cut
    by last update, the list stops short of the final, so the repo is unread."""
    swapped = [
        _record(1, ["gate:tester-passed"], "2026-09-01T00:00:00Z", "2026-10-06T00:00:00Z"),
        _record(2, ["gate:tester-passed"], "2026-10-04T00:00:00Z", "2026-10-05T00:00:00Z"),
        _record(3, ["gate:tester-passed"], "2026-09-15T00:00:00Z", "2026-10-03T00:00:00Z"),
    ]
    forge = LabelForge({"gate:tester-passed": swapped})
    _, _, passed, cut = _gated_prs(forge, REPO, 2, [], {})  # type: ignore[arg-type]
    assert [p.number for p in passed] == [1, 2] and cut == "2026-10-05T00:00:00Z"
    window = {REPO: "2026-10-02T00:00:00+00:00"}  # the last final, before #3 merged
    _, unread = gated_reads(_waiting_facts([], passed_cut={REPO: cut}), [], since=window)
    assert unread == {REPO: PASSED_CUT}
    _, _, passed, cut = _gated_prs(forge, REPO, 3, [], {})  # type: ignore[arg-type]
    assert 3 in [p.number for p in passed] and cut == "2026-10-03T00:00:00Z"


# -- `after`, the board, loose PRs: one stored answer ------------------------------------------


def test_an_after_on_a_pr_whose_labels_were_not_read_asks_the_listed_count() -> None:
    """p2a-r2: a merged batch PR with unread labels is told by the gate-labelled lists: a
    swapped pass there holds, an unread count is unknown, and a cut list is unknown."""
    p = pr(10, "feat/batch-a", state="MERGED", merged_at="2026-10-01T09:00:00Z", labels=None)
    listed = pr(10, "feat/batch-a", state="MERGED", labels=["gate:ops-post-passed"],
                passes_counted=[])  # fmt: skip
    jd = judgements({"widgets#1": j(1)}, [mk_batch("a", [1], events=[dispatch("a")])])
    f = facts([issue(1, state="closed", prs=[p])], schema=27, passed_prs=[listed])
    assert dependency_state(WAITER, "a", jd.batches, f) == "waiting"
    f = facts([issue(1, state="closed", prs=[p])], schema=27,
              passed_prs=[{**listed, "passes_counted": None}])  # fmt: skip
    assert dependency_state(WAITER, "a", jd.batches, f) == "waiting"
    f = facts([issue(1, state="closed", prs=[p])], schema=27, passed_cut={REPO: "unknown"})
    assert dependency_state(WAITER, "a", jd.batches, f) == "waiting"
    f = facts([issue(1, state="closed", prs=[p])], schema=27)
    assert dependency_state(WAITER, "a", jd.batches, f) == "satisfied"


def test_a_loose_pr_held_by_an_uncounted_pass_gets_a_card_and_a_driver_ledger() -> None:
    """p2a-r4: a PR outside every open batch, held only by a swapped pass, is listed."""
    from fr.triage.lanes import gated_pr_lane, unlisted_gated_prs
    from fr.triage.pr_gates import loose_prs

    loose = pr(12, "feat/old", state="MERGED", labels=["gate:tester-passed"], passes_counted=[],
               cross_repo=False)  # fmt: skip
    f = facts([], schema=27, passed_prs=[loose])
    (card,) = unlisted_gated_prs([], f, {})
    assert card.labels == ["gate:tester"]
    lane = gated_pr_lane(card)
    assert lane is not None and "held by gate:tester" in lane.reason
    (led,) = loose_prs(f, [])
    assert led.ledger.labels == frozenset({"gate:tester"})
    f = facts([], schema=27, passed_prs=[{**loose, "passes_counted": ["gate:tester-passed"]}])
    assert unlisted_gated_prs([], f, {}) == [] and loose_prs(f, []) == []


def test_a_card_whose_count_was_not_read_says_so_and_asks_for_no_walk() -> None:
    """p2c-r4: the gate may have passed, so the card names no walk and no pass command, except
    for another gate that holds the PR whatever the count is."""
    from fr.triage.lanes import gated_pr_lane, unlisted_gated_prs

    def reason(*labels: str) -> tuple[str, str]:
        p = pr(12, "feat/old", state="MERGED", labels=list(labels), passes_counted=None)
        (card,) = unlisted_gated_prs([], facts([], schema=27, passed_prs=[p]), {})
        lane = gated_pr_lane(card)
        assert lane is not None
        return lane.lane, lane.reason

    lane, why = reason("gate:tester", "gate:tester-passed")
    assert lane == "needs-tester" and "whether gate:tester-passed counts was not read" in why
    assert "the next collect reads it again" in why and "held by" not in why and "fr " not in why
    lane, why = reason("gate:ops-post", "gate:tester-passed")
    assert lane == "needs-devops" and "--gate ops-post" in why and "--gate tester" not in why
    assert "whether gate:tester-passed counts was not read" in why


# -- the DevOps landing order -------------------------------------------------------------------


FINAL = "2026-12-10T00:00:00Z"


class OrderForge:
    """Merged PRs `number -> (labels, mergedAt)`, whose passes count for those in *passed*; the
    forge calls a pass's count costs are kept in `reads`."""

    def __init__(self, prs: dict[int, tuple[list[str], str]], passed: set[int]) -> None:
        self.prs, self.passed = prs, passed
        self.reads: list[tuple[str, object]] = []
        self.listed: list[tuple[str, bool]] = []
        self.down = False

    def list_label_names(self, repo: str, prefix: str) -> list[str]:
        return sorted({n for labels, _ in self.prs.values() for n in labels})

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]:
        self.listed.append((label, by_update))
        found = [{"number": n, "labels": [{"name": x} for x in labels], "mergedAt": at,
                  "updatedAt": at}
                 for n, (labels, at) in self.prs.items() if label in labels]  # fmt: skip
        return sorted(found, key=lambda r: str(r["updatedAt"]), reverse=True)[:limit]

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        self.reads.append(("events", number))
        return [{"event": "labeled", "label": n, "actor": "op", "created_at": FINAL}
                for n in self.prs[number][0]]  # fmt: skip

    def repo_permission(self, repo: str, login: str) -> str:
        self.reads.append(("permission", login))
        return "write"

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        self.reads.append(("comments", number))
        if self.down:
            raise RuntimeError("HTTP 502")
        gates = [n[len("gate:") : -len("-passed")] for n in self.prs[number][0]]
        return [{"author": "op", "body": marker(g)} for g in gates if number in self.passed]

    def read_file(self, repo: str, path: str) -> str:
        raise RuntimeError("HTTP 404: Not Found")


def _open(
    forge: OrderForge, instance: str = "ops-post", *, since: str | None = FINAL, envs: Any = None
) -> list[int]:
    """The PRs that hold *instance* of the PR landed after every one of *forge*'s."""
    from fr.ops.order import OrderWindow, earlier_open

    log = ["feat: last (#9999)", *(f"feat: x (#{n})" for n in sorted(forge.prs, reverse=True))]
    got = earlier_open(REPO, 9999, instance, forge=forge, git=lambda: log,
                       window=lambda: OrderWindow(since, envs))  # fmt: skip
    return [n for n, _ in got]


PASSED = "gate:ops-post-passed"
OLD, NEW = "2026-12-01T00:00:00Z", "2026-12-11T00:00:00Z"


def test_the_landing_order_holds_an_earlier_pr_whose_ops_post_pass_does_not_count() -> None:
    """p2a-r3: #7 landed before with a hand-swapped `gate:ops-post-passed`."""
    from fr.ops.order import OrderReadError

    assert _open(OrderForge({7: ([PASSED], NEW)}, set())) == [7]
    forge = OrderForge({7: ([PASSED], NEW)}, {7})
    assert _open(forge) == []
    forge.down = True
    with pytest.raises(OrderReadError, match="502"):
        _open(forge)


def test_the_landing_order_judges_only_passes_no_final_proved_and_that_can_hold_it() -> None:
    """p2c-r2: 60 PRs passed before the last final cost no read and stand; the two merged after
    it cost their events and comments each, and one permission read for both."""
    prs = {n: ([PASSED], OLD) for n in range(1, 61)} | {n: ([PASSED], NEW) for n in (61, 62)}
    forge = OrderForge(prs, {61})
    assert _open(forge) == [62]
    assert sorted(map(str, forge.reads)) == sorted(map(str, [
        ("events", 61), ("events", 62), ("comments", 61), ("comments", 62), ("permission", "op"),
    ]))  # fmt: skip
    # a pass at another environment cannot hold @prod: not listed, not judged
    forge = OrderForge({n: (["gate:ops-post@stage-passed"], NEW) for n in range(1, 61)}, set())
    assert _open(forge, "ops-post@prod") == [] and forge.listed == [] and forge.reads == []


def test_the_landing_order_judges_an_old_pass_where_no_final_waits_for_it() -> None:
    """A final proves nothing of an environment that holds none, and there may be no final."""
    prod = {5: (["gate:ops-post@prod-passed"], OLD)}
    assert _open(OrderForge(prod, set()), "ops-post@prod") == []
    assert _open(OrderForge(prod, set()), "ops-post@prod", envs={"prod": False}) == [5]
    assert _open(OrderForge(prod, set()), "ops-post@prod", since=None) == [5]


def test_the_order_window_is_the_clones_last_final_and_its_environments(tmp_path: Path) -> None:
    from fr.ops.order import OrderReadError, OrderWindow, order_window

    from tests.unit.settings_repo import git

    origin, clone = tmp_path / "o.git", tmp_path / "c"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    git(clone, "checkout", "-q", "-B", "main")
    (clone / ".fr").mkdir()
    (clone / ".fr/settings.yaml").write_text(
        "schema: 4\nenvironments:\n  prod: {holds_final: false}\n"
    )
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "x")
    git(clone, "push", "-q", "origin", "main")
    assert order_window(clone) == OrderWindow(None, {"prod": False})
    git(clone, "tag", "v1.0.0")
    git(clone, "push", "-q", "origin", "v1.0.0")
    since = order_window(clone).since
    assert since is not None and since.startswith(git(clone, "log", "-1", "--format=%cs").strip())
    bad = tmp_path / "bad"
    git(tmp_path, "clone", "-q", str(origin), str(bad))
    (bad / ".fr/settings.yaml").write_text("environments: [\n")
    git(bad, "commit", "-qam", "x")
    git(bad, "push", "-q", "origin", "main")
    with pytest.raises(OrderReadError, match="environments could not be read"):
        order_window(bad)


def test_an_unreachable_origin_leaves_the_order_window_at_the_clones_own_tags(
    tmp_path: Path,
) -> None:
    """p2-r1: an ops container without a credential for origin still has a window."""
    from fr.ops.order import OrderWindow, order_window

    from tests.unit.settings_repo import git

    clone = tmp_path / "c"
    git(tmp_path, "init", "-q", "-b", "main", str(clone))
    git(clone, "commit", "-q", "--allow-empty", "-m", "x")
    git(clone, "remote", "add", "origin", str(tmp_path / "gone.git"))
    window = order_window(clone)
    assert window.since is None and window.unfetched
    git(clone, "tag", "v1.0.0")
    git(clone, "tag", "v1.1.0-rc.1")
    window = order_window(clone)
    assert window.unfetched
    assert window == OrderWindow(git(clone, "log", "-1", "--format=%cI").strip(), None,
                                 window.unfetched)  # fmt: skip


def test_with_no_final_and_no_fetch_only_a_cut_pass_list_refuses_the_landing_order() -> None:
    from fr.ops.order import PASS_LIMIT, OrderReadError, OrderWindow, earlier_open

    def ask(forge: OrderForge, envs: Any = None) -> list[int]:
        log = ["feat: last (#9999)", *(f"feat: x (#{n})" for n in sorted(forge.prs, reverse=True))]
        window = OrderWindow(None, envs, "HTTP 403")
        return [n for n, _ in earlier_open(REPO, 9999, "ops-post", forge=forge, git=lambda: log,
                                           window=lambda: window)]  # fmt: skip

    assert ask(OrderForge({7: ([PASSED], NEW)}, set())) == [7]
    many = {n: ([PASSED], NEW) for n in range(1, PASS_LIMIT + 2)}
    with pytest.raises(OrderReadError, match="could not be fetched .HTTP 403."):
        ask(OrderForge(many, set()))
    at_prod = {n: (["gate:ops-post@prod-passed"], NEW) for n in range(1, PASS_LIMIT + 2)}
    assert len(ask(OrderForge(at_prod, set()), {"prod": False})) == PASS_LIMIT


def test_a_cut_pass_list_refuses_the_landing_order_only_short_of_a_final_that_bounds_it() -> None:
    from fr.ops.order import PASS_LIMIT, OrderReadError

    def many(at: str) -> OrderForge:
        return OrderForge({n: ([PASSED], at) for n in range(1, PASS_LIMIT + 2)}, set())

    with pytest.raises(OrderReadError, match="do not reach back"):
        _open(many(NEW))
    assert _open(many(OLD)) == []  # the list reached the last final
    forge = many(OLD)
    assert len(_open(forge, since=None)) == PASS_LIMIT  # no final: the newest are judged
    assert len([r for r in forge.reads if r[0] == "comments"]) == PASS_LIMIT


# -- the release status at an environment that holds no final ----------------------------------


def test_an_uncounted_pass_at_an_environment_that_holds_no_final_holds_only_the_close_out() -> None:
    """p2b-r2: the held gate and its environment are read from the same counted labels."""
    from fr.release_status import release_status

    class Forge:
        def merged_prs(self) -> list[dict[str, Any]]:
            return [{"number": 3, "title": "t", "url": "u", "mergedAt": "2026-10-03T00:00:00Z",
                     "headRefName": "feat/3"}]  # fmt: skip

        def labels(self, number: int) -> list[str]:
            return ["gate:tester@stage-passed"]

        def vouched_passes(self, number: int) -> tuple[str, ...]:
            return ()

    status = release_status(repo=REPO, last_final="v1.0.0", since="2026-10-02T00:00:00+00:00",
                            forge=Forge(), owed_rows=lambda b: {},
                            final_envs={"stage": False})  # fmt: skip
    assert status.waiting == ()
    assert [w.number for w in status.closeout_only] == [3]


# -- the tester and DevOps walkers: `Gate.labels` ---------------------------------------------


class _Walk:
    """What `fr.ops.gate.Gate.labels` reads of the walker it serves (both walkers share it)."""

    def __init__(self, client: PassClient, labels: list[str]) -> None:
        from types import SimpleNamespace

        self.forge, self.labels_read = client, labels
        self.target = SimpleNamespace(repo=REPO, pr=9)
        self._counted: Any = None
        self.views = 0

    def view(self, *, fresh: bool = False) -> dict[str, Any]:
        if fresh or not self.views:
            self.views += 1
            self._view = {"labels": list(self.labels_read)}
        return self._view


def _walk_labels(walk: _Walk, fresh: bool = False) -> list[str]:
    from fr.ops.gate import Gate

    return Gate.labels(walk, fresh=fresh)  # type: ignore[arg-type]


def test_the_walkers_see_an_uncounted_pass_as_its_hold() -> None:
    walk = _Walk(PassClient(ROWS["a hand-swapped label"]), ["gate:tester-passed"])
    assert _walk_labels(walk) == ["gate:tester"]
    reads = list(walk.forge.reads)
    assert _walk_labels(walk) == ["gate:tester"] and walk.forge.reads == reads  # one read
    ok = _Walk(PassClient(ROWS["label and comment"]), ["gate:tester-passed"])
    assert _walk_labels(ok) == ["gate:tester-passed"]


def test_a_walker_refuses_when_a_pass_cannot_be_counted() -> None:
    from fr.ops.gate import StageFailed

    client = PassClient(ROWS["label and comment"])
    client.comments = RuntimeError("HTTP 502")
    with pytest.raises(StageFailed, match="502") as raised:
        _walk_labels(_Walk(client, ["gate:tester-passed"]))
    assert raised.value.code == 2


# -- the acceptance fold and every other reader of `MergedPr.labels` ---------------------------


class _MergedClient(PassClient):
    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        return [{"number": 9, "state": "MERGED", "mergedAt": "x", "headRefName": branch,
                 "isCrossRepository": False}]  # fmt: skip

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return {"state": "MERGED", "merge_commit": "m" * 40, "head_oid": "h" * 40,
                "labels": ["gate:tester-passed"]}  # fmt: skip


def test_listing_a_branchs_merged_prs_counts_no_pass() -> None:
    """p2c-r5: only a reader of the gates asks which passes count, for the PR it picked."""
    from fr.placement.merged import ClientMergedPrs

    client = _MergedClient(ROWS["a hand-swapped label"])
    forge = ClientMergedPrs(client, REPO)  # type: ignore[arg-type]
    (m,) = forge.merged_prs("feat/x")
    assert m.labels == ("gate:tester-passed",) and client.reads == []
    assert forge.vouched_passes(m) == ()
