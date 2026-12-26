"""Every reader of the gates holds a pass label that does not count (spec
2026-12-batch-only-operator-approves R8): a session swapped a PR's hold label for its pass
label, with no `fr:gate-pass` comment. Each reader is shown that PR, and the same PR with the
comment, where today's answer stays. `fr release status` and the train's release facts are
`test_release_status.py`'s and `test_release_facts.py`'s; the rule itself is
`test_ops_pre_pass.py`'s."""

from __future__ import annotations

from typing import Any

import pytest
from fr.triage.batch import dependency_state
from fr.triage.batch_drive import fact_ledger_unknown, fact_ledgers, settled_labels
from fr.triage.collect import _gated_prs, _ledger_reads
from fr.triage.errors import ForgeError
from fr.triage.gated_merged import PASSED_CUT, gated_reads
from fr.triage.lanes import lane_of
from fr.triage.model import Facts, PullRequest, Truncation

from tests.unit.gate_pass_table import ROWS, marker
from tests.unit.test_ops_pre_pass import PassClient
from tests.unit.triage_board_fixtures import REPO, dispatch, facts, issue, j, judgements, pr
from tests.unit.triage_board_fixtures import batch as mk_batch

CLOSEOUT = {"kind": "closeout", "at": "2026-10-01T13:00:00Z", "runner": "fake", "handle": "c"}
WINDOW = "2026-10-01T00:00:00+00:00"


def _landed(
    labels: list[str] | None, counted: list[str] | None, *, closed_out: bool = False
) -> tuple[Facts, Any]:
    """A batch whose merged PR carries *labels*, *counted* the passes collect counted."""
    p = pr(10, "feat/batch-a", state="MERGED", merged_at="2026-10-01T09:00:00Z", labels=labels,
           passes_counted=counted)  # fmt: skip
    f = facts([issue(1, state="closed", prs=[p])], schema=27)
    events = [dispatch("a"), *([CLOSEOUT] if closed_out else [])]
    return f, judgements({"widgets#1": j(1)}, [mk_batch("a", [1], events=events)])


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
    assert dependency_state("a", jd.batches, f) == "waiting"


def test_an_after_on_a_batch_with_an_uncounted_ops_post_pass_waits() -> None:
    f, jd = _landed(["gate:ops-post-passed"], [])
    assert dependency_state("a", jd.batches, f) == "waiting"
    f, jd = _landed(["gate:ops-post-passed"], ["gate:ops-post-passed"])
    assert dependency_state("a", jd.batches, f) == "satisfied"


def test_a_closed_out_batch_keeps_its_labels_as_read() -> None:
    """A close-out starts only once no gate holds the batch: no pass is judged again."""
    f, jd = _landed(["gate:ops-post-passed"], None, closed_out=True)
    assert settled_labels(jd.batches[0], f.issues[0].prs[0]) == ["gate:ops-post-passed"]
    assert dependency_state("a", jd.batches, f) == "satisfied"


# -- collect: what it reads, and how often ----------------------------------------------------


class LedgerForge:
    """`collect`'s forge for the gate ledger: each PR's labels, and who counts its passes."""

    def __init__(self, labels: dict[int, list[str]], counted: list[str] | Exception) -> None:
        self.labels, self.counted = labels, counted
        self.vouched: list[int] = []

    def pr_labels(self, *, repo: str, number: int) -> list[str]:
        return self.labels[number]

    def vouched_passes(self, *, repo: str, number: int, labels: Any) -> list[str]:
        self.vouched.append(number)
        if isinstance(self.counted, Exception):
            raise self.counted
        return self.counted


def _merged_pr(number: int) -> PullRequest:
    return PullRequest.model_validate(
        pr(number, f"feat/b{number}", state="MERGED", created_at="2026-10-01T00:00:00Z")
    )


def _ledger(forge: LedgerForge, known: dict[tuple[str, int], list[str]] | None = None) -> Any:
    from datetime import UTC, datetime

    since = datetime(2026, 9, 1, tzinfo=UTC)
    branches = [("widgets", "feat/b7", since), ("widgets", "feat/b8", since)]
    return _ledger_reads(forge, [_merged_pr(7), _merged_pr(8)], branches, [REPO], None,
                         known or {}, frozenset())  # type: ignore[arg-type]  # fmt: skip


def test_collect_counts_the_passes_of_a_batch_pr_and_reads_none_without_one() -> None:
    forge = LedgerForge({7: ["gate:tester-passed"], 8: ["gate:tester"]}, [])
    got = _ledger(forge)
    assert forge.vouched == [7]  # #8 carries no pass label: no read
    assert got[(REPO, 7)].passes_counted == [] and got[(REPO, 7)].gate_labels() == ["gate:tester"]
    assert got[(REPO, 8)].passes_counted is None and got[(REPO, 8)].gate_labels() == ["gate:tester"]


def test_a_failed_count_leaves_the_pass_unread() -> None:
    forge = LedgerForge({7: ["gate:tester-passed"], 8: []}, ForgeError("HTTP 502"))
    got = _ledger(forge)
    assert got[(REPO, 7)].labels == ["gate:tester-passed"]
    assert got[(REPO, 7)].gate_labels() is None


def test_a_settled_pr_is_carried_without_a_read() -> None:
    forge = LedgerForge({7: [], 8: []}, [])
    got = _ledger(forge, {(REPO, 7): ["gate:tester", "gate:tester-passed"]})
    assert forge.vouched == []
    assert got[(REPO, 7)].gate_labels() == ["gate:tester", "gate:tester-passed"]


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
    held, unread, passed, cut = _gated_prs(forge, REPO, 5, warnings)  # type: ignore[arg-type]
    assert (held, unread, cut) == ([], [], None)
    assert [p.number for p in passed] == [2, 3]
    _, _, _, cut = _gated_prs(forge, REPO, 2, warnings)  # type: ignore[arg-type]
    assert cut == "2026-10-02T00:00:00Z" and warnings == []
    assert set(forge.ordered) == {"gate:tester-passed", "gate:ops-post@prod-passed"}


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
    _, _, passed, cut = _gated_prs(forge, REPO, 2, [])  # type: ignore[arg-type]
    assert [p.number for p in passed] == [1, 2] and cut == "2026-10-05T00:00:00Z"

    def vouch(repo: str, number: int, labels: Any) -> tuple[str, ...]:
        return ()

    window = {REPO: "2026-10-02T00:00:00+00:00"}  # the last final, before #3 merged
    _, unread = gated_reads(_waiting_facts(passed_cut={REPO: cut}), [], since=window, vouch=vouch)
    assert unread == {REPO: PASSED_CUT}
    _, _, passed, cut = _gated_prs(forge, REPO, 3, [])  # type: ignore[arg-type]
    assert 3 in [p.number for p in passed] and cut == "2026-10-03T00:00:00Z"


# -- the waiting list ---------------------------------------------------------------------------


def _waiting_facts(**kw: Any) -> Facts:
    swapped = pr(5, "feat/x", state="MERGED", merged_at="2026-10-02T00:00:00Z",
                 labels=["gate:tester-passed"])  # fmt: skip
    return facts([], schema=27, passed_prs=[swapped], **kw)


def test_the_waiting_list_holds_a_swapped_pass_and_releases_a_counted_one() -> None:
    client = PassClient(ROWS["a hand-swapped label"])

    def vouch(repo: str, number: int, labels: Any) -> tuple[str, ...]:
        from fr.triage.ops_pre_pass import vouched_passes

        return vouched_passes(client, repo, number, list(labels))

    found, unread = gated_reads(_waiting_facts(), [], since={REPO: WINDOW}, vouch=vouch)
    assert unread == {} and [(m.pr, m.gates) for m in found[REPO]] == [(5, ("tester",))]
    client.comments = [{"body": marker("tester"), "author": "op", "association": "MEMBER"}]
    found, unread = gated_reads(_waiting_facts(), [], since={REPO: WINDOW}, vouch=vouch)
    assert (found, unread) == ({}, {})


@pytest.mark.parametrize(
    ("cut", "since", "is_unread"),
    [
        ("2026-09-30T00:00:00Z", WINDOW, False),  # reached back before the last final
        ("2026-10-01T06:00:00Z", WINDOW, True),  # stopped short of it
        ("unknown", WINDOW, True),
        ("2026-09-30T00:00:00Z", None, True),  # no final: every merged PR counts
    ],
)
def test_a_pass_label_list_cut_before_the_last_final_leaves_the_repo_unread(
    cut: str, since: str | None, is_unread: bool
) -> None:
    def vouch(repo: str, number: int, labels: Any) -> tuple[str, ...]:
        return tuple(labels)

    _, unread = gated_reads(_waiting_facts(passed_cut={REPO: cut}), [], since={REPO: since},
                            vouch=vouch)  # fmt: skip
    assert unread == ({REPO: PASSED_CUT} if is_unread else {})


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


@pytest.mark.parametrize(
    ("row", "labels"),
    [
        ("a hand-swapped label", ("gate:tester",)),
        ("label and comment", ("gate:tester-passed",)),
    ],
)
def test_the_acceptance_fold_reads_counted_labels(row: str, labels: tuple[str, ...]) -> None:
    from fr.placement.merged import ClientMergedPrs

    got = ClientMergedPrs(_MergedClient(ROWS[row]), REPO).merged_prs("feat/x")  # type: ignore[arg-type]
    assert [m.labels for m in got] == [labels]


def test_the_acceptance_fold_reads_an_uncountable_pass_as_not_read() -> None:
    from fr.placement.merged import ClientMergedPrs

    client = _MergedClient(ROWS["label and comment"])
    client.events = RuntimeError("HTTP 502")
    got = ClientMergedPrs(client, REPO).merged_prs("feat/x")  # type: ignore[arg-type]
    assert [m.labels for m in got] == [None]
