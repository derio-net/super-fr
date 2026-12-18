"""omp in fr's harness vocabulary (spec 2026-12-15-omp-harness R1, R2, R3, R13, §A).

Phase 1 puts `omp` into the closed harness set with a parity cell on every row; phase 3's
extension (`packages/fr-omp-extension`) raises the cells its markers back. R2's five guards are
`enforced` on omp; nothing here is `unsupported`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.harness import ARGUMENT_VOCABULARY, HARNESSES, TOOL_VOCABULARY, load_matrix
from fr.harness.detect import detect_harness
from fr.harness.observe import OBSERVABLE_HARNESSES, observe
from fr.harness.prose import _HARNESS_LABELS
from fr.run.telemetry import SESSION_ID_ENVS, current_session

pytestmark = pytest.mark.own_artifacts

_RANK = {"unsupported": 0, "absent": 1, "advisory": 2, "partial": 3, "enforced": 4}
_REPO = Path(__file__).resolve().parents[2]


def test_omp_is_a_member_of_the_closed_harness_set() -> None:
    assert "omp" in HARNESSES


def test_every_surface_has_an_omp_cell_and_none_is_unsupported() -> None:
    matrix = load_matrix()
    assert matrix.surfaces
    for surface in matrix.surfaces:
        assert "omp" in surface.harnesses, surface.id
        assert surface.harnesses["omp"].state != "unsupported", surface.id


def test_each_omp_cell_is_at_least_opencodes_or_names_what_is_missing() -> None:
    for surface in load_matrix().surfaces:
        omp, opencode = surface.harnesses["omp"], surface.harnesses["opencode"]
        if _RANK[omp.state] < _RANK[opencode.state]:
            assert omp.scope_note, f"{surface.id}: omp is below opencode with no scope_note"


R2_ENFORCED = (
    "fr-phase-executor-guard",
    "fr-run-idle-guard",
    "fr-isolation-required",
    "fr-isolation-guard",
    "fr-merged-pr-push-guard",
)


@pytest.mark.parametrize("surface_id", R2_ENFORCED)
def test_r2s_five_guards_are_enforced_on_omp(surface_id: str) -> None:
    cell = next(s for s in load_matrix().surfaces if s.id == surface_id).harnesses["omp"]
    assert cell.state == "enforced", surface_id


def test_the_omp_vocabulary_claims_only_names_no_other_harness_uses() -> None:
    assert TOOL_VOCABULARY["omp"] == {"before_subagent_spawn", "session_stop", "task tool"}
    assert set(ARGUMENT_VOCABULARY["omp"]) == {"isolated"}


def test_the_prose_label_for_omp_is_omp() -> None:
    assert _HARNESS_LABELS["omp"] == "omp"


def test_fr_harness_omp_is_detected_and_pi_session_id_alone_is_not_omp() -> None:
    assert detect_harness({"FR_HARNESS": "omp"}) == "omp"
    assert detect_harness({"PI_SESSION_ID": "abc"}) is None


def test_the_session_id_comes_from_pi_session_id_under_omp() -> None:
    assert SESSION_ID_ENVS["omp"] == ("PI_SESSION_ID",)
    env = {"FR_HARNESS": "omp", "PI_SESSION_ID": "01a2787a-7b4f", "CLAUDE_CODE_SESSION_ID": "cc"}
    assert current_session(env) == "01a2787a-7b4f"


def test_the_omp_observer_reads_markers_under_the_extension(
    tmp_path: Path,
) -> None:
    assert "omp" in OBSERVABLE_HARNESSES
    empty = tmp_path / "empty"
    (empty / "plugins/super-fr/hooks").mkdir(parents=True)
    (empty / "plugins/super-fr/hooks/fr-isolation-guard.sh").write_text("#!/bin/sh\n")
    assert observe(empty)["fr-isolation-guard.sh"]["omp"] == "absent"
    ext = tmp_path / "packages/fr-omp-extension/src"
    ext.mkdir(parents=True)
    (tmp_path / "plugins/super-fr/hooks").mkdir(parents=True)
    (tmp_path / "plugins/super-fr/hooks/fr-isolation-guard.sh").write_text("#!/bin/sh\n")
    (ext / "index.ts").write_text("// super-fr-parity: fr-isolation-guard.sh\n")
    seen = observe(tmp_path)
    assert seen["fr-isolation-guard.sh"]["omp"] == "present"
    assert seen["fr-isolation-guard.sh"]["opencode"] == "absent"


@pytest.mark.parametrize("surface_id", ["fr-worktree-create", "fr-worktree-remove"])
def test_the_worktree_rows_say_why_omp_has_no_worktree_event(surface_id: str) -> None:
    cell = next(s for s in load_matrix().surfaces if s.id == surface_id).harnesses["omp"]
    assert cell.state == "absent"
    assert cell.scope_note and "worktree event" in cell.scope_note
