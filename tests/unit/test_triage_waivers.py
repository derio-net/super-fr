"""The one rule for stage and gate, waivers included, and `fr triage batch waive` (spec
2026-12-batch-prerequisite-ancestry R9, R10, R15)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_batch_cmd
from fr.triage.batch import UNSATISFIABLE, Unread, dependency_state, dependency_state_at
from fr.triage.model import Batch, Facts, Issue, PullRequest, load_judgements
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient

REPO = "derio-net/example-repo"
AT = "2026-12-30T10:00:00Z"
DISPATCH = {
    "kind": "dispatch",
    "at": "2026-12-29T10:00:00Z",
    "runner": "herdr",
    "handle": "w1:p0",
    "branch": "feat/batch-b",
}
STAGES = (
    "proposed",
    "dispatched",
    "pr-open",
    "merged",
    "partial",
    "obsolete",
    "cancelled",
    "abandoned",
    "left-scope",
)
FINISHED = ("merged", "partial", "obsolete", "cancelled", "abandoned", "left-scope")


def _batch(waived: str | None = None, **kw: Any) -> Batch:
    waivers = [{"prerequisite": "a", "stage": waived, "reason": "why", "at": AT}] if waived else []
    return Batch.model_validate(
        {
            "id": "b",
            "title": "b",
            "ids": ["example-repo#2"],
            "after": ["a"],
            "waivers": waivers,
            **kw,
        }
    )


UNWAIVED = {
    "proposed": "waiting",
    "dispatched": "waiting",
    "pr-open": "waiting",
    "merged": "satisfied",
    "partial": "unsatisfiable",
    "obsolete": "unsatisfiable",
    "cancelled": "unsatisfiable",
    "abandoned": "unsatisfiable",
    "left-scope": "unsatisfiable",
}


@pytest.mark.parametrize("stage", STAGES)
def test_every_stage_without_a_waiver(stage: str) -> None:
    assert dependency_state_at(_batch(), "a", stage) == UNWAIVED[stage]


@pytest.mark.parametrize("stage", STAGES)
def test_every_stage_with_a_waiver_at_it(stage: str) -> None:
    if stage not in FINISHED:  # an unfinished stage takes no waiver: the model refuses it
        with pytest.raises(ValueError):
            _batch(waived=stage)
        return
    assert dependency_state_at(_batch(waived=stage), "a", stage) == "satisfied"


@pytest.mark.parametrize(
    ("waived", "now"),
    [
        ("cancelled", "abandoned"),
        ("obsolete", "cancelled"),
        ("partial", "abandoned"),
        ("merged", "partial"),
    ],
)
def test_a_waiver_whose_stage_changed_does_not_count(waived: str, now: str) -> None:
    assert dependency_state_at(_batch(waived=waived), "a", now) == UNWAIVED[now]


@pytest.mark.parametrize("stage", ["merged", "partial"])
def test_ops_post_still_holds_a_waived_landed_prerequisite(stage: str) -> None:
    b = _batch(waived=stage)
    assert dependency_state_at(b, "a", stage, labels=("gate:ops-post",)) == "waiting"
    assert dependency_state_at(b, "a", stage, labels=None) == "waiting"  # unread labels
    owed = "its post-merge ops are owed: ops-post (r1)"
    assert dependency_state_at(b, "a", stage, lifecycle=owed) == "waiting"  # typed obligation
    assert dependency_state_at(b, "a", stage, lifecycle=Unread("x")) == "waiting"  # unread
    passed = ("gate:ops-post", "gate:ops-post-passed")
    assert dependency_state_at(b, "a", stage, labels=passed) == "satisfied"


def test_obsolete_is_unsatisfiable_for_a_proposed_dependent_and_met_for_a_dispatched_one() -> None:
    assert "obsolete" in UNSATISFIABLE
    assert dependency_state_at(_batch(), "a", "obsolete") == "unsatisfiable"
    assert dependency_state_at(_batch(events=[DISPATCH]), "a", "obsolete") == "satisfied"


def test_an_unknown_prerequisite_is_unknown() -> None:
    assert dependency_state_at(_batch(waived="cancelled"), "a", None) == "unknown"


def test_the_facts_form_reads_the_stage_and_labels() -> None:
    dep = Batch.model_validate({"id": "a", "title": "a", "ids": ["example-repo#1"]})
    closed = _issue(1, state="closed")
    facts = _facts(closed, _issue(2))
    assert dependency_state(_batch(), "a", [dep, _batch()], facts) == "unsatisfiable"
    assert dependency_state(_batch(waived="obsolete"), "a", [dep], facts) == "satisfied"
    assert dependency_state(_batch(), "z", [dep], facts) == "unknown"


# ------------------------------------------------------------------ the verb


def _issue(n: int, *, state: str = "open") -> Issue:
    return Issue(
        repo=REPO,
        number=n,
        title=f"issue {n}",
        state=state,  # type: ignore[arg-type]
        url=f"https://github.com/{REPO}/issues/{n}",
        author_association="OWNER",
    )


def _facts(*issues: Issue, prs: list[PullRequest] | None = None) -> Facts:
    return Facts(
        viewer="operator",
        schema=3,
        scope="derio-net--example-repo",
        kind="repo",
        collected_at="2026-12-30T09:00:00+00:00",
        repos=[REPO],
        issues=list(issues),
        prs=prs or [],
        config={},
    )


JUDGEMENTS = {
    "schema": 20,
    "tiers": [{"n": 1, "title": "Now"}],
    "issues": {
        "example-repo#1": {"tier": 1},
        "example-repo#2": {"tier": 1},
        "example-repo#3": {"tier": 1},
    },
    "batches": [
        {"id": "a", "title": "a", "ids": ["example-repo#1"]},
        {"id": "b", "title": "b", "ids": ["example-repo#2"], "after": ["a"]},
        {"id": "c", "title": "c", "ids": ["example-repo#3"]},
    ],
}


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, FakeGhClient]:
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(JUDGEMENTS), encoding="utf-8")
    facts = _facts(_issue(1, state="closed"), _issue(2), _issue(3))
    (tmp_path / "facts.json").write_text(json.dumps(facts.to_json()), encoding="utf-8")
    client = FakeGhClient()
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: client)
    return tmp_path, client


def _waive(tmp_path: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", "batch", "waive", *args, "--repo", REPO, "--dir", str(tmp_path)]
    )
    return result.exit_code, result.output


def test_waive_records_prerequisite_stage_reason_and_time(
    state: tuple[Path, FakeGhClient],
) -> None:
    path, client = state
    code, out = _waive(path, "b", "--after", "a", "--reason", "fixed upstream")
    assert code == 0, out
    assert "waived a for batch b while it is obsolete: fixed upstream" in out
    judgements = load_judgements(path / "judgements.yaml")
    waiver = judgements.batches[1].waivers[0]
    assert (waiver.prerequisite, waiver.stage, waiver.reason) == ("a", "obsolete", "fixed upstream")
    assert waiver.at is not None and judgements.schema_ >= 21  # waivers need 21; a write stamps the current
    assert judgements.batches[1].events == []  # not an event: b still reads as never dispatched
    assert not [c for c in client.calls if c[0] != "pr_view"]  # no forge write


def test_a_second_waiver_replaces_the_first(state: tuple[Path, FakeGhClient]) -> None:
    path, _ = state
    assert _waive(path, "b", "--after", "a", "--reason", "one")[0] == 0
    assert _waive(path, "b", "--after", "a", "--reason", "two")[0] == 0
    waivers = load_judgements(path / "judgements.yaml").batches[1].waivers
    assert [w.reason for w in waivers] == ["two"]


@pytest.mark.parametrize(
    ("args", "said"),
    [
        (("z", "--after", "a", "--reason", "r"), "z"),  # an unknown batch
        (("b", "--after", "c", "--reason", "r"), "does not come after"),  # not in `after`
        (("b", "--after", "a", "--reason", "  "), "needs a reason"),  # an empty reason
    ],
)
def test_waive_refuses_and_writes_nothing(
    state: tuple[Path, FakeGhClient], args: tuple[str, ...], said: str
) -> None:
    path, _ = state
    before = (path / "judgements.yaml").read_bytes()
    code, out = _waive(path, *args)
    assert code == 2 and said in out
    assert (path / "judgements.yaml").read_bytes() == before


def test_waive_refuses_an_unfinished_prerequisite(state: tuple[Path, FakeGhClient]) -> None:
    path, _ = state
    facts = _facts(_issue(1), _issue(2), _issue(3))  # a is proposed now
    (path / "facts.json").write_text(json.dumps(facts.to_json()), encoding="utf-8")
    before = (path / "judgements.yaml").read_bytes()
    code, out = _waive(path, "b", "--after", "a", "--reason", "r")
    assert code == 2 and "a is proposed" in out
    assert (path / "judgements.yaml").read_bytes() == before


def test_an_after_edit_keeps_the_waivers_of_the_prerequisites_that_stay(
    state: tuple[Path, FakeGhClient],
) -> None:
    """l-tests-r10, R9: `b` waits on `a` and `c`, both waived; `edit --after a --after d`
    keeps `a`'s waiver and drops `c`'s with `c`."""
    path, client = state
    for n in (1, 2, 3):
        client.add_issue(REPO, n)
    doc = yaml.safe_load((path / "judgements.yaml").read_text())
    doc["schema"] = 21
    doc["batches"].append({"id": "d", "title": "d", "ids": ["example-repo#3"]})
    doc["batches"][2]["ids"] = ["example-repo#1"]  # c: obsolete, as a is
    waived = [{"prerequisite": p, "stage": "obsolete", "reason": "r", "at": "2026-12-30T10:00:00Z"}
              for p in ("a", "c")]  # fmt: skip
    doc["batches"][1].update({"after": ["a", "c"], "waivers": waived})
    (path / "judgements.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    result = CliRunner().invoke(
        app, ["triage", "batch", "edit", "b", "--after", "a", "--after", "d", "--repo", REPO,
              "--dir", str(path)],
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    b = load_judgements(path / "judgements.yaml").batches[1]
    assert b.after == ["a", "d"] and [w.prerequisite for w in b.waivers] == ["a"]
