"""Offline org inventory and operator-driven quiet adoption."""

from __future__ import annotations

import fcntl
import io
import json
import os
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT

from tests.unit.fixtures.adopt_quiet.offline import PROFILE, REMOVE, SWITCH, heads

pytestmark = pytest.mark.own_artifacts
ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/fr-adopt-quiet.py"
OFFLINE = ROOT / "tests/unit/fixtures/adopt_quiet/offline.py"
A = "example-one/a"
B = "example-one/b"


def invoke(home: Path, *args: str, answers: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["python3", str(OFFLINE), str(SCRIPT), *args],
        cwd=home,
        env={"HOME": str(home), "PATH": os.environ["PATH"]},
        text=True,
        input=answers,
        capture_output=True,
        check=False,
    )


def line(out: str, repo: str) -> str:
    return next(row for row in out.splitlines() if row.startswith(repo + " "))


def proof(result: subprocess.CompletedProcess[str]) -> str:
    assert not result.stderr, result.stderr
    for secret in ("example-", "private", "https:", "main", "feature/", "/", "Traceback"):
        assert secret not in result.stdout, result.stdout
    summaries = [row for row in result.stdout.splitlines() if row.startswith("summary ")]
    assert len(summaries) == 1 and len(summaries[0]) <= 200, result.stdout
    return summaries[0]


def test_preview_pages_hook_states_and_blockers_without_writing(tmp_path: Path) -> None:
    branches = {
        "feature/private": {"docs/acceptance/features/a.yaml": "text"},
        "fr-triage/s": {"judgements.yaml": "schema: 999"},
        "fr-queue/slot": {},
    }
    world = {
        A: {},
        B: {"main": {f"{ARTIFACT_ROOT}/plans/a": "a"}},
        "example-one/c": {"main": {f"{OLD_ARTIFACT_ROOT}/archived-plans/a": "a"}},
        "example-one/d": {"main": {f"{ARTIFACT_ROOT}/implemented/plans/a": "a"}},
        "example-one/e": {"main": {PROFILE: "{}", ".fr/ci.yaml": "tests: ci"}},
        "example-one/f": {"main": {PROFILE: "{}", SWITCH: "placement: repo"}},
        "example-one/skip": {"main": {"README": "plain"}},
        "example-one/archived": {"archived": True},
        "example-one/error": {"unreadable": True},
        "example-one/partial": {"branches": {"fr": {}}},
        "example-one/truncated": {"truncated": True},
        "example-two/quiet": {"quiet": True, "main": {}},
        "example-two/app": {"quiet": True, "app": True},
        "example-two/rule": {"quiet": True, "rules": [], "reviews": True},
        "example-two/bad": {"quiet": True, "switch": "placement: quiet\nunknown: true"},
        "example-two/work": {
            "main": {PROFILE: "{}", ".changes/x.yaml": "bump: patch\nsummary: text"},
            "pulls": [["chore/archive-private", "main", "a" * 40, None]],
            "branches": branches,
        },
    }
    before = json.dumps(world)
    (tmp_path / "forge.json").write_text(before)
    result = invoke(tmp_path, "example-one", "example-two")
    assert result.returncode == 1, result.stderr
    out = result.stdout
    assert "repo init" in line(out, A) and "native-preflight" in line(out, A)
    for leaf in "bcdef":
        assert "repo move" in line(out, "example-one/" + leaf)
    assert "skip" not in out
    for leaf in ("error", "truncated"):
        assert "unreadable" in line(out, "example-one/" + leaf)
    assert "unreadable" in line(out, "example-two/bad")
    assert "archived" in line(out, "example-one/archived")
    assert "interrupted" in line(out, "example-one/partial")
    assert "quiet without-app" in line(out, "example-two/quiet")
    assert "quiet app" in line(out, "example-two/app")
    assert "missing-rule review-required" in line(out, "example-two/rule")
    for blocker in (
        "blocked",
        "queue",
        "state-unknown",
        "chore/archive-private",
        ".changes/x.yaml",
        "feature/private",
    ):
        assert blocker in line(out, "example-two/work")
    redacted = invoke(tmp_path, "--redacted", "example-one", "example-two")
    assert redacted.returncode == 1
    assert "listed=15" in proof(redacted)
    assert "state-unknown" in redacted.stdout and "artifact-branch" in redacted.stdout
    assert list(tmp_path.iterdir()) == [tmp_path / "forge.json"]
    assert (tmp_path / "forge.json").read_text() == before


@pytest.mark.parametrize("reason", ["blocked", "unreadable"])
def test_preview_is_incomplete_for_each_problem_alone(tmp_path: Path, reason: str) -> None:
    problem = {"branches": {"fr-queue/slot": {}}} if reason == "blocked" else {"unreadable": True}
    (tmp_path / "forge.json").write_text(json.dumps({A: problem, B: {}}))
    result = invoke(tmp_path, "example-one", "--redacted")
    assert result.returncode == 1 and f"{reason}=1" in proof(result)
    assert list(tmp_path.iterdir()) == [tmp_path / "forge.json"]


def test_redaction_includes_org_failures_and_invalid_input(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text("{}")
    result = invoke(tmp_path, "--redacted", "example-broken")
    assert result.returncode and "unreadable" in result.stdout
    proof(result)
    for args in ([], ["--redacted", "--private"], ["--redacted", "../private"]):
        result = subprocess.run(
            ["python3", str(SCRIPT), *args],
            cwd=tmp_path,
            text=True,
            input="",
            capture_output=True,
            check=False,
        )
        assert result.returncode == 2, result
        assert "private" not in result.stderr + result.stdout


def effects(home: Path) -> list[str]:
    path = home / "effects"
    return path.read_text().splitlines() if path.exists() else []


def rollout(home: Path, names: list[str], *extra: str) -> subprocess.CompletedProcess[str]:
    return invoke(home, "example-one", "--redacted", "--yes", "--only", ",".join(names), *extra)


def trust_fresh(name: str) -> tuple[str, str]:
    return "--trust-fr-config", f"{name}={heads({'quiet': True})['fr-config']}"


def test_fresh_init_owes_rules_until_the_tip_is_reviewed(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: {}, B: {}}))
    first = rollout(tmp_path, [A])
    assert first.returncode == 1 and "review-tip" in first.stdout
    assert "pending=1 changed=1" in proof(first)
    assert effects(tmp_path) == [A + " clone", A + " init"]
    result = rollout(tmp_path, [A], *trust_fresh(A))
    assert result.returncode == 0 and "pending=0 changed=1" in proof(result)
    (tmp_path / "tty").touch()
    terminal = invoke(tmp_path, "example-one", "--yes", "--only", B, answers="yes\n")
    assert terminal.returncode == 0 and "Review the configuration tip?" in terminal.stdout
    assert effects(tmp_path) == [
        A + " clone",
        A + " init",
        A + " rules",
        B + " clone",
        B + " init",
        B + " rules",
    ]


def test_an_archived_repo_must_still_be_enabled(tmp_path: Path) -> None:
    world = {A: {"archived": True}, B: {"archived": True, "main": {"README": "plain"}}}
    (tmp_path / "forge.json").write_text(json.dumps(world))
    result = invoke(tmp_path, "example-one")
    assert "archived" in line(result.stdout, A) and B not in result.stdout
    assert "listed=1" in result.stdout and not effects(tmp_path)


def test_redacted_ids_are_private_and_stable_only_with_saved_state(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: {"quiet": True}}))

    def preview():
        result = invoke(tmp_path, "example-one", "--redacted")
        proof(result)
        return result.stdout.split()[0]

    assert preview() != preview()
    state = tmp_path / ".local/state/fr/adopt-quiet"
    assert not state.exists()
    first = rollout(tmp_path, [A])
    assert first.returncode == 0
    assert (state / "salt").stat().st_mode & 0o777 == 0o600
    assert first.stdout.split()[0] == preview() == rollout(tmp_path, [A]).stdout.split()[0]


def test_setup_refusals_report_only_the_safe_reason(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: {}}))
    state = tmp_path / ".local/state/fr/adopt-quiet"
    previous = os.umask(0o022)
    try:
        state.mkdir(parents=True, mode=0o755)
    finally:
        os.umask(previous)
    assert "state-permissions" in proof(rollout(tmp_path, [A]))
    state.rmdir()
    state.mkdir(mode=0o700)
    with (state / "adoption.log").open("a") as log:
        fcntl.flock(log, fcntl.LOCK_EX)
        assert "locked" in proof(rollout(tmp_path, [A]))
    (tmp_path / ".git").mkdir()
    assert "state-inside-repo" in proof(rollout(tmp_path, [A]))
    assert not effects(tmp_path)


def test_missing_installation_and_missing_reader_are_named(tmp_path: Path) -> None:
    import sys

    for expected in ("install-fr", "reader"):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "example-one", "--redacted"],
            env={"HOME": str(tmp_path), "PATH": str(tmp_path)},
            text=True,
            capture_output=True,
        )
        assert result.returncode == 1 and expected in proof(result)
        if expected == "install-fr":
            (tmp_path / "fr").symlink_to(sys.executable)


def test_reader_survives_an_exception_in_one_request(monkeypatch, capsys) -> None:
    from fr.commands.placement_cmd import read_inventory

    monkeypatch.setattr("sys.stdin", io.StringIO('{}\n{"roots": true}\n'))
    read_inventory()
    first, second = map(json.loads, capsys.readouterr().out.splitlines())
    assert first == {"unreadable": True} and ARTIFACT_ROOT in second["roots"]


def test_selective_apply_and_direct_retry(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: {}, B: {"quiet": True}, "example-one/unselected": {}}))
    assert invoke(tmp_path, "example-one", "--yes").returncode == 2
    assert not effects(tmp_path)
    result = rollout(tmp_path, [A, B], *trust_fresh(A))
    assert result.returncode == 0, result
    assert "selected=2 completed=2 unchanged=1 pending=0 changed=1" in proof(result)
    assert effects(tmp_path) == [A + " clone", A + " init", A + " rules"]
    second = rollout(tmp_path, [A, B])
    assert second.returncode == 0 and "unchanged=2 pending=0 changed=0" in proof(second)
    assert effects(tmp_path) == [A + " clone", A + " init", A + " rules"]
    state = tmp_path / ".local/state/fr/adopt-quiet"
    assert state.stat().st_mode & 0o077 == 0 and list(state.rglob("plan.json"))
    assert list(state.rglob("*.log"))


def test_tty_explicit_choices_only(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: {}, B: {}}))
    (tmp_path / "tty").touch()
    result = invoke(tmp_path, "--yes", answers="example-one\ny\nn\nn\nyes\n")
    assert result.returncode == 0, result
    assert effects(tmp_path) == [A + " clone", A + " init", A + " rules"]


def test_refusals_unknown_and_blocked_do_not_stop_the_next_repo(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    world = {
        A: {"refuse": True},
        "example-one/archived": {"archived": True},
        "example-one/unknown": {"branches": {"fr": {}}},
        "example-one/error": {"unreadable": True},
        "example-one/blocked": {"branches": {"fr-queue/slot": {}}},
        B: {},
    }
    db.write_text(json.dumps(world))
    result = rollout(tmp_path, [*world, "example-one/no-such"], *trust_fresh(B))
    assert result.returncode == 1 and "pending=6" in proof(result)
    assert "init-refused" in result.stdout
    assert effects(tmp_path) == [A + " clone", A + " init", B + " clone", B + " init", B + " rules"]


def test_native_and_reader_failures_stay_in_the_private_log(tmp_path: Path) -> None:
    world = {A: {"refuse": True}, B: {"quiet": True, "switch": "placement: unknown"}}
    (tmp_path / "forge.json").write_text(json.dumps(world))
    result = rollout(tmp_path, [A, B])
    assert result.returncode == 1 and "init-refused" in result.stdout
    assert "pending=2" in proof(result)
    log = tmp_path / ".local/state/fr/adopt-quiet/adoption.log"
    assert log.stat().st_mode & 0o777 == 0o600
    details = log.read_text()
    assert "private-operation-error" in details and "SettingsError" in details


@pytest.mark.parametrize("cause", ["timeout", "os"])
def test_interrupted_write_may_have_landed_and_retry_reads_the_remote(
    tmp_path: Path, cause: str
) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: {"interrupt": cause}, B: {"quiet": True}}))
    first = rollout(tmp_path, [A, B])
    assert first.returncode == 1 and "init-interrupted" in first.stdout
    assert "may-have-landed" in first.stdout and "completed=1" in proof(first)
    log = tmp_path / ".local/state/fr/adopt-quiet/adoption.log"
    assert f"private-operation-{cause}" in log.read_text()
    again = rollout(tmp_path, [A], *trust_fresh(A))
    assert again.returncode == 0 and "completed=1" in proof(again)
    assert effects(tmp_path) == [A + " clone", A + " init", A + " rules"]


def test_effective_protection_without_verifiable_bypasses_is_not_a_write_or_proof(
    tmp_path: Path,
) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: {"quiet": True, "check_fails": ["rules"]}, B: {"quiet": True}}))
    result = rollout(tmp_path, [A, B])
    assert result.returncode == 1 and "rule-unverified" in result.stdout
    summary = proof(result)
    assert (
        "completed=1 unchanged=1 pending=1 changed=0" in summary and "rule-unverified=1" in summary
    )
    state = tmp_path / ".local/state/fr/adopt-quiet"
    assert not list(state.glob("id-*")) and not effects(tmp_path)
    consent = rollout(tmp_path, [A], "--app", A)
    assert (
        consent.returncode == 1 and "rule-unverified=1" in proof(consent) and not effects(tmp_path)
    )


def test_rule_review_and_app_are_distinct_authorizations(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    world = {A: {"quiet": True, "rules": []}, B: {"quiet": True, "rules": [], "refuse_rules": True}}
    db.write_text(json.dumps(world))
    assert rollout(tmp_path, [A]).returncode == 1
    assert not effects(tmp_path)
    tip = heads(world[A])["fr-config"]
    options = ["--trust-fr-config", f"{A}={tip}", "--trust-fr-config", f"{B}={tip}", "--app", B]
    refused = rollout(tmp_path, [A, B], *options)
    assert refused.returncode == 1 and "rules-refused" in refused.stdout
    assert effects(tmp_path) == [A + " rules", B + " rules"]
    assert "app-yes=1 app-no=1" in proof(refused)
    world = json.loads(db.read_text())
    world[B]["refuse_rules"] = False
    db.write_text(json.dumps(world))
    result = rollout(tmp_path, [A, B], *options)
    assert result.returncode == 0 and "changed=1" in proof(result)
    before = effects(tmp_path)
    assert before == [A + " rules", B + " rules", B + " rules", B + " app"]
    assert "changed=0" in proof(rollout(tmp_path, [A, B], *options))
    assert effects(tmp_path) == before


def test_declining_an_owed_app_clears_the_choice_without_a_write(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: {"quiet": True, "reviews": True}}))
    first = rollout(tmp_path, [A], "--app", A)
    assert first.returncode == 1 and "review-required" in first.stdout
    withdrawn = rollout(tmp_path, [A], "--no-app", A)
    assert withdrawn.returncode == 0 and "app-yes=0 app-no=1" in proof(withdrawn)
    assert rollout(tmp_path, [A]).returncode == 0
    assert rollout(tmp_path, [A], "--app", A, "--no-app", A).returncode == 2
    assert not effects(tmp_path)


def test_summary_counts_saved_app_choices_on_an_interactive_retry(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: {"quiet": True}}))
    assert rollout(tmp_path, [A], "--app", A).returncode == 0
    (tmp_path / "tty").touch()
    result = invoke(tmp_path, "--yes", answers="example-one\ny\n")
    assert result.returncode == 0 and "app-yes=1 app-no=0" in result.stdout
    assert effects(tmp_path) == [A + " app"]


def test_pending_pr_still_counts_the_earlier_app_choice(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving()}))
    first = rollout(tmp_path, [A], "--app", A)
    assert first.returncode == 1 and "app-yes=1" in proof(first)
    retry = rollout(tmp_path, [A])
    assert retry.returncode == 1 and "app-yes=1 app-no=0" in proof(retry)
    assert not any(e.endswith(" app") for e in effects(tmp_path))


def test_end_of_input_at_app_key_does_not_skip_other_selections(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: {"quiet": True}, B: {}}))
    (tmp_path / "tty").touch()
    result = invoke(
        tmp_path, "example-one", "--yes", "--only", f"{A},{B}", "--app", A, *trust_fresh(B)
    )
    assert result.returncode == 1 and "app-incomplete" in result.stdout
    assert "completed=1" in result.stdout and effects(tmp_path) == [
        B + " clone",
        B + " init",
        B + " rules",
    ]


def test_existing_app_unknown_read_has_no_write(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: {"quiet": True, "app": True, "app_unreadable": True}}))
    result = rollout(tmp_path, [A], "--app", A)
    assert result.returncode == 1 and "app-incomplete" in result.stdout
    assert "pending=1 changed=0" in proof(result)
    assert not effects(tmp_path)


def test_a_chosen_app_stays_owed_until_its_check_passes(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: {"quiet": True, "app": True, "check_fails": ["app"]}}))
    first = rollout(tmp_path, [A], "--app", A)
    assert first.returncode == 1 and "app-incomplete" in first.stdout, first.stdout
    written = effects(tmp_path)
    for answers in (None, "example-one\ny\n"):
        if answers is None:
            again = rollout(tmp_path, [A])
        else:
            (tmp_path / "tty").touch()
            again = invoke(tmp_path, "--yes", answers=answers)
            (tmp_path / "tty").unlink()
        assert again.returncode == 1 and "app-incomplete" in again.stdout, again.stdout
        assert "pending=1" in again.stdout and effects(tmp_path) == written
    rows = json.loads(db.read_text())
    rows[A]["check_fails"] = []
    db.write_text(json.dumps(rows))
    done = rollout(tmp_path, [A])
    assert done.returncode == 0 and "pending=0" in proof(done)
    assert effects(tmp_path) == written


def test_a_failed_rule_check_is_owed_on_an_identical_retry(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    world = {A: {"quiet": True, "rules": [], "check_fails": ["rules"]}}
    db.write_text(json.dumps(world))
    options = ["--trust-fr-config", f"{A}={heads(world[A])['fr-config']}"]
    for _ in range(2):
        result = rollout(tmp_path, [A], *options)
        assert result.returncode == 1 and "rule-unverified=1" in proof(result), result.stdout
        assert "pending=1" in proof(result)
    assert effects(tmp_path) == [A + " rules"]
    rows = json.loads(db.read_text())
    rows[A]["check_fails"] = []
    db.write_text(json.dumps(rows))
    done = rollout(tmp_path, [A], *options)
    assert done.returncode == 0 and "pending=0" in proof(done)
    assert effects(tmp_path) == [A + " rules"]


CLOSEOUT = {
    "schema": 16,
    "tiers": [{"n": 1, "title": "now"}],
    "issues": {"a#1": {"tier": 1}},
    "batches": [
        {
            "id": "b1",
            "title": "one",
            "ids": ["a#1"],
            "events": [
                {
                    "kind": "closeout",
                    "at": "2026-01-01T00:00:00+00:00",
                    "runner": "fake",
                    "handle": "h",
                }
            ],
        }
    ],
}


def test_a_state_repo_only_a_cached_scope_names_blocks_adoption(tmp_path: Path) -> None:
    state = {"branches": {"fr-triage/s-01234567": {"judgements.yaml": json.dumps(CLOSEOUT)}}}
    (tmp_path / "forge.json").write_text(json.dumps({A: {}, "example-two/state": state}))
    scope = tmp_path / ".cache/fr/triage/example-one"
    scope.mkdir(parents=True)
    (scope / "scope-durable.yaml").write_text("state_repo: example-two/state\n")
    result = rollout(tmp_path, [A])
    assert result.returncode == 1 and "close-out" in result.stdout, result.stdout
    assert not effects(tmp_path)


def test_only_a_queue_slot_the_default_branch_lacks_blocks(tmp_path: Path) -> None:
    slot = "fr-queue/s-01234567/slot-1"
    world = {
        A: {"quiet": True, "branches": {slot: {PROFILE: "{}", "x": "y"}}, "idle": [slot]},
        B: {"quiet": True, "branches": {slot: {PROFILE: "{}", "x": "y"}}},
    }
    (tmp_path / "forge.json").write_text(json.dumps(world))
    result = rollout(tmp_path, [A, B])
    assert (
        result.returncode == 1 and "completed=1" in proof(result) and "pending=1" in result.stdout
    )
    assert not effects(tmp_path)


def moving(**options):
    return {"main": {PROFILE: "{}", ".fr/ci.yaml": "tests: ci"}, **options}


def test_paused_or_interrupted_move_requires_merged_config_and_removal(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    names = ["example-one/" + n for n in ("config", "copy", "switch", "push", "before", "after")]
    world = {n: moving(pause=n.split("/")[1]) for n in names[:4]}
    world[names[0]]["branches"] = {"fr-config": {}}
    world[names[4]] = moving(before_pr=True)
    world[names[5]] = moving(lost_pr=True)
    world[B] = {}
    db.write_text(json.dumps(world))
    first = rollout(tmp_path, [*names, B], *trust_fresh(B))
    assert first.returncode == 1 and "completed=1" in proof(first) and "config-pr" in first.stdout
    assert effects(tmp_path)[-1] == B + " rules"
    retry = rollout(tmp_path, names)
    assert retry.returncode == 1 and "pending=6" in proof(retry)
    assert names[0] + " resume" not in effects(tmp_path)
    assert names[5] + " pr" in effects(tmp_path)
    world = json.loads(db.read_text())
    row = world[names[0]]
    row.update(quiet=True, carried=True)
    row["pulls"][0][-1] = "merged"
    db.write_text(json.dumps(world))
    assert rollout(tmp_path, names).returncode == 1
    before = effects(tmp_path)
    for n in names:
        assert before.count(n + " move") == 1
        assert before.count(n + " pr") == (2 if n == names[4] else 1)
    world = json.loads(db.read_text())
    for n in names:
        row = world[n]
        row["pulls"][-1][-1] = "merged"
        if n != names[0]:
            row["main"] = row["branches"].pop(REMOVE)
    db.write_text(json.dumps(world))
    pending = rollout(tmp_path, names)
    assert pending.returncode == 1 and "pending=1" in proof(pending)
    row = world[names[0]]
    row["main"] = row["branches"].pop(REMOVE)
    row["carried"] = False
    db.write_text(json.dumps(world))
    missing = rollout(tmp_path, names)
    assert missing.returncode == 1 and "config-mismatch" in missing.stdout
    row["carried"] = True
    db.write_text(json.dumps(world))
    done = rollout(tmp_path, names)
    assert done.returncode == 0 and "completed=6 unchanged=6 pending=0 changed=0" in proof(done)
    assert effects(tmp_path) == before


def test_default_advance_preserves_new_product_content(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving(pause="copy")}))
    assert rollout(tmp_path, [A]).returncode == 1
    row = json.loads(db.read_text())[A]
    row["local_main"] = heads(row)["main"]
    row["main"]["product.py"] = "new work"
    row["diverged"] = True
    db.write_text(json.dumps({A: row}))
    refused = rollout(tmp_path, [A])
    assert refused.returncode == 1 and "default-rewritten" in refused.stdout
    assert A + " resume" not in effects(tmp_path)
    row["diverged"] = False
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 1
    current = json.loads(db.read_text())[A]
    assert current["parent"] == heads(row)["main"]
    assert current["branches"][REMOVE] == {PROFILE: "{}", "product.py": "new work"}
    assert effects(tmp_path)[-3:] == [A + " ff-main", A + " resume", A + " pr"]


def test_foreign_checkpoint_is_distinct_from_a_clone_failure(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: moving(pause="copy", missing_copy=True)}))
    assert rollout(tmp_path, [A]).returncode == 1
    result = rollout(tmp_path, [A])
    assert result.returncode == 1 and "foreign-checkpoint" in result.stdout
    assert "pending=1" in proof(result)
    assert effects(tmp_path) == [A + " clone", A + " move"]


def test_real_move_checkpoint_is_accepted_after_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import runpy

    from tests.unit.settings_repo import git, land_on_main, make_repo
    from tests.unit.test_placement_move import _interrupt_before

    monkeypatch.setenv("HOME", str(tmp_path))
    root = make_repo(tmp_path)
    land_on_main(root, "placement: repo\n")
    _interrupt_before(root, "remove", monkeypatch)
    adoption = runpy.run_path(str(SCRIPT))
    refs = {
        branch: git(root, "rev-parse", "origin/" + branch).strip()
        for branch in ("main", "fr", "fr-config")
    }
    row = adoption["Snapshot"](
        A,
        "interrupted",
        refs=refs,
        quiet=True,
        inputs={SWITCH: ("100644", git(root, "rev-parse", "main:" + SWITCH).strip())},
    )
    plan = {"default": "main", "source": refs["main"]}
    resumed = adoption["checkpoint"](root, row, plan)
    assert resumed["done"] == ["copy", "verify", "switch"]
    assert resumed["published"] == refs["fr"] and resumed["source_sha"] == refs["main"]


def test_resume_between_copy_push_and_native_checkout(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving(pause="copy", before_checkout=True)}))
    assert rollout(tmp_path, [A]).returncode == 1
    assert rollout(tmp_path, [A]).returncode == 1
    assert effects(tmp_path) == [A + " clone", A + " move", A + " resume", A + " pr"]


def test_fr_append_fast_forwards_only_a_related_copy(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving(pause="switch")}))
    assert rollout(tmp_path, [A]).returncode == 1
    row = json.loads(db.read_text())[A]
    row["local_fr"] = heads(row)["fr"]
    row["branches"]["fr"]["ledger/more"] = "another append"
    row["memory_status"] = "diverged"
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 1
    assert effects(tmp_path) == [A + " clone", A + " move"]
    row["memory_status"] = "ahead"
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 1
    assert all(A + " " + step in effects(tmp_path) for step in ("ff-fr", "resume", "pr"))


def test_updated_removal_needs_exact_merged_delta(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving()}))
    assert rollout(tmp_path, [A]).returncode == 1
    row = json.loads(db.read_text())[A]
    row["pulls"][0][-1] = "merged"
    row["pulls"][0][2] = "f" * 40
    row["main"] = row["branches"].pop(REMOVE)
    row["main"]["product.py"] = "changed in removal"
    db.write_text(json.dumps({A: row}))
    bad = rollout(tmp_path, [A])
    assert bad.returncode == 1 and "removal-mismatch" in bad.stdout
    row["before_removal"]["product.py"] = row["main"]["product.py"]
    row["parent"] = heads({"main": row["before_removal"]})["main"]
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 0
    assert effects(tmp_path).count(A + " pr") == 1


def test_completed_move_accepts_later_reviewed_configuration(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving()}))
    assert rollout(tmp_path, [A]).returncode == 1
    row = json.loads(db.read_text())[A]
    row["pulls"][0][-1] = "merged"
    row["main"] = row["branches"].pop(REMOVE)
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 0
    row.update(carried=False, switch="placement: quiet\ngit:\n  pr: ask\n")
    db.write_text(json.dumps({A: row}))
    done = rollout(tmp_path, [A])
    assert done.returncode == 0 and "pending=0 changed=0" in proof(done)


def test_adoption_uses_the_native_bound_draft_gate(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving()}))
    assert rollout(tmp_path, [A]).returncode == 1
    assert json.loads(db.read_text())[A]["draft_for"] == A


def test_redacted_apply_cannot_approve_through_the_controlling_terminal(tmp_path: Path) -> None:
    from fr.placement.move import carried_switch

    db = tmp_path / "forge.json"
    product = "placement: repo\ngit:\n  pr: ask\n"
    row = moving(switch=carried_switch(product), ask_pr=True)
    row["main"][SWITCH] = product
    db.write_text(json.dumps({A: row}))
    (tmp_path / "tty").touch()
    result = rollout(tmp_path, [A])
    assert result.returncode == 1 and "removal-pr-approval" in result.stdout
    assert "pending=1" in proof(result) and A + " pr" not in effects(tmp_path)


def test_removal_merge_must_reach_the_current_default_branch(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving()}))
    assert rollout(tmp_path, [A]).returncode == 1
    row = json.loads(db.read_text())[A]
    row["pulls"][0][-1] = "merged"
    row["main"] = row["branches"].pop(REMOVE)
    row["merge_tip"] = heads(row)["main"]
    row["main"]["README.md"] = "another tip"
    row["ancestry"] = "diverged"
    db.write_text(json.dumps({A: row}))
    before = effects(tmp_path)
    held = rollout(tmp_path, [A])
    assert held.returncode == 1 and "pending=1" in proof(held) and "removal-pr" in held.stdout
    row["ancestry"] = "ahead"
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 0
    assert effects(tmp_path) == before


def test_product_settings_remain_owed_after_the_removal_merges(tmp_path: Path) -> None:
    from fr.placement.move import carried_switch

    db = tmp_path / "forge.json"
    product = "placement: repo\ngit:\n  push: ask\n"
    row = moving(switch=carried_switch(product))
    row["main"][SWITCH] = product
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 1
    row = json.loads(db.read_text())[A]
    row["pulls"][0][-1] = "merged"
    row["main"] = row["branches"].pop(REMOVE)
    del row["switch"]
    db.write_text(json.dumps({A: row}))
    before = effects(tmp_path)
    held = rollout(tmp_path, [A])
    assert held.returncode == 1 and "pending=1" in proof(held) and "config-mismatch" in held.stdout
    row["switch"] = carried_switch(product)
    db.write_text(json.dumps({A: row}))
    assert rollout(tmp_path, [A]).returncode == 0
    assert effects(tmp_path) == before


def test_bad_clones_checkpoint_and_unrelated_removal_diff_are_not_resumed(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    world = {
        A: moving(pause="copy"),
        B: moving(extra=True),
        "example-one/wrong": moving(wrong=True),
        "example-one/dirty": moving(dirty=True),
    }
    db.write_text(json.dumps(world))
    first = rollout(tmp_path, list(world))
    assert first.returncode == 1 and "pending=4" in proof(first)
    (path,) = tmp_path.rglob("fr-placement-move.json")
    path.write_text('{"to":"quiet","from":"repo","done":["switch"]}')
    before = effects(tmp_path)
    assert not any(e.endswith(" pr") for e in before)
    assert [e for e in before if e.endswith(" move")] == [A + " move", B + " move"]
    second = rollout(tmp_path, list(world))
    assert second.returncode == 1 and "pending=4" in proof(second)
    assert effects(tmp_path) == before


def test_bad_forge_answers_and_closeout_fail_closed_per_selection(tmp_path: Path) -> None:
    state = {
        "schema": 16,
        "tiers": [{"n": 1, "title": "now"}],
        "issues": {"a#1": {"tier": 1}},
        "batches": [
            {
                "id": "b1",
                "title": "one",
                "ids": ["a#1"],
                "events": [
                    {
                        "kind": "closeout",
                        "at": "2026-01-01T00:00:00+00:00",
                        "runner": "fake",
                        "handle": "h",
                    }
                ],
            }
        ],
    }
    world = {
        A: {"branches": {"fr-triage/s": {"judgements.yaml": json.dumps(state)}}},
        "example-one/invalid": {
            "quiet": True,
            "rules": [{"type": "pull_request", "parameters": []}],
        },
        "example-one/duplicate": {"main": {PROFILE: "{}", SWITCH: "schema: 3\nschema: 4\n"}},
        "example-one/unsupported": {
            "quiet": True,
            "rules": [
                {"type": "pull_request", "parameters": {"required_approving_review_count": -1}}
            ],
        },
        B: {},
    }
    (tmp_path / "forge.json").write_text(json.dumps(world))
    result = rollout(tmp_path, list(world), *trust_fresh(B))
    assert result.returncode == 1 and "close-out" in result.stdout and "pending=4" in proof(result)
    assert effects(tmp_path) == [B + " clone", B + " init", B + " rules"]


def test_pending_work_is_retried_before_the_proof_can_be_recorded(tmp_path: Path) -> None:
    from fr.ops.apply import APPLIED_AWAITING_PROOF

    from tests.unit.test_ops_apply import FakePrompt, World, op, run_j

    class OfflineApply(World):
        def apply(self, operation, env, interactive):
            result = rollout(tmp_path, [A, B], *trust_fresh(B))
            return result.returncode, proof(result)

    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: moving(pause="switch"), B: {}}))
    world = OfflineApply()
    ops = [
        op(
            "rollout",
            phase="post-merge",
            check="proof",
            interactive=True,
            apply="python3 scripts/fr-adopt-quiet.py --yes",
        )
    ]
    for _ in range(2):
        result = run_j(ops, world, FakePrompt())
        assert not result.ok and world.written[-1]["result"] == "failed"
        assert world.written[-1]["reason"] != APPLIED_AWAITING_PROOF
    assert B + " init" in effects(tmp_path)
    rows = json.loads(db.read_text())
    rows[A]["pulls"][0][-1] = "merged"
    rows[A]["main"] = rows[A]["branches"].pop(REMOVE)
    db.write_text(json.dumps(rows))
    assert run_j(ops, world, FakePrompt()).needs_proof == ["rollout"]
    assert world.written[-1]["reason"] == APPLIED_AWAITING_PROOF
    count = len(world.written)
    assert run_j(ops, world, FakePrompt()).needs_proof == ["rollout"]
    assert len(world.written) == count
