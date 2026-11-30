"""The wave driver passes a post-merge gate through the one blocker check `fr gate pass` uses
(spec 2026-12-01-gate-blockers-shared R1-R5)."""

from __future__ import annotations


def test_the_modules_under_test_import() -> None:
    from fr.triage.ledger import read_cursors
    from fr.triage.pr_gates import gate_actions

    assert callable(gate_actions) and callable(read_cursors)


# -- R4: a malformed run cursor fails every ledger read at its ref -------------------------

from pathlib import Path
from typing import Any

import pytest
from fr.triage.errors import TriageError

from tests.unit.test_triage_exit_gates_drive import _git, _ledger_repo


def _corrupt(checkout: Any, text: str, name: str = "bad") -> None:
    clone = checkout.path
    (clone / f"docs/superpowers/runs/{name}.yaml").write_text(text)
    _git(clone, "add", "docs/superpowers")
    _git(clone, "commit", "--quiet", "-m", "bad cursor")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")


@pytest.mark.parametrize("text", ["run: [unclosed\n  - : :\n", "- a\n- b\n"])
def test_r4_read_cursors_names_the_malformed_cursor(tmp_path: Path, text: str) -> None:
    from fr.triage.ledger import read_cursors

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, text)
    with pytest.raises(TriageError, match=r"docs/superpowers/runs/bad\.yaml"):
        read_cursors(checkout, "origin/main")


def test_r4_every_ledger_read_of_that_ref_fails(tmp_path: Path) -> None:
    from fr.triage.ledger import closeout_read, gated_rows_at

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, "- a\n")
    with pytest.raises(TriageError, match="bad.yaml"):
        gated_rows_at(checkout, "origin/main", "feat/batch-b1")
    with pytest.raises(TriageError, match="bad.yaml"):
        closeout_read(checkout, "origin/main", "feat/batch-b1", "example-org/alpha")


def test_r4_the_batch_read_reports_it_once_and_plans_nothing(tmp_path: Path) -> None:
    from fr.triage.wave_driver import WaveDriver

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, "- a\n")
    said: list[str] = []

    class Stub:
        _ledger_rows: dict[Any, Any] = {}

        def _fetched_reader(self, repo: str) -> Any:
            return checkout

        def _report_once(self, key: str, message: str) -> bool:
            if key in said:
                return False
            said.append(key)
            return True

    stub: Any = Stub()
    for _ in range(2):
        assert WaveDriver._gated_rows(stub, "example-org/alpha", "feat/batch-b1", "b1") is None
    assert len(said) == 1 and "bad.yaml" in said[0]


def test_r4_the_loose_read_returns_the_error_once_per_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import triage_batch_cmd, triage_drive_loose

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, "- a\n")
    monkeypatch.setattr(triage_batch_cmd, "_checkout_refusal", lambda path, repo: None)

    class Stub:
        def path_of(self, repo: str) -> Path:
            return checkout.path

        def _fetched_reader(self, repo: str) -> Any:
            return checkout

    got = triage_drive_loose._repo_read(Stub(), "example-org/alpha")  # type: ignore[arg-type]
    assert isinstance(got, TriageError) and "bad.yaml" in str(got)


def test_r4_a_clean_ref_still_reads(tmp_path: Path) -> None:
    from fr.triage.ledger import read_cursors

    assert len(read_cursors(_ledger_repo(tmp_path, walked=True), "origin/main")) == 1
