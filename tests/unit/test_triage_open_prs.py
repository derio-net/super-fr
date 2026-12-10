from __future__ import annotations

import json

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.triage.collect import collect_facts
from fr.triage.errors import ForgeError, TriageError
from fr.triage.model import Scope, load_facts

from tests.unit.triage_fixtures import NOW, FakeForge

SCOPE = Scope(kind="repo", target="example.com/repo")


def _pr(
    number: int,
    *,
    checks: list[dict] | None = None,
    refs: list[dict] | None = None,
    mergeable: str = "MERGEABLE",
) -> dict:
    return {
        "number": number,
        "title": f"PR {number}",
        "state": "OPEN",
        "isDraft": False,
        "mergedAt": None,
        "url": f"https://example.com/pr/{number}",
        "headRefName": "topic",
        "closingIssuesReferences": refs or [],
        "files": [],
        "statusCheckRollup": checks or [],
        "mergeable": mergeable,
        "mergeStateStatus": "CLEAN",
        "reviewDecision": "APPROVED",
    }


def test_open_prs_use_a_separate_bulk_call_and_reduce_checks() -> None:
    linked = {"repository": {"owner": {"login": "example.com"}, "name": "repo"}, "number": 7}
    forge = FakeForge(
        issues={"example.com/repo": [{"number": 7, "title": "issue", "labels": [], "url": "u"}]},
        prs={
            "example.com/repo": [
                _pr(
                    1, checks=[{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}], refs=[linked]
                ),
                _pr(2, checks=[{"conclusion": "PENDING"}], mergeable="UNKNOWN"),
            ]
        },
    )
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert forge.called("list_prs") == [{"repo": "example.com/repo", "state": "all", "limit": 200}]
    assert forge.called("list_open_prs") == [{"repo": "example.com/repo", "limit": 200}]
    assert facts.issues[0].prs[0].number == 1
    assert [p.number for p in facts.prs] == [2]
    assert facts.prs[0].checks == {"pass": 0, "fail": 0, "pending": 1}
    assert facts.prs[0].mergeable == "UNKNOWN"


def test_schema_one_facts_are_refused_with_collect_remedy(tmp_path) -> None:
    path = tmp_path / "facts.json"
    path.write_text(json.dumps({"schema": 1}), encoding="utf-8")
    with pytest.raises(TriageError, match=r"facts\.json.*re-run collect"):
        load_facts(path)


def test_captured_open_pr_shape_parses_with_summary_and_unknown_merge() -> None:
    from pathlib import Path

    from fr.triage.collect import parse_prs

    fixture = (
        Path(__file__).resolve().parent.parent / "fixtures" / "triage" / "super-fr-open-prs.json"
    )
    raw = json.loads(fixture.read_text(encoding="utf-8"))
    ((pr, refs),) = parse_prs("derio-net/super-fr", raw)

    assert pr.state == "OPEN"
    # Each check ran twice on the captured head: counted once (super-fr#1051).
    distinct = {(c["workflowName"], c["name"]) for c in raw[0]["statusCheckRollup"]}
    assert len(distinct) < len(raw[0]["statusCheckRollup"])
    assert pr.checks == {"pass": len(distinct), "fail": 0, "pending": 0}
    assert pr.mergeable == raw[0]["mergeable"]
    assert pr.merge_state == raw[0]["mergeStateStatus"]
    assert pr.review is None  # captured reviewDecision is "" (no review)
    assert refs == []


def test_same_pr_number_in_two_repos_dedupes_per_repo() -> None:
    org = Scope(kind="org", target="example.com")
    linked = {"repository": {"owner": {"login": "example.com"}, "name": "alpha"}, "number": 9}
    forge = FakeForge(
        issues={
            "example.com/alpha": [{"number": 9, "title": "issue", "labels": [], "url": "u"}],
            "example.com/beta": [],
        },
        prs={
            "example.com/alpha": [_pr(5, refs=[linked])],
            "example.com/beta": [_pr(5)],
        },
        repos=[{"name": "alpha", "isArchived": False}, {"name": "beta", "isArchived": False}],
    )
    facts = collect_facts(forge, org, now=NOW)

    assert [(p.repo, p.number) for p in facts.prs] == [("example.com/beta", 5)]


def test_open_pr_anchor_uses_spec_before_debug_and_reads_its_head_body() -> None:
    pr = _pr(2)
    pr["headRefName"] = "feature/spec"
    pr["files"] = [
        {"path": f"{ARTIFACT_ROOT}/journals/debug/incident.md"},
        {"path": f"{ARTIFACT_ROOT}/specs/intent.md"},
    ]
    forge = FakeForge(
        issues={"example.com/repo": []},
        prs={"example.com/repo": [pr]},
        file_bodies={
            ("example.com/repo", f"{ARTIFACT_ROOT}/specs/intent.md", "feature/spec"): "intent"
        },
    )

    got = collect_facts(forge, SCOPE, now=NOW).prs[0]

    assert (got.anchor, got.anchor_path, got.anchor_body, got.anchor_reason) == (
        "spec",
        f"{ARTIFACT_ROOT}/specs/intent.md",
        "intent",
        None,
    )
    assert forge.anchor_reads() == [
        {
            "repo": "example.com/repo",
            "path": f"{ARTIFACT_ROOT}/specs/intent.md",
            "ref": "feature/spec",
        }
    ]


def test_open_pr_anchor_accepts_debug_journal_and_plan_meta_spec_ref() -> None:
    debug = _pr(2)
    debug["files"] = [{"path": f"{ARTIFACT_ROOT}/journals/debug/incident.md"}]
    meta = _pr(3)
    meta["files"] = [{"path": f"{ARTIFACT_ROOT}/plans/intent/_meta.yaml"}]
    forge = FakeForge(
        issues={"example.com/repo": []},
        prs={"example.com/repo": [debug, meta]},
        file_bodies={
            ("example.com/repo", f"{ARTIFACT_ROOT}/journals/debug/incident.md", "topic"): "symptom",
            (
                "example.com/repo",
                f"{ARTIFACT_ROOT}/plans/intent/_meta.yaml",
                "topic",
            ): f"spec: {ARTIFACT_ROOT}/specs/intent.md\n",
        },
    )

    prs = collect_facts(forge, SCOPE, now=NOW).prs

    assert [(p.anchor, p.anchor_path) for p in prs] == [
        ("debug", f"{ARTIFACT_ROOT}/journals/debug/incident.md"),
        ("spec", f"{ARTIFACT_ROOT}/specs/intent.md"),
    ]


def test_open_pr_anchor_is_unanchored_without_a_matching_file_or_after_forge_error() -> None:
    none = _pr(2)
    none["files"] = [{"path": "src/engine.py"}]
    broken = _pr(3)
    broken["files"] = [{"path": f"{ARTIFACT_ROOT}/specs/intent.md"}]
    forge = FakeForge(
        issues={"example.com/repo": []},
        prs={"example.com/repo": [none, broken]},
        file_bodies={
            ("example.com/repo", f"{ARTIFACT_ROOT}/specs/intent.md", "topic"): ForgeError(
                "HTTP 502"
            )
        },
    )

    prs = collect_facts(forge, SCOPE, now=NOW).prs

    assert [(p.anchor, p.anchor_reason) for p in prs] == [
        ("unanchored", "no matching intent file"),
        ("unanchored", "HTTP 502"),
    ]
    assert forge.anchor_reads() == [
        {"repo": "example.com/repo", "path": f"{ARTIFACT_ROOT}/specs/intent.md", "ref": "topic"}
    ]


def test_open_pr_anchor_body_is_capped_and_cross_repo_closing_ref_is_not_an_anchor() -> None:
    pr = _pr(2, refs=[{"repository": {"owner": {"login": "other"}, "name": "repo"}, "number": 8}])
    pr["files"] = [{"path": f"{ARTIFACT_ROOT}/specs/intent.md"}]
    forge = FakeForge(
        issues={"example.com/repo": []},
        prs={"example.com/repo": [pr]},
        file_bodies={("example.com/repo", f"{ARTIFACT_ROOT}/specs/intent.md", "topic"): "x" * 2001},
    )

    got = collect_facts(forge, SCOPE, now=NOW).prs[0]

    assert got.anchor == "spec"
    assert len(got.anchor_body) == 2000


def test_closing_issue_anchor_wins_before_file_anchors() -> None:
    pr = _pr(
        2,
        refs=[{"repository": {"owner": {"login": "example.com"}, "name": "repo"}, "number": 8}],
    )
    pr["files"] = [{"path": f"{ARTIFACT_ROOT}/specs/intent.md"}]
    forge = FakeForge(
        issues={"example.com/repo": [{"number": 8, "title": "issue", "labels": [], "url": "u"}]},
        prs={"example.com/repo": [pr]},
    )

    facts = collect_facts(forge, SCOPE, now=NOW)

    assert facts.prs == []
    assert facts.issues[0].prs[0].anchor == "issue"
    assert forge.anchor_reads() == []


def test_a_linked_non_open_pr_carries_no_invented_checks_or_merge_state() -> None:
    """super-fr#648: a PR linked through `list_prs(state=all)` has no checks or
    merge state in its record; only the open-PR list carries them. Defaults
    that read as data ("0 checks, UNKNOWN") made a merged PR's facts look
    observed — the fields are `None` until the forge actually said them."""
    from fr.triage.collect import join_open, parse_prs

    base = {"title": "t", "isDraft": False, "url": "u", "closingIssuesReferences": []}
    linked = parse_prs(
        "o/r",
        [
            {**base, "number": 1, "state": "MERGED"},
            {**base, "number": 2, "state": "OPEN"},
        ],
    )
    open_list = parse_prs(
        "o/r",
        [
            {
                **base,
                "number": 2,
                "state": "OPEN",
                "statusCheckRollup": [{"conclusion": "SUCCESS"}],
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
            }
        ],
    )
    joined = {pr.number: pr for pr, _ in join_open(linked, [p for p, _ in open_list])}
    merged, live = joined[1], joined[2]
    assert (merged.checks, merged.mergeable, merged.merge_state) == (None, None, None)
    assert live.checks == {"pass": 1, "fail": 0, "pending": 0}
    assert (live.mergeable, live.merge_state) == ("MERGEABLE", "CLEAN")


# gh#936: who opened a PR, and from where, is what attributes it to a batch.


def test_every_pr_read_asks_for_its_author_and_origin() -> None:
    from fr import gh

    fields = gh.PR_LIST_FIELDS.split(",")
    assert "author" in fields and "isCrossRepository" in fields


def test_a_prs_author_and_origin_are_parsed_and_absence_stays_unknown() -> None:
    from fr.triage.collect import parse_prs

    own = {**_pr(1), "author": {"login": "operator"}, "isCrossRepository": False}
    fork = {**_pr(2), "author": {"login": "mallory"}, "isCrossRepository": True}
    unread = _pr(3)
    got = [(p.author, p.cross_repo) for p, _ in parse_prs("example.com/repo", [own, fork, unread])]
    assert got == [("operator", False), ("mallory", True), (None, None)]


def test_collect_records_the_authenticated_user_once() -> None:
    forge = FakeForge(issues={"example.com/repo": []}, prs={"example.com/repo": []}, viewer="me")
    facts = collect_facts(forge, SCOPE, now=NOW)
    assert facts.viewer == "me"
    assert forge.called("viewer_login") == [{}]


def _run(name: str, conclusion: str | None, started: str | None, **extra: object) -> dict:
    return {
        "__typename": "CheckRun",
        "name": name,
        "workflowName": "CI",
        "status": "COMPLETED" if conclusion else "IN_PROGRESS",
        "conclusion": conclusion or "",
        "startedAt": started,
        "completedAt": started if conclusion else None,
        **extra,
    }


def test_a_check_rerun_green_on_the_same_head_supersedes_its_failure() -> None:
    """super-fr#1051: the rollup lists every run on the head; only the latest counts."""
    from pathlib import Path

    from fr.triage.collect import parse_prs

    fixture = (
        Path(__file__).resolve().parent.parent
        / "fixtures"
        / "triage"
        / "super-fr-rerun-checks.json"
    )
    rollup = json.loads(fixture.read_text(encoding="utf-8"))
    assert {c["conclusion"] for c in rollup} >= {"FAILURE", "SUCCESS"}  # the stale runs are there
    ((pr, _),) = parse_prs("derio-net/super-fr", [_pr(1038, checks=rollup)])
    distinct = {(c["workflowName"], c["name"]) for c in rollup}
    assert pr.checks == {"pass": len(distinct), "fail": 0, "pending": 0}


@pytest.mark.parametrize("reverse", [False, True])
def test_the_latest_run_wins_whatever_order_the_rollup_lists_them(reverse: bool) -> None:
    from fr.triage.collect import parse_prs

    runs = [
        _run("test", "SUCCESS", "2026-10-06T17:00:00Z"),
        _run("test", "FAILURE", "2026-10-06T19:00:00Z"),
    ]
    ((pr, _),) = parse_prs("example.com/repo", [_pr(1, checks=runs[::-1] if reverse else runs)])
    assert pr.checks == {"pass": 0, "fail": 1, "pending": 0}


def test_a_queued_rerun_with_no_start_time_is_the_latest_run() -> None:
    """A re-run not yet started must read pending, never the old run's green."""
    from fr.triage.collect import parse_prs

    runs = [
        _run("test", "SUCCESS", "2026-10-06T17:00:00Z"),
        _run("test", None, None, status="QUEUED"),
    ]
    ((pr, _),) = parse_prs("example.com/repo", [_pr(1, checks=runs)])
    assert pr.checks == {"pass": 0, "fail": 0, "pending": 1}


def test_same_named_checks_of_different_workflows_and_status_contexts_stay_apart() -> None:
    from fr.triage.collect import parse_prs

    rollup = [
        _run("test", "SUCCESS", "2026-10-06T17:00:00Z"),
        _run("test", "FAILURE", "2026-10-06T17:00:00Z", workflowName="Nightly"),
        {
            "__typename": "StatusContext",
            "context": "ci/ext",
            "state": "FAILURE",
            "startedAt": "2026-10-06T17:00:00Z",
        },
        {
            "__typename": "StatusContext",
            "context": "ci/ext",
            "state": "SUCCESS",
            "startedAt": "2026-10-06T18:00:00Z",
        },
        {"conclusion": "SUCCESS"},  # no identity at all: counted, never merged
        {"conclusion": "SUCCESS"},
    ]
    ((pr, _),) = parse_prs("example.com/repo", [_pr(1, checks=rollup)])
    assert pr.checks == {"pass": 4, "fail": 1, "pending": 0}


@pytest.mark.parametrize("reverse", [False, True])
def test_runs_no_timestamp_orders_keep_the_worse_state(reverse: bool) -> None:
    """A tie never lets list order pick green over a failure (review of #1051)."""
    from fr.triage.collect import parse_prs

    rollup = [
        {"__typename": "StatusContext", "context": "ci/ext", "state": "FAILURE"},
        {"__typename": "StatusContext", "context": "ci/ext", "state": "SUCCESS"},
    ]
    ((pr, _),) = parse_prs("example.com/repo", [_pr(1, checks=rollup[::-1] if reverse else rollup)])
    assert pr.checks == {"pass": 0, "fail": 1, "pending": 0}
