"""A hand-written after-merge section in the live PR body is refused (spec
2026-12-01-post-merge-steps R4, R5)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.record.pr_body import (
    HEADING_OWED_DISCHARGED,
    HEADING_REVIEW_LENSES,
    REQUIRED_SECTIONS,
    handwritten_after_merge,
)
from fr.run.historical import HISTORICAL_HEADING
from fr.run.verdict import RunRefusal

MARKER = "<!-- rendered by fr for run r1; edit above this line only -->"


def _body(above: str, below: str = "") -> str:
    return f"Summary.\n\n{above}\n\n{MARKER}\n\n{below}\n"


@pytest.mark.parametrize(
    "line",
    [
        "## After merge (operator)",
        "**After merge:** run x",
        "**Post-merge**",
        "### Rollout",
        "  **Operator action:** do y",
        "# roll-out",
    ],
)
def test_a_hand_written_after_merge_line_is_returned(line: str) -> None:
    assert handwritten_after_merge(_body(line), minimal=False) == [line.strip()]


@pytest.mark.parametrize(
    "line",
    [
        "## Deployment notes",
        "The rollout is automatic.",
        "- **Note:** after merge nothing happens",
    ],
)
def test_a_summary_line_is_not_returned(line: str) -> None:
    assert handwritten_after_merge(_body(line), minimal=True) == []


@pytest.mark.parametrize(
    "heading",
    [
        *REQUIRED_SECTIONS,
        HEADING_REVIEW_LENSES,
        HEADING_OWED_DISCHARGED,
        HISTORICAL_HEADING,
        "## Tests",
    ],
)
def test_fr_rendered_headings_are_allowed(heading: str) -> None:
    assert handwritten_after_merge(_body(heading, heading), minimal=True) == []


def test_a_line_inside_a_fence_is_not_searched() -> None:
    assert handwritten_after_merge(_body("```\n## After merge\n```"), minimal=True) == []


def test_full_searches_above_the_marker_only_and_minimal_the_whole_body() -> None:
    body = _body("Nothing here.", "## After merge (operator)")
    assert handwritten_after_merge(body, minimal=False) == []
    assert handwritten_after_merge(body, minimal=True) == ["## After merge (operator)"]


# -- deliver (R4) --------------------------------------------------------------------------

STATE: Any = SimpleNamespace(run="r1", branch="feat/x", workflow="fr-goal@1", pr=None, steps={})


def _deliver(mp: pytest.MonkeyPatch, tmp_path: Path, live: str) -> None:
    import fr.run.deliver as deliver

    from tests.unit.test_run_verdict_deliver import _pr_gate

    _pr_gate(live=live)(mp, deliver, tmp_path)
    deliver.deliver_pr_gate(tmp_path, STATE, "https://example.com/o/r/pull/3", lambda _s: None)


def _sections() -> str:
    return "\n".join(REQUIRED_SECTIONS) + "\n"


def test_deliver_refuses_a_live_body_with_an_after_merge_section(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    live = "## After merge (operator)\n\nRun `x`.\n\n" + MARKER + "\n\n" + _sections()
    with pytest.raises(RunRefusal) as raised:
        _deliver(monkeypatch, tmp_path, live)
    assert raised.value.exit_code == 2
    text = " ".join(say.text for say in raised.value.lines)
    for part in ("## After merge (operator)", "ops.yaml", "## Manual operations", "EDIT-PR"):
        assert part in text, part


@pytest.mark.parametrize("heading", ["After merging", "After the merge", "Once merged"])
def test_handwritten_debug_step_names_the_declaration(monkeypatch, tmp_path, heading):
    """p4-r3: an @1 fix is sent to the plain reshape, which accepts @1."""
    monkeypatch.setattr(STATE, "workflow", "fr-debugging@1")
    with pytest.raises(RunRefusal) as raised:
        _deliver(monkeypatch, tmp_path, _body(f"## {heading}\nRun x", _sections()))
    text = " ".join(say.text for say in raised.value.lines)
    assert heading in text and "followup" in text and "ops.yaml" not in text
    assert "fr run reshape r1`" in text and "--reopen-debug" not in text


@pytest.mark.parametrize(
    ("workflow", "carrier"),
    [
        ("fr-goal@1", "the plan's ops.yaml that"),
        ("fr-debugging@1", "the reviewed debug followup (preview `fr run reshape r1`"),
        ("fr-debugging@2", "the reviewed debug followup (`fr run reshape r1 --reopen-debug`) that"),
    ],
)
def test_deliver_refuses_a_persons_commands_before_the_merge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, workflow: str, carrier: str
) -> None:
    """premerge-ops-coverage R24, l-tests-r1: the live body of a planned and of a debug run, each
    sent to a carrier that its version still accepts at `deliver`."""
    monkeypatch.setattr(STATE, "workflow", workflow)
    live = _body(
        "## Before merging\n\n```sh\ncurl -fsS https://example.com/x | sh\n```", _sections()
    )
    monkeypatch.setattr(STATE, "base_branch", "main", raising=False)
    monkeypatch.setattr(  # a schema-2 run reads the body with the PR's identity
        "fr.run.ci_evidence.delivery_pr",
        lambda *_a, **_k: {"url": "https://example.com/o/r/pull/3", "body": live},
    )
    with pytest.raises(RunRefusal) as raised:
        _deliver(monkeypatch, tmp_path, live)
    assert raised.value.exit_code == 2
    text = " ".join(say.text for say in raised.value.lines)
    for part in ("  ## Before merging\n", f"an op of {carrier}", "`rows:`", "EDIT-PR",
                 "`fr ops gate --run r1 --gate ops-pre`"):  # fmt: skip
        assert part in text, (part, text)


@pytest.mark.parametrize(
    ("workflow", "route"),
    [
        ("fr-debugging@1", "`fr run reshape r1`"),
        ("fr-debugging@2", "`fr run reshape r1 --reopen-debug`"),
        ("fr-goal@1", "the plan's ops.yaml"),
    ],
)
def test_after_merge_carrier_names_a_route_the_version_accepts(workflow, route):
    from fr.run.deliver import op_carrier

    assert route in op_carrier(SimpleNamespace(run="r1", workflow=workflow))


def test_deliver_passes_the_same_body_without_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _deliver(monkeypatch, tmp_path, "Summary.\n\n" + MARKER + "\n\n" + _sections())


@pytest.mark.parametrize("line", ["## Post-mortem", "## Merge notes", "**Deploy target:** x"])
def test_near_misses_in_a_summary_are_not_returned(line: str) -> None:
    """l-tests-r5: a heading that only resembles a step word is not refused."""
    assert handwritten_after_merge(_body(line), minimal=True) == []


# -- a person's work before the merge (spec 2026-12-batch-premerge-ops-coverage R24) ---------


@pytest.mark.parametrize(
    "section",
    [
        "### Before merging\n\n```sh\ngh api repos/o/r --jq .visibility\n```",
        "## Operator walk\n\nRun `kubectl apply -f walk.yaml`.",
        "**Manual steps**\n\n1. `gh pr checks 1 --watch`",
    ],
)
def test_a_hand_written_pre_merge_section_with_a_command_is_returned(section: str) -> None:
    from fr.record.pr_body import handwritten_before_merge

    heading = section.split("\n")[0]
    assert handwritten_before_merge(_body(section), minimal=False) == [heading]


@pytest.mark.parametrize(
    "section",
    [
        "### Before merging\n\nRead the notes.",
        "## Operator walk\n\n`fr ops gate --run r1 --gate ops-pre`",
        "**Manual steps**\n\n```\nfr tester gate --run r1 --yes\n```",
    ],
)
def test_no_command_or_only_fr_calls_is_not_returned(section: str) -> None:
    from fr.record.pr_body import handwritten_before_merge

    assert handwritten_before_merge(_body(section), minimal=True) == []


def test_fr_rendered_pre_merge_heading_is_allowed() -> None:
    from fr.record.pr_body import handwritten_before_merge

    rendered = "## Pre-merge verification owed\n\n- `x` (prerelease) — `gh api repos/o/r`"
    assert handwritten_before_merge(_body(rendered, rendered), minimal=True) == []


@pytest.mark.parametrize(
    "section",
    [
        # p1-r7: a bold lead's section ends at the first paragraph that is not its list or fence
        "**Pre-merge review:** done.\n\nRun `uv run pytest tests/unit` locally.",
        # an H1 is the document's title, never a section
        "# Read this before the merge\n\n`kubectl apply -f x.yaml`",
        # an HTML comment, as in a PR template, renders nothing
        "<!--\n## Before merging\n\n```sh\ngh api repos/o/r\n```\n-->",
        # a prompt sign before a tracked call
        "## Operator walk\n\n```sh\n$ fr ops gate --run r1 --gate ops-pre\n```",
    ],
)
def test_ordinary_text_is_not_a_pre_merge_section(section: str) -> None:
    from fr.record.pr_body import handwritten_before_merge

    assert handwritten_before_merge(_body(section), minimal=False) == []


@pytest.mark.parametrize(
    "command",
    [
        "fr ops status && kubectl delete ns prod",
        "fr ops status; kubectl delete ns prod",
        "fr ops status | sh",
        "fr ops apply $(kubectl get ns -o name) --yes",
    ],
)
def test_a_command_chained_after_a_tracked_call_is_returned(command: str) -> None:
    """p1-r7: only a chain whose every part is an `fr ops` or `fr tester` call is exempt."""
    from fr.record.pr_body import handwritten_before_merge

    section = f"## Operator walk\n\n```sh\n{command}\n```"
    assert handwritten_before_merge(_body(section), minimal=False) == ["## Operator walk"]


@pytest.mark.parametrize("joined", ["<id>;", "<id>&&", "<id>|"])
def test_an_operator_joined_to_a_bracket_still_splits_the_chain(joined: str) -> None:
    """p1-r17."""
    from fr.record.pr_body import handwritten_before_merge

    command = f"fr ops gate --run {joined} kubectl delete ns prod"
    section = f"## Operator walk\n\n```sh\n{command}\n```"
    assert handwritten_before_merge(_body(section), minimal=False) == ["## Operator walk"]


@pytest.mark.parametrize(
    "command", ["fr ops status 2>&1", "fr ops status &> out.log", "fr ops status >| out.log"]
)
def test_a_real_redirect_keeps_a_tracked_call_tracked(command: str) -> None:
    """p1-r17: a redirect is no chain."""
    from fr.record.pr_body import handwritten_before_merge

    section = f"## Operator walk\n\n```sh\n{command}\n```"
    assert handwritten_before_merge(_body(section), minimal=False) == []


@pytest.mark.parametrize(
    "section",
    [
        "**Before merging**\n\n`kubectl delete ns x`",
        "**Before merging**\n\nRun this:\n\n```sh\nkubectl delete ns x\n```",
    ],
)
def test_a_bold_lead_alone_on_its_line_is_a_heading(section: str) -> None:
    """p1-r18: its section runs to the next heading or bold lead."""
    from fr.record.pr_body import handwritten_before_merge

    assert handwritten_before_merge(_body(section), minimal=False) == ["**Before merging**"]


@pytest.mark.parametrize(
    "lead", ["**Before merging**:", "**Before merging** —", "**Before merging**."]
)
def test_a_bold_lead_with_only_punctuation_after_it_is_a_heading(lead: str) -> None:
    """p1-r22."""
    from fr.record.pr_body import handwritten_before_merge

    section = f"{lead}\n\n`kubectl delete ns x`"
    assert handwritten_before_merge(_body(section), minimal=False) == [lead]
