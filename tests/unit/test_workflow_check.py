"""`fr workflow check` semantic validation — spec §4.A/§4.F, Phase 6.

`check_workflow(manifest, None)` is pure and takes an already-PARSED
`WorkflowManifest` — a manifest with a structurally invalid schema (unknown
`schema:` version, unknown top-level/step key) can never reach it, because
`fr.workflow.model.parse_manifest` already refuses to construct one (see
`test_workflow_model.py`). What `check_workflow` catches is everything only
meaningful once a valid step graph exists: duplicate step ids, dangling
`needs`, cycles, capability names outside the closed set, and a `for_each`
that contradicts its manifest's `unit`.

The CLI (`fr workflow check <name>`) is the single place BOTH failure
classes — parse-time `WorkflowError` and semantic `check_workflow` errors,
including "unknown schema" — surface uniformly as an exit-1 report; that
half is exercised at the bottom of this file via the `fr.cli` app directly
(no MCP/subprocess — `resolve_workflow`'s `shipped_root` and
`resolve_repo_root`'s `$FR_REPO_ROOT` override are both test-friendly).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.workflow.check import check_workflow
from fr.workflow.model import parse_manifest
from typer.testing import CliRunner

from tests.unit.shipped_env import defaults_root

runner_cli = CliRunner()


def _manifest(text: str):
    return parse_manifest(text)


_ITERATE = "step 'a': CLI steps and operator gates cannot iterate"
_EXECUTOR = "step 'a': put the agent, skills and tier on an executing agent step"
_RESULTS = "step 'a': CLI steps record command results only"
_AGENT = "step 'a': an executing agent needs a non-engine station and no command"


@pytest.mark.parametrize(
    ("step", "reason"),
    [
        ("kind: cli, station: engine, run: echo, for_each: phase", _ITERATE),
        ("kind: cli, station: engine, run: echo, skill: x", _EXECUTOR),
        ("kind: cli, station: engine, run: echo, tier: hard", _EXECUTOR),
        ("kind: cli, station: engine, run: echo, evidence: [review]", _RESULTS),
        ("kind: cli, station: engine, run: echo, emits: [report]", _RESULTS),
        (
            "kind: cli, station: editor, run: echo",
            "step 'a': CLI and group stations must be engine",
        ),
        ("kind: agent, station: engine, agent: reader", _AGENT),
        ("kind: agent, station: editor, skill: x, run: echo", _AGENT),
        ("kind: agent, station: editor, agent: ' '", "name a nonblank agent or at least one skill"),
        ("kind: agent, station: bad_role, agent: x", "String should match pattern"),
        ("kind: agent, agent: x", "step 'a': a nonblank id and station are required"),
        ("kind: agent, station: ed, skill: x, emits: [pr]", "emitting a PR requires continuation"),
        ("kind: agent, station: ed, skill: x, gate: operator, for_each: phase", _ITERATE),
        (
            "kind: agent, station: engine, for_each: phase, "
            "steps: [{id: b, kind: agent, agent: x}]",
            "step 'b': a nonblank id and station are required",
        ),
        (
            "kind: agent, station: engine, for_each: phase, "
            "steps: [{id: b, kind: cli, station: engine, run: echo}]",
            "step 'b': CLI steps and operator gates cannot iterate",
        ),
        (
            "kind: agent, station: engine, for_each: phase, "
            "steps: [{id: b, kind: agent, station: ed, agent: x, gate: operator}]",
            "step 'b': CLI steps and operator gates cannot iterate",
        ),
    ],
)
def test_solo_invalid_execution_refused_at_check_and_before_isolation(
    tmp_path: Path, step: str, reason: str
) -> None:
    """lens-batch-refusal-table-test: each case is refused for its own rule, named in the
    output of both `fr workflow check` and `fr run start`, never for some other reason."""
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "solo.yaml").write_text(
        f"workflow: solo\nschema: 2\nunit: run\nsteps: [{{id: a, {step}}}]\n"
    )
    for args, code in [
        (["workflow", "check", "solo"], 1),
        (["run", "start", "solo", "--branch", "b"], 2),
    ]:
        result = _invoke(None, repo, shipped, args)
        assert result.exit_code == code, result.output
        assert "workflow" in result.output and "isolation" not in result.output
        assert reason in " ".join(result.output.split()), result.output


def test_solo_start_and_ordered_agent_brief(tmp_path: Path) -> None:
    from tests.unit.test_run_cli import _brief_of, _invoke, _repo, _write_shape
    from tests.unit.test_workflow_model import SOLO

    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "editorial", SOLO)
    result = _invoke(repo, shipped, ["run", "start", "editorial", "--branch", "b", "--run-id", "r"])
    assert result.exit_code == 0, result.output
    brief = _brief_of(_invoke(repo, shipped, ["run", "advance", "r"]).output)
    assert brief["workflow"] == "editorial@2" and brief["staffing"] == "solo"
    assert brief["station"] == "editor" and not brief["station_defaulted"]
    assert brief["agent"] == "reader" and brief["skill"] == ["read", "revise"]


def test_clean_manifest_has_no_errors() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\nrequires: [git]\n"
        "steps:\n"
        "  - id: a\n    kind: cli\n    run: echo hi\n    emits: [spec]\n"
        "  - id: b\n    kind: cli\n    run: echo bye\n    needs: [spec]\n"
    )
    assert check_workflow(manifest, None) == []


def test_duplicate_step_ids_reported() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: a\n    kind: cli\n    run: echo 1\n"
        "  - id: a\n    kind: cli\n    run: echo 2\n"
    )
    errors = check_workflow(manifest, None)
    assert any("duplicate" in e and "'a'" in e for e in errors)


def test_needs_an_artifact_no_earlier_step_emits() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: a\n    kind: cli\n    run: echo hi\n    needs: [ghost]\n"
    )
    errors = check_workflow(manifest, None)
    assert any("ghost" in e and "'a'" in e for e in errors)


def test_needs_an_artifact_only_a_later_step_emits_is_dangling() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: a\n    kind: cli\n    run: echo hi\n    needs: [late]\n"
        "  - id: b\n    kind: cli\n    run: echo bye\n    emits: [late]\n"
    )
    errors = check_workflow(manifest, None)
    assert any("late" in e for e in errors)


def test_cycle_in_needs_emits_is_reported() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: a\n    kind: cli\n    run: echo a\n    needs: [y]\n    emits: [x]\n"
        "  - id: b\n    kind: cli\n    run: echo b\n    needs: [x]\n    emits: [y]\n"
    )
    errors = check_workflow(manifest, None)
    assert any("cycle" in e.lower() for e in errors)


def test_unknown_capability_in_requires_reported() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\nrequires: [git, telepathy]\nsteps: []\n"
    )
    errors = check_workflow(manifest, None)
    assert any("telepathy" in e for e in errors)


def test_known_capabilities_produce_no_error() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "requires: [git, tests, scm, browser, network, devcontainer]\nsteps: []\n"
    )
    assert check_workflow(manifest, None) == []


def test_for_each_phase_is_legal_in_a_run_unit_shape() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n  - id: a\n    kind: agent\n    agent: x\n    for_each: phase\n"
    )
    assert check_workflow(manifest, None) == []


def test_for_each_phase_is_an_error_in_a_phase_unit_shape() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: phase\n"
        "steps:\n  - id: a\n    kind: agent\n    agent: x\n    for_each: phase\n"
    )
    errors = check_workflow(manifest, None)
    assert any("for_each" in e and "'a'" in e for e in errors)


def test_multiple_problems_all_reported_together() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\nrequires: [nonsense]\n"
        "steps:\n"
        "  - id: a\n    kind: cli\n    run: echo hi\n"
        "  - id: a\n    kind: cli\n    run: echo bye\n    needs: [ghost]\n"
    )
    errors = check_workflow(manifest, None)
    assert len(errors) >= 3


# ── CLI: `fr workflow check` — one report for parse-time AND semantic errors ──


def _repo(tmp_path: Path) -> Path:
    (tmp_path / ".fr" / "workflows").mkdir(parents=True)
    return tmp_path


def _invoke(monkeypatch: object, repo: Path, shipped: Path, argv: list[str]):
    import os

    from fr.cli import app

    env = {
        **os.environ,
        "FR_REPO_ROOT": str(repo),
        "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(shipped, "workflows")),
    }
    return runner_cli.invoke(app, argv, env=env)


def test_cli_exits_zero_on_a_clean_shape(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "ok.yaml").write_text(
        "workflow: ok\nschema: 1\nunit: run\nsteps:\n  - id: a\n    kind: cli\n    run: echo hi\n"
    )
    result = _invoke(None, repo, shipped, ["workflow", "check", "ok"])
    assert result.exit_code == 0, result.output


def test_cli_exits_one_on_a_semantic_error(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "bad.yaml").write_text(
        "workflow: bad\nschema: 1\nunit: run\n"
        "steps:\n  - id: a\n    kind: cli\n    run: echo hi\n    needs: [ghost]\n"
    )
    result = _invoke(None, repo, shipped, ["workflow", "check", "bad"])
    assert result.exit_code == 1


def test_cli_exits_one_on_an_unsupported_schema_version(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "future.yaml").write_text("workflow: future\nschema: 3\nunit: run\nsteps: []\n")
    result = _invoke(None, repo, shipped, ["workflow", "check", "future"])
    assert result.exit_code == 1
    assert "schema" in result.output.lower()


def test_cli_all_validates_every_discoverable_shape(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "ok.yaml").write_text(
        "workflow: ok\nschema: 1\nunit: run\nsteps:\n  - id: a\n    kind: cli\n    run: echo hi\n"
    )
    (shipped / "bad.yaml").write_text(
        "workflow: bad\nschema: 1\nunit: run\n"
        "steps:\n  - id: a\n    kind: cli\n    run: echo hi\n    needs: [ghost]\n"
    )
    result = _invoke(None, repo, shipped, ["workflow", "check", "--all"])
    assert result.exit_code == 1
    assert "ok" in result.output
    assert "bad" in result.output


# --- r2-f2: a `kind: cli` step with no `run:` is not expressible ------------


def test_a_cli_step_with_no_run_command_is_an_error() -> None:
    """`Step.run` is optional (agent steps have none), so "cli implies run"
    can only be a semantic check. Unchecked it produced a green run that
    executed nothing: `advance` rendered `""` and `subprocess.run("",
    shell=True)` exits 0."""
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\nsteps:\n  - id: silent\n    kind: cli\n"
    )
    errors = check_workflow(manifest, None)
    assert len(errors) == 1
    assert "silent" in errors[0]
    assert "run:" in errors[0]


def test_a_cli_step_whose_run_is_only_whitespace_is_an_error() -> None:
    manifest = _manifest(
        'workflow: x\nschema: 1\nunit: run\nsteps:\n  - id: blank\n    kind: cli\n    run: "   "\n'
    )
    assert [e for e in check_workflow(manifest, None) if "blank" in e]


def test_an_agent_step_with_no_run_command_is_fine() -> None:
    """The check must not leak onto the kind that legitimately has no `run:`."""
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\nsteps:\n  - id: think\n    kind: agent\n"
    )
    assert check_workflow(manifest, None) == []


# ── review r5-b5: `--all` must not pass vacuously ─────────────────────


def test_cli_all_fails_when_nothing_is_discoverable(tmp_path: Path, monkeypatch) -> None:
    """`--all` printed "no workflow shapes found" and exited 0, so smoke
    step §8.0.3 of the 2026-08-14 spec — "`fr workflow check --all` over the
    INSTALLED shipped manifests" — passed on a host where nothing was
    installed: the exact state it exists to detect."""
    from fr.workflow import resolve as resolve_mod

    repo = _repo(tmp_path)
    empty_shipped = tmp_path / "shipped"
    empty_shipped.mkdir()
    # Defeat the wheel-internal copy too, or there is no "nothing" to test.
    monkeypatch.setattr(resolve_mod, "packaged_shipped_workflows_dir", lambda: None)
    # And the FOURTH source, which is neither of the two above: the marketplace
    # clone at `~/.claude/plugins/marketplaces/derio-net--super-fr/...`, which
    # `_discovery_dirs` appends unconditionally and no env var can redirect.
    # On a host with super-fr actually installed it made this test find
    # `fr-goal: ok` and exit 0 — a test named "nothing is discoverable" passing
    # while something was. Pointing HOME at an empty directory is the honest
    # simulation of the host the test describes, and it defeats any other
    # home-derived source a later change might add, which patching the one
    # constant would not.
    empty_home = tmp_path / "home"
    empty_home.mkdir()
    monkeypatch.setenv("HOME", str(empty_home))

    result = _invoke(None, repo, empty_shipped, ["workflow", "check", "--all"])

    assert result.exit_code == 1, result.output
    assert "no workflow shapes found" in result.output
    # The refusal names every place it looked, so the operator can fix one.
    assert str(empty_shipped) in result.output
    assert "FR_SHIPPED_DEFAULTS_DIR" in result.output


def test_cli_all_finds_the_wheel_internal_shapes_with_no_plugin_installed(
    tmp_path: Path,
) -> None:
    """The other half: with nothing but the `fr` wheel — no marketplace
    clone, no repo shapes — the shipped `fr-goal` still validates. This is
    what a hermes pod and an OpenCode consumer actually have."""
    repo = _repo(tmp_path)
    absent = tmp_path / "no-such-plugin-install"

    result = _invoke(None, repo, absent, ["workflow", "check", "--all"])

    assert result.exit_code == 0, result.output
    assert "fr-goal: ok" in result.output


def test_a_shipped_shape_resolves_from_the_wheel_when_no_plugin_is_installed(
    tmp_path: Path,
) -> None:
    from fr.workflow.resolve import resolve_workflow

    manifest = resolve_workflow("fr-goal", tmp_path, shipped_root=tmp_path / "nope")

    assert manifest.workflow == "fr-goal"


def test_an_installed_plugin_still_beats_the_wheel_copy(tmp_path: Path) -> None:
    """The wheel copy is LAST on purpose: an operator can update the
    marketplace clone independently of the `fr` wheel, so a shape they
    installed must win."""
    from fr.workflow.resolve import resolve_workflow

    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "fr-goal.yaml").write_text(
        "workflow: fr-goal\nschema: 1\nunit: run\n"
        "steps:\n  - id: only\n    kind: cli\n    run: echo installed\n"
    )

    manifest = resolve_workflow("fr-goal", tmp_path, shipped_root=shipped)

    assert [s.id for s in manifest.steps] == ["only"]


# --- nested for_each groups (fr-goal methodology restoration, phase 1) ---

_CLEAN_NEST = (
    "workflow: x\nschema: 1\nunit: run\n"
    "steps:\n"
    "  - id: plan\n    kind: agent\n    emits: [plan]\n"
    "  - id: implement\n    kind: agent\n    needs: [plan]\n"
    "    for_each: phase\n    emits: [journal:plan]\n"
    "    steps:\n"
    "      - id: implement-phase\n        kind: agent\n"
    "        needs: [plan]\n        emits: [journal:plan]\n"
    "      - id: review-phase\n        kind: agent\n"
    "        needs: [journal:plan]\n        emits: [journal:plan]\n"
)


def test_clean_nested_group_has_no_errors() -> None:
    assert check_workflow(_manifest(_CLEAN_NEST), None) == []


def test_nested_member_with_unsatisfied_needs_is_dangling() -> None:
    """`review-phase` needs an artifact no earlier member (or step) emits —
    the error names the member, not the group."""
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: implement\n    kind: agent\n"
        "    for_each: phase\n"
        "    steps:\n"
        "      - id: review-phase\n        kind: agent\n"
        "        needs: [ghost]\n"
    )
    errors = check_workflow(manifest, None)
    assert any("ghost" in e and "review-phase" in e for e in errors)


def test_cyclic_nest_is_refused() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: implement\n    kind: agent\n"
        "    for_each: phase\n"
        "    steps:\n"
        "      - id: m-a\n        kind: agent\n"
        "        needs: [y]\n        emits: [x]\n"
        "      - id: m-b\n        kind: agent\n"
        "        needs: [x]\n        emits: [y]\n"
    )
    errors = check_workflow(manifest, None)
    assert any("cycle" in e.lower() for e in errors)


def test_member_with_for_each_is_refused() -> None:
    """Nesting is one level deep: a member may not fan out again."""
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: implement\n    kind: agent\n"
        "    for_each: phase\n"
        "    steps:\n"
        "      - id: m-a\n        kind: agent\n"
        "        for_each: phase\n"
    )
    errors = check_workflow(manifest, None)
    assert any("m-a" in e and "for_each" in e for e in errors)


def test_members_on_a_step_without_for_each_are_refused() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: solo\n    kind: agent\n"
        "    steps:\n"
        "      - id: m-a\n        kind: agent\n"
    )
    errors = check_workflow(manifest, None)
    assert any("solo" in e for e in errors)


def test_duplicate_ids_across_nest_are_reported() -> None:
    manifest = _manifest(
        "workflow: x\nschema: 1\nunit: run\n"
        "steps:\n"
        "  - id: dup\n    kind: agent\n"
        "  - id: implement\n    kind: agent\n"
        "    for_each: phase\n"
        "    steps:\n"
        "      - id: dup\n        kind: agent\n"
    )
    errors = check_workflow(manifest, None)
    assert any("duplicate" in e and "'dup'" in e for e in errors)


def test_resolve_keeps_nested_members_intact(tmp_path: Path) -> None:
    """Resolution is manifest-level: a grouped shape resolves through the
    repo > shipped order with its members untouched."""
    from fr.workflow.resolve import resolve_workflow

    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "grouped.yaml").write_text(_CLEAN_NEST)

    manifest = resolve_workflow("grouped", tmp_path, shipped_root=shipped)

    group = next(s for s in manifest.steps if s.id == "implement")
    assert [m.id for m in group.steps] == ["implement-phase", "review-phase"]
