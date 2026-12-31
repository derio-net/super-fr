"""`fr ops stub` proposes the op a pre-merge row is walked by (spec
2026-12-batch-premerge-ops-coverage R9): `walk-<row-id>`, `phase: pre-merge`, `rows:`, the
walk's commands and `check: TODO`, which self-review refuses until a person has read the
commands. With `--run` it lists a debug run's uncovered rows and writes nothing."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.ops.coverage import OwedRow
from fr.ops.model import TODO_CHECK
from fr.ops.stub import propose_walks, walk_commands
from fr.verification.resolve import resolve_strategy
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import FRAGMENTS_REL, write_matrix_fragments
from tests.unit.test_plan_acceptance_links import _create_plan, _repo

runner = CliRunner()
SPEC_REL = f"{ARTIFACT_ROOT}/specs/2026-07-04-toy.md"


def test_one_walk_stub_per_row_with_its_commands_and_the_todo_check() -> None:
    rows = [OwedRow("live", "prerelease"), OwedRow("client", "client-live")]
    ops = propose_walks(rows, set(), lambda r: [f"walk {r.id}"])
    assert ops == [
        {
            "id": f"walk-{r.id}",
            "summary": f"Walk the acceptance row {r.id} ({r.strategy}) before the merge",
            "phase": "pre-merge",
            "rows": [r.id],
            "commands": [f"walk {r.id}"],
            "check": TODO_CHECK,
        }
        for r in rows
    ]


def test_a_declared_id_is_left_alone() -> None:
    rows = [OwedRow("live", "prerelease"), OwedRow("client", "client-live")]
    ops = propose_walks(rows, {"walk-live"}, lambda r: [])
    assert [o["id"] for o in ops] == ["walk-client"]


def test_a_row_id_an_op_id_cannot_spell_is_made_one_and_loads(tmp_path: Path) -> None:
    """p1-r12: the stub the command writes for such a row is an `ops.yaml` fr loads."""
    from fr.ops.load import load_ops
    from fr.ops.stub import append_ops

    (op,) = propose_walks([OwedRow("a/b c", "prerelease")], set(), lambda r: [])
    assert op["id"] == "walk-a-b-c" and op["rows"] == ["a/b c"]
    (tmp_path / "ops.yaml").write_text(append_ops(None, [op]))
    (loaded,) = load_ops(tmp_path, tmp_path).ops
    assert loaded.op.rows == ("a/b c",)


def test_a_walk_runs_through_fr_verification_walk() -> None:
    manifest = resolve_strategy("client-live", None)
    (command,) = walk_commands(manifest, "client", "scenarios/c.sh", "r1", "feat/x")
    assert command == (
        "fr verification walk --run r1 --model <model> --strategy client-live "
        "--client <client-repo> --row client"
    )


def test_a_prerelease_walk_cuts_the_rc_and_runs_as_written(tmp_path: Path) -> None:
    """`walk` refuses a `source: prerelease` strategy, so the op carries the route: cut the
    rc, install it into a throwaway prefix through the repo's contract, run the scenario in
    the client repo. It runs as written once its two `<…>` placeholders are filled."""
    from tests.unit.test_verification_walk import INSTALL

    root = tmp_path / "repo"
    (root / ".fr").mkdir(parents=True)
    (root / ".fr" / "candidate-install").write_text(INSTALL)
    (root / ".fr" / "candidate-install").chmod(0o755)
    (root / "scenarios").mkdir()
    (root / "scenarios" / "pr.sh").write_text(
        '#!/bin/sh\necho "scenario ran in $(pwd) with $(fakefr --version)"\n'
    )
    manifest = resolve_strategy("prerelease", None)
    cut, route = walk_commands(manifest, "pr", "scenarios/pr.sh", "r1", "b")
    assert cut == "fr verification prerelease --branch b"
    client = tmp_path / "client"
    client.mkdir()
    command = route.replace("<source>", str(root)).replace("<client-repo>", str(client))
    out = subprocess.run(
        ["sh", "-c", command], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    assert f"scenario ran in {client.resolve()} with fakefr 1.2.3" in out


# --- the command -------------------------------------------------------------------------


def _plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ops: str | None = None) -> Path:
    root = _repo(tmp_path, matrix=True)
    row = (
        "  - id: live\n    capability: Cap\n    acceptance: live\n"
        f'    origin: ["own:{SPEC_REL}#R1"]\n    status: walk-owed\n'
        "    verify: client-live\n    scenario: scenarios/live.sh\n"
    )
    write_matrix_fragments(root, "schema_version: 4\norg: derio-net\nrepo: own\nrows:\n" + row)
    (root / SPEC_REL).write_text(
        "# Toy\n\n## Requirements\n\nR1. x\n\n"
        "## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|--|--|--|--|\n"
    )
    plan_dir = _create_plan(root)
    if ops is not None:
        (plan_dir / "ops.yaml").write_text(ops)
    monkeypatch.chdir(root)
    return plan_dir


def _fragment(root: Path) -> Path:
    """The fragment that holds `_plan`'s row: the repo has a second one, and a glob gives them
    in the order of the filesystem."""
    return root / FRAGMENTS_REL / f"{Path(SPEC_REL).stem}.yaml"


def _stub(plan_dir: Path, *extra: str):  # type: ignore[no-untyped-def]
    rel = plan_dir.relative_to(Path.cwd().resolve()) if plan_dir.is_absolute() else plan_dir
    return runner.invoke(app, ["ops", "stub", "--plan", str(rel), *extra])


def test_the_stub_previews_the_walk_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan_dir = _plan(tmp_path, monkeypatch)
    shown = _stub(plan_dir.resolve())
    assert shown.exit_code == 0, shown.output
    assert "walk-live" in shown.output and "rows:" in shown.output
    assert "fr verification walk" in shown.output and "check: TODO" in shown.output
    assert "nothing written" in shown.output
    assert not (plan_dir / "ops.yaml").exists()


def test_the_stub_appends_keeping_every_byte_then_self_review_refuses_the_todo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.parser import parse as parse_plan
    from fr.plan_ops import self_review

    before = (
        "schema_version: 4\n# kept as written\nops:\n"
        "  - {id: other, summary: Another op, phase: pre-merge, check: proof}\n"
    )
    plan_dir = _plan(tmp_path, monkeypatch, before)
    written = _stub(plan_dir.resolve(), "--yes")
    assert written.exit_code == 0, written.output
    text = (plan_dir / "ops.yaml").read_text()
    assert text.startswith(before)
    (op,) = [o for o in yaml.safe_load(text)["ops"] if o["id"] == "walk-live"]
    assert op["rows"] == ["live"] and op["check"] == TODO_CHECK and op["phase"] == "pre-merge"
    errors = [i.message for i in self_review(parse_plan(plan_dir)) if i.severity == "error"]
    assert any("walk-live" in e and TODO_CHECK in e for e in errors), errors
    assert not any("pre-merge rows with no op" in e for e in errors), errors
    again = _stub(plan_dir.resolve(), "--yes")  # covered now: nothing more to propose
    assert again.exit_code == 0 and (plan_dir / "ops.yaml").read_text() == text


def test_the_debug_checklist_lists_the_uncovered_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_premerge_refusals import debug_at_its_step

    root, cli, _, _ = debug_at_its_step(tmp_path, monkeypatch)
    shown = cli("ops", "stub", "--run", "r")
    assert shown.exit_code == 0, shown.output
    assert "live (client-live)" in shown.output and "rows_without_op" in shown.output
    assert "a fix with no other step says `none: <reason>`" in shown.output
    assert "walk-live" in shown.output


def test_the_stub_binds_the_shapes_default_strategy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r1: a row with no `verify:` takes the shape's default, as `deliver` reads it."""
    from types import SimpleNamespace

    plan_dir = _plan(tmp_path, monkeypatch)
    root = Path.cwd()
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "candidate-install").write_text("#!/bin/sh\n")
    (root / ".fr" / "candidate-install").chmod(0o755)
    frag = _fragment(root)
    frag.write_text(frag.read_text().replace("    verify: client-live\n", ""))
    (root / SPEC_REL).write_text(
        (root / SPEC_REL)
        .read_text()
        .replace(
            "## Implementation Plans",
            "## Verification\n\n- nothing: none — none\n\n## Implementation Plans",
        )
    )
    monkeypatch.setattr(
        "fr.workflow.resolve.workflow_for_plan",
        lambda plan, *a, **k: SimpleNamespace(verification="client-live"),
    )
    shown = _stub(plan_dir.resolve())
    assert shown.exit_code == 0, shown.output
    assert "walk-live" in shown.output, shown.output


def test_the_stub_says_when_the_walk_op_exists_but_names_no_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r6: never "nothing missing" while self-review refuses the row."""
    ops = (
        "schema_version: 4\nops:\n  - {id: walk-live, summary: s, phase: pre-merge, check: proof}\n"
    )
    plan_dir = _plan(tmp_path, monkeypatch, ops)
    shown = _stub(plan_dir.resolve())
    assert shown.exit_code == 0, shown.output
    assert "`walk-live` exists" in shown.output and "rows: [live]" in shown.output
    assert "no pre-merge row without an op" not in shown.output


def test_a_row_id_is_quoted_in_the_walk_command() -> None:
    """p1-r19: a row id with a space stays one word."""
    manifest = resolve_strategy("client-live", None)
    (command,) = walk_commands(manifest, "live walk", None, "r1", "feat/x")
    assert command.endswith("--row 'live walk'")


def test_the_stub_names_a_row_whose_strategy_does_not_resolve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r16: the stub the refusal points at says what clears it."""
    plan_dir = _plan(tmp_path, monkeypatch)
    frag = _fragment(Path.cwd())
    frag.write_text(frag.read_text().replace("verify: client-live", "verify: client-lvie"))
    shown = _stub(plan_dir.resolve())
    assert shown.exit_code == 0, shown.output
    assert "`live` (client-lvie)" in shown.output and "verify:" in shown.output
    assert "no pre-merge row without an op" not in shown.output


def test_the_debug_checklist_names_a_row_whose_strategy_does_not_resolve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r16: `fr ops stub --run` too."""
    from fr.ops.coverage import OwedRow

    from tests.unit.test_premerge_refusals import debug_at_its_step

    _, cli, _, _ = debug_at_its_step(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "fr.ops.coverage.feature_rows",
        lambda root: [OwedRow("typo", "client-lvie", error="no strategy client-lvie")],
    )
    shown = cli("ops", "stub", "--run", "r")
    assert shown.exit_code == 0, shown.output
    assert "typo (client-lvie)" in shown.output and "verify:" in shown.output


HOSTILE = "x$(touch${IFS}pwned)`touch pwned`\"; touch pwned; ' touch pwned #"


def _shell(command: str, cwd: Path, bin_: Path) -> list[str]:
    """Run *command* in a shell where `fr` and `installer` print their arguments."""
    for name in ("fr", "installer"):
        (bin_ / name).write_text('#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done\n')
        (bin_ / name).chmod(0o755)
    env = {"PATH": f"{bin_}:/usr/bin:/bin", "TMPDIR": str(bin_)}
    done = subprocess.run(["sh", "-c", command], cwd=cwd, env=env, capture_output=True, text=True,
                          check=True)  # fmt: skip
    return done.stdout.splitlines()


def test_no_value_of_the_pr_adds_a_command_to_a_walk(tmp_path: Path) -> None:
    """l-security-r5: what the stub writes, run in a shell, takes each value as one word."""
    root, client, bin_ = (tmp_path / n for n in ("repo", "client", "bin"))
    for folder in (root, client, bin_):
        folder.mkdir()
    (root / HOSTILE).write_text('#!/bin/sh\nprintf "ran %s\\n" "$*"\n')
    walk = resolve_strategy("client-live", None)
    (command,) = walk_commands(walk, HOSTILE, None, HOSTILE, HOSTILE)
    command = command.replace("<model>", "m").replace("<client-repo>", str(client))
    said = _shell(command, root, bin_)
    assert said[said.index("--run") + 1] == HOSTILE and said[said.index("--row") + 1] == HOSTILE

    prerelease = resolve_strategy("prerelease", None).model_copy(
        update={"install": ("installer", "{source}", "--to={bin}", HOSTILE),
                "scenario": ("{scenario}", HOSTILE)}
    )  # fmt: skip
    cut, route = walk_commands(prerelease, "r", HOSTILE, "r1", HOSTILE)
    assert _shell(cut, root, bin_)[-1] == HOSTILE
    route = route.replace("<source>", "src").replace("<client-repo>", str(client))
    said = _shell(route, root, bin_)
    assert said[0] == "src" and said[1].endswith("/bin") and said[2] == HOSTILE
    assert said[-1] == f"ran {HOSTILE}"
    assert not list(tmp_path.rglob("pwned"))
