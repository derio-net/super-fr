"""Offline org inventory and operator-driven quiet adoption."""

from __future__ import annotations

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
    assert result.returncode == 0, result.stderr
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
    assert redacted.returncode == 0
    assert "listed=15" in proof(redacted)
    assert "state-unknown" in redacted.stdout and "artifact-branch" in redacted.stdout
    assert list(tmp_path.iterdir()) == [tmp_path / "forge.json"]
    assert (tmp_path / "forge.json").read_text() == before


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


def test_selective_apply_and_direct_retry(tmp_path: Path) -> None:
    db = tmp_path / "forge.json"
    db.write_text(json.dumps({A: {}, B: {"quiet": True}, "example-one/unselected": {}}))
    assert invoke(tmp_path, "example-one", "--yes").returncode == 2
    assert not effects(tmp_path)
    result = rollout(tmp_path, [A, B])
    assert result.returncode == 0, result
    assert "selected=2 completed=2 unchanged=1 pending=0 changed=1" in proof(result)
    assert effects(tmp_path) == [A + " clone", A + " init"]
    second = rollout(tmp_path, [A, B])
    assert second.returncode == 0 and "unchanged=2 pending=0 changed=0" in proof(second)
    assert effects(tmp_path) == [A + " clone", A + " init"]
    state = tmp_path / ".local/state/fr/adopt-quiet"
    assert state.stat().st_mode & 0o077 == 0 and list(state.rglob("plan.json"))
    assert list(state.rglob("*.log"))


def test_tty_explicit_choices_only(tmp_path: Path) -> None:
    (tmp_path / "forge.json").write_text(json.dumps({A: {}, B: {}}))
    (tmp_path / "tty").touch()
    result = invoke(tmp_path, "--yes", answers="example-one\ny\nn\nn\n")
    assert result.returncode == 0, result
    assert effects(tmp_path) == [A + " clone", A + " init"]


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
    result = rollout(tmp_path, [*world, "example-one/no-such"])
    assert result.returncode == 1 and "pending=6" in proof(result)
    assert "init-refused" in result.stdout
    assert effects(tmp_path) == [A + " clone", A + " init", B + " clone", B + " init"]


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
        assert result.returncode == 1 and "rules-incomplete" in result.stdout, result.stdout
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
    first = rollout(tmp_path, [*names, B])
    assert first.returncode == 1 and "completed=1" in proof(first) and "config-pr" in first.stdout
    assert effects(tmp_path)[-1] == B + " init"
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
    db.write_text(json.dumps(world))
    done = rollout(tmp_path, names)
    assert done.returncode == 0 and "completed=6 unchanged=6 pending=0 changed=0" in proof(done)
    row["carried"] = False
    db.write_text(json.dumps(world))
    missing = rollout(tmp_path, names)
    assert missing.returncode == 1 and "config-mismatch" in missing.stdout
    assert effects(tmp_path) == before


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
    from fr.placement.move import _carried_switch

    db = tmp_path / "forge.json"
    product = "placement: repo\ngit:\n  push: ask\n"
    row = moving(switch=_carried_switch(product))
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
    row["switch"] = _carried_switch(product)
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
    result = rollout(tmp_path, list(world))
    assert result.returncode == 1 and "close-out" in result.stdout and "pending=4" in proof(result)
    assert effects(tmp_path) == [B + " clone", B + " init"]


def test_pending_work_is_retried_before_the_proof_can_be_recorded(tmp_path: Path) -> None:
    from fr.ops.apply import APPLIED_AWAITING_PROOF

    from tests.unit.test_ops_apply import FakePrompt, World, op, run_j

    class OfflineApply(World):
        def apply(self, operation, env, interactive):
            result = rollout(tmp_path, [A, B])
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
