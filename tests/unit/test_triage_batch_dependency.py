"""A batch's `after` on a batch whose PR carries `ops-post` waits for that gate (spec
2026-12-09-gates-and-queue R29e): met only once every instance passed, never at the merge
alone, and not met while the dependency's labels cannot be read."""

from __future__ import annotations

from typing import Any

import pytest
from fr.triage.batch import dependency_state_at
from fr.triage.model import Batch

B = Batch.model_validate({"id": "b", "title": "b", "ids": ["r#1"], "after": ["a"]})


def meets(stage: str, **kw: Any) -> bool:
    """Whether B's `after` on `a`, at *stage*, is met (`dependency_state_at`)."""
    return dependency_state_at(B, "a", stage, **kw) == "satisfied"


def test_a_merged_dependency_with_no_ops_post_is_met_at_the_merge() -> None:
    assert meets("merged", labels=())
    assert meets("merged", labels=("gate:tester",))
    assert meets("merged")  # no labels given: as before


def test_a_held_ops_post_instance_keeps_the_dependency_unmet() -> None:
    assert not meets("merged", labels=("gate:ops-post",))
    assert not meets(
        "merged", labels=("gate:ops-post@prod", "gate:ops-post", "gate:ops-post-passed")
    )


def test_every_instance_passed_meets_it() -> None:
    held = ("gate:ops-post", "gate:ops-post@prod")
    passed = ("gate:ops-post-passed", "gate:ops-post@prod-passed")
    assert meets("merged", labels=(*held, *passed))


def test_an_old_devops_hold_is_an_ops_post_hold() -> None:
    assert not meets("merged", labels=("gate:devops",))
    assert meets("merged", labels=("gate:devops", "gate:devops-passed"))


def test_a_malformed_ops_post_hold_keeps_it_unmet() -> None:
    assert not meets("merged", labels=("gate:ops-post@Prod",))


def test_unread_labels_are_not_met() -> None:
    assert not meets("merged", labels=None)


def test_an_unmerged_dependency_is_not_met_whatever_its_labels() -> None:
    assert not meets("pr-open", labels=())
    # 2026-12-batch-prerequisite-ancestry R10: obsolete has no landing, so it no longer meets it
    assert dependency_state_at(B, "a", "obsolete", labels=None) == "unsatisfiable"


def test_dependency_state_says_why_it_waits() -> None:
    from fr.triage.batch import dependency_why

    assert "gate:ops-post@prod" in dependency_why("merged", ("gate:ops-post@prod",))
    assert "cannot be read" in dependency_why("merged", None)
    assert dependency_why("merged", ()) == ""
    assert "gate:ops-post" in dependency_why("partial", ("gate:ops-post",))  # a waived partial


def test_a_merged_pr_never_read_is_told_by_the_gated_prs_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A finished batch's merged PR carries no labels in facts: `gated_prs` says whether it
    still holds a gate, and a failed read of it is unknown."""
    from types import SimpleNamespace

    from fr.triage import batch as batch_mod
    from fr.triage.model import GatedUnread, PullRequest

    repo = "derio-net/super-fr"
    pr = PullRequest(repo=repo, number=7, title="t", state="MERGED", is_draft=False,
                     url="u", head_ref="feat/batch-b", head_oid="h")  # fmt: skip
    monkeypatch.setattr(batch_mod, "batch_pr", lambda _b, _f: pr)

    def facts(**kw: object) -> object:
        return SimpleNamespace(
            **{
                "gated_prs": [],
                "passed_prs": [],
                "passed_cut": {},
                "gated_unread": [],
                "warnings": [],
                **kw,
            }
        )

    assert batch_mod.dependency_labels(None, facts()) == []  # type: ignore[arg-type]
    gated = pr.model_copy(update={"labels": ["gate:ops-post"]})
    got = batch_mod.dependency_labels(None, facts(gated_prs=[gated]))  # type: ignore[arg-type]
    assert got == ["gate:ops-post"]
    unread = GatedUnread(repo=repo, why="HTTP 502")
    assert batch_mod.dependency_labels(None, facts(gated_unread=[unread])) is None  # type: ignore[arg-type]


def test_a_gated_read_at_its_limit_leaves_a_merged_dependency_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p3-r3: a gated-PR list that returned its limit may have cut off this PR's hold, so the
    dependency's labels are unknown (`after` not met), never "none held"."""
    from types import SimpleNamespace

    from fr.triage import batch as batch_mod
    from fr.triage.model import PullRequest, Truncation

    repo = "derio-net/super-fr"
    pr = PullRequest(repo=repo, number=7, title="t", state="MERGED", is_draft=False,
                     url="u", head_ref="feat/batch-b", head_oid="h")  # fmt: skip
    monkeypatch.setattr(batch_mod, "batch_pr", lambda _b, _f: pr)
    cut = Truncation(source="gated-prs", target=repo, limit=200)
    facts = SimpleNamespace(
        gated_prs=[], passed_prs=[], passed_cut={}, gated_unread=[], warnings=[cut]
    )
    assert batch_mod.dependency_labels(None, facts) is None  # type: ignore[arg-type]
    assert not meets("merged", labels=None)
    other = SimpleNamespace(gated_prs=[], passed_prs=[], passed_cut={}, gated_unread=[], warnings=[
        Truncation(source="gated-prs", target="o/other", limit=200)])  # fmt: skip
    assert batch_mod.dependency_labels(None, other) == []  # type: ignore[arg-type]
