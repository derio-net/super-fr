"""Read-only GitHub evidence and the actual quiet push path on a disposable bare remote."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from fr.git_policy.push import atomic_push

from tests.unit.settings_repo import git
from tests.unit.test_push_quiet import OTHER, Q, _code_commit, _fr_commit, _other_feature_pushes
from tests.unit.test_push_quiet import ws as ws

pytestmark = pytest.mark.own_artifacts

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check-fr-history.py"
spec = importlib.util.spec_from_file_location("check_fr_history", SCRIPT)
assert spec and spec.loader
history = importlib.util.module_from_spec(spec)
spec.loader.exec_module(history)


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--apply"],
        ["a"],
        ["a/.."],
        ["../b"],
        ["a/b\n"],
        ["a/b?x"],
        ["a/b/c"],
        ["--proposal", "a/b"],
    ],
)
def test_invalid_target_never_contacts_github(args, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("unexpected request"))
    assert history.main(args) == 2


def test_proposal_offline_without_gh(monkeypatch, capsys):
    monkeypatch.setenv("PATH", "")
    assert history.main(["--proposal"]) == 0
    proposal = json.loads(capsys.readouterr().out)
    assert proposal["conditions"] == {"ref_name": {"include": ["refs/heads/fr"], "exclude": []}}
    assert proposal["target"] == "branch" and proposal["enforcement"] == "active"
    assert proposal["bypass_actors"] == []
    assert sorted(r["type"] for r in proposal["rules"]) == ["deletion", "non_fast_forward"]
    assert history.main(["owner/repo"]) == 2


def rule(kind, rid=42, scope="Repository", source="Owner/Repo"):
    return {"type": kind, "ruleset_id": rid, "ruleset_source_type": scope, "ruleset_source": source}


@pytest.fixture
def api(monkeypatch):
    # Model gh api --paginate --slurp: a list of pages, not one flattened array.
    responses = {
        "branches/fr": {"name": "fr", "protected": True, "protection": {"enabled": False}},
        "rules/branches/fr": [[rule("deletion")], [rule("non_fast_forward")]],
        "rulesets/42": {
            "id": 42,
            "source": "Owner/Repo",
            "source_type": "Repository",
            "target": "branch",
            "enforcement": "active",
            "bypass_actors": [],
            "conditions": {"ref_name": {"include": ["refs/heads/fr"], "exclude": []}},
            "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}],
        },
    }

    def get(argv, *, capture_output, timeout, check):
        assert capture_output and check and 0 < timeout <= 60
        assert argv[-1].startswith("repos/owner/repo/")
        endpoint = argv[-1].removeprefix("repos/owner/repo/")
        pages = ["--paginate", "--slurp"] if endpoint == "rules/branches/fr" else []
        assert argv[:-1] == ["gh", "api", "--hostname", "github.com", "--method", "GET", *pages]
        response = responses[endpoint]
        if isinstance(response, Exception):
            raise response
        body = response if isinstance(response, bytes) else json.dumps(response).encode()
        return subprocess.CompletedProcess(argv, 0, stdout=body)

    monkeypatch.setattr(subprocess, "run", get)
    return responses


def test_audit_valid_floor_across_pages(api, capsys):
    assert history.main(["owner/repo"]) == 0
    assert "verified by ruleset 42" in capsys.readouterr().out


@pytest.mark.parametrize(
    "pages",
    [
        [[]],
        [[rule("deletion")]],
        [[rule("non_fast_forward")]],
        [[rule("deletion"), rule("non_fast_forward", 43)]],
        [[rule(k, 7, "Organization", "owner") for k in ("deletion", "non_fast_forward")]],
    ],
)
def test_protected_flag_or_unrelated_rules_are_not_a_floor(api, pages):
    api["rules/branches/fr"] = pages
    del api["rulesets/42"]  # no candidate, no detail request
    assert history.main(["owner/repo"]) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"conditions": {"ref_name": {"include": ["~ALL"], "exclude": []}}},
        {"conditions": {"ref_name": {"include": ["refs/heads/fr"], "exclude": ["other"]}}},
        {"bypass_actors": [{"actor_type": "Team", "actor_id": 1}]},
    ],
)
def test_audit_known_gaps(api, change):
    api["rulesets/42"].update(change)
    assert history.main(["owner/repo"]) == 1


@pytest.mark.parametrize("independent", [False, True])
@pytest.mark.parametrize(
    "actors",
    [
        [None],
        [{"actor_type": "Team", "actor_id": 1}, {}],
        [{"actor_id": 1}],
        [{"actor_type": "Team", "actor_id": True}],
        [{"actor_type": "Team", "actor_id": None}],
        [{"actor_type": "Team", "actor_id": 1, "bypass_mode": False}],
    ],
)
def test_malformed_bypass_is_unknown_even_with_another_floor(api, capsys, actors, independent):
    if independent:
        api["rules/branches/fr"].append([rule("deletion", 43), rule("non_fast_forward", 43)])
        api["rulesets/43"] = {**api["rulesets/42"], "id": 43}
    api["rulesets/42"]["bypass_actors"] = actors
    assert history.main(["owner/repo"]) == 2
    result = capsys.readouterr()
    assert not result.out and "malformed bypass" in result.err


@pytest.mark.parametrize(
    "actor",
    [
        {"actor_type": "OrganizationAdmin", "actor_id": None, "bypass_mode": "always"},
        {"actor_type": "DeployKey", "actor_id": None},
        {"actor_type": "RepositoryRole", "actor_id": 5, "bypass_mode": "pull_request"},
        {"actor_type": "Integration", "actor_id": 7, "bypass_mode": "exempt"},
    ],
)
def test_known_bypass_disqualifies_only_its_own_pair(api, actor):
    api["rulesets/42"]["bypass_actors"] = [actor]
    assert history.main(["owner/repo"]) == 1
    api["rules/branches/fr"].append([rule("deletion", 43), rule("non_fast_forward", 43)])
    api["rulesets/43"] = {**api["rulesets/42"], "id": 43, "bypass_actors": []}
    assert history.main(["owner/repo"]) == 0


@pytest.mark.parametrize("classic", [True, False])
def test_verified_floor_with_more_constraints_needs_review(api, classic, capsys):
    if classic:
        api["branches/fr"]["protection"]["enabled"] = True
    else:
        api["rules/branches/fr"].append([rule("pull_request", 9)])
    assert history.main(["owner/repo"]) == 1
    message = capsys.readouterr().out
    assert "floor verified" in message and ("classic" if classic else "pull_request") in message


@pytest.mark.parametrize(
    "endpoint,value",
    [
        ("branches/fr", {"name": "fr-config", "protection": {"enabled": False}}),
        ("branches/fr", {"name": "fr", "protected": True}),
        ("branches/fr", subprocess.CalledProcessError(1, "gh", stderr=b"private error 404")),
        ("rules/branches/fr", subprocess.TimeoutExpired("gh", 30)),
        ("rules/branches/fr", []),
        ("rules/branches/fr", [[None]]),
        ("rules/branches/fr", [[rule("deletion", source="other/repo")]]),
        ("rules/branches/fr", [[rule("deletion", True)]]),
        ("rulesets/42", b"private error"),
        ("rulesets/42", b"\xff"),
    ],
)
def test_unreadable_or_malformed_evidence_is_unknown(api, capsys, endpoint, value):
    api[endpoint] = value
    assert history.main(["owner/repo"]) == 2
    captured = capsys.readouterr()
    assert "unknown" in captured.err and "private" not in captured.err + captured.out


@pytest.mark.parametrize(
    "change",
    [
        {"id": 41},
        {"target": "tag"},
        {"source": "other/repo"},
        {"source_type": "Organization"},
        {"enforcement": "evaluate"},
        {"enforcement": "disabled"},
        {"rules": [{"type": "deletion"}]},
        {"rules": [None]},
        {"bypass_actors": None},
        {"conditions": {"ref_name": {"include": ["refs/heads/fr"]}}},
    ],
)
def test_contradictory_or_incomplete_detail_is_unknown(api, change):
    api["rulesets/42"].update(change)
    assert history.main(["owner/repo"]) == 2


def test_unprotected_flag_contradicts_effective_floor(api):
    api["branches/fr"]["protected"] = False
    assert history.main(["owner/repo"]) == 2
    api["rules/branches/fr"] = [[]]
    assert history.main(["owner/repo"]) == 1


@pytest.mark.parametrize("bad_id", [42, 43])
@pytest.mark.parametrize("unavailable", [True, False])
def test_valid_pair_cannot_mask_failed_or_contradictory_reads(api, bad_id, unavailable):
    api["rules/branches/fr"].append([rule("deletion", 43), rule("non_fast_forward", 43)])
    api["rulesets/43"] = {**api["rulesets/42"], "id": 43}
    if unavailable:
        api[f"rulesets/{bad_id}"] = subprocess.TimeoutExpired("gh", 30)
    else:
        api[f"rulesets/{bad_id}"]["rules"] = [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request"},
        ]
    assert history.main(["owner/repo"]) == 2


@pytest.mark.parametrize(
    ("include", "exclude", "expected"),
    [
        (["refs/heads/fr-config"], [], 2),
        (["~ALL"], ["refs/heads/fr"], 2),
        (["refs/heads/*"], ["refs/heads/f?"], 2),
        (["refs/heads/f*"], ["refs/heads/fr-config"], 0),
        (["~DEFAULT_BRANCH", "refs/heads/fr"], [], 0),
        (["refs/heads/fr", "~DEFAULT_BRANCH"], [], 0),
        (["~DEFAULT_BRANCH"], [], 2),
    ],
)
def test_duplicate_must_actually_cover_fr(api, include, exclude, expected):
    api["rules/branches/fr"].append([rule("deletion", 43), rule("non_fast_forward", 43)])
    api["rulesets/43"] = {
        **api["rulesets/42"],
        "id": 43,
        "conditions": {"ref_name": {"include": include, "exclude": exclude}},
    }
    assert history.main(["owner/repo"]) == expected


def test_broader_pair_cannot_hide_malformed_bypass_evidence(api):
    api["rules/branches/fr"].append([rule("deletion", 43), rule("non_fast_forward", 43)])
    api["rulesets/43"] = {
        **api["rulesets/42"],
        "id": 43,
        "conditions": {"ref_name": {"include": ["~ALL"], "exclude": []}},
        "bypass_actors": None,
    }
    assert history.main(["owner/repo"]) == 2


def test_repeated_bypass_key_cannot_hide_an_exception(api, capsys):
    detail = json.dumps(api["rulesets/42"])
    api["rulesets/42"] = ('{"bypass_actors":[{"actor_id":12345}],' + detail[1:]).encode()
    assert history.main(["owner/repo"]) == 2
    assert "12345" not in capsys.readouterr().err


def test_source_scope_cannot_change_across_pages_for_the_same_ruleset(api):
    api["rules/branches/fr"].append([rule("deletion", 42, "Organization", "owner")])
    assert history.main(["owner/repo"]) == 2


@pytest.mark.parametrize(
    ("scope", "source", "expected"),
    [("Organization", "other-org", 2), ("Organization", "OwNeR", 0), ("Enterprise", "parent", 0)],
)
def test_inherited_source_must_be_consistent_even_with_a_proven_pair(api, scope, source, expected):
    api["rules/branches/fr"].append([rule("deletion", 99, scope, source)])
    assert history.main(["owner/repo"]) == expected


def test_inherited_history_rule_contradicts_unprotected_flag(api):
    api["branches/fr"]["protected"] = False
    api["rules/branches/fr"] = [[rule("deletion", 9, "Organization", "owner")]]
    assert history.main(["owner/repo"]) == 2


def test_hidden_bypass_is_unknown_unless_independent_floor_proven(api):
    del api["rulesets/42"]["bypass_actors"]
    assert history.main(["owner/repo"]) == 2
    api["rules/branches/fr"].append([rule("deletion", 43), rule("non_fast_forward", 43)])
    api["rulesets/43"] = {
        **api["rulesets/42"],
        "id": 43,
        "bypass_actors": [{"actor_type": "Team", "actor_id": 1}],
    }
    assert history.main(["owner/repo"]) == 2
    api["rulesets/43"]["bypass_actors"] = []
    assert history.main(["owner/repo"]) == 0


@pytest.fixture
def protected(ws):
    wt, fr_root, origin = ws
    git(origin, "config", "receive.denyDeletes", "true")
    git(origin, "config", "receive.denyNonFastForwards", "true")
    _code_commit(wt)
    _fr_commit(fr_root, "initial.md")
    atomic_push(wt, fr_root, "origin", "feat/q", code=True)
    return wt, fr_root, origin


@pytest.mark.parametrize("code", [False, True])
def test_concurrent_quiet_push_preserves_both_features(protected, tmp_path, code):
    wt, fr_root, origin = protected
    if code:
        _code_commit(wt, "feat(q): more code")
    _fr_commit(fr_root)
    _other_feature_pushes(tmp_path, origin, "other")
    other = git(origin, "rev-parse", "fr").strip()
    atomic_push(wt, fr_root, "origin", "feat/q", code=code)
    git(origin, "merge-base", "--is-ancestor", other, "fr")
    assert git(origin, "show", f"fr:{Q}/evidence/note.md") == "x\n"
    assert git(origin, "show", f"fr:{OTHER}/evidence/x.md") == "y\n"
    assert git(origin, "rev-parse", "feat/q") == git(wt, "rev-parse", "HEAD")


@pytest.mark.parametrize("destructive", [":refs/heads/fr", "+HEAD:refs/heads/fr"])
def test_atomic_rejection_leaves_both_refs_unchanged(protected, destructive):
    wt, _, origin = protected
    before = git(origin, "rev-parse", "fr", "feat/q")
    _code_commit(wt, "feat(q): must not land")
    with pytest.raises(subprocess.CalledProcessError) as refused:
        git(wt, "push", "--atomic", "origin", "feat/q", destructive)
    assert "[remote rejected]" in refused.value.stderr
    assert git(origin, "rev-parse", "fr", "feat/q") == before
