"""Every form in which something names an artifact resolves on a converted branch as it did
before (spec 2026-12-12-fr-branch-layout R9): nothing that points at an old id or path is
rewritten."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.acceptance.logical import resolution_problem, resolve_logical
from fr.artifacts.layout import layout_for
from fr.artifacts.view import view_for
from fr.cli import app
from fr.epic.check import check_epic
from fr.epic.speclink import specs_naming
from typer.testing import CliRunner

from tests.unit import old_answers as world
from tests.unit.epic_helpers import add_entries, decision, write_epic
from tests.unit.old_branch import ACC, FR, entry, journal
from tests.unit.placement_product import _home
from tests.unit.test_placement_convert_refuses import Repo, repo
from tests.unit.test_straggler import behind, converted_elsewhere, pushed

__all__ = ["_home", "repo"]

SPEC, PLAN, RUN = "2026-12-04-linked", "2026-12-05-linked", "2026-12-05-feat-linked"
TOP = "features/feat__linked"
EVIDENCE = f"{ACC}/evidence/seen.md"


@pytest.fixture
def converted(repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    """The branch of `repo` with a feature that everything points at, converted."""
    plain = tmp_path / "plain"
    plain.mkdir()
    write_epic(plain)
    entries = add_entries(
        plain, "demo", decision("d1", imported=f"spec:{SPEC}#s-one"),
        decision("d2", imported=f"plan:{PLAN}#p-one"),
    )  # fmt: skip
    pushed(repo, {
        f"epics/{FR}/epics/demo.md": (plain / f"{FR}/epics/demo.md").read_text(),
        f"epics/{FR}/journals/epics/demo.md": entries.read_text(),
        f"{TOP}/OWNER": "feat/linked\n",
        f"{TOP}/{FR}/specs/{SPEC}-design.md": "---\nepic: demo#S1\n---\n# Linked\n",
        **world.plan(TOP, PLAN, ticked=False),
        f"{TOP}/{FR}/journals/specs/{SPEC}.md": journal(SPEC, scope="spec")
            + entry("s-one", scope="spec"),
        f"{TOP}/{FR}/journals/plans/{PLAN}.md": journal(PLAN, "p-one"),
        f"{TOP}/{FR}/runs/{RUN}.yaml": world.cursor(RUN, "feat/linked", SPEC, PLAN),
        f"{TOP}/{EVIDENCE}": "seen\n",
    })  # fmt: skip
    converted_elsewhere(repo)
    behind(repo)
    monkeypatch.chdir(repo.product)
    return repo


def place(repo: Repo, rel: str) -> Path:
    return repo.shared / "features/2026-12/linked" / rel


def fr(*argv: str) -> str:
    done = CliRunner().invoke(app, list(argv))
    assert done.exit_code == 0, done.output
    return done.output


def test_a_rows_references(converted: Repo) -> None:
    for ref, at in ((f"spec:{SPEC}", "spec.md"), (f"spec:{SPEC}#R1", "spec.md"),
                    (f"plan:{PLAN}", "plans/linked")):  # fmt: skip
        assert resolution_problem(ref, converted.product) is None, ref
        found = resolve_logical(ref, converted.product)
        assert found is not None and converted.product / found == place(converted, at), ref
    assert resolution_problem("epic:demo#S1", converted.product) is None


def test_an_epics_decisions_import_from_other_features_journals(converted: Repo) -> None:
    assert check_epic(converted.product, "demo") == []
    assert "demo" in fr("epic", "check", "demo")


def test_an_epics_key_in_a_spec(converted: Repo) -> None:
    (link,) = specs_naming(converted.product, "demo")
    assert link.sub_feature == "S1" and link.path == place(converted, "spec.md")


def test_an_old_name_as_a_commands_argument(converted: Repo) -> None:
    assert "features/2026-12/linked/spec.md" in fr("spec", "show", SPEC).replace("\n", "")
    assert "p-one" in fr("journal", "render", "--scope", "plan", "--slug", PLAN)
    assert "s-one" in fr("journal", "render", "--scope", "spec", "--slug", SPEC)
    assert "feat/linked" in fr("run", "status", RUN)
    assert fr("pickup", f"{FR}/plans/{PLAN}", "--phase", "1").strip()


def test_a_path_inside_a_cursor(converted: Repo) -> None:
    from fr.run.model import parse_run_state

    layout = layout_for(converted.product, read_only=True)
    state = parse_run_state(place(converted, "runs/linked/run.yaml").read_text())
    said = {
        kind: rel for step in state.steps.values() for kind, rel in (step.emitted or {}).items()
    }
    assert said["plan"].startswith(f"{FR}/plans/")  # as it was written
    assert layout.emitted(said["spec"]) == place(converted, "spec.md")
    assert layout.emitted(said["plan"]) == place(converted, "plans/linked")


def test_an_evidence_path(converted: Repo) -> None:
    view = view_for(converted.product)
    assert view.holds(EVIDENCE) and not view.holds(f"{ACC}/evidence/unseen.md")


def test_the_old_ids_of_a_feature(converted: Repo) -> None:
    index = layout_for(converted.product, read_only=True).index
    for group, old in (("features", "feat__linked"), ("spec", SPEC), ("plans", PLAN),
                       ("runs", RUN)):  # fmt: skip
        assert [fid for fid, _ in index.old(group, old)] == ["2026-12-linked"], old
