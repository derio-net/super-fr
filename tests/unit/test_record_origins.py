"""A step record refuses a new row whose origin names nothing (gh#2264): the wrong name is
found at `brainstorm`, not at a later `fr acceptance check`. An origin fr cannot read is
said and never refused."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.acceptance.origin import origin_problems
from fr.record.model import RECORD_SCHEMA_VERSION
from fr.run.model import load_run_state

from tests.integration.test_fr_goal_shape import _workspace
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.record_support import RUN, commit_all, fr, snapshot, write_record
from tests.unit.requirements_support import seed_requirements
from tests.unit.settings_repo import make_repo

__all__ = ["quiet"]

SPEC = "docs/fr/specs/2026-12-01-w-design.md"


def _at_brainstorm(tmp_path: Path) -> Path:
    root = _workspace(tmp_path, "feat/o")
    seed_requirements(root, SPEC)
    commit_all(root, "spec")
    for argv in (
        ["run", "start", "fr-goal", "--branch", "feat/o", "--run-id", RUN],
        ["run", "advance", RUN],
    ):
        out = fr(root, argv)
        assert out.exit_code == 0, (argv, out.output)
    return root


def _resolve(root: Path, *origins: str):
    row = {"id": "new-row", "capability": "W", "acceptance": "it works",
           "origin": list(origins), "status": "not-implemented"}  # fmt: skip
    record = write_record(
        root,
        {"schema_version": RECORD_SCHEMA_VERSION, "run": RUN, "step": "brainstorm",
         "outcome": "done", "emitted": {"spec": SPEC}, "evidence": {"answered_by": "agent"},
         "acceptance": [row]},
    )  # fmt: skip
    before = snapshot(root)
    argv = ["run", "resolve", RUN, "--step", "brainstorm", "--record", str(record)]
    return fr(root, [*argv, "--no-advance"]), before


def test_wrong_origins_keep_brainstorm_open_and_a_corrected_record_passes(tmp_path: Path) -> None:
    root = _at_brainstorm(tmp_path)
    for origin, why in (
        ("spec:2026-12-01-x#R1", "no spec '2026-12-01-x'"),
        ("spec:2026-12-01-w#R9", "lists no R9 (it lists R1)"),
        ("spec:2026-12-01-w#r1", "lists no r1"),
        ("spec:2026-12-01-w#R01", "lists no R01"),
        ("spec:2026-12-01-w#R1,R2", "lists no R1,R2"),
        ("t:docs/gone.md", "no such path"),
    ):
        out, before = _resolve(root, origin)
        assert out.exit_code == 2, out.output
        said = " ".join(out.output.split())
        assert "new-row" in said and origin in said and why in said, said
        assert snapshot(root) == before
        assert load_run_state(root, RUN).steps["brainstorm"].state != "done"
    out, _ = _resolve(root, "spec:2026-12-01-w#R1")
    assert out.exit_code == 0, out.output
    assert load_run_state(root, RUN).steps["brainstorm"].state == "done"


def test_an_older_rows_dead_origin_does_not_block_a_valid_new_row(tmp_path: Path) -> None:
    root = _at_brainstorm(tmp_path)
    fragment = next((root / "docs/acceptance/features").glob("*.yaml"))
    fragment.write_text(fragment.read_text().replace(SPEC, "docs/fr/specs/2020-gone-design.md"))
    commit_all(root, "old debt")
    out, _ = _resolve(root, "spec:2026-12-01-w#R1")
    assert out.exit_code == 0, out.output


@pytest.mark.parametrize(
    "text",
    ["# w\n", "# w\n\n## Requirements\n\nR2. b\nR1. a\n", b"# w \xff\n"],
    ids=["no-list", "broken-list", "not-utf8"],
)
def test_an_origin_fr_cannot_read_is_said_and_never_refused(
    tmp_path: Path, text: str | bytes
) -> None:
    root = make_repo(tmp_path)
    spec = root / SPEC
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_bytes(text if isinstance(text, bytes) else text.encode())
    found = origin_problems(["spec:2026-12-01-w#R1"], root, "work")
    assert found.invalid == []
    assert len(found.unread) == 1 and "spec:2026-12-01-w#R1" in found.unread[0]


def test_a_file_the_same_record_creates_is_there(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    ref = "work:docs/fr/journals/specs/new.md"
    assert origin_problems([ref], root, "work").invalid == [f"{ref}: no such path in this repo"]
    pending = {root / "docs/fr/journals/specs/new.md"}
    assert origin_problems([ref], root, "work", pending=pending).invalid == []


def test_a_directory_fr_may_not_read_is_said_and_never_refused(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    for rel in (SPEC, "docs/hidden/x.md"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("# w\n")
    shut = [(root / SPEC).parent, root / "docs/hidden"]
    for d in shut:
        d.chmod(0)
    try:
        if os.access(shut[0], os.R_OK):
            pytest.skip("this user reads every directory")
        found = origin_problems(["spec:2026-12-01-w#R1", "work:docs/hidden/x.md"], root, "work")
    finally:
        for d in shut:
            d.chmod(0o755)
    assert found.invalid == [] and len(found.unread) == 2


def test_an_unreachable_placement_view_is_said_and_never_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.artifacts.view as view

    def unreachable(*_: object, **__: object) -> None:
        raise view.ViewUnreachable("origin/fr cannot be read")

    monkeypatch.setattr(view, "view_for", unreachable)
    found = origin_problems(["work:docs/fr/audits/x.md"], make_repo(tmp_path), "work")
    assert found.invalid == [] and "origin/fr cannot be read" in found.unread[0]


def test_a_broken_feature_file_hides_a_spec_and_never_refuses(quiet) -> None:
    fid = quiet.layout().new_feature("feat/other")
    book = quiet.layout().path("spec", fid, feature=fid).parent / "feature.yaml"
    book.parent.mkdir(parents=True, exist_ok=True)
    book.write_text("<<<<<<< ours\n")
    found = origin_problems(["spec:2026-12-01-old#R1"], quiet.root, "work")
    assert found.invalid == [] and "feature fr cannot read" in found.unread[0]


def test_another_repos_origin_is_not_judged(tmp_path: Path) -> None:
    found = origin_problems(["elsewhere:docs/x.md#R1"], make_repo(tmp_path), "work")
    assert (found.invalid, found.unread) == ([], [])


def test_a_quiet_spec_written_in_the_same_step_resolves_before_it_is_committed(quiet) -> None:
    fid = quiet.layout().new_feature("feat/view")
    spec = quiet.layout().path("spec", fid, feature=fid)
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("# view\n\n## Requirements\n\nR1. It shows.\n")
    refs = [f"spec:{fid}#R1", f"spec:{fid}#R2", "spec:2026-12-veiw#R1"]
    found = origin_problems(refs, quiet.root, "work")
    assert found.unread == []
    assert [p.partition(": ")[0] for p in found.invalid] == refs[1:]
