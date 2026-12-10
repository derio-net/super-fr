# ruff: noqa: E501
"""`scripts/setup-config-app.sh` (spec 2026-12-09-quiet-cutover R23).

Runs against a stateful stub `gh` on PATH; nothing here touches a real repo or the network.
The sandbox `<tmp>/stub/` is the stub's world, one JSON file per piece of state; the stub
applies every write to those files (a second run sees the first) and logs every call
(`calls.log`) and every write body (`bodies.log`). The script holds no key, so there is
no `curl` and no `openssl` key handling to stub.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "setup-config-app.sh"
SOURCE = REPO / "scripts" / "workflows" / "fr-config-change.yml"
APP_ID = 777
INST_ID = 66
PERMS = {"contents": "write", "metadata": "read", "pull_requests": "write"}

GH_STUB = r"""#!/usr/bin/env bash
d="$STUB_DIR"
echo "$*" >> "$d/calls.log"
body() { local b; b="$(cat)"; echo "$1 $(jq -c . <<<"$b")" >> "$d/bodies.log"; printf '%s' "$b"; }
nf() { echo "gh: Not Found (HTTP 404)" >&2; exit 1; }
case "$*" in
  "api --paginate orgs/o/installations?per_page=100")
    [ -f "$d/installations.fail" ] && { echo "gh: Resource not accessible (HTTP 403)" >&2; exit 1; }
    cat "$d/installations.json" ;;
  "api --paginate user/installations/66/repositories?per_page=100") cat "$d/install_repos.json" ;;
  "api repos/o/r") cat "$d/repo.json" ;;
  "api repos/o/r/rules/branches/main")
    [ -f "$d/rules.fail" ] && { echo "gh: Server Error (HTTP 500)" >&2; exit 1; }
    cat "$d/rules.json" ;;
  "api repos/o/r/branches/main/protection")
    [ -f "$d/protection.fail" ] && { echo "gh: Resource not accessible by integration (HTTP 403)" >&2; exit 1; }
    [ -f "$d/protection.json" ] && cat "$d/protection.json" || { echo "gh: Branch not protected (HTTP 404)" >&2; exit 1; } ;;
  "api repos/o/r/contents/.github/workflows/fr-config-change.yml?ref=main")
    [ -f "$d/workflow_remote.json" ] && cat "$d/workflow_remote.json" || nf ;;
  "api repos/o/r/pulls?head=o:fr-config-app-workflow&state=open") cat "$d/pulls_open.json" ;;
  "api repos/o/r/git/ref/heads/main") echo '{"object":{"sha":"abc123"}}' ;;
  "api repos/o/r/git/ref/heads/fr-config-app-workflow") [ -f "$d/wf_branch" ] && echo '{"object":{"sha":"x"}}' || nf ;;
  "api -X POST repos/o/r/git/refs --input -") body POST-ref >/dev/null; touch "$d/wf_branch" ;;
  "api -X PUT repos/o/r/contents/.github/workflows/fr-config-change.yml --input -") body PUT-contents >/dev/null ;;
  "api -X POST repos/o/r/pulls --input -") body POST-pull >/dev/null; echo '[{"number":1}]' > "$d/pulls_open.json" ;;
  "variable list --repo o/r --json name,value") cat "$d/variables.json" ;;
  "variable set FR_CONFIG_APP_ID --body "*" --repo o/r")
    s="$*"; v="${s#*--body }"; v="${v%% --repo*}"
    echo "[{\"name\":\"FR_CONFIG_APP_ID\",\"value\":\"$v\"}]" > "$d/variables.json" ;;
  "api repos/o/r/branches/fr-config") [ -f "$d/config_branch" ] && echo '{"name":"fr-config"}' || nf ;;
  "api repos/o/r/rulesets") jq '[.[] | {id, name, source_type}]' "$d/rulesets.json" ;;
  "api repos/o/r/rulesets/"[0-9]*)
    s="$*"; id="${s##*/}"; jq --argjson id "$id" '.[] | select(.id == $id)' "$d/rulesets.json" ;;
  "api -X POST repos/o/r/rulesets --input -")
    b="$(body POST-ruleset)"
    jq --argjson b "$b" '. + [$b + {id: (length + 200), source_type: "Repository"}]' "$d/rulesets.json" > "$d/r.tmp" && mv "$d/r.tmp" "$d/rulesets.json" ;;
  "api -X PUT repos/o/r/rulesets/"*" --input -")
    id="$(awk '{print $4}' <<<"$*")"; id="${id##*/}"
    b="$(body PUT-ruleset)"
    jq --argjson b "$b" --argjson id "$id" \
      'map(if .id == $id then $b + {id: $id, source_type: "Repository"} else . end)' "$d/rulesets.json" > "$d/r.tmp" && mv "$d/r.tmp" "$d/rulesets.json" ;;
  *) echo "stub gh: unexpected call: $*" >&2; exit 99 ;;
esac
"""


def _j(sandbox: Path, name: str, obj: Any) -> None:
    (sandbox / name).write_text(json.dumps(obj))


def installation(**over: Any) -> dict[str, Any]:
    inst = {
        "id": INST_ID,
        "app_id": APP_ID,
        "app_slug": "super-fr-config",
        "repository_selection": "selected",
        "permissions": dict(PERMS),
    }
    return {"installations": [{**inst, **over}]}


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    d = tmp_path / "stub"
    d.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(GH_STUB)
    gh.chmod(0o755)
    _j(d, "installations.json", installation())
    _j(d, "install_repos.json", {"repositories": [{"full_name": "o/r"}]})
    _j(d, "repo.json", {"default_branch": "main"})
    _j(d, "rules.json", [])
    _j(d, "pulls_open.json", [])
    _j(d, "variables.json", [])
    _j(d, "rulesets.json", [])
    (d / "config_branch").write_text("")
    return d


def run(sandbox: Path, *args: str, answers: str = "y\n" * 10) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": f"{sandbox.parent / 'bin'}:{os.environ['PATH']}",
        "HOME": str(sandbox.parent),
        "STUB_DIR": str(sandbox),
    }
    return subprocess.run(
        ["bash", str(SCRIPT), "o/r", *args],
        input=answers,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def calls(sandbox: Path) -> list[str]:
    log = sandbox / "calls.log"
    return log.read_text().splitlines() if log.exists() else []


def writes(sandbox: Path) -> list[str]:
    log = sandbox / "bodies.log"
    out = log.read_text().splitlines() if log.exists() else []
    var = [c for c in calls(sandbox) if c.startswith("variable set")]
    return [*out, *var]


def _protected(sandbox: Path) -> None:
    _j(
        sandbox,
        "rules.json",
        [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}}],
    )


def test_a_dry_run_prints_every_step_and_writes_nothing(sandbox: Path) -> None:
    done = run(sandbox, "--dry-run")
    assert done.returncode == 0, done.stderr
    assert "would: open a pull request adding .github/workflows/fr-config-change.yml" in done.stdout
    assert "would: gh variable set FR_CONFIG_APP_ID --body 777" in done.stdout
    assert "would: POST repos/o/r/rulesets" in done.stdout
    assert writes(sandbox) == []


def test_the_script_holds_no_key_and_never_traces() -> None:
    text = SCRIPT.read_text()
    assert "set -x" not in text and "openssl dgst" not in text and "curl" not in text
    assert "private" not in text.lower().replace("private repo", "")
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_bad_arguments_exit_2(sandbox: Path) -> None:
    env = {"PATH": os.environ["PATH"], "STUB_DIR": str(sandbox)}
    for argv in ([], ["nope"], ["o/r", "--wat"], ["a/b/c"]):
        done = subprocess.run(
            ["bash", str(SCRIPT), *argv], capture_output=True, text=True, env=env, check=False
        )
        assert done.returncode == 2, argv


def test_a_full_setup_opens_the_workflow_pr_sets_the_variable_and_creates_the_ruleset(
    sandbox: Path,
) -> None:
    done = run(sandbox)
    assert done.returncode == 0, done.stdout + done.stderr
    bodies = [
        json.loads(line.split(" ", 1)[1])
        for line in (sandbox / "bodies.log").read_text().splitlines()
    ]
    put = next(b for b in bodies if "content" in b)
    import base64

    assert base64.b64decode(put["content"]) == SOURCE.read_bytes()
    assert put["branch"] == "fr-config-app-workflow" and "sha" not in put
    pull = next(b for b in bodies if b.get("head") == "fr-config-app-workflow")
    assert pull["base"] == "main"
    assert json.loads((sandbox / "variables.json").read_text()) == [
        {"name": "FR_CONFIG_APP_ID", "value": str(APP_ID)}
    ]
    (rs,) = json.loads((sandbox / "rulesets.json").read_text())
    assert rs["name"] == "protect fr-config" and rs["bypass_actors"] == []
    assert rs["conditions"]["ref_name"]["include"] == ["refs/heads/fr-config"]
    rules = {r["type"]: r.get("parameters") for r in rs["rules"]}
    assert set(rules) == {"deletion", "non_fast_forward", "pull_request"}
    assert rules["pull_request"]["required_approving_review_count"] == 1
    assert rules["pull_request"]["dismiss_stale_reviews_on_push"] is True
    assert "FR_CONFIG_APP_KEY" in done.stdout and "organizations/o/settings/secrets" in done.stdout


def test_a_second_run_changes_nothing(sandbox: Path) -> None:
    assert run(sandbox).returncode == 0
    (sandbox / "calls.log").write_text("")
    (sandbox / "bodies.log").write_text("")
    # the workflow merged
    _j(
        sandbox,
        "workflow_remote.json",
        {"content": __import__("base64").b64encode(SOURCE.read_bytes()).decode(), "sha": "s1"},
    )
    again = run(sandbox)
    assert again.returncode == 0, again.stdout + again.stderr
    assert writes(sandbox) == [] and "apply?" not in again.stdout
    assert again.stdout.count("ok:") >= 3


def test_an_open_workflow_pr_is_not_opened_twice(sandbox: Path) -> None:
    _j(sandbox, "pulls_open.json", [{"number": 5}])
    done = run(sandbox)
    assert done.returncode == 0
    assert not [
        b
        for b in (sandbox / "bodies.log").read_text().splitlines()
        if "fr-config-app-workflow" in b
    ]


def test_a_default_branch_that_requires_an_approving_review_refuses_the_workflow(
    sandbox: Path,
) -> None:
    _protected(sandbox)
    done = run(sandbox)
    assert done.returncode == 1
    assert "--accept-single-approver" in done.stderr and "second identity" in done.stderr
    assert writes(sandbox) == []  # nothing, not even the variable or the ruleset


def test_the_flag_accepts_a_single_approver_and_adds_the_workflow(sandbox: Path) -> None:
    _protected(sandbox)
    done = run(sandbox, "--accept-single-approver")
    assert done.returncode == 0, done.stderr
    assert any(
        "fr-config-app-workflow" in line
        for line in (sandbox / "bodies.log").read_text().splitlines()
    )


def test_an_installation_with_other_permissions_is_refused(sandbox: Path) -> None:
    _j(sandbox, "installations.json", installation(permissions={**PERMS, "issues": "write"}))
    done = run(sandbox)
    assert done.returncode == 1 and "exactly" in done.stderr and writes(sandbox) == []


def test_an_installation_on_selected_repositories_without_this_one_is_refused(
    sandbox: Path,
) -> None:
    _j(sandbox, "install_repos.json", {"repositories": [{"full_name": "o/other"}]})
    done = run(sandbox)
    assert done.returncode == 1 and "not one of them" in done.stderr and writes(sandbox) == []


def test_an_installation_on_all_repositories_needs_no_repository_list(sandbox: Path) -> None:
    _j(sandbox, "installations.json", installation(repository_selection="all"))
    done = run(sandbox)
    assert done.returncode == 0, done.stderr
    assert not [c for c in calls(sandbox) if "user/installations" in c]


def test_a_credential_that_cannot_read_installations_stops_naming_the_page(
    sandbox: Path,
) -> None:
    (sandbox / "installations.fail").write_text("")
    done = run(sandbox)
    assert done.returncode == 1
    assert "https://github.com/organizations/o/settings/installations" in done.stderr
    assert writes(sandbox) == []


def test_without_the_app_only_the_ruleset_is_created_and_a_second_reviewer_is_named(
    sandbox: Path,
) -> None:
    _j(sandbox, "installations.json", {"installations": []})
    done = run(sandbox)
    assert done.returncode == 0, done.stderr
    assert "second reviewer must approve" in done.stdout
    assert [
        json.loads(line.split(" ", 1)[1])["name"]
        for line in (sandbox / "bodies.log").read_text().splitlines()
    ] == ["protect fr-config"]
    assert not [c for c in calls(sandbox) if c.startswith("variable set")]


def test_no_ruleset_is_made_while_fr_config_does_not_exist(sandbox: Path) -> None:
    (sandbox / "config_branch").unlink()
    done = run(sandbox)
    assert done.returncode == 0
    assert json.loads((sandbox / "rulesets.json").read_text()) == []
    assert "no fr-config branch yet" in done.stdout


def test_a_ruleset_that_drifted_is_put_back(sandbox: Path) -> None:
    assert run(sandbox).returncode == 0
    rs = json.loads((sandbox / "rulesets.json").read_text())
    rs[0]["bypass_actors"] = [{"actor_id": 1, "actor_type": "Integration", "bypass_mode": "always"}]
    _j(sandbox, "rulesets.json", rs)
    (sandbox / "bodies.log").write_text("")
    assert run(sandbox).returncode == 0
    assert json.loads((sandbox / "rulesets.json").read_text())[0]["bypass_actors"] == []


def test_a_declined_write_stops_with_no_later_write(sandbox: Path) -> None:
    done = run(sandbox, answers="n\n")
    assert done.returncode == 1 and "declined" in done.stderr and writes(sandbox) == []


def test_the_settings_check_fix_names_the_script() -> None:
    from fr.config.protection import fix_text

    assert "scripts/setup-config-app.sh" in fix_text("fr-config")


def _classic(sandbox: Path, count: int) -> None:
    _j(
        sandbox,
        "protection.json",
        {"required_pull_request_reviews": {"required_approving_review_count": count}},
    )


@pytest.mark.parametrize(
    ("how", "setup", "refused"),
    [
        ("ruleset review", lambda d: _protected(d), True),
        ("classic review", lambda d: _classic(d, 1), True),
        ("classic without review count", lambda d: _classic(d, 0), False),
        ("nothing (both 404)", lambda d: None, False),
        ("rules read fails (500)", lambda d: (d / "rules.fail").write_text(""), True),
        ("protection read fails (403)", lambda d: (d / "protection.fail").write_text(""), True),
    ],
)
def test_the_review_check_reads_both_places_and_fails_closed(
    sandbox: Path, how: str, setup: Any, refused: bool
) -> None:
    """Finding p6-sec-6: a ruleset and classic branch protection both count; a 404 is
    "none", any other failed read is "requires a review"."""
    setup(sandbox)
    done = run(sandbox)
    if refused:
        assert done.returncode == 1, how
        assert "--accept-single-approver" in done.stderr and writes(sandbox) == [], how
        assert run(sandbox, "--accept-single-approver").returncode == 0, how
    else:
        assert done.returncode == 0, (how, done.stderr)
        assert any(
            "fr-config-app-workflow" in b for b in (sandbox / "bodies.log").read_text().splitlines()
        ), how
