"""Every form in which something names an artifact resolves on a converted branch as it did
before (spec 2026-12-12-fr-branch-layout R9): nothing that points at an old id or path is
rewritten."""

from __future__ import annotations

import os
import subprocess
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
from tests.unit.old_branch import ACC, DAY, FR, T0, bookkeeping, entry, git, journal
from tests.unit.placement_product import _home
from tests.unit.test_placement_convert_refuses import Repo, repo
from tests.unit.test_straggler import behind, converted_elsewhere, pushed

__all__ = ["_home", "repo"]

SPEC, PLAN, RUN = "2026-12-04-linked", "2026-12-05-linked", "2026-12-05-feat-linked"
TOP = "features/feat__linked"
EVIDENCE = f"{ACC}/evidence/seen.md"


FAR, FARTHER = "2026-12-06-far", "2026-12-07-farther"


def merged_later(repo: Repo) -> tuple[str, str, str]:
    """(base, head, merge) of a merge on `main` after everything these tests push to `fr`."""
    work, when = repo.product, {"GIT_COMMITTER_DATE": f"{T0 + 24 * DAY} +0000"}
    base = git(work, "rev-parse", "main")
    tree = git(work, "rev-parse", "main^{tree}")
    made = [base]
    for parents in ([base], [base, "head"]):
        args = [a for p in parents for a in ("-p", made[-1] if p == "head" else p)]
        done = subprocess.run(
            ["git", "-C", str(work), "commit-tree", tree, *args, "-m", "later"],
            env={**os.environ, **when}, check=True, capture_output=True, text=True,
        )  # fmt: skip
        made.append(done.stdout.strip())
    git(work, "push", "-q", "origin", f"{made[2]}:refs/heads/main")
    git(work, "fetch", "-q", "origin")
    return made[0], made[1], made[2]


def apart(repo: Repo) -> dict[str, str]:
    """A spec and its plan in one old directory, made on two branches; and a debug journal
    whose directory no branch owned. All merged, none closed out."""
    table = (
        "# Far\n\n## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n"
        f"|---|---|---|---|\n| farther | `o/p` | `{FARTHER}` | — |\n"
    )
    spec, alone = f"features/moved__{FAR}", "features/moved__debug-2026-12-06-alone"
    facts = merged_later(repo)
    merged = {
        path: text + "  moved: true\n" * path.endswith("merged.yaml")
        for top in (spec, alone, "features/feat__far", "features/feat__farther")
        for path, text in bookkeeping(top, "x", facts, merged=True).items()
    }
    return merged | {
        f"{spec}/OWNER": f"moved/{FAR}\n",
        f"{spec}/{FR}/specs/{FAR}-design.md": table,
        **world.plan(spec, FARTHER, ticked=True),
        "features/feat__far/OWNER": "feat/far\n",
        f"features/feat__far/{FR}/runs/r-far.yaml": world.cursor("r-far", "feat/far", FAR, "x")
            .replace(f"    emitted:\n      plan: {FR}/plans/x\n", ""),
        "features/feat__farther/OWNER": "feat/farther\n",
        f"features/feat__farther/{FR}/runs/r-farther.yaml":
            world.cursor("r-farther", "feat/farther", "x", FARTHER)
            .replace(f"    emitted:\n      spec: {FR}/specs/x-design.md\n", ""),
        f"{alone}/OWNER": "moved/debug-2026-12-06-alone\n",
        f"{alone}/{FR}/journals/debug/2026-12-06-alone.md":
            journal("2026-12-06-alone", "seen", scope="debug"),
    }  # fmt: skip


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
        f"{TOP}/{FR}/specs/{SPEC}-design.md": "---\nepic: demo#S1\n---\n# Linked\n\n"
            "## Requirements\n\n| ID | Requirement |\n|---|---|\n| R1 | It spins. |\n",
        f"{TOP}/{ACC}/features/{SPEC}.yaml": world.rows("spins", feature=SPEC),
        **{path: text.replace(f"specs/{PLAN}-design", f"specs/{SPEC}-design")
           for path, text in world.plan(TOP, PLAN, ticked=False).items()},
        f"{TOP}/{FR}/journals/specs/{SPEC}.md": journal(SPEC, scope="spec")
            + entry("s-one", scope="spec"),
        f"{TOP}/{FR}/journals/plans/{PLAN}.md": journal(PLAN, "p-one"),
        f"{TOP}/{FR}/runs/{RUN}.yaml": world.cursor(RUN, "feat/linked", SPEC, PLAN),
        f"{TOP}/{EVIDENCE}": "seen\n",
        **apart(repo),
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


@pytest.mark.parametrize("cited", [SPEC, "2026-12-linked"])
def test_the_asks_of_a_phase_whatever_id_its_rows_cite(converted: Repo, cited: str) -> None:
    """`deliver` counts them for a feature that was in flight when the branch was converted:
    its plan names the spec by the old id, and a row added since cites the new one."""
    from fr.artifacts.layout import layout_for
    from fr.parser import parse
    from fr.proportionality import _phases

    git(converted.product, "checkout", "-q", "-b", "feat/linked")
    layout_for(converted.product)
    rows = place(converted, "acceptance.yaml")
    rows.write_text(rows.read_text().replace(f"spec:{SPEC}#R1", f"spec:{cited}#R1"))
    assert f"spec:{cited}#R1" in rows.read_text()
    plan = parse(layout_for(converted.product).path("plan", PLAN))
    phases = [p.phase.model_copy(update={"acceptance": ["spins"]}) for p in plan.phases]
    assert "1 agentic phase serves 1 of 1 requirements (R1)." in _phases(
        converted.product, plan, phases
    )


def test_an_evidence_path(converted: Repo) -> None:
    view = view_for(converted.product)
    assert view.holds(EVIDENCE) and not view.holds(f"{ACC}/evidence/unseen.md")


def test_the_old_ids_of_a_feature(converted: Repo) -> None:
    index = layout_for(converted.product, read_only=True).index
    for group, old in (("features", "feat__linked"), ("spec", SPEC), ("plans", PLAN),
                       ("runs", RUN)):  # fmt: skip
        assert [fid for fid, _ in index.old(group, old)] == ["2026-12-linked"], old


def test_a_specs_plan_in_another_feature_is_found(converted: Repo) -> None:
    """A spec and its plan can have been made on two branches, so they are two features. One
    old directory held both: its spec was owed, and must not read as "cross-repo?" now."""
    from fr.closeout import _owed_in_features

    found, held = _owed_in_features(converted.product)
    assert held == []
    owed = {o.feature: o.clear for o in found["spec"]}
    assert owed["2026-12-far"] == "fr archive --branch feat/far"


def test_a_feature_with_no_branch_is_closed_out_by_its_id(converted: Repo) -> None:
    """An old directory no branch owned was closed out by the name fr gave it. Both that name
    and the new id do it now, and the command fr prints is one that works."""
    from fr.closeout import _owed_in_features

    found, _ = _owed_in_features(converted.product)
    (clear,) = {o.clear for o in found["debug_journal"] if o.feature == "2026-12-alone"}
    assert clear == "fr archive --branch 2026-12-alone"
    assert "recorded" in fr(*clear.split()[1:])
    assert "already recorded" in fr("archive", "--branch", "moved/debug-2026-12-06-alone")
