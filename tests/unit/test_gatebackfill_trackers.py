"""P2.T1: tracker bodies, markers and the printed pass command (spec gate-backfill §F)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.archive_followups import owned_owed_key
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.gatebackfill import trackers as t

from tests.unit.gatebackfill_fixtures import ME

KEY = "plan:2026-04-02-fleet#p3"


def test_tracker_body_ends_with_the_pr_marker_then_the_owed_marker_and_is_owned() -> None:
    body = t.tracker_body(KEY, "fleet: phase 3", "ops-post", 41)
    lines = body.splitlines()
    assert lines[-2] == "<!-- fr-gate:ops-post pr:41 -->"
    assert lines[-1] == f"<!-- fr-owed:{KEY} -->"
    issue = {"number": 5, "body": body, "labels": ["fr:owed"], "author": {"login": ME}}
    assert owned_owed_key(issue, frozenset({ME})) == KEY


def test_fr_gate_marker_reads_only_an_exact_second_to_last_line() -> None:
    body = t.tracker_body(KEY, "x", "tester", 7)
    assert t.fr_gate_marker(body) == ("tester", 7)
    assert t.fr_gate_marker(body + "\n") == ("tester", 7)
    assert t.fr_gate_marker("a\n<!-- fr-gate:tester pr:7 -->\nb\nc") is None
    assert t.fr_gate_marker("a\n<!-- fr-gate:tester pr:7 x -->\n<!-- fr-owed:k -->") is None
    assert t.fr_gate_marker("<!-- fr-owed:k -->") is None


def test_the_pass_command_carries_notes_and_devops_names_a_run_or_the_escape() -> None:
    assert '--notes "' in t.pass_command("tester", 3)
    assert "--run" not in t.pass_command("tester", 3)
    assert t.pass_command("ops-post", 3).endswith("--no-run-evidence")
    assert t.pass_command("ops-post", 3, run_id="r-1").endswith("--run r-1")


def test_the_adopt_and_link_comments_end_with_their_markers() -> None:
    adopt = t.adopt_comment(KEY, "ops-post", 41)
    assert adopt.splitlines()[-1] == f"<!-- fr-gate-adopt:{KEY} gate:ops-post pr:41 -->"
    assert t.fr_adopt_marker(adopt) == (KEY, "ops-post", 41)
    assert t.fr_adopt_marker("nothing") is None
    link = t.link_comment(KEY, "example-org/widgets#9")
    assert link.splitlines()[-1] == f"<!-- fr-gate-link:{KEY} tracker:example-org/widgets#9 -->"


def test_run_for_head_is_none_without_a_cursor(tmp_path: Path) -> None:
    assert t.run_for_head(tmp_path, "feat/x") is None
    assert t.run_for_head(tmp_path, "") is None


@pytest.mark.parametrize("gate", ["tester", "ops-post"])
def test_body_names_the_delivering_pr(gate: str) -> None:
    assert f"Delivered by #12 (merged). Held by gate:{gate}" in t.tracker_body(KEY, "x", gate, 12)


# --- p2-r1: the key's own discharge command ---------------------------------------------------


def test_discharge_command_per_key_kind(tmp_path: Path) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path, owed_body

    from tests.unit.test_merge_evidence import _write_plan

    row_cmd = t.discharge_command("row:ops-walk", repo_root=tmp_path)
    assert row_cmd.startswith("fr acceptance set-status --id ops-walk --status walked --walk ")
    for flag in ("--harness", "--model", "--strategy"):
        assert f'{flag} "<' in row_cmd
    spec = tmp_path / f"{ARTIFACT_ROOT}/specs" / "2026-10-20-widget-design.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# Widget\n")
    out = t.discharge_command("spec:2026-10-20-widget#step4", repo_root=tmp_path)
    assert "fr closeout outcome --spec" in out and "--step 4 --ran" in out
    assert out.endswith("--supersede") and "--evidence" in out
    _write_plan(tmp_path, "2026-10-20-ops", [("manual", False)])
    plan = t.discharge_command("plan:2026-10-20-ops#p1", repo_root=tmp_path)
    assert plan.startswith(f"fr plan edit {ARTIFACT_ROOT}/plans/2026-10-20-ops --tick P1.")
    unchecked = t.discharge_command("issue:example-org/widgets#9", repo_root=tmp_path)
    assert "Refs example-org/widgets#9" in unchecked and "close " not in unchecked
    key = "row:ops-journal"
    entry = JournalEntry(
        kind="owed", scope="spec", id="owed-1", created="2026-10-11T10:00:00+00:00",
        title="owed", body=owed_body(what="w", why="y", how="h", key=key),
    )  # fmt: skip
    append_journal_entry(journal_path(tmp_path, "spec", "some-slug"), "some-slug", entry)
    got = t.discharge_command(key, repo_root=tmp_path)
    assert got.startswith(
        "fr journal resolve --scope spec --slug some-slug --id owed-1 --state fixed"
    )
    assert '--note "' in got and "--body" not in got


def test_p4_r2_resolve_run_omits_both_run_flags_for_devops_only() -> None:
    cmd = t.pass_command("ops-post", 3, resolve_run=True)
    assert "--run" not in cmd and "--no-run-evidence" not in cmd and '--notes "' in cmd
    assert t.pass_command("tester", 3, resolve_run=True) == t.pass_command("tester", 3)


# --- 2026-12-batch-forge-writes R7: any trusted login's trackers and comments are fr's own ---

OTHER = "fr-two"
STRANGER = "someone-else"
TWO = frozenset({ME, OTHER})


def _tracker(author: str, is_bot: bool | None = None) -> dict[str, object]:
    body = t.tracker_body(KEY, "t", "tester", 41)
    return {"number": 5, "body": body, "labels": ["fr:owed"],
            "author": {"login": author, "is_bot": is_bot}}  # fmt: skip


@pytest.mark.parametrize(
    ("author", "ours"),
    [(ME, True), (OTHER, True), ("FR-Two", True), (STRANGER, False), ("", False)],
)
def test_a_tracker_of_any_trusted_login_is_owned(author: str, ours: bool) -> None:
    assert (owned_owed_key(_tracker(author), TWO) == KEY) is ours
    assert t.is_ours(_tracker(author), TWO) is ours


def test_an_empty_trust_owns_nothing() -> None:
    assert owned_owed_key(_tracker(ME), frozenset()) is None


@pytest.mark.parametrize(("is_bot", "ours"), [(True, True), (False, False), (None, False)])
def test_a_listed_bot_owns_only_a_bots_tracker(is_bot: bool | None, ours: bool) -> None:
    assert (owned_owed_key(_tracker("x", is_bot), frozenset({"x[bot]"})) == KEY) is ours


@pytest.mark.parametrize(("is_bot", "ours"), [(True, True), (False, False), (None, False)])
def test_a_listed_bot_owns_only_a_bots_comments(is_bot: bool | None, ours: bool) -> None:
    """R8: a forge gives a bot's comment as the bare login and its account type; a person of
    that name adopts nothing."""
    listed = frozenset({"x[bot]"})
    texts = (
        t.adopt_comment(KEY, "tester", 41),
        t.adopt_discharged_comment(KEY, 41, "walked"),
    )
    comments = [{"author": "x", "is_bot": is_bot, "body": text} for text in texts]
    assert bool(t.adopt_states(comments, listed)) is ours
    assert bool(t.adopt_discharged(comments, listed)) is ours


def test_adopt_and_evidence_comments_of_any_trusted_login_count() -> None:
    comments = [
        {"author": OTHER, "body": t.adopt_comment(KEY, "tester", 41)},
        {"author": STRANGER, "body": t.adopt_comment("row:r-x", "tester", 41)},
        {"author": OTHER, "body": t.adopt_discharged_comment(KEY, 41, "walked")},
        {"author": STRANGER, "body": t.adopt_discharged_comment("row:r-x", 41, "forged")},
    ]
    assert t.adopt_states(comments, TWO) == {(KEY, "tester", 41): "held"}
    assert t.adopt_discharged(comments, TWO) == {(KEY, 41)}
    assert t.adopt_states(comments, frozenset({ME})) == {}
