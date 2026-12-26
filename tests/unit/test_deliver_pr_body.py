"""`deliver` renders the PR body and refuses a PR missing a required section
(spec 2026-09-25-lean-cost-aware-process §5.C.4, §7 item 13) — so a PR like
#612, delivered with no out-of-scope section, cannot be delivered again."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.run.model import load_run_state

from tests.unit import fixture_templates
from tests.unit.record_support import (
    RUN,
    commit_all,
    fr,
    git,
    implement_record,
    issued_ticket,
    resolve_empty_lens_review,
    snapshot,
    started_run,
    write_record,
)

pytestmark = pytest.mark.own_artifacts

PR = "https://github.com/derio-net/super-fr/pull/1"


def _at_deliver(tmp_path: Path) -> Path:
    """A run whose `deliver` step is briefed: an independent copy of the worker's
    template (spec 2026-11-19-local-suite-cost §3.B), built once by `_build_at_deliver`."""
    fixture_templates.current().copy("at_deliver", _build_at_deliver, tmp_path)
    return tmp_path / "workspace"


def _build_at_deliver(tmp_path: Path, **inputs: str) -> None:
    if inputs:
        from tests.unit.record_support import _build_started_run

        _build_started_run(tmp_path, **inputs)
        root = tmp_path / "workspace"
    else:
        root = started_run(tmp_path)
    impl = implement_record(
        journal=[
            {"kind": "finding", "id": "p1-f1", "title": "edge case", "review_scope": "in"},
            {"kind": "finding", "id": "p1-f2", "title": "old debt", "review_scope": "out"},
        ],
        resolves=[
            {"id": "p1-f1", "state": "fixed", "body": "covered"},
            # Filed, so `deliver` finds it accounted for (exit-gates R9).
            {
                "id": "p1-f2",
                "state": "deferred",
                "body": "predates this change",
                "tracked_by": "derio-net/super-fr#99",
            },
        ],
    )
    step = ["run", "resolve", RUN, "--step"]
    rec = write_record(root, impl)
    assert (
        fr(root, [*step, "implement-phase", "--item", "phase/1", "--record", str(rec)]).exit_code
        == 0
    )  # one call: the resolve also briefs review-phase (R4)
    review = {
        "run": RUN, "step": "review-phase", "item": "phase/1", "outcome": "done",
        "journal": [{"kind": "review", "id": "r-p1", "title": "review", "body": "clean"}],
        "evidence": {"review": "r-p1", "reviewer": "reviewer-1"},
    }  # fmt: skip
    rec = write_record(root, review)
    out = fr(root, [*step, "review-phase", "--item", "phase/1", "--record", str(rec)])
    assert out.exit_code == 0, out.output
    # One call (R4): the same resolve runs journal-check and briefs lens-review;
    # its set is empty, so it resolves with no reviewer and briefs deliver.
    assert load_run_state(root, RUN).steps["lens-review"].state == "running"
    resolve_empty_lens_review(root)
    assert load_run_state(root, RUN).steps["deliver"].state == "running"
    account_seeded_row(root)
    commit_all(root, "at deliver")
    (root / "suite.log").write_text("1 passed in 0.01s\n")
    # the self-check: a template built wrong fails here, naming itself (review p2-r1)
    from fr.run.code_tree import newest_code_mtime

    assert load_run_state(root, RUN).steps["deliver"].state == "running", "deliver not briefed"
    assert git(root, "status", "--porcelain").strip() == "?? suite.log", "tree not at deliver"
    newest = newest_code_mtime(root, None, ignore=[root / "suite.log"])
    assert newest is not None
    assert (root / "suite.log").lstat().st_mtime >= newest[0], (
        f"suite.log is older than {newest[1]}: deliver would refuse it as stale"
    )


def account_seeded_row(root: Path) -> None:
    """The seeded `unwired` row cites the spec, so `deliver` asks where its rest
    is tracked (exit-gates R9): give it an issue."""
    from tests.unit.record_support import SEEDED_ROW

    out = fr(
        root,
        [
            *("acceptance", "set-status", "--id", SEEDED_ROW, "--status", "unwired"),
            *("--issue", "derio-net/super-fr#98", "--notes", "the rest is tracked"),
        ],
    )
    assert out.exit_code == 0, out.output


def _deliver(root: Path, *, ticket: str | None = None):
    data = {
        "run": RUN, "step": "deliver", "outcome": "done",
        "emitted": {"pr": PR}, "evidence": {"tests": "suite.log"},
    }  # fmt: skip
    # A record names the ticket of the attempt it answers (spec 2026-12-batch-workflow-solo
    # §C), the one open now unless the caller names another.
    data["ticket"] = ticket if ticket is not None else issued_ticket(root, "deliver")
    rec = write_record(root, data)
    return rec, fr(root, ["run", "resolve", RUN, "--step", "deliver", "--record", str(rec)])


def _body(root: Path) -> Path:
    return root / ARTIFACT_ROOT / "runs" / f"{RUN}.records" / "pr-body.md"


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    import fr.gh

    served: dict[str, str] = {}

    def view_pr_body(ref: str, *, cwd: Path | None = None) -> str:
        served["ref"] = ref
        return served["body"]

    monkeypatch.setattr(fr.gh, "view_pr_body", view_pr_body)
    monkeypatch.setattr("fr.real_ghclient.RealGhClient.list_sub_issues", lambda *_: ())
    return served


def test_deliver_renders_the_body_and_refuses_a_pr_missing_the_out_of_scope_section(
    tmp_path: Path, live: dict[str, str]
) -> None:
    root = _at_deliver(tmp_path)
    live["body"] = "## Summary\n\nshipped\n\n## Findings\n\n- p1-f1\n"

    rec, out = _deliver(root)

    assert out.exit_code == 2, out.output
    assert "Out-of-scope findings" in out.output
    assert live["ref"] == PR
    body = _body(root).read_text()
    for heading in ("## Findings", "## Out-of-scope findings", "## Proportionality", "## Cost"):
        assert heading in body, heading
    findings, out_of_scope = body.split("## Out-of-scope findings")
    assert "p1-f1" in findings.split("## Findings")[1]
    assert "p1-f2" in out_of_scope.split("## Proportionality")[0]
    assert load_run_state(root, RUN).steps["deliver"].state == "running"
    assert rec.exists()


def test_a_pr_with_every_section_delivers(tmp_path: Path, live: dict[str, str]) -> None:
    root = _at_deliver(tmp_path)
    live["body"] = "never read before the render"
    _deliver(root)  # renders pr-body.md, refused: the live body lacks every section
    live["body"] = _body(root).read_text()

    rec, out = _deliver(root)

    assert out.exit_code == 0, out.output
    assert load_run_state(root, RUN).steps["deliver"].state == "done"
    assert not rec.exists() and not _body(root).exists()


def test_no_out_of_scope_findings_renders_none(tmp_path: Path) -> None:
    from fr.record.pr_body import missing_sections, render_out_of_scope

    assert render_out_of_scope([]) == "None."
    assert missing_sections("## Findings\n## Out-of-scope findings\nNone.\n") == [
        "## Requirements",
        "## Shape of the change",
        "## Pre-merge verification owed",
        "## Post-merge verification owed",
        "## Manual operations",
        "## PR settle",
        "## Proportionality",
        "## Cost",
    ]


def test_an_unreadable_pr_refuses_and_changes_nothing_but_the_render(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.gh

    root = _at_deliver(tmp_path)

    def boom(ref: str, *, cwd: Path | None = None) -> str:
        raise fr.gh.GhError("no pull requests found")

    monkeypatch.setattr(fr.gh, "view_pr_body", boom)
    before = snapshot(root)

    _rec, out = _deliver(root)

    assert out.exit_code == 2, out.output
    assert "pr-body.md" in out.output
    after = snapshot(root)
    changed = {k for k in after if before.get(k) != after[k]} | (set(before) - set(after))
    assert changed <= {
        f"{ARTIFACT_ROOT}/runs/{RUN}.records/pr-body.md",
        f"{ARTIFACT_ROOT}/runs/{RUN}.records/deliver.yaml",
    }


# --- the spec is the contract (spec 2026-09-29 §A): no input sections ------


_REMOVED_SECTIONS = (
    "## Built without operator confirmation",
    "## Input coverage",
    "## Design inventory",
)


def test_the_required_sections_carry_no_input_section() -> None:
    from fr.record.pr_body import REQUIRED_SECTIONS

    assert REQUIRED_SECTIONS == (
        "## Requirements",
        "## Findings",
        "## Out-of-scope findings",
        "## Shape of the change",
        "## Pre-merge verification owed",
        "## Post-merge verification owed",
        "## Manual operations",
        "## PR settle",
        "## Proportionality",
        "## Cost",
    )


def test_a_live_body_missing_the_post_merge_section_is_refused() -> None:
    from fr.record.pr_body import REQUIRED_SECTIONS, missing_sections

    dropped = "## Post-merge verification owed"
    body = "\n\n".join(h for h in REQUIRED_SECTIONS if h != dropped)

    assert missing_sections(body) == [dropped]


def test_the_body_renders_post_merge_rows_and_tests_and_no_input_section(
    tmp_path: Path, live: dict[str, str]
) -> None:
    """R7: the Post-merge and Tests sections survive the input layer's removal."""
    from fr.record.pr_body import REQUIRED_SECTIONS, render_pr_body

    from tests.unit.requirements_support import row, write_matrix

    root = _at_deliver(tmp_path)
    write_matrix(
        root,
        [
            row("docs/spec.md", status="unwired"),
            row("docs/spec.md", rid="live-run", status="not-implemented", verify="live"),
        ],
    )
    live["body"] = "never read before the render"
    _deliver(root)  # records `tests`, then refuses: the live body lacks every section

    body = render_pr_body(root, load_run_state(root, RUN))

    positions = [body.index(h) for h in REQUIRED_SECTIONS]
    assert positions == sorted(positions)
    for heading in _REMOVED_SECTIONS:
        assert heading not in body
    owed = body.split("## Post-merge verification owed")[1].split("## ")[0]
    assert "`live-run`" in owed and "live-run acceptance" in owed
    assert "req-r1" not in owed
    findings = body.split("## Findings")[1].split("## Out-of-scope findings")[0]
    assert "p1-f1" in findings


# --- R9: historical reviews are listed by name (spec 2026-10-05 §D) -----------


def _mark_historical(root: Path) -> None:
    """Phase 1's review as adoption infers one: `reviewer=historical`."""
    from fr.run import tickets, units
    from fr.run.model import save_run_state

    state = load_run_state(root, RUN)
    record = units.with_evidence(
        state.steps["implement"], "phase/1/review-phase", {"reviewer": "historical"}
    )
    # Model adoption before delivery was issued. A later hand edit to this cursor
    # would correctly fail the ticket check before the live body was even read.
    state = state.model_copy(update={"steps": {**state.steps, "implement": record}})
    attempt = units.open_attempt(state.steps["deliver"], "step/deliver")
    assert attempt and attempt.ticket
    issued = tickets.sealed(state, "step/deliver", attempt, attempt.ticket)
    cursor = save_run_state(root, issued)
    git(root, "commit", "-qm", "historical review", "--only", "--", str(cursor))


def test_the_body_lists_historical_reviews_when_a_unit_carries_one(tmp_path: Path) -> None:
    from fr.record.pr_body import render_pr_body

    root = _at_deliver(tmp_path)
    assert "## Historical reviews" not in render_pr_body(root, load_run_state(root, RUN))
    _mark_historical(root)

    body = render_pr_body(root, load_run_state(root, RUN))

    section = body.split("## Historical reviews")[1].split("## ")[0]
    assert "phase 1 — journal r-p1" in section


def test_missing_sections_reports_a_required_extra_heading() -> None:
    from fr.record.pr_body import REQUIRED_SECTIONS, missing_sections

    body = "\n\n".join(REQUIRED_SECTIONS)

    assert missing_sections(body) == []
    assert missing_sections(body, required=(*REQUIRED_SECTIONS, "## Historical reviews")) == [
        "## Historical reviews"
    ]


def test_deliver_refuses_a_live_body_lacking_the_historical_section(
    tmp_path: Path, live: dict[str, str]
) -> None:
    root = _at_deliver(tmp_path)
    _mark_historical(root)
    live["body"] = "never read before the render"
    _deliver(root)  # renders pr-body.md, refused
    rendered = _body(root).read_text()
    head, tail = rendered.split("## Historical reviews")
    live["body"] = head + "## " + tail.split("## ", 1)[1]

    _, out = _deliver(root)

    assert out.exit_code == 2, out.output
    assert "## Historical reviews" in out.output
    live["body"] = rendered

    _, out = _deliver(root)

    assert out.exit_code == 0, out.output


def test_deliver_refuses_a_live_body_that_keeps_the_heading_but_drops_the_list(
    tmp_path: Path, live: dict[str, str]
) -> None:
    # Review p2-r1: the operator's ok is given against the LIST of historical
    # reviews, so an emptied section is as much a refusal as a missing one.
    root = _at_deliver(tmp_path)
    _mark_historical(root)
    live["body"] = "never read before the render"
    _deliver(root)  # renders pr-body.md, refused
    rendered = _body(root).read_text()
    head, tail = rendered.split("## Historical reviews")
    live["body"] = head + "## Historical reviews\n\nNone.\n\n## " + tail.split("## ", 1)[1]

    _, out = _deliver(root)

    assert out.exit_code == 2, out.output
    assert "- phase 1 — journal" in " ".join(out.output.split())
