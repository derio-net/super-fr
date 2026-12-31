"""What `fr triage collect` reads to count pass labels, and what a facts file whose counts were
never read shows (spec 2026-12-batch-only-operator-approves R7, R8)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.triage.batch import dependency_state
from fr.triage.batch_drive import fact_ledger_unknown, fact_ledgers
from fr.triage.collect import ClientForge
from fr.triage.gated_merged import GatedInputs, gated_reads
from fr.triage.model import Batch, Facts, Judgements, Scope, load_facts
from typer.testing import CliRunner

from tests.unit.gate_pass_table import ROWS, marker
from tests.unit.test_ops_pre_pass import PassClient
from tests.unit.triage_board_fixtures import COLLECTED, dispatch, issue, j, judgements, pr
from tests.unit.triage_board_fixtures import batch as mk_batch
from tests.unit.triage_fixtures import FakeForge

WAITER = Batch.model_validate({"id": "waiter", "title": "w", "ids": ["widgets#99"]})
"""The batch whose `after` is asked about: it waives nothing (dependency_state's dependent)."""
REPO = "example-org/widgets"
SCOPE = Scope(kind="repo", target=REPO)
CLOSEOUT = {"kind": "closeout", "at": "2026-10-01T13:00:00Z", "runner": "fake", "handle": "c"}
OPEN_BATCH, CLOSED_BATCH, LOOSE = 10, 11, 12
LABELS = {
    OPEN_BATCH: ["gate:ops-post-passed"],
    CLOSED_BATCH: ["gate:ops-post-passed"],
    LOOSE: ["gate:tester", "gate:tester-passed"],
}
HEADS = {OPEN_BATCH: "feat/batch-a", CLOSED_BATCH: "feat/batch-c", LOOSE: "feat/loose"}


def _raw_issue(number: int, state: str) -> dict[str, Any]:
    return {"number": number, "title": "t", "body": "", "labels": [], "state": state,
            "url": f"https://github.com/{REPO}/issues/{number}",
            "createdAt": "2026-09-20T09:00:00Z", "updatedAt": "2026-10-01T09:00:00Z",
            "closedAt": "2026-10-01T12:00:00Z" if state == "CLOSED" else None,
            "assignees": [], "author": {"login": "operator"}}  # fmt: skip


class CountingForge(FakeForge):
    """`collect`'s forge with the real rule behind `vouched_passes`: each PR's events, comments,
    settings and permission reads are counted. A PR in *passed* carries fr's comment."""

    def __init__(self, passed: set[int], labels: dict[int, list[str]] = LABELS) -> None:
        self.updated = dict.fromkeys(labels, "2026-10-02T00:00:00Z")
        self.of = {n: list(names) for n, names in labels.items()}
        self.passed = passed
        self.reads: Counter[tuple[int, str]] = Counter()
        self.down: set[int] = set()
        super().__init__(
            issues={REPO: [_raw_issue(3, "OPEN")]}, prs={REPO: []},
            closed={(REPO, n): _raw_issue(n, "CLOSED") for n in (1, 2)},
            head_prs={(REPO, HEADS[n]): [self._record(n)] for n in labels if n != LOOSE},
        )  # fmt: skip

    def _record(self, number: int) -> dict[str, Any]:
        return {"number": number, "title": "t", "state": "MERGED", "isDraft": False,
                "createdAt": "2026-10-01T11:00:00Z", "mergedAt": "2026-10-01T12:00:00Z",
                "url": f"https://github.com/{REPO}/pull/{number}", "headRefName": HEADS[number],
                "closingIssuesReferences": [], "author": {"login": "operator"},
                "isCrossRepository": False}  # fmt: skip

    def list_label_names(self, *, repo: str, prefix: str) -> list[str]:
        return ["gate:tester", "gate:tester-passed", "gate:ops-post", "gate:ops-post-passed"]

    def list_merged_prs_by_label(
        self, *, repo: str, label: str, limit: int, by_update: bool = False
    ) -> list[dict[str, Any]]:
        return [
            {**self._record(n), "updatedAt": self.updated[n], "labels": [{"name": x} for x in on]}
            for n, on in self.of.items()
            if label in on
        ][:limit]

    def pr_labels(self, *, repo: str, number: int) -> list[str]:
        self.calls.append(("pr_labels", {"repo": repo, "number": number}))
        return list(self.of[number])

    def vouched_passes(self, *, repo: str, number: int, labels: Any) -> list[str]:
        client = PassClient(ROWS["label and comment"])
        client.events = [{"event": "labeled", "label": n, "actor": "op",
                          "created_at": "2026-10-01T12:30:00Z"} for n in labels]  # fmt: skip
        gates = [n[len("gate:") : -len("-passed")] for n in labels if n.endswith("-passed")]
        client.comments = [
            {"author": "op", "association": "MEMBER", "body": marker(g)}
            for g in gates if number in self.passed
        ]  # fmt: skip
        if number in self.down:
            client.comments = RuntimeError("HTTP 502")
        permission = client.repo_permission

        def counted(repo: str, login: str) -> str:
            client.reads.append("permission")
            return permission(repo, login)

        client.repo_permission = counted  # type: ignore[method-assign]
        try:
            return ClientForge(client).vouched_passes(  # type: ignore[arg-type]
                repo=repo, number=number, labels=labels
            )
        finally:
            self.reads.update((number, kind) for kind in client.reads)

    def judged(self) -> set[int]:
        """The PRs whose passes were judged since the last call."""
        numbers = {number for number, _ in self.reads}
        self.reads.clear()
        return numbers


def _judgements() -> Judgements:
    """Batch a (merged), batch c (merged and closed out) and batch d, which waits for both."""
    return judgements({f"widgets#{n}": j(1) for n in (1, 2, 3)}, [
        mk_batch("a", [1], events=[dispatch("a")]),
        mk_batch("c", [2], events=[dispatch("c"), CLOSEOUT]),
        mk_batch("d", [3], after=["a", "c"]),
    ])  # fmt: skip


def _state(root: Path) -> None:
    doc = _judgements().model_dump(mode="json", by_alias=True, exclude_none=True)
    (root / "judgements.yaml").write_text(yaml.safe_dump(doc))


def _collect(
    monkeypatch: pytest.MonkeyPatch, forge: CountingForge, root: Path, *extra: str
) -> Facts:
    import fr.commands.triage_cmd as triage_cmd

    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    got = CliRunner().invoke(app, ["triage", "collect", "--repo", REPO, "--dir", str(root), *extra])
    assert got.exit_code == 0, got.output
    return load_facts(root / "facts.json")


def _merged(facts: Facts, number: int) -> list[list[str] | None]:
    """How every copy of PR *number* in *facts* that has labels reads its gates."""
    listed = [*facts.batch_prs, *facts.gated_prs, *facts.passed_prs]
    return [p.gate_labels() for p in listed if p.number == number and p.labels is not None]


def test_a_second_full_collect_judges_only_the_passes_that_changed_or_were_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _state(tmp_path)
    forge = CountingForge(passed=set(LABELS))
    forge.down = {CLOSED_BATCH}
    facts = _collect(monkeypatch, forge, tmp_path)
    assert {kind for _, kind in forge.reads} >= {"events", "permission", "comments"}
    assert forge.reads[(LOOSE, "events")] == forge.reads[(OPEN_BATCH, "events")] == 1
    assert forge.judged() == {OPEN_BATCH, CLOSED_BATCH, LOOSE}
    assert set(map(str, _merged(facts, CLOSED_BATCH))) == {"None"}

    forge.down = set()  # only the pass that was not read is read again
    facts = _collect(monkeypatch, forge, tmp_path)
    assert forge.judged() == {CLOSED_BATCH}
    assert dependency_state(WAITER, "c", _judgements().batches, facts) == "satisfied"

    _collect(monkeypatch, forge, tmp_path)
    assert forge.judged() == set()  # nothing changed: no event, comment or permission read

    forge.updated[LOOSE] = "2026-10-03T00:00:00Z"
    _collect(monkeypatch, forge, tmp_path)
    assert forge.judged() == {LOOSE}


def test_a_pass_that_did_not_count_is_judged_again_while_the_pr_stays_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2c-r1, p2d-r1: `forge.comments: off`, or write access for the login that added the
    label, makes the pass count and leaves the PR's `updatedAt` and labels alone. A partial
    collect that carries the repo reads nothing."""
    import fr.commands.triage_cmd as triage_cmd

    _state(tmp_path)
    forge = CountingForge(passed={CLOSED_BATCH})
    facts = _collect(monkeypatch, forge, tmp_path)
    assert _merged(facts, LOOSE) == [["gate:tester"]]
    assert dependency_state(WAITER, "a", _judgements().batches, facts) == "waiting"
    forge.judged()
    triage_cmd.collect_into(SCOPE, tmp_path, only=[])
    assert forge.judged() == set()

    forge.passed = set(LABELS)
    facts = _collect(monkeypatch, forge, tmp_path)
    assert forge.judged() == {OPEN_BATCH, LOOSE}
    assert _merged(facts, LOOSE) == [["gate:tester", "gate:tester-passed"]]
    assert dependency_state(WAITER, "a", _judgements().batches, facts) == "satisfied"
    assert fact_ledger_unknown(_judgements().batches, facts, {"a": "merged"}) == set()


# -- facts written before a pass was counted --------------------------------------------------


def _schema_26() -> dict[str, Any]:
    """A facts file of schema 26, which has none of `passes_counted`, a PR's `updated_at` or
    `passed_cut`: each PR carries a pass label that nobody judged."""
    landed = {
        n: pr(n, HEADS[n], state="MERGED", merged_at="2026-10-01T12:00:00Z", labels=LABELS[n])
        for n in LABELS
    }
    doc = Facts.model_validate({
        "schema": 27, "scope": "example-org--widgets", "kind": "repo", "collected_at": COLLECTED,
        "repos": [REPO], "viewer": "operator",
        "issues": [issue(1, state="closed"), issue(2, state="closed"), issue(3)],
        "batch_prs": [landed[OPEN_BATCH], landed[CLOSED_BATCH]], "passed_prs": [landed[LOOSE]],
    }).to_json()  # fmt: skip
    doc["schema"] = 26
    del doc["passed_cut"]
    for p in [*doc["batch_prs"], *doc["passed_prs"]]:
        del p["passes_counted"], p["updated_at"]
    return doc


def _nothing_passed(facts: Facts) -> None:
    from fr.triage.kanban import build_board
    from fr.triage.lanes import unlisted_gated_prs
    from fr.triage.pr_gates import loose_prs
    from fr.triage.views import drive_snapshot, needs_you

    jd = _judgements()
    stages = {"a": "merged", "c": "merged"}
    assert fact_ledgers(jd.batches, facts, stages) == {}
    assert fact_ledger_unknown(jd.batches, facts, stages) == {"a"}
    assert [dependency_state(WAITER, b, jd.batches, facts) for b in "ac"] == ["waiting", "waiting"]
    found, unread = gated_reads(facts, jd.batches, since={REPO: None})
    assert found == {} and "not read" in unread[REPO]
    assert [p.labels for p in unlisted_gated_prs(jd.batches, facts, {})] == [LABELS[LOOSE]]
    assert loose_prs(facts, jd.batches) == []  # the driver passes nothing it cannot judge
    snap = drive_snapshot(facts, jd, gated=GatedInputs(since={REPO: None}))
    assert snap.ledger_unknown == {"a"}
    assert any("could not be read" in n.text for n in needs_you(facts, jd))
    assert build_board(facts, jd, {}) is not None


@pytest.mark.parametrize("swapped", [True, False])
def test_facts_of_the_schema_before_show_no_pass_until_the_next_collect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, swapped: bool
) -> None:
    _state(tmp_path)
    (tmp_path / "facts.json").write_text(json.dumps(_schema_26()))
    _nothing_passed(load_facts(tmp_path / "facts.json"))

    forge = CountingForge(passed=set() if swapped else set(LABELS))
    facts = _collect(monkeypatch, forge, tmp_path)
    assert forge.judged() == set(LABELS)
    jd = _judgements()
    told = [dependency_state(WAITER, b, jd.batches, facts) for b in "ac"]
    assert told == ["waiting" if swapped else "satisfied"] * 2
    assert fact_ledger_unknown(jd.batches, facts, {"a": "merged", "c": "merged"}) == set()
    found, unread = gated_reads(facts, jd.batches, since={REPO: None})
    assert unread == {}
    assert {m.pr for m in found.get(REPO, ())} == (set(LABELS) if swapped else set())


def test_a_partial_collect_carries_an_unjudged_pass_as_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.commands.triage_cmd as triage_cmd

    _state(tmp_path)
    (tmp_path / "facts.json").write_text(json.dumps(_schema_26()))
    forge = CountingForge(passed=set(LABELS))
    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    facts, _, stats = triage_cmd.collect_into(SCOPE, tmp_path, only=[])
    assert stats.carried_repos == {REPO} and forge.judged() == set()
    _nothing_passed(facts)

    _nothing_passed(load_facts(tmp_path / "facts.json"))
    _collect(monkeypatch, forge, tmp_path)  # the next collect that reads the repo
    assert forge.judged() == set(LABELS)


def test_a_closed_out_batch_another_one_waits_for_is_judged_past_a_cut_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pass-label list is newest first and never shrinks, so an old batch's PR drops out of
    it. A batch that still waits for that one must not wait for good."""
    _state(tmp_path)
    forge = CountingForge(passed=set(LABELS))
    facts = _collect(monkeypatch, forge, tmp_path, "--pr-limit", "1")
    assert REPO in facts.passed_cut
    assert CLOSED_BATCH not in {p.number for p in facts.passed_prs}
    assert dependency_state(WAITER, "c", _judgements().batches, facts) == "satisfied"
    forge.judged()
    _collect(monkeypatch, forge, tmp_path, "--pr-limit", "1")
    assert forge.judged() == set()


# -- one failed read, per reader ---------------------------------------------------------------


def test_a_failed_pass_label_list_leaves_the_repo_unread_and_keeps_what_was_read() -> None:
    """The hold labels' lists were read; a swapped pass is found only by the pass label's."""
    from fr.triage.collect import _gated_prs
    from fr.triage.errors import ForgeError

    forge = CountingForge(passed=set())
    real = forge.list_merged_prs_by_label

    def down(**kw: Any) -> list[dict[str, Any]]:
        if kw.get("by_update"):
            raise ForgeError("HTTP 502")
        return real(**kw)

    forge.list_merged_prs_by_label = down  # type: ignore[method-assign]
    held, unread, passed, cut = _gated_prs(forge, REPO, 50, [], {})
    assert (held, [p.number for p in passed], cut) == ([], [LOOSE], None)
    assert [(u.repo, u.why) for u in unread] == [(REPO, "HTTP 502")]


@pytest.mark.parametrize("broken", ["events", "comments", "settings"])
def test_the_live_release_status_is_unknown_when_a_pass_cannot_be_counted(broken: str) -> None:
    from fr.commands.release_cmd import ClientReleaseForge
    from fr.release_status import GateStateUnknownError, _verified_pass

    client = PassClient(ROWS["label and comment"])
    setattr(client, broken, RuntimeError("HTTP 502"))
    client.pr_view = lambda repo, number: {"labels": ["gate:tester-passed"]}  # type: ignore[attr-defined]
    forge = ClientReleaseForge(client, REPO, 50, follows=lambda a, b: False)
    with pytest.raises(GateStateUnknownError, match="502"):
        _verified_pass(forge, 9, ["gate:tester-passed"])
