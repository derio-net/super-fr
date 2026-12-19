# ruff: noqa: E501
"""Train release protections exercised against a stateful, offline forge fixture."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "setup-release-app.sh"
APP_ID = 424242

GH_STUB = r"""#!/usr/bin/env bash
d="$STUB_DIR"
echo "$*" >> "$d/calls.log"
body() { local b; b="$(cat)"; echo "$1 $2 $(jq -c . <<<"$b")" >> "$d/bodies.log"; printf '%s' "$b"; }
nf() { echo "gh: Not Found (HTTP 404)" >&2; exit 1; }
case "$*" in
  "api repos/o/r/environments/release")
    [ ! -f "$d/environment.fail" ] || { echo "HTTP 502" >&2; exit 1; }
    [ -f "$d/environment.json" ] && cat "$d/environment.json" || nf ;;
  "api repos/o/r/environments/release/deployment-branch-policies")
    jq '{total_count: length, branch_policies: .}' "$d/policies.json" ;;
  "api -X PUT repos/o/r/environments/release --input -")
    body PUT env | jq '{name: "release", can_admins_bypass,
      deployment_branch_policy,
      protection_rules: ([{type: "branch_policy"}]
        + (if .wait_timer > 0 then [{type: "wait_timer", wait_timer}] else [] end)
        + (if (.reviewers | length) > 0 then [{type: "required_reviewers", reviewers}] else [] end))}' \
      > "$d/environment.json"
    [ -f "$d/policies.json" ] || echo '[]' > "$d/policies.json" ;;
  "api -X POST repos/o/r/environments/release/deployment-branch-policies --input -")
    b="$(body POST policy)"
    jq --argjson b "$b" '. + [$b + {id: (length + 100)}]' "$d/policies.json" > "$d/p.tmp" && mv "$d/p.tmp" "$d/policies.json" ;;
  "api -X DELETE repos/o/r/environments/release/deployment-branch-policies/"*)
    s="$*"; id="${s##*/}"
    jq --argjson id "$id" 'map(select(.id != $id))' "$d/policies.json" > "$d/p.tmp" && mv "$d/p.tmp" "$d/policies.json" ;;
  "api --paginate repos/o/r/rulesets") jq '[.[] | {id, name, source_type}]' "$d/rulesets.json" ;;
  "api repos/o/r/rulesets/"[0-9]*)
    s="$*"; id="${s##*/}"; jq --argjson id "$id" '.[] | select(.id == $id)' "$d/rulesets.json" ;;
  "api -X POST repos/o/r/rulesets --input -")
    b="$(body POST ruleset)"
    jq --argjson b "$b" '. + [$b + {id: (length + 200), source_type: "Repository"}]' "$d/rulesets.json" > "$d/r.tmp" && mv "$d/r.tmp" "$d/rulesets.json" ;;
  "api -X PUT repos/o/r/rulesets/"*" --input -")
    id="$(awk '{print $4}' <<<"$*")"; id="${id##*/}"
    b="$(body PUT "ruleset/$id")"
    jq --argjson b "$b" --argjson id "$id" \
      'map(if .id == $id then $b + {id: $id, source_type: "Repository"} else . end)' "$d/rulesets.json" > "$d/r.tmp" && mv "$d/r.tmp" "$d/rulesets.json" ;;
  *) echo "stub gh: unexpected call: $*" >&2; exit 99 ;;
esac
"""


def _j(sandbox: Path, name: str, obj: Any) -> None:
    (sandbox / "stub" / name).write_text(json.dumps(obj))


def _read(sandbox: Path, name: str) -> Any:
    return json.loads((sandbox / "stub" / name).read_text())


def good_env() -> dict[str, Any]:
    return {
        "name": "release",
        "can_admins_bypass": False,
        "protection_rules": [{"type": "branch_policy"}],
        "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
    }


APP_BYPASS = {"actor_id": APP_ID, "actor_type": "Integration", "bypass_mode": "always"}
DEFAULT_COND = {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}}


def protect_main(*, bypass: bool = False, rsc: bool = False) -> dict[str, Any]:
    rules: list[dict[str, Any]] = [{"type": "deletion"}, {"type": "non_fast_forward"}]
    if rsc:
        rules.append(
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [{"context": "ci-ok"}],
                },
            }
        )
    return {
        "id": 7,
        "name": "protect main",
        "target": "branch",
        "enforcement": "active",
        "source_type": "Repository",
        "node_id": "RRS_abc",
        "conditions": DEFAULT_COND,
        "rules": rules,
        "bypass_actors": [dict(APP_BYPASS)] if bypass else [],
    }


def tag_ruleset() -> dict[str, Any]:
    return {
        "id": 8,
        "name": "protect release tags",
        "target": "tag",
        "enforcement": "active",
        "source_type": "Repository",
        "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}},
        "rules": [{"type": "deletion"}, {"type": "update"}],
        "bypass_actors": [],
    }


def require_ruleset() -> dict[str, Any]:
    return {
        "id": 9,
        "name": "require ci-ok",
        "target": "branch",
        "enforcement": "active",
        "source_type": "Repository",
        "conditions": DEFAULT_COND,
        "rules": protect_main(rsc=True)["rules"][2:],
        "bypass_actors": [dict(APP_BYPASS)],
    }


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    if shutil.which("jq") is None:
        pytest.skip("jq is required for protection setup")
    (tmp_path / "stub").mkdir()
    (tmp_path / "tmp").mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(GH_STUB)
    (bin_dir / "gh").chmod(0o755)
    _j(tmp_path, "environment.json", good_env())
    _j(tmp_path, "policies.json", [{"id": 1, "name": "main", "type": "branch"}])
    _j(
        tmp_path,
        "rulesets.json",
        [protect_main(), tag_ruleset(), {**require_ruleset(), "bypass_actors": []}],
    )
    return tmp_path


def run(
    sandbox: Path, *args: str, stdin: str = "", repo: str | None = "o/r"
) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": f"{sandbox / 'bin'}:{os.environ['PATH']}",
        "STUB_DIR": str(sandbox / "stub"),
        "HOME": str(sandbox),
        "TMPDIR": str(sandbox / "tmp"),
    }
    cmd = ["bash", str(SCRIPT)]
    if repo:
        cmd += ["--repo", repo]
    return subprocess.run(
        cmd + list(args), input=stdin, capture_output=True, text=True, env=env, check=False
    )


def calls(sandbox: Path) -> list[str]:
    p = sandbox / "stub" / "calls.log"
    return p.read_text().splitlines() if p.exists() else []


def writes(sandbox: Path) -> list[str]:
    return [c for c in calls(sandbox) if c.startswith("api -X ")]


def answers(*lines: str) -> str:
    return "".join(f"{x}\n" for x in lines)


# --- the frame: arguments, syntax, confirmation, dry-run (R3, R4, R5) ---


def test_protection_setup_does_not_read_app_credentials(sandbox: Path) -> None:
    result = run(sandbox, "--dry-run")
    assert result.returncode == 0, result.stderr
    assert not any(
        item.startswith(("secret ", "variable ", "api --paginate orgs/")) for item in calls(sandbox)
    )
    assert not writes(sandbox)


def test_bad_arguments_exit_2_with_usage(sandbox: Path) -> None:
    for args in (["--nope"], ["--repo"], ["stage"]):
        r = run(sandbox, *args, repo=None)
        assert r.returncode == 2 and "usage:" in r.stderr, args
    assert run(sandbox, "--repo", "noslash", repo=None).returncode == 2
    assert not writes(sandbox)


def test_setup_creates_protected_environment_and_rules_once(sandbox: Path) -> None:
    for name in ("environment.json", "policies.json"):
        (sandbox / "stub" / name).unlink()
    _j(sandbox, "rulesets.json", [])
    result = run(sandbox, "--dry-run")
    assert result.returncode == 0 and not writes(sandbox)
    assert all(
        f'"name":"{name}"' in result.stdout
        for name in (
            "require ci-ok",
            "protect main",
            "protect release tags",
        )
    )

    result = run(sandbox, stdin=answers("y", "y", "y", "y", "y"))
    assert result.returncode == 0, result.stderr
    assert _read(sandbox, "environment.json") == good_env()
    assert [(p["name"], p["type"]) for p in _read(sandbox, "policies.json")] == [("main", "branch")]
    rules = {r["name"]: r for r in _read(sandbox, "rulesets.json")}
    assert not any(rule["bypass_actors"] for rule in rules.values())
    assert rules["require ci-ok"]["rules"] == protect_main(rsc=True)["rules"][2:]
    assert rules["protect main"]["rules"] == protect_main()["rules"]
    assert rules["protect release tags"]["rules"] == tag_ruleset()["rules"]
    assert rules["protect release tags"]["conditions"] == tag_ruleset()["conditions"]

    before = writes(sandbox)
    result = run(sandbox)
    assert result.returncode == 0, result.stderr
    assert writes(sandbox) == before


def test_repair_removes_app_bypasses_and_preserves_existing_rules(sandbox: Path) -> None:
    history = protect_main(bypass=True, rsc=True)
    require = require_ruleset()
    require["rules"][0]["parameters"]["required_status_checks"] = [{"context": "security"}]
    _j(sandbox, "rulesets.json", [history, tag_ruleset(), require])
    result = run(sandbox, stdin=answers("y", "y"))
    assert result.returncode == 0, result.stderr
    assert writes(sandbox) == [
        "api -X PUT repos/o/r/rulesets/9 --input -",
        "api -X PUT repos/o/r/rulesets/7 --input -",
    ]
    repaired = {r["id"]: r for r in _read(sandbox, "rulesets.json")}
    assert repaired[7]["rules"] == history["rules"]
    assert repaired[7]["bypass_actors"] == repaired[9]["bypass_actors"] == []
    assert repaired[9]["rules"][0]["parameters"]["required_status_checks"] == [
        {"context": "security"},
        {"context": "ci-ok"},
    ]


@pytest.mark.parametrize("index", [0, 1, 2], ids=["history", "tags", "ci"])
def test_setup_preserves_every_protected_ref(sandbox: Path, index: int) -> None:
    rulesets = _read(sandbox, "rulesets.json")
    rule = rulesets[index]
    extra = "refs/tags/stable-*" if index == 1 else "refs/heads/maintenance"
    rule["conditions"]["ref_name"]["include"].append(extra)
    _j(sandbox, "rulesets.json", rulesets)
    preview = run(sandbox, "--dry-run")
    assert preview.returncode == 0 and "would:" not in preview.stdout, preview.stderr

    rule["bypass_actors"] = [APP_BYPASS]
    _j(sandbox, "rulesets.json", rulesets)
    result = run(sandbox, stdin=answers("y"))
    assert result.returncode == 0, result.stderr
    repaired = _read(sandbox, "rulesets.json")[index]
    assert repaired["conditions"] == rule["conditions"]
    assert repaired["bypass_actors"] == []


@pytest.mark.parametrize("index", [0, 1, 2], ids=["history", "tags", "ci"])
@pytest.mark.parametrize("conflict", ["excluded", "wrong-target", "other-scope"])
def test_conflicting_scope_refuses_before_proposing_any_write(
    sandbox: Path, index: int, conflict: str
) -> None:
    rulesets = _read(sandbox, "rulesets.json")
    rule = rulesets[index]
    scope = rule["conditions"]["ref_name"]
    if conflict == "excluded":
        scope["exclude"] = ["refs/tags/v1*" if index == 1 else "refs/heads/main"]
    elif conflict == "wrong-target":
        rule["target"] = "branch" if index == 1 else "tag"
    else:
        scope["include"] = ["refs/tags/custom" if index == 1 else "refs/heads/maintenance"]
    _j(sandbox, "rulesets.json", rulesets)
    _j(sandbox, "environment.json", {**good_env(), "can_admins_bypass": True})
    for args in (["--dry-run"], []):
        result = run(sandbox, *args, stdin=answers("y", "y"))
        assert result.returncode != 0 and rule["name"] in result.stderr
        assert "would:" not in result.stdout and not writes(sandbox)


def test_repairs_the_environment_without_weakening_its_wait_timer(sandbox: Path) -> None:
    env = good_env()
    env["can_admins_bypass"] = True
    env["protection_rules"].append({"type": "wait_timer", "wait_timer": 5})
    _j(sandbox, "environment.json", env)
    _j(sandbox, "policies.json", [{"id": 2, "name": "main", "type": "tag"}])
    result = run(sandbox, stdin=answers("y", "y", "y"))
    assert result.returncode == 0, result.stderr
    assert writes(sandbox) == [
        "api -X PUT repos/o/r/environments/release --input -",
        "api -X DELETE repos/o/r/environments/release/deployment-branch-policies/2",
        "api -X POST repos/o/r/environments/release/deployment-branch-policies --input -",
    ]
    assert _read(sandbox, "environment.json") == {**env, "can_admins_bypass": False}
    assert [p["type"] for p in _read(sandbox, "policies.json")] == ["branch"]


def test_unreadable_or_declined_environment_stops_before_protection_changes(sandbox: Path) -> None:
    failed = sandbox / "stub" / "environment.fail"
    failed.touch()
    result = run(sandbox)
    assert result.returncode != 0 and "HTTP 502" in result.stderr
    assert not writes(sandbox)
    failed.unlink()
    _j(sandbox, "environment.json", {**good_env(), "can_admins_bypass": True})
    result = run(sandbox, stdin=answers("n"))
    assert result.returncode != 0 and "declined" in result.stderr
    assert not writes(sandbox)
