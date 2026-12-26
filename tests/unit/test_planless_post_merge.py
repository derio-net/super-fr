"""A planless fix after its merge (spec 2026-12-batch-workflow-solo §D, R12, R13; review p5-r1,
p5-r2, p5-r3): its post-merge tester steps are walked and recorded bound to the run, the
landing and the reviewed obligations before `fr gate pass` passes their instance; a removed or
hand-moved gate label never stops that pass; and its post-merge ops run only once the PR
merged at the head its obligations bind, after every earlier landing's.

The run is a real delivered schema-2 debug run (`test_solo_debug._delivering`); the forge is
`FakeGhClient`, carrying the obligations marker the run's delivery published."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import gate_cmd
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.test_ops_run_source import _commit
from tests.unit.test_solo_debug import _delivering

REPO = "derio-net/super-fr"
LAND = "c" * 40
TESTER = {
    "schema_version": 1,
    "tester": [
        {"id": "inspect", "phase": "post-merge", "action": "Inspect it", "expect": "All ready"}
    ],
}
OPS = {
    "schema_version": 1,
    "ops": [
        {
            "id": "deploy",
            "phase": "post-merge",
            "summary": "Deploy it",
            "check": "test -f ../deployed",
            "apply": "touch ../deployed",
        }
    ],
}


def _forge(root: Path, labels: list[str]) -> FakeGhClient:
    """PR #5, merged at `LAND`, carrying the obligations marker run `r`'s delivery posts."""
    from fr.run.model import load_run_state
    from fr.verification.exit import run_exit
    from fr.verification.lifecycle import owed_marker, run_owed

    state = load_run_state(root, "r")
    owed = run_owed(root, state, run_exit(root, state).gates)
    assert owed is not None
    fake = FakeGhClient()
    fake.comment_association = "OWNER"
    fake.prs[(REPO, 5)] = {
        "state": "MERGED", "draft": False, "head_ref": "b", "base_ref": "main", "head_oid": LAND,
        "mergeable": "UNKNOWN", "title": "t", "body": "b", "labels": list(labels),
    }  # fmt: skip
    fake.comment_pr(REPO, 5, owed_marker(owed))
    return fake


@pytest.fixture()
def tester(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Any]:
    root, cli = _delivering(tmp_path, monkeypatch, TESTER)
    _commit(root)
    return root, cli


def _gate_pass(fake: FakeGhClient, monkeypatch: pytest.MonkeyPatch, *args: str) -> Any:
    monkeypatch.setattr(gate_cmd, "client_for_target", lambda *a: fake)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: None)
    argv = ["gate", "pass", "--repo", REPO, "--pr", "5", "--gate", "tester", "--run", "r",
            "--notes", "walked", *args]  # fmt: skip
    return CliRunner().invoke(app, argv)


class Prompt:
    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)

    def ask(self, text: str) -> str:
        return self.answers.pop(0)

    def confirm(self, text: str) -> bool:
        return True


def _walk(root: Path, fake: FakeGhClient, monkeypatch: pytest.MonkeyPatch, *answers: str) -> Any:
    from fr.run.model import load_run_state
    from fr.tester.post import PostWalk, walk

    said: list[str] = []
    passes: list[list[str]] = []

    def gate_pass(argv: list[str]) -> int:
        passes.append(argv)
        return int(_gate_pass(fake, monkeypatch, "--yes").exit_code)

    w = PostWalk(root=root, state=load_run_state(root, "r"), repo=REPO, pr=5, forge=fake,
                 prompt=Prompt(*answers) if answers else None, say=said.append,
                 gate_pass=gate_pass)  # fmt: skip
    return walk(w), said, passes


def _passed(fake: FakeGhClient) -> bool:
    return any(c[0] == "edit_pr_labels" and "gate:tester-passed" in c[1]["add"] for c in fake.calls)


def test_a_planless_tester_instance_does_not_pass_without_its_recorded_outcome(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = tester
    fake = _forge(root, ["gate:tester"])
    refused = _gate_pass(fake, monkeypatch, "--yes")
    assert refused.exit_code == 2, refused.output
    assert "tester step inspect (tester): no recorded outcome" in refused.output
    assert not _passed(fake)


def test_the_merged_walker_records_the_outcome_and_passes_the_instance(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = tester
    fake = _forge(root, ["gate:tester"])
    code, said, _ = _walk(root, fake, monkeypatch)  # a preview records nothing
    assert code == 0 and any("nothing done" in s for s in said), said
    assert _gate_pass(fake, monkeypatch, "--yes").exit_code == 2
    code, said, passes = _walk(root, fake, monkeypatch, "ran all replicas ready")
    assert code == 0, said
    assert passes and passes[0][:2] == ["gate", "pass"]
    assert _passed(fake)
    passed = [c[1]["body"] for c in fake.calls if c[0] == "comment_pr"][-1]
    assert f"run=r landing={LAND}" in passed, passed


@pytest.mark.parametrize(
    "stray",
    [
        "landing=" + "d" * 40,  # another landing
        "instance=tester@prod",  # a sibling instance
        "run=other",  # another run
        "obligations=" + "0" * 64,  # another declaration
        "outcome=owed",  # recorded, but not done
    ],
)
def test_an_outcome_for_another_landing_instance_run_or_declaration_discharges_nothing(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch, stray: str
) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now
    from fr.ops.source import run_source
    from fr.tester.post import Outcome, binding_line

    root, _ = tester
    fake = _forge(root, ["gate:tester"])
    source = run_source(root, "r")
    assert source.digest is not None and source.journal_name is not None
    line = binding_line(Outcome("r", "tester", "inspect", LAND, source.digest, "ran"))
    key = stray.split("=", 1)[0]
    line = " ".join(stray if part.startswith(f"{key}=") else part for part in line.split())
    append_journal_entry(source.journal(), source.journal_name, JournalEntry(
        kind="discovery", scope="debug", id="tester-inspect", created=journal_now(),
        title="forged", body=f"{line}\nit is fine",
    ))  # fmt: skip
    _commit(root)
    refused = _gate_pass(fake, monkeypatch, "--yes")
    assert refused.exit_code == 2, refused.output
    assert not _passed(fake)


def test_a_rejected_receipt_names_its_path_and_why_instead_of_asking_for_a_walk(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r14: a receipt this host holds but cannot trust is said as rejected, with its
    path and the reason, never as a walk nobody made."""
    from fr.run.model import load_run_state
    from fr.tester.post import PostWalkError, require_receipts

    root, _ = tester
    fake = _forge(root, ["gate:tester"])
    code, said, _ = _walk(root, fake, monkeypatch, "ran all replicas ready")
    assert code == 0, said
    [receipt] = (Path.home() / ".local" / "state" / "fr" / "tester-post").iterdir()
    receipt.chmod(0o644)
    with pytest.raises(PostWalkError) as refused:
        require_receipts(root, load_run_state(root, "r"), "tester", LAND, REPO)
    why = str(refused.value)
    assert f"{receipt} is open to other users (mode 644)" in why, why
    assert "is rejected" in why and "no receipt on this host" not in why, why
    receipt.unlink()
    with pytest.raises(PostWalkError, match="no receipt on this host of a human confirming"):
        require_receipts(root, load_run_state(root, "r"), "tester", LAND, REPO)


def test_a_journal_entry_without_this_hosts_receipt_passes_nothing(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """lens-batch-tester-receipt: an outcome bound to this run, instance, landing and
    declaration, written to the journal by hand, is no human's: the pass refuses until the
    step is walked and confirmed at a terminal here, which leaves this host's receipt."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now
    from fr.ops.source import run_source
    from fr.tester.post import Outcome, binding_line

    root, _ = tester
    fake = _forge(root, ["gate:tester"])
    source = run_source(root, "r")
    assert source.digest is not None and source.journal_name is not None
    line = binding_line(Outcome("r", "tester", "inspect", LAND, source.digest, "ran"))
    append_journal_entry(source.journal(), source.journal_name, JournalEntry(
        kind="discovery", scope="debug", id="tester-inspect", created=journal_now(),
        title="written by hand", body=f"{line}\nit is fine",
    ))  # fmt: skip
    _commit(root)
    refused = _gate_pass(fake, monkeypatch, "--yes")
    assert refused.exit_code == 2, refused.output
    assert "no receipt on this host" in " ".join(refused.output.split()), refused.output
    assert not _passed(fake)
    code, said, _ = _walk(root, fake, monkeypatch, "ran all replicas ready")
    assert code == 0 and any("no receipt on this host" in s for s in said), said
    assert _passed(fake)


@pytest.mark.parametrize("stealth", [True, False])
def test_a_walk_with_nothing_published_says_whether_delivering_again_helps(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch, stealth: bool
) -> None:
    from fr.tester.post import PostWalkError

    root, _ = tester
    fake = _forge(root, ["gate:tester"])
    monkeypatch.setattr(fake, "list_issue_comments", lambda *a: [])
    monkeypatch.setattr("fr.placement.forge_guard.in_stealth", lambda root: stealth)
    with pytest.raises(PostWalkError) as refused:
        _walk(root, fake, monkeypatch, "ran all replicas ready")
    said = str(refused.value)
    assert ("publishes nothing under stealth" in said) is stealth, said
    assert ("deliver it again" in said) is not stealth, said


def test_the_walker_refuses_a_journal_it_cannot_read(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """lens-batch-walk-lenient: an unparseable debug journal is never "no outcomes": the walk
    refuses before asking or appending anything."""
    from fr.ops.source import run_source
    from fr.tester.post import PostWalkError

    root, _ = tester
    fake = _forge(root, ["gate:tester"])
    journal = run_source(root, "r").journal()
    before = journal.read_text() + "\n<!-- fr:journal garbled -->\n"
    journal.write_text(before)
    with pytest.raises(PostWalkError, match="cannot be read"):
        _walk(root, fake, monkeypatch, "ran all replicas ready")
    assert journal.read_text() == before and not _passed(fake)


@pytest.mark.parametrize("labels", [[], ["gate:tester-passed"]], ids=["removed", "hand-moved"])
def test_a_removed_or_hand_moved_label_does_not_stop_the_typed_pass(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch, labels: list[str]
) -> None:
    root, _ = tester
    fake = _forge(root, labels)
    code, said, _ = _walk(root, fake, monkeypatch, "ran all replicas ready")
    assert code == 0, said
    comments = [c[1]["body"] for c in fake.calls if c[0] == "comment_pr"]
    assert any(f"run=r landing={LAND}" in b for b in comments), comments
    edits = [c[1] for c in fake.calls if c[0] == "edit_pr_labels"]
    if labels:  # the hand-moved pass does not count (R8): the hold goes back first
        assert edits.pop(0)["add"] == frozenset({"gate:tester"})
        assert edits.pop(0)["remove"] == frozenset({"gate:tester-passed"})
        assert edits[-1]["remove"] == frozenset({"gate:tester"})
    else:
        assert edits[-1]["remove"] == frozenset()
    assert [e["add"] for e in edits] == [frozenset({"gate:tester-passed"})]


def test_a_planless_runs_post_merge_op_does_not_run_before_its_merge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import ops_cmd

    from tests.unit.test_ops_run_source import Prompt as OpsPrompt

    root, cli = _delivering(tmp_path, monkeypatch, OPS)
    _commit(root)
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    monkeypatch.setattr(ops_cmd, "_prompt", OpsPrompt)
    monkeypatch.setattr(ops_cmd, "_interactive", lambda: True)
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    assert cli("ops", "trust", "--run", "r").exit_code == 0
    _commit(root)
    for verb in (("apply", "deploy", "--yes"), ("attest", "deploy", "--note", "done")):
        refused = cli("ops", *verb, "--run", "r")
        assert refused.exit_code == 2, (verb, refused.output)
        assert "post-merge ops run only once it merged" in refused.output, refused.output
    assert not (root.parent / "deployed").exists()


def _tester_items(root: Path, state: Any, landing: str | None) -> list[Any]:
    from fr.run.dod import definition_of_done

    dod = definition_of_done(root, state, landing=landing)
    return [i for g in dod.groups for i in g.items if i.what.startswith("tester step")]


def test_the_dod_reports_an_outcome_from_an_earlier_landing_owed(
    tester: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R13: `fr run dod` reads the head the PR merged at, as `fr gate pass` does, so an
    outcome recorded for an earlier landing is owed; with no merged head nothing discharges."""
    from fr.commands.dod_cmd import _landing
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now
    from fr.ops.source import run_source
    from fr.run.model import load_run_state
    from fr.tester.post import Outcome, binding_line

    root, _ = tester
    earlier = "d" * 40
    source = run_source(root, "r")
    assert source.digest is not None and source.journal_name is not None
    line = binding_line(Outcome("r", "tester", "inspect", earlier, source.digest, "ran"))
    append_journal_entry(source.journal(), source.journal_name, JournalEntry(
        kind="discovery", scope="debug", id="tester-inspect", created=journal_now(),
        title="tester step inspect: ran", body=f"{line}\nall ready",
    ))  # fmt: skip
    _commit(root)
    state = load_run_state(root, "r")
    deliver = state.steps["deliver"].model_copy(update={"emitted": {"pr": "5"}})
    delivered = state.model_copy(update={"steps": {**state.steps, "deliver": deliver}})
    fake = _forge(root, [])  # PR #5, merged at LAND
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: REPO)
    monkeypatch.setattr("fr.hostclient.client_for_repo", lambda root: fake)
    landing = _landing(root, delivered)
    assert landing == LAND
    (item,) = _tester_items(root, delivered, landing)
    assert not item.discharged and item.why.startswith("no recorded outcome"), item
    (item,) = _tester_items(root, delivered, None)
    assert not item.discharged and "merged head is not known" in item.why, item
    (item,) = _tester_items(root, delivered, earlier)
    assert item.discharged, item
    fake.prs[(REPO, 5)]["state"] = "OPEN"
    assert _landing(root, delivered) is None
    # l-errors-r7: a forge that cannot be read is an unreadable input (exit 2), never "owed"
    from fr.run.dod import DodError

    def unreachable(repo: str, number: int) -> dict[str, Any]:
        raise FakeGhError("HTTP 502")

    monkeypatch.setattr(fake, "pr_view", unreachable)
    with pytest.raises(DodError, match="HTTP 502"):
        _landing(root, delivered)


class OrderForge(FakeGhClient):
    """`FakeGhClient` with the merged PRs that hold an `ops-post` label (R29d's read)."""

    def __init__(self, held: list[dict[str, Any]]) -> None:
        super().__init__()
        self.held = held

    def list_label_names(self, repo: str, prefix: str) -> list[str]:
        return sorted({n for p in self.held for n in p["labels"] if n.startswith(prefix)})

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]:
        return [p for p in self.held if label in p["labels"]]


def _ready(
    root: Path, fake: Any, state: Any, log: tuple[str, ...] = ("fix: b (#5)", "feat: a (#3)")
) -> str | None:
    from dataclasses import replace

    from fr.ops.order import OrderWindow
    from fr.ops.post_ready import refusal
    from fr.ops.source import run_source

    source = replace(run_source(root, "r"), run=state)
    # newest first: #3 landed before #5; the whole first-parent log, no tag window (gap (b)
    # of round 1: a typed ops-post from before the last final tag can still be owed)
    return refusal(source, source.load().ops, connect=lambda: (fake, REPO),
                   subjects=lambda: log, follows=lambda verified, merged: False,
                   window=OrderWindow)  # fmt: skip


@pytest.mark.parametrize(
    ("case", "why"),
    [
        ("open", "is not merged"),
        ("earlier", "waits for the post-merge ops of PRs that landed earlier: PR #3"),
        # l-tests-r5: an earlier typed landing whose label was removed still holds
        ("typed-earlier", "waits for the post-merge ops of PRs that landed earlier: PR #3"),
        # l-security-r1: the published digest with less owed is not the reviewed obligations
        ("weakened", "pinned declaration is not the one its delivery published"),
        ("unreleased", "without an ops-pre pass"),
        ("ready", None),
    ],
)
def test_post_merge_ops_wait_for_the_merge_and_earlier_landings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, why: str | None
) -> None:
    from fr.run.model import load_run_state

    from tests.unit.test_ops_run_source import OPS as WITH_PRE

    root, _ = _delivering(tmp_path, monkeypatch, WITH_PRE if case == "unreleased" else OPS)
    _commit(root)
    state = load_run_state(root, "r")
    deliver = state.steps["deliver"].model_copy(update={"emitted": {"pr": "5"}})
    delivered = state.model_copy(update={"steps": {**state.steps, "deliver": deliver}})
    held = [{"number": 3, "labels": ["gate:ops-post"]}] if case == "earlier" else []
    fake = OrderForge(held)
    plain = _forge(root, [])
    fake.prs, fake.issue_comments, fake.comment_association = (
        plain.prs, plain.issue_comments, "OWNER",
    )  # fmt: skip
    if case == "open":
        fake.prs[(REPO, 5)]["state"] = "OPEN"
    if case == "typed-earlier":
        from fr.verification.lifecycle import Owed, owed_marker

        fake.prs[(REPO, 3)] = {**fake.prs[(REPO, 5)], "head_oid": "e" * 40, "labels": []}
        fake.comment_pr(REPO, 3, owed_marker(Owed("other", "d" * 64, False, ("ops-post",))))
    if case == "weakened":
        from dataclasses import replace

        from fr.verification.lifecycle import owed_marker, parse_owed

        (marker,) = fake.issue_comments[(REPO, 5)]
        published = parse_owed(marker["body"])
        assert published is not None and published.post
        marker["body"] = owed_marker(replace(published, post=()))
    got = _ready(root, fake, delivered)
    assert (got is None) if why is None else (got is not None and why in got), got
    if case == "typed-earlier":  # a log that does not show #5 cannot say what landed first
        from fr.ops.order import OrderReadError

        with pytest.raises(OrderReadError, match="first-parent log"):
            _ready(root, fake, delivered, ("feat: a (#3)",))
