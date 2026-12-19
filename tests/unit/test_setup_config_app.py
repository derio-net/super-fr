# ruff: noqa: E501
"""`scripts/setup-config-app.sh` (spec 2026-12-09-quiet-cutover R23).

Runs against a stateful stub `gh` on PATH; nothing here touches a real repo or the network.
The sandbox `<tmp>/stub/` is the stub's world, one JSON file per piece of state; the stub
applies every write to those files (a second run sees the first) and logs every call
(`calls.log`) and every write body (`bodies.log`). The key reaches the script only as a
path (`--key`): it is checked with the real `openssl`, signs the JWT a stub `curl` receives,
and is handed to the stub's `gh secret set` on stdin.
"""

from __future__ import annotations

import base64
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
TIP = "a" * 40
"""fr-config's tip in the stub."""
ROOT = "b" * 40
"""fr-config's first commit: made by the move, through no pull request."""

GH_STUB = r"""#!/usr/bin/env bash
d="$STUB_DIR"
echo "$*" >> "$d/calls.log"
body() { local b; b="$(cat)"; echo "$1 $(jq -c . <<<"$b")" >> "$d/bodies.log"; printf '%s' "$b"; }
nf() { echo "gh: Not Found (HTTP 404)" >&2; exit 1; }
E="repos/o/r/environments/fr-config-app"
case "$*" in
  "api --paginate orgs/o/installations?per_page=100")
    [ -f "$d/installations.fail" ] && { echo "gh: Resource not accessible (HTTP 403)" >&2; exit 1; }
    cat "$d/installations.json" ;;
  "api --paginate user/installations/"*)
    # what GitHub answers to gh's own OAuth token, whatever its scopes
    echo "gh: You must authenticate with an access token authorized to a GitHub App (HTTP 403)" >&2; exit 1 ;;
  "api repos/o/r") cat "$d/repo.json" ;;
  "api --paginate repos/o/r/rules/branches/main?per_page=100")
    [ -f "$d/rules.404" ] && nf
    [ -f "$d/rules.fail" ] && { echo "gh: Server Error (HTTP 500)" >&2; exit 1; }
    cat "$d/rules.json" ;;
  "api repos/o/r/branches/main/protection")
    [ -f "$d/protection.fail" ] && { echo "gh: Resource not accessible by integration (HTTP 403)" >&2; exit 1; }
    [ -f "$d/protection.json" ] && cat "$d/protection.json" || { echo "gh: Branch not protected (HTTP 404)" >&2; exit 1; } ;;
  "api repos/o/r/branches/main") cat "$d/branch_main.json" ;;
  "api repos/o/r/contents/.github/workflows/fr-config-change.yml?ref=main")
    [ -f "$d/workflow_remote.json" ] && cat "$d/workflow_remote.json" || nf ;;
  "api repos/o/r/contents/.github/workflows/fr-config-change.yml?ref=fr-config-app-workflow")
    [ -f "$d/wf_branch_content.json" ] && cat "$d/wf_branch_content.json" || nf ;;
  "api repos/o/r/compare/main...fr-config-app-workflow") cat "$d/compare.json" ;;
  "api repos/o/r/pulls?head=o:fr-config-app-workflow&state=open") cat "$d/pulls_open.json" ;;
  "api repos/o/r/git/ref/heads/main") echo '{"object":{"sha":"abc123"}}' ;;
  "api repos/o/r/git/ref/heads/fr-config-app-workflow") [ -f "$d/wf_branch" ] && echo '{"object":{"sha":"x"}}' || nf ;;
  "api -X POST repos/o/r/git/refs --input -") body POST-ref >/dev/null; touch "$d/wf_branch" ;;
  "api -X PUT repos/o/r/contents/.github/workflows/fr-config-change.yml --input -")
    b="$(body PUT-contents)"
    jq '{content}' <<<"$b" > "$d/wf_branch_content.json"
    echo '{"files":[{"filename":".github/workflows/fr-config-change.yml"}]}' > "$d/compare.json" ;;
  "api -X POST repos/o/r/pulls --input -") body POST-pull >/dev/null; echo '[{"number":1}]' > "$d/pulls_open.json" ;;
  "api $E") [ -f "$d/env.json" ] && cat "$d/env.json" || nf ;;
  "api -X PUT $E --input -")
    b="$(body PUT-env)"
    jq '{can_admins_bypass, deployment_branch_policy,
         protection_rules: ((if .wait_timer > 0 then [{type: "wait_timer", wait_timer}] else [] end)
           + (if (.reviewers | length) > 0 then [{type: "required_reviewers",
                reviewers: [.reviewers[] | {type, reviewer: {id}}]}] else [] end))}' <<<"$b" > "$d/env.json" ;;
  "api $E/deployment-branch-policies") cat "$d/policies.json" ;;
  "api -X POST $E/deployment-branch-policies --input -")
    b="$(body POST-policy)"
    jq --argjson b "$b" '.branch_policies += [$b + {id: (.branch_policies | length + 900)}]' "$d/policies.json" > "$d/p.tmp" && mv "$d/p.tmp" "$d/policies.json" ;;
  "api -X DELETE $E/deployment-branch-policies/"*)
    s="$*"; id="${s##*/}"
    echo "DELETE-policy $id" >> "$d/bodies.log"
    jq --argjson id "$id" '.branch_policies |= map(select(.id != $id))' "$d/policies.json" > "$d/p.tmp" && mv "$d/p.tmp" "$d/policies.json" ;;
  "secret list --env fr-config-app --repo o/r --json name") cat "$d/env_secrets.json" ;;
  "secret list --repo o/r --json name") cat "$d/repo_secrets.json" ;;
  "secret set FR_CONFIG_APP_KEY --env fr-config-app --repo o/r")
    cat > "$d/stored_key"
    echo "secret-set" >> "$d/bodies.log"
    echo '[{"name":"FR_CONFIG_APP_KEY"}]' > "$d/env_secrets.json" ;;
  "api --paginate repos/o/r/actions/organization-secrets?per_page=100")
    [ -f "$d/org_secrets.fail" ] && { echo "gh: Resource not accessible (HTTP 403)" >&2; exit 1; }
    cat "$d/org_secrets.json" ;;
  "variable list --repo o/r --json name,value") cat "$d/variables.json" ;;
  "variable set FR_CONFIG_APP_ID --body "*" --repo o/r")
    s="$*"; v="${s#*--body }"; v="${v%% --repo*}"
    echo "[{\"name\":\"FR_CONFIG_APP_ID\",\"value\":\"$v\"}]" > "$d/variables.json" ;;
  "api repos/o/r/branches/fr-config")
    [ -f "$d/config_branch" ] || nf
    n="$(cat "$d/tip_reads" 2>/dev/null || echo 0)"; echo $((n + 1)) > "$d/tip_reads"
    tip="$(cat "$d/config_tip")"
    [ "$n" -ge 1 ] && [ -f "$d/config_tip.next" ] && tip="$(cat "$d/config_tip.next")"
    echo "{\"name\":\"fr-config\",\"commit\":{\"sha\":\"$tip\"}}" ;;
  "api repos/o/r/git/trees/"*"?recursive=1") cat "$d/config_tree.json" ;;
  "api --paginate repos/o/r/commits?sha="*"&per_page=100") cat "$d/config_commits.json" ;;
  "api repos/o/r/commits/"*"/pulls")
    s="$*"; c="${s#api repos/o/r/commits/}"; c="${c%/pulls}"
    [ -f "$d/pulls_$c.json" ] && cat "$d/pulls_$c.json" || echo '[]' ;;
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

CURL_STUB = r"""#!/usr/bin/env bash
d="$STUB_DIR"
echo "$*" >> "$d/curl_calls.log"
out="" url="" hf=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -w) shift 2 ;;
    -H) case "$2" in @*) hf="${2#@}" ;; esac; shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
cat "$hf" > "$d/auth"
case "$url" in
  "https://api.github.com/repos/o/r/installation")
    cp "$d/repo_installation.json" "$out"; cat "$d/repo_installation.status" ;;
  *) echo "stub curl: unexpected call: $url" >&2; exit 99 ;;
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
    for name, text in (("gh", GH_STUB), ("curl", CURL_STUB)):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    _j(d, "installations.json", installation())
    _j(d, "repo_installation.json", {"id": INST_ID, "app_id": APP_ID})
    (d / "repo_installation.status").write_text("200")
    _j(d, "repo.json", {"default_branch": "main"})
    _j(d, "rules.json", [])
    _j(d, "pulls_open.json", [])
    _j(d, "variables.json", [])
    _j(d, "rulesets.json", [])
    _j(d, "branch_main.json", {"name": "main", "protected": False})
    _j(d, "policies.json", {"branch_policies": []})
    _j(d, "env_secrets.json", [])
    _j(d, "repo_secrets.json", [])
    _j(d, "org_secrets.json", {"total_count": 0, "secrets": []})
    (d / "config_branch").write_text("")
    (d / "config_tip").write_text(TIP)
    _j(d, "config_tree.json", {"truncated": False, "tree": [
        {"path": ".fr", "mode": "040000", "type": "tree"},
        {"path": ".fr/settings.yaml", "mode": "100644", "type": "blob"},
        {"path": ".fr/candidate-install", "mode": "100755", "type": "blob"},
    ]})  # fmt: skip
    _j(d, "config_commits.json", [
        {"sha": TIP, "commit": {"message": "chore(fr): carry\n\nbody", "author": {"name": "op"}}},
        {"sha": ROOT, "commit": {"message": "chore(fr): create .fr/", "author": {"name": "op"}}},
    ])  # fmt: skip
    _j(d, f"pulls_{TIP}.json", [{"number": 5, "merged_at": "2026-12-01T00:00:00Z",
                                  "base": {"ref": "fr-config"}}])  # fmt: skip
    key = tmp_path / "app.pem"
    subprocess.run(["openssl", "genrsa", "-out", str(key), "2048"], check=True, capture_output=True)
    return d


def key_of(sandbox: Path) -> str:
    return str(sandbox.parent / "app.pem")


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


def full(sandbox: Path, *args: str, answers: str = "y\n" * 20) -> subprocess.CompletedProcess[str]:
    """A run that hands the app's key over (`--key`)."""
    return run(sandbox, "--key", key_of(sandbox), *args, answers=answers)


def _protected(sandbox: Path) -> None:
    _j(
        sandbox,
        "rules.json",
        [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}}],
    )


def test_a_dry_run_prints_every_step_and_writes_nothing(sandbox: Path) -> None:
    done = full(sandbox, "--dry-run")
    assert done.returncode == 0, done.stderr
    assert "would: PUT repos/o/r/environments/fr-config-app" in done.stdout
    assert "would: gh secret set FR_CONFIG_APP_KEY --env fr-config-app" in done.stdout
    assert "would: open a pull request adding .github/workflows/fr-config-change.yml" in done.stdout
    assert "would: gh variable set FR_CONFIG_APP_ID --body 777" in done.stdout
    assert "would: POST repos/o/r/rulesets" in done.stdout
    assert writes(sandbox) == []


def test_the_key_reaches_only_openssl_by_path_and_gh_on_stdin() -> None:
    text = SCRIPT.read_text()
    code = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    assert not [line for line in code if "set -x" in line]
    key_lines = [line for line in text.splitlines() if "KEYPATH" in line]
    uses = [line for line in key_lines if '<"$KEYPATH"' in line or '-in "$KEYPATH"' in line]
    assert any("gh secret set" in line and "--env" in line for line in uses)
    assert any('openssl pkey -in "$KEYPATH"' in line for line in uses)
    assert not any("echo" in line and "$KEYPATH" in line for line in key_lines)
    assert "org secret an org owner sets" not in text
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_bad_arguments_exit_2(sandbox: Path) -> None:
    env = {"PATH": os.environ["PATH"], "STUB_DIR": str(sandbox)}
    for argv in ([], ["nope"], ["o/r", "--wat"], ["a/b/c"], ["o/r", "--key"]):
        done = subprocess.run(
            ["bash", str(SCRIPT), *argv], capture_output=True, text=True, env=env, check=False
        )
        assert done.returncode == 2, argv


def _bodies(sandbox: Path) -> list[tuple[str, Any]]:
    out = []
    for line in (sandbox / "bodies.log").read_text().splitlines():
        kind, _, rest = line.partition(" ")
        out.append((kind, json.loads(rest) if rest.startswith(("{", "[")) else rest))
    return out


def test_a_full_setup_makes_the_environment_stores_the_key_and_does_the_rest(
    sandbox: Path,
) -> None:
    done = full(sandbox)
    assert done.returncode == 0, done.stdout + done.stderr
    bodies = _bodies(sandbox)
    env = next(b for k, b in bodies if k == "PUT-env")
    assert env["can_admins_bypass"] is False and env["reviewers"] == [] and env["wait_timer"] == 0
    assert env["deployment_branch_policy"] == {
        "protected_branches": False,
        "custom_branch_policies": True,
    }
    assert json.loads((sandbox / "policies.json").read_text())["branch_policies"] == [
        {"name": "main", "type": "branch", "id": 900}
    ]
    assert (sandbox / "stored_key").read_text() == Path(key_of(sandbox)).read_text()
    assert str(Path(key_of(sandbox)).read_text()[40:80]) not in done.stdout + done.stderr
    put = next(b for k, b in bodies if k == "PUT-contents")
    import base64

    assert base64.b64decode(put["content"]) == SOURCE.read_bytes()
    assert put["branch"] == "fr-config-app-workflow" and "sha" not in put
    pull = next(b for k, b in bodies if k == "POST-pull")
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
    assert "org secret an org owner" not in done.stdout


def _merged(sandbox: Path) -> None:
    import base64

    _j(
        sandbox,
        "workflow_remote.json",
        {"content": base64.b64encode(SOURCE.read_bytes()).decode(), "sha": "s1"},
    )


def _reset_logs(sandbox: Path) -> None:
    (sandbox / "calls.log").write_text("")
    (sandbox / "bodies.log").write_text("")


def test_a_second_run_changes_nothing(sandbox: Path) -> None:
    assert full(sandbox).returncode == 0
    _reset_logs(sandbox)
    _merged(sandbox)
    # the forge adds parameters of its own to a ruleset it stored
    rs = json.loads((sandbox / "rulesets.json").read_text())
    for rule in rs[0]["rules"]:
        if rule["type"] == "pull_request":
            rule["parameters"]["allowed_merge_methods"] = ["merge", "squash", "rebase"]
            rule["parameters"]["required_reviewers"] = []
    _j(sandbox, "rulesets.json", rs)
    again = run(sandbox)
    assert again.returncode == 0, again.stdout + again.stderr
    assert writes(sandbox) == [] and "apply?" not in again.stdout
    assert again.stdout.count("ok:") >= 6


def test_without_a_key_the_variable_waits(sandbox: Path) -> None:
    done = run(sandbox)
    assert done.returncode == 0, done.stderr
    assert "--key" in done.stdout and "waits" in done.stdout
    assert not [c for c in calls(sandbox) if c.startswith("variable set")]


def test_a_file_that_is_not_a_private_key_is_refused(sandbox: Path, tmp_path: Path) -> None:
    bad = tmp_path / "bad.pem"
    bad.write_text("-----BEGIN PRIVATE KEY-----\nnot a key\n-----END PRIVATE KEY-----\n")
    done = run(sandbox, "--key", str(bad))
    assert done.returncode == 1 and "not a PEM private key" in done.stderr
    assert not (sandbox / "stored_key").exists()


def test_a_policy_that_allows_other_branches_is_fixed(sandbox: Path) -> None:
    _j(
        sandbox,
        "env.json",
        {
            "can_admins_bypass": False,
            "deployment_branch_policy": {
                "protected_branches": False,
                "custom_branch_policies": True,
            },
            "protection_rules": [],
        },
    )
    _j(
        sandbox,
        "policies.json",
        {
            "branch_policies": [
                {"id": 5, "name": "*", "type": "branch"},
                {"id": 6, "name": "main", "type": "tag"},
            ]
        },
    )
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    assert [
        {k: v for k, v in pol.items() if k != "id"}
        for pol in json.loads((sandbox / "policies.json").read_text())["branch_policies"]
    ] == [{"name": "main", "type": "branch"}]
    assert "DELETE-policy 5" in (sandbox / "bodies.log").read_text()


@pytest.mark.parametrize(
    "env",
    [
        {"can_admins_bypass": True,
         "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}},
        {"can_admins_bypass": False, "deployment_branch_policy": None},
        {"can_admins_bypass": False,
         "deployment_branch_policy": {"protected_branches": True, "custom_branch_policies": False}},
    ],
)  # fmt: skip
def test_an_admin_bypass_or_a_policy_of_any_branch_is_fixed(
    sandbox: Path, env: dict[str, Any]
) -> None:
    """As setup-release-app.sh does for `release`: the environment is PUT back."""
    _j(sandbox, "env.json", {**env, "protection_rules": []})
    _j(sandbox, "policies.json", {"branch_policies": [{"id": 7, "name": "main", "type": "branch"}]})
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    fixed = json.loads((sandbox / "env.json").read_text())
    assert fixed["can_admins_bypass"] is False
    assert fixed["deployment_branch_policy"] == {
        "protected_branches": False,
        "custom_branch_policies": True,
    }


def test_reviewers_and_a_wait_already_on_the_environment_are_kept(sandbox: Path) -> None:
    _j(
        sandbox,
        "env.json",
        {
            "can_admins_bypass": True,
            "deployment_branch_policy": {
                "protected_branches": False,
                "custom_branch_policies": True,
            },
            "protection_rules": [
                {"type": "wait_timer", "wait_timer": 5},
                {
                    "type": "required_reviewers",
                    "reviewers": [{"type": "User", "reviewer": {"id": 42}}],
                },
            ],
        },
    )
    _j(sandbox, "policies.json", {"branch_policies": [{"id": 7, "name": "main", "type": "branch"}]})
    assert full(sandbox).returncode == 0
    put = next(b for k, b in _bodies(sandbox) if k == "PUT-env")
    assert put["wait_timer"] == 5 and put["reviewers"] == [{"type": "User", "id": 42}]


def test_a_copy_of_the_key_a_branch_can_read_is_named(sandbox: Path) -> None:
    _j(sandbox, "repo_secrets.json", [{"name": "FR_CONFIG_APP_KEY"}])
    _j(sandbox, "org_secrets.json", {"secrets": [{"name": "FR_CONFIG_APP_KEY"}]})
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    assert "repository secret FR_CONFIG_APP_KEY" in done.stdout
    assert "org secret FR_CONFIG_APP_KEY" in done.stdout


def test_an_open_workflow_pr_from_our_branch_is_not_opened_twice(sandbox: Path) -> None:
    assert full(sandbox).returncode == 0
    _reset_logs(sandbox)
    done = run(sandbox)
    assert done.returncode == 0, done.stderr
    assert "already open and holds only the workflow" in done.stdout
    assert not [k for k, _ in _bodies(sandbox) if k in ("POST-pull", "POST-ref", "PUT-contents")]


@pytest.mark.parametrize("what", ["other content", "another file"])
def test_an_existing_workflow_branch_that_is_not_ours_is_refused(sandbox: Path, what: str) -> None:
    """Finding p6-r5: an existing branch is read before a pull request from it is opened or
    recommended."""
    import base64

    (sandbox / "wf_branch").write_text("")
    content = SOURCE.read_bytes() + (b"# extra\n" if what == "other content" else b"")
    _j(sandbox, "wf_branch_content.json", {"content": base64.b64encode(content).decode()})
    files = [{"filename": ".github/workflows/fr-config-change.yml"}]
    if what == "another file":
        files.append({"filename": ".github/workflows/evil.yml"})
    _j(sandbox, "compare.json", {"files": files})
    for open_pr in ([], [{"number": 5}]):
        _j(sandbox, "pulls_open.json", open_pr)
        done = full(sandbox)
        assert done.returncode == 1, done.stdout
        assert "fr-config-app-workflow" in done.stderr and "Delete it" in done.stderr
        assert "already open" not in done.stdout
        assert not [k for k, _ in _bodies(sandbox) if k == "POST-pull"]


def test_an_existing_workflow_branch_that_is_ours_gets_its_pull_request(sandbox: Path) -> None:
    import base64

    (sandbox / "wf_branch").write_text("")
    _j(
        sandbox,
        "wf_branch_content.json",
        {"content": base64.b64encode(SOURCE.read_bytes()).decode()},
    )
    _j(sandbox, "compare.json", {"files": [{"filename": ".github/workflows/fr-config-change.yml"}]})
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    assert [k for k, _ in _bodies(sandbox) if k == "POST-pull"] == ["POST-pull"]


def test_a_default_branch_that_requires_an_approving_review_refuses_steps_two_to_five(
    sandbox: Path,
) -> None:
    """R23 and finding p6-r7: the refusal skips the app's steps, the ruleset still runs, and
    the script exits 1 naming what it skipped; the text names the installation (p6-r4)."""
    _protected(sandbox)
    done = full(sandbox)
    assert done.returncode == 1
    err = done.stderr
    assert "--accept-single-approver" in err and "second identity" in err
    assert "remove o/r from" in err and "installation" in err and "fr-config-app" in err
    assert "steps 2-5" in err and "skipped" in err
    assert [k for k, _ in _bodies(sandbox)] == ["POST-ruleset"]
    assert not (sandbox / "stored_key").exists()


def test_the_flag_accepts_a_single_approver_and_adds_the_workflow(sandbox: Path) -> None:
    _protected(sandbox)
    done = full(sandbox, "--accept-single-approver")
    assert done.returncode == 0, done.stderr
    assert "POST-pull" in [k for k, _ in _bodies(sandbox)]


def test_an_installation_with_other_permissions_is_refused(sandbox: Path) -> None:
    _j(sandbox, "installations.json", installation(permissions={**PERMS, "issues": "write"}))
    done = full(sandbox)
    assert done.returncode == 1 and "exactly" in done.stderr and writes(sandbox) == []


def _refused_by_the_app(sandbox: Path, status: str, body: dict[str, Any]) -> str:
    (sandbox / "repo_installation.status").write_text(status)
    _j(sandbox, "repo_installation.json", body)
    done = full(sandbox)
    assert done.returncode == 1 and writes(sandbox) == []
    return done.stderr


def test_an_installation_on_selected_repositories_without_this_one_is_refused(
    sandbox: Path,
) -> None:
    err = _refused_by_the_app(sandbox, "404", {"message": "Not Found"})
    assert "not one of them" in err and f"settings/installations/{INST_ID}" in err


def test_a_key_github_does_not_accept_for_the_app_is_refused(sandbox: Path) -> None:
    err = _refused_by_the_app(sandbox, "401", {"message": "Bad credentials"})
    assert "HTTP 401" in err and "another app" in err


def test_an_answer_about_another_installation_is_refused(sandbox: Path) -> None:
    err = _refused_by_the_app(sandbox, "200", {"id": 1, "app_id": 2})
    assert "another installation" in err


@pytest.mark.parametrize("selection", ["selected", "all"])
def test_the_app_itself_says_it_reaches_the_repo(sandbox: Path, selection: str) -> None:
    """`GET user/installations/<id>/repositories` refuses gh's OAuth token, so the script asks
    as the app: a JWT the key signed, in a header no argv holds."""
    _j(sandbox, "installations.json", installation(repository_selection=selection))
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    assert not [c for c in calls(sandbox) if "user/installations" in c]
    jwt = (sandbox / "auth").read_text().strip().removeprefix("Authorization: Bearer ")
    signed, _, sig = jwt.rpartition(".")

    def raw(part: str) -> bytes:
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))

    claims = json.loads(raw(signed.split(".")[1]))
    assert claims["iss"] == APP_ID and claims["exp"] - claims["iat"] <= 600
    (sandbox / "sig").write_bytes(raw(sig))
    (sandbox / "signed").write_text(signed)
    pub = sandbox / "pub.pem"
    subprocess.run(
        ["openssl", "pkey", "-in", key_of(sandbox), "-pubout", "-out", str(pub)], check=True
    )
    subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", str(pub), "-signature", str(sandbox / "sig"),
         str(sandbox / "signed")],
        check=True, capture_output=True,
    )  # fmt: skip
    for text in (done.stdout, done.stderr, (sandbox / "curl_calls.log").read_text()):
        assert jwt not in text and sig not in text


def test_without_the_key_the_repositories_are_named_as_unchecked(sandbox: Path) -> None:
    done = run(sandbox)
    assert done.returncode == 0, done.stderr
    assert "not checked" in done.stdout
    assert f"settings/installations/{INST_ID}" in done.stdout
    assert not (sandbox / "curl_calls.log").exists()


def test_a_credential_that_cannot_read_installations_stops_naming_the_page(
    sandbox: Path,
) -> None:
    (sandbox / "installations.fail").write_text("")
    done = full(sandbox)
    assert done.returncode == 1
    assert "https://github.com/organizations/o/settings/installations" in done.stderr
    assert writes(sandbox) == []


def test_without_the_app_only_the_ruleset_is_created_and_a_second_reviewer_is_named(
    sandbox: Path,
) -> None:
    _j(sandbox, "installations.json", {"installations": []})
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    assert "second reviewer must approve" in done.stdout
    assert [k for k, _ in _bodies(sandbox)] == ["POST-ruleset"]
    assert not [c for c in calls(sandbox) if c.startswith(("variable set", "secret set"))]


def test_rules_only_does_not_touch_the_installed_app_and_still_requires_tip_review(
    sandbox: Path,
) -> None:
    refused = run(sandbox, "--rules-only", answers="n\n")
    assert refused.returncode == 1 and "trust fr-config at" in refused.stdout
    assert not writes(sandbox)
    done = run(sandbox, "--rules-only")
    assert done.returncode == 0, done.stderr
    assert [k for k, _ in _bodies(sandbox)] == ["POST-ruleset"]
    assert run(sandbox, "--rules-only", "--check").returncode == 0
    assert not any(
        item in call
        for call in calls(sandbox)
        for item in ("installations", "environments", "secret ", "variable ", "contents/")
    )


def test_rules_only_refuses_to_report_done_without_a_branch(sandbox: Path) -> None:
    (sandbox / "config_branch").unlink()
    result = run(sandbox, "--rules-only", "--yes")
    assert result.returncode != 0 and "done." not in result.stdout
    assert "no fr-config branch" in result.stdout + result.stderr and not writes(sandbox)


def test_no_ruleset_is_made_while_fr_config_does_not_exist(sandbox: Path) -> None:
    (sandbox / "config_branch").unlink()
    done = full(sandbox)
    assert done.returncode == 0
    assert json.loads((sandbox / "rulesets.json").read_text()) == []
    assert "no fr-config branch yet" in done.stdout


def test_a_ruleset_that_drifted_is_put_back(sandbox: Path) -> None:
    assert full(sandbox).returncode == 0
    rs = json.loads((sandbox / "rulesets.json").read_text())
    rs[0]["bypass_actors"] = [{"actor_id": 1, "actor_type": "Integration", "bypass_mode": "always"}]
    _j(sandbox, "rulesets.json", rs)
    _reset_logs(sandbox)
    assert run(sandbox).returncode == 0
    assert json.loads((sandbox / "rulesets.json").read_text())[0]["bypass_actors"] == []


def _ruleset(**over: Any) -> dict[str, Any]:
    rs: dict[str, Any] = {
        "id": 300,
        "source_type": "Repository",
        "name": "protect fr-config",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["refs/heads/fr-config"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "required_signatures"},
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 2, "dismiss_stale_reviews_on_push": True,
                "require_code_owner_review": True, "require_last_push_approval": True,
                "required_review_thread_resolution": True,
                "allowed_merge_methods": ["merge"]}},
        ],
        "bypass_actors": [],
    }  # fmt: skip
    rs.update(over)
    return rs


def test_a_stronger_existing_ruleset_is_kept(sandbox: Path) -> None:
    """Finding p6-r6: at least as strong as asked is ok, and nothing is written."""
    _j(sandbox, "rulesets.json", [_ruleset()])
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    assert "PUT-ruleset" not in [k for k, _ in _bodies(sandbox)]
    assert json.loads((sandbox / "rulesets.json").read_text()) == [_ruleset()]


def test_a_weaker_ruleset_is_strengthened_and_keeps_what_it_held(sandbox: Path) -> None:
    weak = _ruleset(enforcement="evaluate")
    weak["rules"] = [r for r in weak["rules"] if r["type"] != "deletion"]
    weak["rules"][-1]["parameters"]["require_last_push_approval"] = False
    _j(sandbox, "rulesets.json", [weak])
    done = full(sandbox)
    assert done.returncode == 0, done.stderr
    (rs,) = json.loads((sandbox / "rulesets.json").read_text())
    assert rs["enforcement"] == "active"
    rules = {r["type"]: r.get("parameters") for r in rs["rules"]}
    assert set(rules) == {"deletion", "non_fast_forward", "required_signatures", "pull_request"}
    pr = rules["pull_request"]
    assert pr["required_approving_review_count"] == 2 and pr["require_code_owner_review"] is True
    assert pr["require_last_push_approval"] is True and pr["allowed_merge_methods"] == ["merge"]
    _reset_logs(sandbox)
    assert run(sandbox).returncode == 0
    assert "PUT-ruleset" not in [k for k, _ in _bodies(sandbox)]


def test_a_declined_write_stops_with_no_later_write(sandbox: Path) -> None:
    done = full(sandbox, answers="n\n")
    assert done.returncode == 1 and "declined" in done.stderr and writes(sandbox) == []


def test_the_settings_check_fix_names_the_script() -> None:
    from fr.config.protection import fix_text

    assert "scripts/setup-config-app.sh" in fix_text("fr-config")


BY_RULESET = {"name": "main", "protected": True, "protection": {"enabled": False}}
"""What GitHub says of a branch that rulesets protect and classic protection does not."""


def _ruled(sandbox: Path, *pages: list[dict[str, Any]], missing: bool = False) -> None:
    _j(sandbox, "branch_main.json", BY_RULESET)
    (sandbox / "rules.json").write_text("\n".join(json.dumps(p) for p in pages))
    if missing:
        (sandbox / "rules.404").write_text("")


def _pr_rule(**parameters: Any) -> dict[str, Any]:
    return {
        "type": "pull_request",
        "parameters": {"required_approving_review_count": 0, **parameters},
    }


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
        (
            "protection 404 but the branch has classic protection",
            lambda d: _j(
                d,
                "branch_main.json",
                {"name": "main", "protected": True, "protection": {"enabled": True}},
            ),
            True,
        ),
        (
            "protected by a ruleset alone, which asks for no review",
            lambda d: _ruled(d, [{"type": "deletion"}, _pr_rule()]),
            False,
        ),
        (
            "a ruleset that asks for a code owner's review",
            lambda d: _ruled(d, [_pr_rule(require_code_owner_review=True)]),
            True,
        ),
        (
            "a ruleset that asks for approval of the last push",
            lambda d: _ruled(d, [_pr_rule(require_last_push_approval=True)]),
            True,
        ),
        (
            "classic approval of the last push",
            lambda d: _j(
                d,
                "protection.json",
                {
                    "required_pull_request_reviews": {
                        "required_approving_review_count": 0,
                        "require_last_push_approval": True,
                    }
                },
            ),
            True,
        ),
        (
            "a ruleset that names required reviewers",
            lambda d: _ruled(d, [_pr_rule(required_reviewers=[{"minimum_approvals": 1}])]),
            True,
        ),
        (
            "a review rule on the second page",
            lambda d: _ruled(
                d, [{"type": "deletion"}], [_pr_rule(required_approving_review_count=1)]
            ),
            True,
        ),
        (
            "protected by rulesets, but the rules answer 404",
            lambda d: _ruled(d, missing=True),
            True,
        ),
        ("protected by rulesets, but no rule is listed", lambda d: _ruled(d, []), True),
        (
            "classic code owner review",
            lambda d: _j(
                d,
                "protection.json",
                {
                    "required_pull_request_reviews": {
                        "required_approving_review_count": 0,
                        "require_code_owner_reviews": True,
                    }
                },
            ),
            True,
        ),
        (
            "protection 404 and only `protected: true` to go by",
            lambda d: _j(d, "branch_main.json", {"name": "main", "protected": True}),
            True,
        ),
        (
            "protection 404 and the branch flag unreadable",
            lambda d: _j(d, "branch_main.json", {"name": "main"}),
            True,
        ),
    ],
)
def test_the_review_check_reads_both_places_and_fails_closed(
    sandbox: Path, how: str, setup: Any, refused: bool
) -> None:
    """Finding p6-sec-6: a ruleset and classic branch protection both count; a 404 is
    "none" only when the branch says it is not protected (p6-r10), any other failed read is
    "requires a review"."""
    setup(sandbox)
    done = full(sandbox)
    if refused:
        assert done.returncode == 1, how
        assert "--accept-single-approver" in done.stderr, how
        assert [k for k, _ in _bodies(sandbox)] == ["POST-ruleset"], how
        assert full(sandbox, "--accept-single-approver").returncode == 0, how
    else:
        assert done.returncode == 0, (how, done.stderr)
        assert "POST-pull" in [k for k, _ in _bodies(sandbox)], how


# --- l-security-r2: the ruleset trusts only a tip the operator reviewed ----------------------


def test_before_protecting_fr_config_the_tree_and_unreviewed_commits_are_shown_and_confirmed(
    sandbox: Path,
) -> None:
    done = run(sandbox)
    assert done.returncode == 0, done.stdout + done.stderr
    out = done.stdout
    assert f"fr-config is at {TIP}" in out
    assert "100755 .fr/candidate-install" in out and "100644 .fr/settings.yaml" in out
    assert f"{ROOT[:12]} op chore(fr): create .fr/" in out  # no merged pull request
    assert TIP[:12] + " op" not in out  # merged through pull request 5
    assert "trust fr-config at" in out
    assert [k for k, _ in _bodies(sandbox)][-1] == "POST-ruleset"


def test_declining_the_trust_question_writes_no_ruleset(sandbox: Path) -> None:
    _j(sandbox, "installations.json", {"installations": []})  # only the ruleset step asks
    done = run(sandbox, answers="n\n")
    assert done.returncode == 1 and "declined" in done.stderr
    assert json.loads((sandbox / "rulesets.json").read_text()) == []


def test_yes_needs_the_reviewed_tip(sandbox: Path) -> None:
    _j(sandbox, "installations.json", {"installations": []})
    done = run(sandbox, "--yes")
    assert done.returncode == 1
    assert f"--trust-fr-config {TIP}" in done.stderr
    assert json.loads((sandbox / "rulesets.json").read_text()) == []

    moved = run(sandbox, "--yes", "--trust-fr-config", "c" * 40)
    assert moved.returncode == 1 and "moved" in moved.stderr
    assert json.loads((sandbox / "rulesets.json").read_text()) == []

    ok = run(sandbox, "--yes", "--trust-fr-config", TIP)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert [k for k, _ in _bodies(sandbox)] == ["POST-ruleset"]


def test_a_tip_that_moves_before_the_write_refuses_it(sandbox: Path) -> None:
    _j(sandbox, "installations.json", {"installations": []})
    (sandbox / "config_tip.next").write_text("d" * 40)
    done = run(sandbox, "--yes", "--trust-fr-config", TIP)
    assert done.returncode == 1 and "moved" in done.stderr
    assert json.loads((sandbox / "rulesets.json").read_text()) == []


def test_a_truncated_tree_is_refused(sandbox: Path) -> None:
    _j(sandbox, "installations.json", {"installations": []})
    tree = json.loads((sandbox / "config_tree.json").read_text())
    _j(sandbox, "config_tree.json", {**tree, "truncated": True})
    done = run(sandbox)
    assert done.returncode == 1 and "truncated" in done.stderr
    assert json.loads((sandbox / "rulesets.json").read_text()) == []


def test_forge_text_reaches_the_terminal_without_control_characters(sandbox: Path) -> None:
    _j(sandbox, "installations.json", {"installations": []})
    _j(sandbox, "config_commits.json", [
        {"sha": ROOT, "commit": {"message": "x\u001b]0;pwned\u0007y", "author": {"name": "e\u001b[2Jv"}}},
    ])  # fmt: skip
    done = run(sandbox)
    assert done.returncode == 0, done.stderr
    assert "\x1b" not in done.stdout and "\x07" not in done.stdout


def test_a_ruleset_already_strong_asks_nothing_and_reads_no_tree(sandbox: Path) -> None:
    _j(sandbox, "rulesets.json", [_ruleset()])
    done = run(sandbox, "--yes")  # no --trust-fr-config: nothing to trust
    assert done.returncode == 0, done.stdout + done.stderr
    assert not [c for c in calls(sandbox) if "git/trees" in c]


# ------------------------------------------------ --check: the read-only answer (gh#2002)


def _check(sandbox: Path) -> tuple[int, str]:
    """The exit code and the last stdout line, which `fr ops status` shows as the reason."""
    _reset_logs(sandbox)
    done = run(sandbox, "--check", answers="")
    assert writes(sandbox) == [], "--check writes nothing"
    assert not [c for c in calls(sandbox) if "orgs/o/installations" in c]  # needs no org owner
    assert "git/trees" not in "".join(calls(sandbox))
    return done.returncode, done.stdout.strip().splitlines()[-1]


def test_check_names_every_gap_and_passes_once_the_setup_is_whole(sandbox: Path) -> None:
    code, said = _check(sandbox)  # nothing is set up, and the app's workflow is not used
    assert (code, said) == (1, "not set up: fr-config is not protected")
    _merged(sandbox)
    code, said = _check(sandbox)
    assert code == 1
    for gap in (
        "fr-config is not protected",
        "the environment fr-config-app is not set up",
        "fr-config-app has no secret FR_CONFIG_APP_KEY",
        "the variable FR_CONFIG_APP_ID holds no app id",
    ):
        assert gap in said
    assert full(sandbox).returncode == 0
    assert _check(sandbox) == (0, "set up.")


def test_check_passes_on_the_ruleset_alone_where_the_app_is_not_used(sandbox: Path) -> None:
    _j(sandbox, "installations.json", {"installations": []})
    assert run(sandbox).returncode == 0
    assert _check(sandbox) == (0, "set up: the ruleset alone, without the configuration app")


def test_check_fails_on_a_weak_ruleset_or_a_missing_branch(sandbox: Path) -> None:
    _merged(sandbox)
    assert full(sandbox).returncode == 0
    rulesets = json.loads((sandbox / "rulesets.json").read_text())
    weak = [{**r, "enforcement": "disabled"} for r in rulesets]
    _j(sandbox, "rulesets.json", weak)
    assert _check(sandbox) == (1, "not set up: fr-config is not protected")
    _j(sandbox, "rulesets.json", rulesets)
    (sandbox / "config_branch").unlink()
    assert _check(sandbox) == (1, "not set up: fr-config is not protected")


def test_check_fails_when_the_environment_admits_another_branch(sandbox: Path) -> None:
    _merged(sandbox)
    assert full(sandbox).returncode == 0
    policies = json.loads((sandbox / "policies.json").read_text())
    policies["branch_policies"].append({"id": 7, "name": "*", "type": "branch"})
    _j(sandbox, "policies.json", policies)
    assert _check(sandbox) == (1, "not set up: the environment fr-config-app is not set up")


def test_check_takes_no_key(sandbox: Path) -> None:
    """`--key` marks the secret as stored, so a check given one would pass without it."""
    assert full(sandbox, "--check").returncode == 2


def test_check_fails_while_the_apps_setup_is_half_done(sandbox: Path) -> None:
    """review d-r3: right after an apply without the key, the workflow's pull request is
    unmerged and nothing else of the app exists."""
    assert run(sandbox).returncode == 0
    code, said = _check(sandbox)
    assert code == 1 and "main does not hold .github/workflows/fr-config-change.yml" in said
    assert "fr-config-app has no secret FR_CONFIG_APP_KEY" in said


def test_check_never_passes_a_ruleset_whose_bypass_list_it_cannot_see(sandbox: Path) -> None:
    """review d-r6: the forge leaves `bypass_actors` out for a caller without write access."""
    _merged(sandbox)
    assert full(sandbox).returncode == 0
    rulesets = json.loads((sandbox / "rulesets.json").read_text())
    hidden = [{k: v for k, v in r.items() if k != "bypass_actors"} for r in rulesets]
    _j(sandbox, "rulesets.json", hidden)
    code, said = _check(sandbox)
    assert code == 1 and said.startswith("could not check: ") and "bypass" in said


@pytest.mark.parametrize(
    "gone", ["repo.json", "rulesets.json", "env_secrets.json", "variables.json"]
)
def test_a_failed_read_says_it_could_not_check(sandbox: Path, gone: str) -> None:
    """review d-r10: the last line is the op's reason; it was a step heading, or nothing."""
    _merged(sandbox)
    assert full(sandbox).returncode == 0
    (sandbox / gone).unlink()
    code, said = _check(sandbox)
    assert code == 1 and said.startswith("could not check: ")


def test_check_names_a_readable_copy_of_the_key_and_a_variable_that_is_no_id(
    sandbox: Path,
) -> None:
    _merged(sandbox)
    assert full(sandbox).returncode == 0
    _j(sandbox, "repo_secrets.json", [{"name": "FR_CONFIG_APP_KEY"}])
    _j(sandbox, "variables.json", [{"name": "FR_CONFIG_APP_ID", "value": "super-fr"}])
    code, said = _check(sandbox)
    assert code == 1 and "a copy of FR_CONFIG_APP_KEY" in said and "holds no app id" in said


def test_check_fails_on_an_org_copy_of_the_key_or_when_it_cannot_tell(sandbox: Path) -> None:
    _merged(sandbox)
    assert full(sandbox).returncode == 0
    _j(sandbox, "org_secrets.json", {"secrets": [{"name": "FR_CONFIG_APP_KEY"}]})
    code, said = _check(sandbox)
    assert code == 1 and "a copy of FR_CONFIG_APP_KEY" in said
    (sandbox / "org_secrets.fail").write_text("")
    code, said = _check(sandbox)
    assert code == 1 and said.startswith("could not check: ")
    (sandbox / "org_secrets.fail").unlink()
    _j(sandbox, "org_secrets.json", {"message": "not a list"})
    code, said = _check(sandbox)
    assert code == 1 and said.startswith("could not check: ")


def test_check_fails_on_a_workflow_the_script_would_replace(sandbox: Path) -> None:
    import base64

    _merged(sandbox)
    assert full(sandbox).returncode == 0
    old = {"content": base64.b64encode(b"name: old\n").decode(), "sha": "s0"}
    _j(sandbox, "workflow_remote.json", old)
    code, said = _check(sandbox)
    assert code == 1 and "fr-config-change.yml on main is not this checkout's" in said
