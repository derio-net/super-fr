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


def test_a_second_prove_writes_nothing(repo: Path) -> None:
    assert _prove("rehearse", "--note", "done").exit_code == 0
    before = _journal(repo)
    res = _prove("rehearse", "--note", "again")
    assert res.exit_code == 2 and "DONE (proof)" in res.output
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
    res = runner.invoke(app, ["ops", "apply", "rehearse", "--yes", "--plan", PLAN_REL])
    assert "no apply — do it by hand" in res.output
    assert "fr ops prove rehearse" in res.output
