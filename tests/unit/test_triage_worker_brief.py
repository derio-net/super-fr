"""The claude-cloud worker brief's first step (spec 2026-10-07-cloud-triage R19, §H,
Test Plan 13): check fr, check the two agent types, end BLOCKED naming the `agents`
artifact when they are missing (never asking for a re-home), and enter isolation
through the CLI before any edit."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from fr.triage.batch_dispatch import CLOUD_PREFLIGHT_RUNNERS, render_brief
from fr.triage.model import Judgements

from tests.unit.test_triage_batch_dispatch import JUDGEMENTS, MEMBERS, REPO, _facts


def _brief(runner: str | None, *, remedy: str | None = None) -> str:
    j = Judgements.model_validate(yaml.safe_load(JUDGEMENTS))
    return render_brief(
        j.batches[0],
        j,
        _facts(),
        repo=REPO,
        closing_refs=[f"Closes {REPO}#{n}" for n in MEMBERS],
        reserved_version=None,
        runner=runner,
        remedy=remedy,
    )


def _preflight(brief: str) -> str:
    start = brief.index("## Before anything else")
    return brief[start : brief.index("\n## ", start + 1)]


def test_only_the_claude_cloud_runner_gets_the_preflight() -> None:
    assert CLOUD_PREFLIGHT_RUNNERS == frozenset({"claude-cloud"})
    for runner in (None, "herdr", "fake"):
        assert "## Before anything else" not in _brief(runner)


def test_the_preflight_comes_before_the_batch() -> None:
    brief = _brief("claude-cloud")
    lines = brief.splitlines()
    assert lines[0].startswith("/fr-goal ")
    assert brief.index("## Before anything else") < brief.index("Batch `lifecycle`")


def test_it_checks_fr_and_installs_super_fr_when_missing() -> None:
    step = _preflight(_brief("claude-cloud"))
    assert "`fr --version`" in step
    assert "super-fr" in step and "scripts/bootstrap.sh" in step


def test_a_stale_fr_is_updated_before_anything_else() -> None:
    """gh#1098: a pre-warmed spare runs the fr its setup script installed before the
    latest release. The brief installed fr only when missing; now `fr cloud doctor`'s
    `fr` line (installed against the latest release) decides, and a FAIL reruns the
    setup script, which updates the existing clone and reinstalls."""
    step = _preflight(_brief("claude-cloud"))
    assert "`cd /tmp && fr cloud doctor --repo <checkout>`" in step
    assert "older than the latest release" in step
    assert step.index("fr cloud doctor") < step.index("```bash")


def test_the_batch_skill_is_required_and_its_absence_blocks() -> None:
    """gh#1098: a worker without /fr-goal skipped spec, plan and review and shipped a PR
    with no run. The brief requires the skill, names where the setup script installed
    it, and ends BLOCKED when it cannot run it."""
    step = _preflight(_brief("claude-cloud"))
    assert "`/fr-goal`" in step
    assert "plugins/super-fr/skills/fr-goal/SKILL.md" in step
    assert "a PR with no run" in step
    assert "needs_action: the `fr-goal` skill" in step


def test_a_debug_batch_requires_fr_debugging() -> None:
    j = Judgements.model_validate(yaml.safe_load(JUDGEMENTS))
    batch = j.batches[0].model_copy(update={"skill": "debug"})
    brief = render_brief(
        batch, j, _facts(), repo=REPO, closing_refs=[], reserved_version=None,
        runner="claude-cloud",
    )  # fmt: skip
    step = _preflight(brief)
    assert "`/fr-debugging`" in step and "skills/fr-debugging/SKILL.md" in step


def test_agents_are_checked_by_dispatchability_not_by_file() -> None:
    """gh#1098: a worker "confirmed" the agents by listing `.claude/agents/`."""
    step = _preflight(_brief("claude-cloud"))
    assert "not proof" in step and ".claude/agents/" in step
    assert "whether the super-fr hooks" in step


def test_fr_off_path_is_found_before_it_is_called_missing() -> None:
    """p7-r6: an installed fr merely off PATH is `~/.local/bin/fr`: put it on PATH,
    never re-clone over the existing source."""
    step = _preflight(_brief("claude-cloud"))
    assert "`cd /tmp && ~/.local/bin/fr --version`" in step
    assert step.index("`fr --version`") < step.index("~/.local/bin/fr --version")
    assert 'export PATH="$HOME/.local/bin:$PATH"' in step


def test_a_missing_fr_is_installed_by_the_cloud_setup_script_itself() -> None:
    """p7-r6: one install recipe, the setup script `fr cloud setup-script` prints (it
    installs rsync/jq/uv and reuses an existing clone), embedded whole — never a second
    hand-written one-liner."""
    from fr import cloud

    step = _preflight(_brief("claude-cloud"))
    body = cloud.setup_script(REPO)
    assert body.strip() in step
    assert "git clone --quiet --branch main https://" not in step.replace(body.strip(), "")


def test_the_setup_script_reuses_an_existing_clone_and_installs_its_dependencies() -> None:
    from fr import cloud

    body = cloud.setup_script()
    assert 'if [ -d "$src/.git" ]' in body
    # the newest stable release through bootstrap.sh, never origin/main (an RC while a
    # gate is pending); bootstrap.sh cleans its managed clone on a channel switch
    assert "checkout --quiet --force -B main origin/main" not in body
    assert "show origin/main:scripts/bootstrap.sh" in body
    for dep in ("rsync", "jq", "uv"):
        assert dep in body


def test_it_checks_both_agent_types() -> None:
    step = _preflight(_brief("claude-cloud"))
    assert "`fr-spec-reviewer`" in step and "`fr-phase-executor`" in step
    assert "dispatchable" in step


def test_missing_agents_end_the_turn_blocked_naming_the_artifact() -> None:
    step = _preflight(_brief("claude-cloud"))
    assert "BLOCKED" in step and "needs_action" in step
    assert "`agents` artifact" in step
    assert "`fr init agents`" in step and "`fr migrate artifacts --yes`" in step
    assert "re-home" in step and "same way" in step


def test_isolation_is_entered_through_the_cli_before_any_edit() -> None:
    step = _preflight(_brief("claude-cloud"))
    assert "`fr isolation up --branch fr/lifecycle`" in step or "fr isolation up" in step
    assert "before any edit" in step


def test_the_remedy_block_rides_on_the_needs_action_when_given() -> None:
    from fr.cloud import AGENTS_ITEM, remedy_block

    block = remedy_block([AGENTS_ITEM])
    step = _preflight(_brief("claude-cloud", remedy=block))
    assert block.splitlines()[0] in step
    assert step.count("This is a Claude Code cloud session") == 1
    assert "This is a Claude Code cloud session" not in _preflight(_brief("claude-cloud"))


def test_the_doctor_and_the_setup_script_run_from_tmp() -> None:
    """Spec 2026-12-batch-cloud-worker-adoption R15: a pipeline's shell guard allows a
    command that leads with `cd /tmp`, and the doctor keeps the repo's checks with `--repo`."""
    step = _preflight(_brief("claude-cloud"))
    assert "`cd /tmp && fr cloud doctor --repo <checkout>`" in step
    assert "`/tmp/fr-cloud-setup.sh`" in step
    assert "`cd /tmp && bash fr-cloud-setup.sh`" in step
    assert "`fr cloud doctor`" not in step


def test_a_grant_request_ends_the_turn_blocked_with_that_text() -> None:
    """Spec R14: `up` refuses with a request when the branch is the session's own checkout."""
    step = _preflight(_brief("claude-cloud"))
    tail = step[step.index("5. ") :]
    assert "worker grant" in tail and "BLOCKED" in tail
    assert "needs_action: the whole text `fr isolation up` printed" in tail
    assert re.search(r"`fr isolation up --branch \S+ --grant <grant>`", tail), tail


_COMMAND = re.compile(r"`((?:fr|cd|bash|export|~/)[ /][^`]*)`")


def _commands(step: str) -> list[str]:
    """Every command the preflight tells the worker to run: its code spans that start with
    a command, outside the embedded setup script and the needs_action texts."""
    outside = re.sub(r"```bash\n.*?```", "", step, flags=re.S)
    lines = [line for line in outside.splitlines() if "needs_action:" not in line]
    return [m for line in lines for m in _COMMAND.findall(line)]


@pytest.mark.skipif(shutil.which("jq") is None, reason="the shell guard needs jq")
def test_no_preflight_command_is_refused_by_the_shell_guard(tmp_path: Path) -> None:
    """Spec R15: with a live pipeline sentinel, every command the preflight names passes the
    real shell guard as it stands; the guard allows no new command for it."""
    from tests.unit.test_hooks_guard import decision, payload, run_hook, write_sentinel

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    write_sentinel(tmp_path / "sentinels", repo)
    from fr.triage.batch_dispatch import _cloud_preflight

    commands = _commands("\n".join(_cloud_preflight("feat/batch-lifecycle", None, repo=REPO)))
    assert any("fr cloud doctor --repo" in c for c in commands), commands
    assert any("--grant" in c for c in commands), commands
    for command in commands:
        line = command.replace("<checkout>", str(repo)).replace("<grant>", "fr-worker-grant:x")
        result = run_hook(payload(line, repo), tmp_path / "sentinels")
        assert decision(result) is None, (line, result.stdout)


@pytest.mark.parametrize("status", ["blocked", "working", "unknown"])
def test_a_blocked_worker_is_never_asked_to_re_home(status: str) -> None:
    """A worker that stopped on the missing agents is `blocked`: drift never re-homes a
    session that is not idle, so no rehome request is emitted for that state."""
    from fr.triage.drift import Ledger, RunVersion, plan_drift

    rv = RunVersion("lifecycle", "item", "fr/lifecycle", "run-1", "5.0.0", status)
    assert plan_drift([rv], "6.0.0", Ledger()).rehomes == ()
