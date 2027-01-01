"""Label creation, the board's approval asks and the briefs (spec
2026-10-11-merge-train-safety §A "Label creation", "The walk", "Briefs and the
tripwire"; R4, R5, R6).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.ghclient import UnsupportedForgeOperation
from fr.labels import APPROVED_FR
from fr.triage.approval_labels import ensure_approval_label
from fr.triage.batch_dispatch import NO_APPROVAL_LINE, conflict_brief, render_brief
from fr.triage.kanban import build_board
from fr.triage.model import Batch, Facts, Judgements
from fr.triage.views import NEED_LABELS, needs_you
from typer.testing import CliRunner

from tests.unit.triage_board_fixtures import (
    DELIVERED,
    REPO,
    URL,
    batch,
    dispatch,
    facts,
    issue,
    j,
    judgements,
    pr,
)

# ------------------------------------------------------------------ label creation (R4)


class Labels:
    def __init__(self, *, exists: bool = False, unsupported: bool = False) -> None:
        self.exists, self.unsupported = exists, unsupported
        self.created: set[str] = set()  # the labels `ensure_labels` made, so each is checked alone
        self.calls: list[str] = []
        self.files: dict[str, str] = {}  # the default branch's files (contents API, R9)

    def read_file(self, repo: str, path: str) -> str:
        """The contents API at the default branch (R9): `files` serves `.fr/settings.yaml`."""
        from fr.gh import GhError

        if path not in self.files:
            raise GhError("gh: Not Found (HTTP 404)", stderr="gh: Not Found (HTTP 404)")
        return self.files[path]

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        """The contents API at *ref* (`GhClient.read_file_at_ref`): `files` at the default
        branch (`HEAD`); any other ref, `fr-config` included, holds nothing, as a repo with
        no configuration branch answers."""
        if ref != "HEAD":
            from fr.gh import GhError

            raise GhError("gh: Not Found (HTTP 404)", stderr="gh: Not Found (HTTP 404)")
        return self.read_file(repo, path)

    def label_exists(self, repo: str, name: str) -> bool:
        self.calls.append(f"exists {repo} {name}")
        if self.unsupported:
            raise UnsupportedForgeOperation("label_exists", "gitlab")
        return self.exists or name in self.created

    def ensure_labels(self, repo: str, labels: list[Any]) -> None:
        self.calls.append(f"create {repo} {[getattr(x, 'name', x) for x in labels]}")
        self.created.update(getattr(x, "name", x) for x in labels)


def test_p3_r2_labels_off_creates_no_label_and_says_so() -> None:
    client, said, seen = Labels(), [], set()  # type: ignore[var-annotated]
    client.files[".fr/settings.yaml"] = "forge:\n  labels: 'off'\n"
    ensure_approval_label(client, "o/r", said.append, seen=seen)
    assert client.calls == []
    off = "forge.labels: off (disabled by repo setting)"
    assert said == [
        f"label approved-fr not ensured on o/r: {off}",
        f"label ready-fr not ensured on o/r: {off}",
    ]


def test_a_missing_label_is_created_once_per_repo_and_said() -> None:
    client, said, seen = Labels(), [], set()  # type: ignore[var-annotated]
    ensure_approval_label(client, "o/r", said.append, seen=seen)
    ensure_approval_label(client, "o/r", said.append, seen=seen)
    # `ready-fr` (triage-intake R8) is ensured beside `approved-fr`, once each per repo
    assert client.calls == [
        "exists o/r approved-fr",
        "create o/r ['approved-fr']",
        "exists o/r ready-fr",
        "create o/r ['ready-fr']",
    ]
    assert said == ["created label approved-fr on o/r", "created label ready-fr on o/r"]


def test_an_existing_label_is_silent() -> None:
    client, said = Labels(exists=True), []  # type: ignore[var-annotated]
    ensure_approval_label(client, "o/r", said.append, seen=set())
    assert client.calls == ["exists o/r approved-fr", "exists o/r ready-fr"] and said == []


def test_preapproved_fr_is_created_only_for_a_repo_with_an_approvers_list() -> None:
    client, said = Labels(), []  # type: ignore[var-annotated]
    ensure_approval_label(client, "o/r", said.append, seen=set(), listed=True)
    assert client.created == {"approved-fr", "ready-fr", "preapproved-fr"}
    assert "created label preapproved-fr on o/r" in said


def test_a_forge_that_cannot_check_labels_warns_and_never_fails() -> None:
    said: list[str] = []
    ensure_approval_label(Labels(unsupported=True), "o/r", said.append, seen=set())
    assert len(said) == 2 and all(line.startswith("warning:") and "o/r" in line for line in said)
    assert "approved-fr" in said[0] and "ready-fr" in said[1]


def test_a_forge_error_warns_too() -> None:
    from fr.gh import GhError

    class Refuses(Labels):
        def ensure_labels(self, repo: str, labels: list[Any]) -> None:
            raise GhError("HTTP 403", returncode=1)

    said: list[str] = []
    ensure_approval_label(Refuses(), "o/r", said.append, seen=set())
    assert said[0].startswith("warning:")


def test_a_failing_approved_label_ensure_still_creates_ready_fr_with_a_warning() -> None:
    """One label that cannot be created never hides the other (triage-intake R8)."""
    from fr.gh import GhError

    class RefusesApproved(Labels):
        def ensure_labels(self, repo: str, labels: list[Any]) -> None:
            if any(getattr(x, "name", x) == "approved-fr" for x in labels):
                raise GhError("HTTP 403", returncode=1)
            super().ensure_labels(repo, labels)

    client, said = RefusesApproved(), []  # type: ignore[var-annotated]
    ensure_approval_label(client, "o/r", said.append, seen=set())
    assert client.created == {"ready-fr"}
    assert client.calls[-2:] == ["exists o/r ready-fr", "create o/r ['ready-fr']"]
    assert len(said) == 2
    assert said[0].startswith("warning: cannot ensure label approved-fr on o/r")
    assert said[1] == "created label ready-fr on o/r"


def test_an_unreadable_labels_policy_says_one_line_per_label_and_writes_nothing() -> None:
    """`_labels_off`'s second branch: the settings file is unreadable, so the policy is
    unknown and fr writes no label, one line for each of the two."""
    client, said = Labels(), []  # type: ignore[var-annotated]
    client.files[".fr/settings.yaml"] = "forge: [not, a, mapping\n"
    ensure_approval_label(client, "o/r", said.append, seen=set())
    assert client.calls == []
    assert len(said) == 2
    assert said[0].startswith("label approved-fr not ensured on o/r: ")
    assert said[1].startswith("label ready-fr not ensured on o/r: ")


def _collect(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, labels: Labels) -> Any:
    from fr.commands import triage_cmd
    from fr.triage.collect import ClientForge

    from tests.unit.triage_fixtures import FakeForge

    fake = FakeForge(issues={"derio-net/super-fr": []}, prs={"derio-net/super-fr": []})
    forge = ClientForge(labels)  # type: ignore[arg-type]
    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    monkeypatch.setattr(triage_cmd, "collect_facts_counted", _collected(fake))
    result = CliRunner().invoke(
        app, ["triage", "collect", "--repo", "derio-net/super-fr", "--dir", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    return result


def test_collect_writes_no_label_and_says_which_repos_lack_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#1268: collect is a read. It never creates `approved-fr`; it counts the repos
    that lack it, which the first dispatch to each creates (R4's other call sites)."""
    labels = Labels()
    result = _collect(tmp_path, monkeypatch, labels)
    assert labels.calls == ["exists derio-net/super-fr approved-fr"]
    assert "1 repo lacks approved-fr; the first batch dispatch to it creates it" in result.output


def test_collect_is_silent_when_every_repo_has_the_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    labels = Labels(exists=True)
    result = _collect(tmp_path, monkeypatch, labels)
    assert labels.calls == ["exists derio-net/super-fr approved-fr"]
    assert "approved-fr" not in result.output


def test_collect_counts_no_repo_whose_labels_are_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    labels = Labels()
    labels.files[".fr/settings.yaml"] = "forge:\n  labels: 'off'\n"
    result = _collect(tmp_path, monkeypatch, labels)
    assert labels.calls == [] and "approved-fr" not in result.output


def _collected(fake: Any) -> Any:
    from datetime import UTC, datetime

    from fr.triage.collect import collect_facts_counted

    def run(forge: Any, scope: Any, **kw: Any) -> Any:
        return collect_facts_counted(fake, scope, **{**kw, "now": datetime.now(UTC)})

    return run


def test_init_scaffold_creates_the_label_on_a_github_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import init_cmd

    labels = Labels()
    monkeypatch.setattr(init_cmd, "approval_label_target", lambda root: (labels, "o/r"))
    monkeypatch.setattr(init_cmd, "scaffold_profile", lambda *a, **kw: tmp_path / "p")
    result = CliRunner().invoke(
        app, ["init", "scaffold", "--repo", str(tmp_path), "--profile", "dev", "--purpose", "x"]
    )
    assert result.exit_code == 0, result.output
    assert "create o/r ['approved-fr']" in labels.calls
    assert labels.calls[-1] == "create o/r ['ready-fr']"


@pytest.mark.parametrize("listed", [True, False])
def test_init_scaffold_creates_preapproved_fr_where_the_repo_lists_approvers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, listed: bool
) -> None:
    from fr.commands import init_cmd

    labels = Labels()
    labels.files[".fr/triage.yaml"] = "approvers: [op]\n" if listed else "pr_authors: [op]\n"
    monkeypatch.setattr(init_cmd, "approval_label_target", lambda root: (labels, "o/r"))
    init_cmd._ensure_approval_label(tmp_path)
    assert ("preapproved-fr" in labels.created) is listed


@pytest.mark.parametrize(
    ("origin", "slug"),
    [
        (None, None),
        ("https://github.com/derio-net/widgets.git", "derio-net/widgets"),
        ("git@github.com:derio-net/widgets.git", "derio-net/widgets"),
        ("https://gitlab.com/derio-net/widgets.git", None),
    ],
    ids=["no-origin", "github-https", "github-ssh", "gitlab"],
)
def test_init_scaffold_targets_only_a_github_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, origin: str | None, slug: str | None
) -> None:
    """p1-r3: the REAL `approval_label_target` (the autouse conftest stub undone)."""
    monkeypatch.undo()  # also undoes the suite's sandbox: set back what this reads
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("FR_FORGE_API", "graphql")
    from fr.commands import init_cmd
    from fr.real_ghclient import RealGhClient

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    if origin is not None:
        subprocess.run(["git", "-C", str(tmp_path), "remote", "add", "origin", origin], check=True)
    got = init_cmd.approval_label_target(tmp_path)
    if slug is None:
        assert got is None
    else:
        assert got is not None and got[1] == slug and isinstance(got[0], RealGhClient)


# ------------------------------------------------------------------ the board (R5)


def _one(*, labels: list[str] | None, events: list[dict[str, Any]] | None = None,
         judged: int = 9, **kw: Any) -> tuple[Facts, Judgements]:  # fmt: skip
    # Its run delivered (batch-merge-readiness R1) unless a test says otherwise.
    the_pr = pr(20, "feat/batch-x", labels=labels, **{**DELIVERED, **kw})
    f = facts(
        [issue(1, prs=[the_pr])], prs=[the_pr], schema=10, config={REPO: {"queue": {"ci": "push"}}}
    )  # a repo with no queue block holds all
    jd = judgements(
        {"widgets#1": j(1)},
        [batch("x", [1], wave=1, events=[dispatch("x"), *(events or [])])],
        schema=judged,
    )
    return f, jd


def test_a_green_unlabelled_batch_pr_asks_for_the_label_draft_or_not() -> None:
    for draft in (False, True):
        f, jd = _one(labels=[], is_draft=draft)
        (need,) = [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
        assert need.ref == "x" and need.href == f"{URL}/pull/20"
        assert need.text == "PR #20 is green: label it approved-fr to merge"


def test_a_labelled_green_pr_asks_nothing() -> None:
    f, jd = _one(labels=[APPROVED_FR.name])
    assert not [n for n in needs_you(f, jd) if n.kind == "approve-pr"]


def test_a_red_or_pending_pr_is_not_asked_for_approval() -> None:
    f, jd = _one(labels=[], checks={"pass": 1, "fail": 1, "pending": 0})
    assert not [n for n in needs_you(f, jd) if n.kind == "approve-pr"]


_APPROVED = {"kind": "approval", "at": "2026-10-01T12:00:00Z", "pr": 20, "head": "sha-old"}


def test_a_voided_approval_asks_for_a_re_label() -> None:
    f, jd = _one(labels=[APPROVED_FR.name], events=[_APPROVED])  # a head fr did not make
    (need,) = [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
    assert need.text == "PR #20 changed since you approved it at sha-old: re-label to merge"
    # after fr removed the label and recorded the void, the ask is the same
    voided = {**_APPROVED, "voided_at": "sha-20"}
    f, jd = _one(labels=[], events=[_APPROVED, voided])
    (need,) = [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
    assert "re-label to merge" in need.text


def test_need_labels_name_the_new_kinds_and_drop_ready_pr() -> None:
    assert {"approve-pr", "red-pr"} <= set(NEED_LABELS)
    assert not {"queue-ejected", "enqueue-refused"} & set(NEED_LABELS)  # R22: nothing enqueues
    assert "ready-pr" not in NEED_LABELS


def test_the_kanban_card_of_an_unapproved_green_member_awaits_approval() -> None:
    # Not delivered: a delivered one is the Reviewer lane's (batch-merge-readiness R4).
    f, jd = _one(labels=[], cursor=None, cursor_read=None)
    board = build_board(f, jd, {})
    (card,) = [c for col in board.columns for c in col.cards if c.batch.id == "x"]
    assert card.readiness is not None and card.readiness.kind == "not-delivered"  # R7
    assert card.hint == ""


# ------------------------------------------------------------------ the briefs (R6)


def _brief_inputs() -> tuple[Batch, Judgements, Facts]:
    f, jd = _one(labels=[])
    return jd.batches[0], jd, f


def test_the_dispatch_brief_says_never_to_add_the_label() -> None:
    b, jd, f = _brief_inputs()
    text = render_brief(b, jd, f, repo="example-org/widgets", closing_refs=["Closes #1"],
                        reserved_version=None)  # fmt: skip
    assert NO_APPROVAL_LINE in text
    assert NO_APPROVAL_LINE.startswith("Never merge a PR") and "`approved-fr`" in NO_APPROVAL_LINE


def test_the_conflict_brief_says_never_to_add_the_label() -> None:
    b, _, _ = _brief_inputs()
    text = conflict_brief(b, tests=None, pr=20, head="h", paths=["a.py"], branch="feat/batch-x",
                          base="origin/main", mirrors=[])  # fmt: skip
    assert NO_APPROVAL_LINE in text


def test_the_adopt_message_says_never_to_add_the_label() -> None:
    from fr.triage.batch_adopt import adopt_message

    b, _, _ = _brief_inputs()
    assert NO_APPROVAL_LINE in adopt_message(b, "item", "old", "new", None, None)


# ------------------------------------------------------------------ review fixes


def test_a_ci_none_repo_asks_for_the_label_with_no_check_at_all() -> None:
    """p1-r2: a `ci none` repo's PR has no checks; the driver holds it for the label,
    so the board must ask for it (and show the card awaiting approval)."""
    f, jd = _one(labels=[], checks={"pass": 0, "fail": 0, "pending": 0})
    assert not [n for n in needs_you(f, jd) if n.kind == "approve-pr"]  # CI repo: pending
    (need,) = [n for n in needs_you(f, jd, ci_none={REPO}) if n.kind == "approve-pr"]
    assert need.ref == "x"
    # The card's hint is a not-delivered PR's (a delivered one is the Reviewer lane's).
    f, jd = _one(labels=[], checks={"pass": 0, "fail": 0, "pending": 0}, cursor=None,
                 cursor_read=None)  # fmt: skip
    board = build_board(f, jd, {}, ci_none={REPO})
    (card,) = [c for col in board.columns for c in col.cards if c.batch.id == "x"]
    assert card.readiness is not None and card.readiness.kind == "not-delivered"


def test_the_page_threads_ci_none_to_needs_you() -> None:
    from fr.triage.render import render_overview

    f, jd = _one(labels=[], checks={"pass": 0, "fail": 0, "pending": 0})
    assert 'data-need="approve-pr"' not in render_overview(f, jd)
    assert 'data-need="approve-pr"' in render_overview(f, jd, ci_none={REPO})


def test_a_board_render_builds_one_snapshot_and_one_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p1-r8: the board's actions and its awaiting-approval cards share one plan."""
    from fr.triage import kanban

    counts = {"snapshot": 0, "pass": 0}
    real_snap, real_pass = kanban.drive_snapshot, kanban.drive_pass

    def snap(*a: Any, **kw: Any) -> Any:
        counts["snapshot"] += 1
        return real_snap(*a, **kw)

    def one_pass(*a: Any, **kw: Any) -> Any:
        counts["pass"] += 1
        return real_pass(*a, **kw)

    monkeypatch.setattr(kanban, "drive_snapshot", snap)
    monkeypatch.setattr(kanban, "drive_pass", one_pass)
    f, jd = _one(labels=[])
    build_board(f, jd, {})
    assert counts == {"snapshot": 1, "pass": 1}


def test_a_green_pr_whose_run_has_not_delivered_is_never_asked_for_the_label() -> None:
    """p1-r7, batch-merge-readiness R3, R4: while the run has not delivered, the board does not
    invite an approval `deliver` would void; it says what it waits for instead. A PR with no
    run cursor at all (R12) is the operator's: the Need names its next action."""
    from fr.triage.readiness import NO_CURSOR_ACTION

    running = {"run": "r1", "step": "deliver", "kind": "none", "unit": None}
    f, jd = _one(labels=[], cursor=running, cursor_read="read")
    assert not [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
    f, jd = _one(labels=[], cursor=None, cursor_read="read")
    (need,) = [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
    assert need.text == f"PR #20: no run cursor names feat/batch-x: {NO_CURSOR_ACTION}"
    assert "label it" not in need.text


@pytest.mark.parametrize("labels", [[], [APPROVED_FR.name]], ids=["unapproved", "approved"])
def test_a_cursor_the_driver_cannot_read_is_a_need_naming_its_remedy(labels: list[str]) -> None:
    """l-errors-r3: no clone, or a read that failed with a known cause, is the operator's
    (`readiness._mover`), approved or not; the Need says what to do, as the card does."""
    f, jd = _one(labels=labels, cursor=None, cursor_read="no-clone")
    (need,) = [n for n in needs_you(f, jd) if n.kind == "cursor-unread"]
    assert need.ref == "x" and need.href == f"{URL}/pull/20"
    assert need.text == f"PR #20: clone {REPO} on the driver host"
    why = "fetch of feat/batch-x failed: network down"
    f, jd = _one(labels=labels, cursor=None, cursor_read="unread", cursor_detail=why)
    (need,) = [n for n in needs_you(f, jd) if n.kind == "cursor-unread"]
    assert need.text == f"PR #20: fix what stops the run cursor being read: {why}"
    assert not [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
    assert "cursor-unread" in NEED_LABELS


def test_an_unread_cursor_with_no_cause_is_no_need_the_driver_reads_it_again() -> None:
    f, jd = _one(labels=[], cursor=None, cursor_read="unread")
    assert not [n for n in needs_you(f, jd) if n.kind == "cursor-unread"]


def test_a_green_pr_waiting_on_a_real_conflict_is_not_asked_for_approval() -> None:
    """queue-followups R2: its conflict Need speaks for it."""
    conflict = {"kind": "conflict", "at": "2026-10-01T12:00:00Z", "head": "sha-20",
                "paths": ["a.py"], "delivered": "session"}  # fmt: skip
    f, jd = _one(labels=[APPROVED_FR.name], events=[conflict], mergeable="CONFLICTING")
    assert not [n for n in needs_you(f, jd) if n.kind == "approve-pr"]


def test_an_ended_approval_asks_for_the_label_without_naming_a_push() -> None:
    """queue-followups R1: the label was removed at the approved head; no push voided it."""
    ended = {**_APPROVED, "at": "2026-10-01T13:00:00Z", "voided_at": "sha-old"}
    f, jd = _one(labels=[], events=[_APPROVED, ended], head_oid="sha-old")
    (need,) = [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
    assert need.text == "PR #20: approval ended (label removed): label it approved-fr to merge"


def test_a_fragment_void_asks_for_a_review_of_the_fragment_not_a_label() -> None:
    """spec 2026-12-batch-release-fragment-pin R7: the head did not move, and no label was
    removed: the change fragment changed."""
    void = {**_APPROVED, "at": "2026-10-01T13:00:00Z", "voided_at": "sha-old",
            "fragment": "d" * 64, "voided_by": "fragment"}  # fmt: skip
    f, jd = _one(labels=[], events=[_APPROVED, void], head_oid="sha-old", judged=20)
    (need,) = [n for n in needs_you(f, jd) if n.kind == "approve-pr"]
    assert need.text == (
        "PR #20: its change fragment changed since you approved it at sha-old: review it and "
        "re-label to merge"
    )
