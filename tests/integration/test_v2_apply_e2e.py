"""End-to-end test: `fr apply --dry-run` against a fixture v2 plan."""

from __future__ import annotations

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from typer.testing import CliRunner

from tests.fixture_loader import unit_fixture

FIXTURE = unit_fixture("v2_plan_minimal")


@pytest.fixture(autouse=True)
def _outside_this_checkout(tmp_path, monkeypatch):
    """`fr` reads its settings from the working directory: never from this repo's."""
    monkeypatch.chdir(tmp_path)


@pytest.fixture()
def fake_gh_factory(monkeypatch):
    """Patch `_make_gh_client` to return a FakeGhClient."""
    from tests.unit.fakes import FakeGhClient

    fake = FakeGhClient()
    monkeypatch.setattr(
        "fr.commands.apply_cmd._make_gh_client",
        lambda: fake,
    )
    return fake


def test_vk_v2_apply_default_is_dry_run(fake_gh_factory):
    """fr apply <plan> (no flags) is a dry-run; emits a creation summary."""
    from fr.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["apply", str(FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "create Issue" in result.output
    assert "phase 1" in result.output
    # Dry-run shows the "pass --yes" hint
    assert "--yes" in result.output
    # Dry-run still observes (read methods may be called) but must NOT
    # have invoked any mutating method.
    write_methods = {
        "create_issue",
        "edit_issue_labels",
        "edit_issue_state",
        "edit_issue_body",
        "ensure_labels",
    }
    called = {c[0] for c in fake_gh_factory.calls}
    assert called.isdisjoint(write_methods), f"unexpected writes: {called & write_methods}"


def test_vk_v2_apply_yes_actually_calls_gh(fake_gh_factory, tmp_path):
    """fr apply <plan> --yes actually mutates via the fake gh."""
    # Apply --yes now writes `tracking_issue` back into the plan yaml, so
    # use a tmp copy inside a proper git repo (with origin) to keep the
    # shared fixture clean and satisfy the reachability gate.
    import shutil
    import subprocess

    import yaml
    from fr.cli import app

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True)
    subprocess.run(["git", "-C", str(work), "config", "user.email", "t@x"], check=True)
    subprocess.run(["git", "-C", str(work), "config", "user.name", "T"], check=True)

    plan_copy = work / "v2_plan_minimal"
    shutil.copytree(FIXTURE, plan_copy)
    # Seed the spec referenced by the fixture.
    meta = yaml.safe_load((plan_copy / "_meta.yaml").read_text())
    if meta.get("spec"):
        spec_path = work / meta["spec"]
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text("# stub spec\n")

    subprocess.run(["git", "-C", str(work), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", "init"], check=True)
    subprocess.run(
        ["git", "-C", str(work), "push", "-q", "-u", "origin", "HEAD"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(work), "remote", "set-head", "origin", "--auto"],
        check=True,
        capture_output=True,
    )

    runner = CliRunner()
    result = runner.invoke(app, ["apply", str(plan_copy), "--yes"])
    assert result.exit_code == 0, result.output
    # Should have created at least the Issue + ensured labels
    methods = [c[0] for c in fake_gh_factory.calls]
    assert "ensure_labels" in methods
    assert "create_issue" in methods


def test_vk_v2_apply_all_walks_plans_dir(tmp_path, monkeypatch):
    """--all globs plans/ folders and applies each (dry-run)."""
    import shutil

    from fr.cli import app

    from tests.unit.fakes import FakeGhClient

    # Build a tmp repo-shaped tree with two plan folders
    plans = tmp_path / ARTIFACT_ROOT / "plans"
    plans.mkdir(parents=True)
    shutil.copytree(FIXTURE, plans / "first")
    shutil.copytree(FIXTURE, plans / "second")
    monkeypatch.chdir(tmp_path)

    fake = FakeGhClient()
    monkeypatch.setattr("fr.commands.apply_cmd._make_gh_client", lambda: fake)

    runner = CliRunner()
    result = runner.invoke(app, ["apply", "--all"])
    assert result.exit_code == 0, result.output
    # Both plans should have been processed (each has plan: 2026-05-09-fixture-minimal)
    assert result.output.count("plan: 2026-05-09-fixture-minimal") == 2


def test_vk_v2_apply_rejects_both_arg_and_all(monkeypatch):
    """plan_dir + --all is a usage error."""
    from fr.cli import app

    from tests.unit.fakes import FakeGhClient

    monkeypatch.setattr("fr.commands.apply_cmd._make_gh_client", lambda: FakeGhClient())
    runner = CliRunner()
    result = runner.invoke(app, ["apply", str(FIXTURE), "--all"])
    assert result.exit_code == 2


def test_vk_v2_apply_missing_args_exits_2(monkeypatch):
    """No plan_dir and no --all is a usage error."""
    from fr.cli import app

    from tests.unit.fakes import FakeGhClient

    monkeypatch.setattr("fr.commands.apply_cmd._make_gh_client", lambda: FakeGhClient())
    runner = CliRunner()
    result = runner.invoke(app, ["apply"])
    assert result.exit_code == 2


def test_vk_v2_apply_json_format(fake_gh_factory):
    """fr apply <plan> --format json emits parseable JSON."""
    import json

    from fr.cli import app

    runner = CliRunner()
    result = runner.invoke(app, ["apply", str(FIXTURE), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["applied"] is False  # default dry-run
    assert len(payload["plans"]) == 1
    plan_payload = payload["plans"][0]
    assert plan_payload["plan"] == "2026-05-09-fixture-minimal"
    kinds = [m["kind"] for m in plan_payload["mutations"]]
    assert "IssueCreate" in kinds


def test_vk_v2_apply_invalid_format(monkeypatch):
    """--format must be text or json."""
    from fr.cli import app

    from tests.unit.fakes import FakeGhClient

    monkeypatch.setattr("fr.commands.apply_cmd._make_gh_client", lambda: FakeGhClient())
    runner = CliRunner()
    result = runner.invoke(app, ["apply", str(FIXTURE), "--format", "xml"])
    assert result.exit_code == 2
