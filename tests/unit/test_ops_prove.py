"""`fr ops prove`: the writer of a `check: proof` op's `result: proof` entry
(spec 2026-10-22-fr-ops R7). Before it, nothing wrote one, so a proof op could
never close (#1934's cut-over ops)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.ops_row_support import planned

__all__ = ["planned"]

runner = CliRunner()
PLAN_REL = f"{ARTIFACT_ROOT}/plans/p"
OPS = """schema_version: 1
ops:
  - id: rehearse
    summary: Rehearse the move on a mirror
    phase: post-merge
    check: proof
    commands: [run the rehearsal]
  - id: proof-na
    summary: a proof op that does not apply here
    phase: post-merge
    check: proof
    na_if: 'true'
  - id: click-ui
    summary: Enable the toggle in the UI
    phase: post-merge
    commands: [open the settings page]
  - id: checked
    summary: has a check
    phase: post-merge
    check: 'true'
"""


class Prompt:
    def __init__(self, terminal: bool = True, answer: bool = True) -> None:
        self.terminal, self.answer = terminal, answer
        self.asked: list[str] = []

    def has_terminal(self) -> bool:
        return self.terminal

    def confirm(self, text: str) -> bool:
        self.asked.append(text)
        return self.answer


def _journal(repo: Path) -> str:
    return "".join(p.read_text() for p in (repo / f"{ARTIFACT_ROOT}/journals").rglob("*.md"))


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture()
def prompt(monkeypatch) -> Prompt:
    p = Prompt()
    monkeypatch.setattr("fr.commands.ops_cmd._prompt", lambda: p)
    return p


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch, prompt: Prompt) -> Path:
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    root = tmp_path / "r"
    (root / PLAN_REL).mkdir(parents=True)
    (root / PLAN_REL / "ops.yaml").write_text(OPS)
    _git(root, "init", "-q", "-b", "feat/x")
    _git(root, "add", "-A")
    _git(root, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "seed")
    from fr.ops.load import load_ops, load_ops_config
    from fr.ops.trust import fingerprint, grant_trust, head_tree, tree_digest

    tree = head_tree(root)
    fp = fingerprint(
        load_ops(root / PLAN_REL, root).ops,
        load_ops_config(root),
        root,
        code_tree=tree_digest(tree),
    )
    grant_trust(root, "p", fp, tree=tree)
    monkeypatch.chdir(root)
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    return root


def _prove(*args: str):
    return runner.invoke(app, ["ops", "prove", *args, "--plan", PLAN_REL])


def _status(op: str) -> str:
    return runner.invoke(app, ["ops", "status", op, "--plan", PLAN_REL]).output


def test_prove_records_a_proof_and_the_op_reads_done_proof(repo: Path) -> None:
    assert "awaiting a recorded proof" in _status("rehearse")
    res = _prove("rehearse", "--note", "move verified; acceptance and debt matched")
    assert res.exit_code == 0, res.output
    assert "DONE (proof)" in res.output
    body = _journal(repo)
    assert "result: proof" in body and "attested_by: operator" in body
    assert "move verified; acceptance and debt matched" in body
    assert "DONE (proof)" in _status("rehearse")


def test_a_proved_op_can_be_proved_again_after_a_confirmation(repo: Path, prompt: Prompt) -> None:
    """review d-r2: the gate ignores a proof carried at the PR head or recorded before a
    refresh reopened the op, while status still reads DONE (proof); a fresh proof on the
    ops branch is the way out, so prove must not refuse it."""
    assert _prove("rehearse", "--note", "first").exit_code == 0
    res = _prove("rehearse", "--note", "again on the ops branch")
    assert res.exit_code == 0, res.output
    assert "already DONE (proof)" in prompt.asked[-1]
    assert _journal(repo).count("result: proof") == 2


def test_a_declined_re_prove_writes_nothing(repo: Path, prompt: Prompt) -> None:
    assert _prove("rehearse", "--note", "first").exit_code == 0
    before = _journal(repo)
    prompt.answer = False
    assert _prove("rehearse", "--note", "again").exit_code == 2
    assert _journal(repo) == before


def test_prove_is_refused_for_an_op_without_check_proof(repo: Path) -> None:
    res = _prove("click-ui", "--note", "x")
    assert res.exit_code == 2 and "not a proof op" in res.output and "fr ops attest" in res.output
    res = _prove("checked", "--note", "x")
    assert res.exit_code == 2 and "not a proof op" in res.output
    assert "op click-ui" not in _journal(repo) and "op checked" not in _journal(repo)


def test_prove_is_refused_for_an_op_that_does_not_apply(repo: Path) -> None:
    res = _prove("proof-na", "--note", "x")
    assert res.exit_code == 2 and "N/A" in res.output
    assert "op proof-na" not in _journal(repo)


def test_attest_still_refuses_a_proof_op_and_names_prove(repo: Path) -> None:
    res = runner.invoke(app, ["ops", "attest", "rehearse", "--note", "x", "--plan", PLAN_REL])
    assert res.exit_code == 2 and "fr ops prove" in res.output


def test_prove_is_refused_without_a_terminal(repo: Path, prompt: Prompt) -> None:
    prompt.terminal = False
    res = _prove("rehearse", "--note", "x")
    assert res.exit_code == 2 and "terminal" in res.output
    assert "op rehearse" not in _journal(repo)


def test_prove_declined_writes_nothing(repo: Path, prompt: Prompt) -> None:
    prompt.answer = False
    res = _prove("rehearse", "--note", "x")
    assert res.exit_code == 2 and prompt.asked and "rehearse" in prompt.asked[0]
    assert "op rehearse" not in _journal(repo)


def test_prove_is_refused_outside_an_ops_profile(repo: Path, monkeypatch) -> None:
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: False)
    res = _prove("rehearse", "--note", "x")
    assert res.exit_code == 2 and "fr isolation up --profile" in res.output


@pytest.mark.parametrize(
    ("note", "says"),
    [("", "must say"), ("one\ntwo", "single line"), ("y" * 201, "200 characters")],
)
def test_prove_needs_a_one_line_note(repo: Path, prompt: Prompt, note: str, says: str) -> None:
    res = _prove("rehearse", "--note", note)
    assert res.exit_code == 2 and says in res.output
    assert prompt.asked == [] and "op rehearse" not in _journal(repo)


def test_a_proof_note_is_the_operators_text_not_a_probe_body(repo: Path) -> None:
    res = _prove("rehearse", "--note", "[x] diff empty {mirror}")
    assert res.exit_code == 0, res.output
    assert "[x] diff empty {mirror}" in _journal(repo)


def test_apply_on_a_proof_op_names_prove(repo: Path) -> None:
    """review d-r1: needs-proof is not a failure, so the gate reaches its own message."""
    res = runner.invoke(app, ["ops", "apply", "rehearse", "--yes", "--plan", PLAN_REL])
    assert res.exit_code == 0, res.output
    assert "no apply — do it by hand" in res.output
    assert "fr ops prove rehearse" in res.output
    assert "op rehearse" not in _journal(repo)


def test_a_proof_op_with_an_apply_is_applied_once_then_awaits_its_proof(
    repo: Path, tmp_path: Path
) -> None:
    """review d-r4: after its apply a proof op still reads OPEN; that is not a failed
    apply, and a second run does not apply it again."""
    marker = tmp_path / "applied"
    ops = OPS + (
        "  - id: drill\n    summary: run the drill\n    phase: post-merge\n"
        f"    check: proof\n    apply: echo x >> {marker}\n"
    )
    (repo / PLAN_REL / "ops.yaml").write_text(ops)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "drill")
    from fr.ops.load import load_ops, load_ops_config
    from fr.ops.trust import fingerprint, grant_trust, head_tree, tree_digest

    tree = head_tree(repo)
    fp = fingerprint(
        load_ops(repo / PLAN_REL, repo).ops,
        load_ops_config(repo),
        repo,
        code_tree=tree_digest(tree),
    )
    grant_trust(repo, "p", fp, tree=tree)
    first = runner.invoke(app, ["ops", "apply", "drill", "--yes", "--plan", PLAN_REL])
    assert first.exit_code == 0, first.output
    assert "fr ops prove drill" in first.output and "undo" not in first.output
    second = runner.invoke(app, ["ops", "apply", "drill", "--yes", "--plan", PLAN_REL])
    assert second.exit_code == 0, second.output
    assert "fr ops prove drill" in second.output
    assert marker.read_text().count("x") == 1
    assert _prove("drill", "--note", "drill passed").exit_code == 0
    assert "DONE (proof)" in _status("drill")


# --- a proof of an op that names rows is bound to the PR head and the op's text (R15) -------


def test_a_proof_of_an_op_that_names_rows_records_its_head_and_text(planned: Path) -> None:
    from fr.ops.load import load_ops
    from fr.ops.trust import op_text

    from tests.unit.ops_row_support import PLAN_REL as ROWS_PLAN
    from tests.unit.ops_row_support import journal as row_journal
    from tests.unit.ops_row_support import ops

    res = ops("prove", "walk-live", "--note", "walked it live")
    assert res.exit_code == 0, res.output
    # the PR commit below fr's own: the merge base with the feature's branch
    head = subprocess.run(["git", "-C", str(planned), "rev-parse", "origin/feat/walk"],
                          capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
    (lo,) = [x for x in load_ops(planned / ROWS_PLAN, planned).ops if x.op.id == "walk-live"]
    body = row_journal(planned)
    for line in (f"head: {head}", f"text: {op_text(lo.op)}", "harness: operator",
                 "model: human"):  # fmt: skip
        assert line in body, line
    assert "DONE (proof)" in ops("status", "walk-live").output


def test_a_changed_op_or_an_unbound_proof_reads_open_everywhere(planned: Path) -> None:
    """R15: `fr ops status`, `fr gate pass` and `fr run dod` read the op's items through the
    one predicate, so all of them read OPEN once the op's text moved."""
    from fr.ops.holds import gate_items, pre_merge_op_items
    from fr.run.dod import definition_of_done
    from fr.run.model import load_run_state

    from tests.unit.ops_row_support import OPS as ROWS_OPS
    from tests.unit.ops_row_support import ops, write_ops

    assert ops("prove", "walk-live", "--note", "walked").exit_code == 0
    assert ops("prove", "plain", "--note", "done").exit_code == 0
    state = load_run_state(planned, "r1")

    def read() -> dict[str, bool]:
        items = {i.what: i.discharged for i in pre_merge_op_items(planned, state)}
        gated = {i.what: i.discharged for i in gate_items(planned, state, "ops-post")
                 if i.what.startswith("op ")}  # fmt: skip
        dod = {i.what: i.discharged
               for g in definition_of_done(planned, state).groups for i in g.items
               if i.what.startswith("op ")}  # fmt: skip
        assert items == gated == dod
        return items

    assert read() == {"op walk-live [pre-merge]": True, "op plain [pre-merge]": True}
    write_ops(planned, ROWS_OPS.replace("Walk the live row", "Walk the live row again")
              .replace("summary: no row", "summary: still no row"))  # fmt: skip
    assert read() == {"op walk-live [pre-merge]": False, "op plain [pre-merge]": True}
    status = ops("status", "walk-live")
    assert "OPEN" in status.output and "the op changed" in status.output
    assert "DONE (proof)" in ops("status", "plain").output


def test_prove_refuses_an_op_that_names_rows_when_the_pr_head_cannot_be_told(
    planned: Path,
) -> None:
    from tests.unit.ops_row_support import journal as row_journal
    from tests.unit.ops_row_support import ops

    subprocess.run(["git", "-C", str(planned), "branch", "-m", "feat/walk", "elsewhere"],
                   check=True)  # fmt: skip
    subprocess.run(["git", "-C", str(planned), "update-ref", "-d",
                    "refs/remotes/origin/feat/walk"], check=True)  # fmt: skip
    res = ops("prove", "walk-live", "--note", "walked")
    assert res.exit_code == 2 and "feat/walk" in res.output and "nothing written" in res.output
    assert "op walk-live" not in row_journal(planned)
