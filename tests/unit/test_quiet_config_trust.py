"""One quiet commit, temporary HOME and git origin, synthetic GitHub responses only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr import gh
from fr.commands.settings_cmd import settings_app
from fr.config import degraded, protection, tip, trust
from fr.config.space import quiet_config_space
from fr.isolation.types import profiles_config
from fr.ops.load import load_ops_config
from fr.real_ghrestclient import RealGhRestClient
from fr.run.ci_evidence import load_gate_checks
from fr.triage.batch_dispatch import check_config_fresh
from fr.triage.collect import ClientForge, read_config_lenient, read_declared_state_repo
from fr.triage.errors import TriageError
from fr.verification.resolve import resolve_strategy
from fr.workflow.resolve import resolve_workflow
from typer.testing import CliRunner

from tests.unit.settings_repo import git
from tests.unit.test_config_degraded import MINE_CANDIDATE, MINE_LIGHT, PROFILES
from tests.unit.test_config_protection_executors import INSTALL, RULES, SLUG, _quiet_with_config

pytestmark = pytest.mark.own_artifacts

BASE = f"repos/{SLUG}"
CONFIG = f"{BASE}/branches/fr-config"
DEFAULT = f"{BASE}/branches/stable"
RULE = f"{BASE}/rules/branches/"
ORG = f"user/memberships/orgs/{SLUG.split('/')[0]}"


class Site:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.sha = git(root, "rev-parse", "origin/fr-config").strip()
        self.user = {"type": "User", "login": SLUG.split("/")[0], "id": 71}
        self.owner = self.user.copy()
        self.repo = {
            "id": 55,
            "full_name": SLUG,
            "owner": self.owner,
            "private": True,
            "visibility": "private",
            "archived": False,
            "disabled": False,
            "default_branch": "stable",
            "permissions": {"admin": True},
        }
        self.replies: dict[str, Any] = {
            "user": self.user,
            BASE: self.repo,
            CONFIG: {"name": "fr-config", "protected": False, "commit": {"sha": self.sha}},
            DEFAULT: {"name": "stable", "protected": False, "commit": {"sha": "a" * 40}},
            RULE + "fr-config": [],
            RULE + "stable": [],
        }
        self.calls: list[str] = []

    def gh(self, args: list[str]) -> str:
        assert args[:3] == ["api", "--hostname", "github.com"]
        route = args[3]
        self.calls.append(route)
        answer = self.replies[route]
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer)

    def invoke(self, *args: str, ok: bool = True) -> str:
        result = CliRunner().invoke(settings_app, ["trust", *args], catch_exceptions=False)
        assert result.exit_code == (0 if ok else 2), result.output
        return result.output

    def grant(self, *, ok: bool = True) -> str:
        return self.invoke("--grant", "--expect", self.sha, ok=ok)

    def organization(self) -> None:
        self.owner.update(type="Organization", id=81)
        self.user.update(login="owner")
        self.replies[ORG] = {
            "user": self.user,
            "organization": self.owner.copy(),
            "role": "admin",
            "state": "active",
        }

    @property
    def file(self) -> Path:
        return next((Path.home() / ".config/fr").rglob("*.json"))


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> Site:
    home = tmp_path.resolve() / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    root = _quiet_with_config(tmp_path, getattr(request, "param", {}))
    monkeypatch.chdir(root)
    instance = Site(root)
    monkeypatch.setattr(gh, "_run_gh", instance.gh)
    monkeypatch.setattr(trust, "origin", lambda path: SLUG)
    monkeypatch.setattr(protection, "_origin_slug", lambda path: SLUG)
    return instance


def test_inspect_confirm_store_and_remove_offline(site: Site) -> None:
    output = site.invoke()
    assert site.sha in output and "neither" in output and SLUG in output
    assert not (Path.home() / ".config/fr").exists()
    for args in [
        ("--grant",),
        ("--expect", site.sha),
        ("--grant", "--revoke"),
        ("--grant", "--expect", site.sha[:12]),
        ("--grant", "--expect", "b" * 40),
    ]:
        site.invoke(*args, ok=False)
    assert "owner grant" in site.grant()
    assert "owner grant" in site.invoke()
    path = site.file
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert json.loads(path.read_text())["default_branch"] == "stable"
    site.replies.clear()
    site.invoke("--revoke")
    assert not path.exists()


@pytest.mark.parametrize(
    "problem",
    [
        "member",
        "pending",
        "other-org",
        "bot",
        "collaborator",
        "public",
        "internal",
        "disabled",
        "archived",
        "renamed",
        "wrong-default",
        "id",
        "type",
        "classic",
        "partial",
        "default-rules",
        "missing",
        "malformed",
        "forbidden",
        "404",
    ],
)
def test_only_positive_unprotected_personal_or_organization_ownership(
    site: Site, problem: str
) -> None:
    if problem in ("member", "pending", "other-org"):
        site.organization()
        membership = site.replies[ORG]
        if problem == "member":
            membership["role"] = "member"
        elif problem == "pending":
            membership["state"] = "pending"
        else:
            membership["organization"]["id"] += 1
    else:
        mutations: dict[str, tuple[dict[str, Any], str, Any]] = {
            "bot": (site.user, "type", "Bot"),
            "collaborator": (site.user, "id", 11),
            "public": (site.repo, "private", False),
            "internal": (site.repo, "visibility", "internal"),
            "disabled": (site.repo, "disabled", True),
            "archived": (site.repo, "archived", True),
            "renamed": (site.repo, "full_name", "other/name"),
            "wrong-default": (site.repo, "default_branch", "fr-config"),
            "id": (site.repo, "id", True),
            "type": (site.owner, "type", "Bot"),
            "classic": (site.replies[DEFAULT], "protected", True),
            "partial": (site.replies, RULE + "fr-config", [{"type": "deletion"}]),
            "default-rules": (site.replies, RULE + "stable", [{"type": "pull_request"}]),
            "missing": (site.replies[CONFIG], "protected", None),
            "malformed": (site.replies[DEFAULT], "name", "main"),
            "forbidden": (site.replies, RULE + "stable", gh.GhError("secret (HTTP 403)")),
            "404": (site.replies, RULE + "fr-config", gh.GhError("secret (HTTP 404)")),
        }
        target, key, value = mutations[problem]
        target[key] = value
    assert "secret" not in site.grant(ok=False)
    assert not (Path.home() / ".config/fr").exists()


@pytest.mark.parametrize("route", [CONFIG, DEFAULT])
@pytest.mark.parametrize(
    "checks",
    [
        {"enforcement_level": "everyone"},
        {"contexts": ["build"]},
        {"checks": [{"context": "build"}]},
        {"contexts": None},
        "unknown",
    ],
)
def test_classic_summary_cannot_contradict_unprotected_flag(
    site: Site, route: str, checks: object
) -> None:
    site.replies[route]["protection"] = {"enabled": False, "required_status_checks": checks}
    assert "not unprotected" in site.grant(ok=False)


def test_exact_free_plan_for_both_branches_and_active_organization_owner(site: Site) -> None:
    site.organization()
    error = json.loads((RULES / "free-plan.error.json").read_text())
    for branch in ("stable", "fr-config"):
        site.replies[RULE + branch] = gh.GhError(
            error["stderr"], stderr=error["stderr"], stdout=error["stdout"]
        )
    site.grant()
    site.replies[ORG]["role"] = "member"
    assert "neither" in site.invoke()


@pytest.mark.parametrize(
    "problem", ["mode", "parent", "symlink", "hardlink", "extra", "duplicate", "transfer", "reused"]
)
def test_malformed_or_unsafe_storage_and_identity_changes_never_authorize(
    site: Site, problem: str
) -> None:
    site.grant()
    path = site.file
    if problem == "mode":
        path.chmod(0o644)
    elif problem == "parent":
        path.parent.chmod(0o755)
    elif problem == "symlink":
        path.symlink_to(path.rename(site.root / "grant"))
    elif problem == "hardlink":
        (site.root / "grant").hardlink_to(path)
    elif problem == "extra":
        path.write_text(json.dumps({**json.loads(path.read_text()), "allow": True}))
    elif problem == "duplicate":
        path.write_text('{"host":"other",' + path.read_text()[1:])
    elif problem == "transfer":
        site.owner["id"] = site.user["id"] = 91
    else:
        site.repo["id"] += 1
    assert "neither" in site.invoke()


@pytest.mark.parametrize(
    "url",
    [
        "https://else.invalid/a/r",
        "https://github.com@else.invalid/a/r",
        "git@github.com:a/r/other",
        "http://github.com/a/r",
    ],
)
def test_origin_is_not_a_profile_or_an_arbitrary_url(tmp_path: Path, url: str) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "remote", "add", "origin", url)
    assert trust.origin(tmp_path) is None
    git(tmp_path, "remote", "set-url", "origin", f"git@github.com:{SLUG}.git")
    assert trust.origin(tmp_path) == SLUG


FILES = {
    ".fr/ops.yaml": "timeout_seconds: 31\n",
    ".fr/ci.yaml": "gate_checks: [verify]\ntests: ci\n",
    ".fr/profiles.yaml": PROFILES,
    ".fr/candidate-install": "#!/bin/sh\necho reviewed\n",
    ".fr/workflows/fr-goal-light.yaml": MINE_LIGHT,
    ".fr/verifications/candidate.yaml": MINE_CANDIDATE,
}


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_authorized_immutable_consumers_and_bootstrap(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = site.root
    space = quiet_config_space(root)
    site.grant()
    for path in FILES:
        (space.checkout / path).unlink()
    git(root, "replace", site.sha, "HEAD")
    assert "REPO-OVERRIDE" in resolve_workflow("fr-goal-light", root).description
    assert "REPO-OVERRIDE" in resolve_strategy("candidate", root).description
    assert load_gate_checks(root) == ["verify"]
    assert load_ops_config(root).timeout_seconds == 31
    assert profiles_config(root)["profiles"]["dev"]["ops"]
    token = degraded._BUILDING_CLIENT.set(True)
    try:
        assert "forge" not in profiles_config(root)
    finally:
        degraded._BUILDING_CLIENT.reset(token)
    first = tip.export_checked(space, None, "install")
    install = first / ".fr/candidate-install"
    assert install.read_text() == FILES[".fr/candidate-install"]
    install.write_text("changed")
    second = tip.export_checked(space, None, "install")
    assert (second / ".fr/candidate-install").read_text() == FILES[".fr/candidate-install"]
    from fr.verification.effective import install_problem

    assert install_problem(resolve_strategy("candidate", root), root) is None
    git(root, "replace", "-d", site.sha)
    site.invoke("--revoke")
    assert "REPO-OVERRIDE" not in resolve_workflow("fr-goal-light", root).description
    assert "forge" not in profiles_config(root)
    with pytest.raises(protection.ProtectionError):
        tip.export_checked(space, None, "install")


@pytest.mark.parametrize("site", [FILES], indirect=True)
@pytest.mark.parametrize("change", ["tip", "user", "policy", "visibility", "default", "owner"])
def test_warm_decisions_are_not_authority(site: Site, change: str) -> None:
    space = quiet_config_space(site.root)
    site.grant()
    protection.fetch_tip(space, "warm")
    assert protection.read_checked(space, None, "ops", "run") == FILES[".fr/ops.yaml"]
    with pytest.raises(protection.ProtectionError):
        protection.read_checked(space, None, "ops", "run", no_fetch=True)
    with pytest.raises(protection.ProtectionError):
        tip.export_checked(space, None, "run", no_fetch=True)
    if change == "tip":
        site.replies[CONFIG]["commit"]["sha"] = "b" * 40
    elif change == "policy":
        site.replies[DEFAULT]["protected"] = True
    elif change == "visibility":
        site.repo.update(visibility="public", private=False)
    elif change == "default":
        site.repo["default_branch"] = "new"
        site.replies[BASE + "/branches/new"] = {**site.replies[DEFAULT], "name": "new"}
        site.replies[RULE + "new"] = []
    elif change == "user":
        site.user["id"] += 1
    else:
        site.organization()
    assert load_gate_checks(site.root) is None
    assert "forge" not in profiles_config(site.root)
    with pytest.raises(protection.ProtectionError):
        protection.read_checked(space, None, "ops", "run")


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_stale_tracking_and_unavailable_fetch_do_not_supply_guarded_bytes(site: Site) -> None:
    root = site.root
    space = quiet_config_space(root)
    site.grant()
    protection.fetch_tip(space, "prime cache")
    git(root, "update-ref", "refs/remotes/origin/fr-config", "HEAD")
    assert protection.read_checked(space, None, "ops", "run") == FILES[".fr/ops.yaml"]
    git(root.parent / "origin.git", "update-ref", "-d", "refs/heads/fr-config")
    with pytest.raises(protection.UncheckedTipError):
        protection.read_checked(space, None, "ops", "run")


@pytest.mark.parametrize(
    "site",
    [
        {
            **FILES,
            ".fr/workflows/extra.yaml": MINE_LIGHT,
            ".fr/verifications/extra.yaml": MINE_CANDIDATE,
        }
    ],
    indirect=True,
)
def test_manifest_inventory_uses_authorized_snapshot_only(site: Site) -> None:
    from fr.verification.resolve import list_strategies
    from fr.workflow.resolve import discover_names

    site.grant()
    config = quiet_config_space(site.root).dir
    for folder in ("workflows", "verifications"):
        (config / folder / "extra.yaml").rename(config / folder / "dirty.yaml")
    (config / "verifications/candidate.yaml").unlink()
    names = discover_names(site.root)
    assert "extra" in names and "dirty" not in names
    entries = dict(list_strategies(site.root))
    assert entries["extra"] == entries["candidate"] == "repo"
    assert "dirty" not in entries


def test_enforcement_needs_no_owner_identity(site: Site) -> None:
    site.replies[RULE + "fr-config"] = json.loads(
        (RULES / "pull-request-approved-dismiss-stale.json").read_text()
    )
    assert "enforcement" in site.invoke()
    assert "user" not in site.calls and BASE not in site.calls


TRIAGE = "pr_authors: [author]\npost_merge: [deploy]\nqueue:\n  ci: push\n"
TRIAGE_FILES = {**FILES, ".fr/triage.yaml": TRIAGE}


class Reader(RealGhRestClient):
    def __init__(self, site: Site) -> None:
        super().__init__()
        self.site = site
        self.reads: list[str] = []

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        assert repo == SLUG
        if path == ".fr/settings.yaml":
            return "schema: 2\nplacement: quiet\ntriage:\n  state_repo: other/state\n"
        self.reads.append(ref)
        return TRIAGE if ref == self.site.sha else "pr_authors: [other]\npost_merge: [wrong]"

    def branch_rules(self, repo: str, branch: str) -> Any:
        return []


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
def test_forge_only_collection_bound_to_action_and_current_pass(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GH_HOST", raising=False)
    site.grant()
    reader = Reader(site)
    forge = ClientForge(reader)
    config, _ = read_config_lenient(forge, SLUG)
    assert (
        config is not None and config.pr_authors == ["author"] and config.post_merge == ["deploy"]
    )
    assert reader.reads == [site.sha]
    assert read_declared_state_repo(forge, SLUG) is None
    check_config_fresh(config, TRIAGE)
    assert protection.refusal_at(site.root, None, "run post_merge") is None
    with pytest.raises(TriageError):
        check_config_fresh(config, "post_merge: [wrong]")
    config.post_merge[0] = "wrong"
    with pytest.raises(TriageError):
        check_config_fresh(config, TRIAGE.replace("deploy", "wrong"))
    config.post_merge[0] = "deploy"
    check_config_fresh(config, TRIAGE)
    site.invoke("--revoke")
    assert protection.refusal_at(site.root, None, "run post_merge")
    with pytest.raises(TriageError):
        check_config_fresh(config, TRIAGE)


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
def test_prior_facts_cannot_ride_a_new_grant(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GH_HOST", raising=False)
    site.grant()
    forge = ClientForge(Reader(site))
    old, _ = read_config_lenient(forge, SLUG)
    assert old is not None
    check_config_fresh(old, TRIAGE)
    checkout = quiet_config_space(site.root).checkout
    git(checkout, "commit", "--allow-empty", "-qm", "new")
    git(checkout, "push", "-q", "origin", "fr-config")
    site.sha = git(checkout, "rev-parse", "HEAD").strip()
    site.replies[CONFIG]["commit"]["sha"] = site.sha
    site.grant()
    assert protection.refusal_at(site.root, None, "run post_merge")
    latest, _ = read_config_lenient(forge, SLUG)
    with pytest.raises(TriageError):
        check_config_fresh(old, TRIAGE)
    check_config_fresh(latest, TRIAGE)
    assert protection.refusal_at(site.root, None, "run post_merge") is None
    protection.forget()
    assert protection.refusal_at(site.root, None, "run post_merge")
    with pytest.raises(TriageError):
        check_config_fresh(latest, TRIAGE)


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
def test_driver_reload_keeps_live_commands_but_disk_cannot_replay_authority(
    site: Site, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.collect_epics import _index
    from fr.triage.model import (
        Facts,
        Issue,
        IssueClaim,
        PullRequest,
        StaleInProgress,
        load_facts,
        trusted_logins,
    )

    from tests.unit.test_triage_epics import _index as index_body

    monkeypatch.delenv("GH_HOST", raising=False)
    site.grant()
    config, _ = read_config_lenient(ClientForge(Reader(site)), SLUG)
    assert config is not None

    index = _index(
        {"body": index_body(), "author": {"login": "author"}, "authorAssociation": "NONE"},
        config,
        "viewer",
    )
    assert index is not None
    stamp = "2026-12-20T00:00:00Z"
    claim = IssueClaim(
        signer="scope",
        batch="batch",
        claimed=stamp,
        heartbeat=stamp,
        expires=stamp,
        comment_id=12,
        created_at=stamp,
    )
    pr = PullRequest(
        repo=SLUG,
        number=3,
        author="author",
        title="local-title",
        state="OPEN",
        is_draft=False,
        url="url",
    )
    issue = Issue(
        repo=SLUG,
        number=1,
        title="local-issue",
        state="open",
        url="url",
        author="author",
        prs=[pr],
        claims=[claim],
        admit_digest="local-digest",
        admit_read=True,
    )
    closed = StaleInProgress(
        key=f"{SLUG.split('/')[1]}#2", title="local-closed", url="url", state="held", claims=[claim]
    )
    facts = Facts(
        scope=SLUG,
        kind="repo",
        collected_at=stamp,
        repos=[SLUG],
        issues=[issue],
        prs=[pr],
        batch_prs=[pr],
        stale_in_progress=[closed],
        epics={f"{SLUG}#1": index},
        config={SLUG: config},
    )
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(facts.to_json()))
    saved = path.read_text()
    assert "local-" not in saved and "deploy" not in saved and "comment_id" not in saved
    assert json.loads(saved)["epics"] == {}
    restored = load_facts(path)
    assert restored.epics == facts.epics
    assert restored.issues == [issue] and restored.stale_in_progress == [closed]
    assert restored.batch_prs == [pr]
    live = restored.config_for(SLUG)
    assert live.post_merge == ["deploy"]
    assert protection.refusal_at(site.root, None, "run queue") is None
    check_config_fresh(live, TRIAGE)
    assert protection.refusal_at(site.root, None, "run post_merge") is None
    site.invoke("--revoke")
    with pytest.raises(TriageError):
        check_config_fresh(live, TRIAGE)
    reloaded = load_facts(path)
    assert not reloaded.epics
    later = reloaded.config_for(SLUG)
    check_config_fresh(later, TRIAGE, strip_guarded=True)
    assert not later.post_merge and later.queue is None
    assert trusted_logins(later, "viewer") == {"viewer"}


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
def test_a_profile_selected_forge_cannot_attest_to_pins_or_labels(site: Site) -> None:
    from fr.ci_request import _unprotected
    from fr.placement.dispatch_pin import PinHoldError, require_enforced

    from tests.unit.test_config_protection_executors import _Rules

    site.grant()
    other = _Rules()
    assert _unprotected(site.root, other)
    with pytest.raises(PinHoldError):
        require_enforced(site.root, other)  # type: ignore[arg-type]
    assert other.asked == []
    reader = Reader(site)
    reader._host = "enterprise.example.invalid"
    config, _ = read_config_lenient(ClientForge(reader), SLUG)
    assert config is not None and not config.post_merge


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_placement_no_fetch_does_not_skip_guarded_reads(site: Site) -> None:
    from fr.placement.quiet import fetch_switch

    site.grant()
    assert profiles_config(site.root)["profiles"]["dev"]["ops"]
    before = len(site.calls)
    assert fetch_switch(site.root, no_fetch=True) == "quiet"
    assert load_gate_checks(site.root) == ["verify"]
    assert "user" in site.calls[before:]
    site.replies[DEFAULT]["protection"] = {"enabled": True}
    assert load_gate_checks(site.root) is None


def test_private_storage_cannot_be_redirected_to_a_checkout(site: Site) -> None:
    (Path.home() / ".config").symlink_to(site.root, target_is_directory=True)
    site.grant(ok=False)
    assert not (site.root / "fr").exists()


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_unknown_evidence_refuses_execution_without_leaking_gh_output(site: Site) -> None:
    site.grant()
    site.replies[RULE + "stable"] = gh.GhError(
        "secret", stderr="rate limited (HTTP 403)", stdout='{"message":"secret"}'
    )
    with pytest.raises(protection.ProtectionReadError) as error:
        profiles_config(site.root)
    from fr.triage.quota import is_rate_limited

    assert is_rate_limited(str(error.value)) and "secret" not in str(error.value)
    assert "forge" not in profiles_config(site.root, unknown_ok=True)
    assert "secret" not in site.invoke()


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
def test_queue_reads_current_values_and_rejects_reloaded_facts(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.gitseam import Checkout
    from fr.triage.model import Facts
    from fr.triage.queue_exec import required_names

    monkeypatch.delenv("GH_HOST", raising=False)
    site.grant()
    reader = Reader(site)
    config, _ = read_config_lenient(ClientForge(reader), SLUG)
    assert config is not None
    facts = Facts.model_construct(config={SLUG: config})
    assert facts.config_for(SLUG).queue is not None
    assert protection.refusal_at(site.root, None, "run queue") is None
    assert required_names(reader, Checkout.at(site.root), SLUG, "stable") == ["verify"]
    replay = config.model_validate_json(config.model_dump_json())
    facts.config[SLUG] = replay
    assert facts.config_for(SLUG).queue is not None
    assert protection.refusal_at(site.root, None, "run queue")


@pytest.mark.parametrize(
    "site",
    [
        {
            ".fr/verifications/candidate.yaml": MINE_CANDIDATE.replace(
                "install: .fr/candidate-install", "install: echo"
            )
        }
    ],
    indirect=True,
)
def test_retained_override_cannot_run_after_revocation(site: Site) -> None:
    from fr.verification.walk import WalkError

    from tests.unit.test_config_protection_executors import _walk

    site.grant()
    manifest = resolve_strategy("candidate", site.root)
    site.invoke("--revoke")
    with pytest.raises(WalkError, match="lost authority"):
        _walk(site.root, manifest=manifest)


@pytest.mark.parametrize(
    "site", [{".fr/candidate-install": "#!/bin/sh\ntouch ran\n"}], indirect=True
)
def test_shipped_strategy_rechecks_export_after_manifest_lookup(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.verification import resolve
    from fr.verification.walk import WalkError

    from tests.unit.test_config_protection_executors import _walk

    site.grant()
    original = resolve.strategy_identity
    lookups: list[str] = []

    def revoke_after_export(name: str, root: Path) -> tuple[str, str]:
        identity = original(name, root)
        lookups.append(name)
        if len(lookups) == 2:  # the first is before the walk waits for its CPUs
            site.file.unlink()
        return identity

    monkeypatch.setattr(resolve, "strategy_identity", revoke_after_export)
    with pytest.raises(WalkError, match="lost its owner authorization"):
        _walk(site.root)
    assert not (site.root / "ran").exists()


def test_bad_storage_does_not_conceal_real_enforcement(site: Site) -> None:
    site.grant()
    site.file.write_text("invalid")
    site.replies[RULE + "fr-config"] = json.loads(
        (RULES / "pull-request-approved-dismiss-stale.json").read_text()
    )
    output = site.invoke()
    assert "enforcement" in output and site.sha in output and "invalid or unreadable" in output
    site.grant(ok=False)


def test_absent_authorized_profiles_use_the_no_file_service_default(site: Site) -> None:
    from fr.services.resolve import resolve_services

    site.grant()
    assert profiles_config(site.root) == {}
    assert resolve_services(site.root).ci.source == "default"


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_successful_fetch_of_another_tip_is_not_authority(site: Site) -> None:
    site.grant()
    other = git(site.root, "rev-parse", site.sha + "^").strip()
    git(site.root.parent / "origin.git", "update-ref", "refs/heads/fr-config", other)
    assert "does not match" in site.grant(ok=False)
    with pytest.raises(protection.UncheckedTipError, match="does not match"):
        protection.read_checked(quiet_config_space(site.root), None, "ops", "run")


def test_a_settled_tip_is_verified_without_a_second_fetch(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 2026-12-batch-ready-tickets R8: `--no-fetch` starts no git network process, and the
    fetched tip must still be the authenticated one."""
    site.grant()
    space = quiet_config_space(site.root)
    real = protection._git_out

    def offline(where: Path, *args: str) -> str | None:
        assert "fetch" not in args
        return real(where, *args)

    monkeypatch.setattr(protection, "_git_out", offline)
    with protection.settled([(site.root, "refs/remotes/origin/fr-config")]):
        grant = trust.snapshot(space)
        assert grant is not None and grant.sha == site.sha
        git(site.root, "update-ref", "refs/remotes/origin/fr-config", "origin/main")
        with pytest.raises(protection.UncheckedTipError, match="does not match"):
            trust.snapshot(space)
    with pytest.raises(AssertionError):  # outside, it fetches
        trust.snapshot(space)


@pytest.mark.parametrize(
    "site", [{".fr/candidate-install": INSTALL.format(sentinel="authorized")}], indirect=True
)
def test_owner_walk_runs_only_the_authorized_executable(site: Site) -> None:
    from tests.unit.test_config_protection_executors import _walk

    site.grant()
    dirty = quiet_config_space(site.root).dir / "candidate-install"
    dirty.write_text(INSTALL.format(sentinel="dirty"))
    _walk(site.root)
    assert (site.root / "authorized").exists() and not (site.root / "dirty").exists()


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_export_refuses_an_existing_destination(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tempfile

    site.grant()
    mkdtemp = tempfile.mkdtemp

    def occupied(*, prefix: str) -> str:
        path = Path(mkdtemp(prefix=prefix))
        (path / ".fr").mkdir()
        (path / ".fr/candidate-install").write_text("collision")
        return str(path)

    monkeypatch.setattr(tempfile, "mkdtemp", occupied)
    with pytest.raises(protection.UncheckedTipError, match="cannot export"):
        tip.export_checked(quiet_config_space(site.root), None, "install")


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_shipped_walk_refuses_an_override_appearing_after_selection(site: Site) -> None:
    from fr.verification.walk import WalkError

    from tests.unit.test_config_protection_executors import _walk

    manifest = resolve_strategy("candidate", site.root)
    assert "REPO-OVERRIDE" not in manifest.description
    site.grant()
    with pytest.raises(WalkError, match="changed or lost authority"):
        _walk(site.root, manifest=manifest)


@pytest.mark.parametrize("site", [FILES], indirect=True)
def test_default_walk_survives_an_unreadable_installer(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.verification.effective import effective_shape_default

    site.grant()
    entry = trust.entry_at

    def unreadable(space: Any, sha: str, name: str) -> tuple[str, str] | None:
        if name == ".fr/candidate-install":
            raise protection.UncheckedTipError("unreadable installer")
        return entry(space, sha, name)

    monkeypatch.setattr(trust, "entry_at", unreadable)
    with pytest.raises(protection.UncheckedTipError, match="unreadable installer"):
        effective_shape_default("candidate", site.root)


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
def test_missing_exact_switch_is_not_a_missing_optional_config(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GH_HOST", raising=False)
    site.grant()

    class Missing(Reader):
        def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
            if ref == site.sha and path == ".fr/settings.yaml":
                raise gh.GhError("not found (HTTP 404)")
            return super().read_file_at_ref(repo, path, ref)

    with pytest.raises(TriageError, match=site.sha):
        read_config_lenient(ClientForge(Missing(site)), SLUG)


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
def test_retired_release_refusal_survives_the_end_of_the_pass(
    site: Site, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.triage.model import Facts, load_facts

    monkeypatch.delenv("GH_HOST", raising=False)
    site.grant()

    class Retired(Reader):
        def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
            if path == ".fr/triage.yaml":
                return TRIAGE + "  release: workflow\n"
            return super().read_file_at_ref(repo, path, ref)

    config, _ = read_config_lenient(ClientForge(Retired(site)), SLUG)
    assert config is not None
    facts = Facts(
        scope=SLUG,
        kind="repo",
        collected_at="2026-12-20T00:00:00Z",
        repos=[SLUG],
        issues=[],
        config={SLUG: config},
    )
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(facts.to_json()))
    protection.forget()
    stored = load_facts(path)
    assert stored.release_refusal(SLUG) and not stored.config_for(SLUG).post_merge


@pytest.mark.parametrize("site", [TRIAGE_FILES], indirect=True)
@pytest.mark.parametrize("change", ["external-revoke", "protected"])
def test_driver_rechecks_between_collection_reload_and_action(
    site: Site, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: str
) -> None:
    from dataclasses import replace

    from fr.triage.gitseam import Checkout
    from fr.triage.model import Facts, load_facts
    from fr.triage.queue_exec import QueueExecutor
    from fr.triage.wave_queue import QueueAction, QueuePlan

    from tests.unit.test_queue_exec import _eject_ports

    monkeypatch.delenv("GH_HOST", raising=False)
    site.grant()
    config, _ = read_config_lenient(ClientForge(Reader(site)), SLUG)
    assert config is not None
    facts = Facts(
        scope=SLUG,
        kind="repo",
        collected_at="2026-12-20T00:00:00Z",
        repos=[SLUG],
        issues=[],
        config={SLUG: config},
    )
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(facts.to_json()))
    assert load_facts(path).config_for(SLUG).pr_authors == ["author"]
    calls: list[str] = []
    executor = QueueExecutor(
        replace(_eject_ports(calls), repo=SLUG, checkout=Checkout.at(site.root))
    )
    if change == "external-revoke":
        site.file.unlink()
    else:
        site.replies[DEFAULT]["protected"] = True
    action = QueueAction(kind="queue-train", repo=SLUG, detail="train")
    lines = executor.execute(QueuePlan(repo=SLUG, actions=(action,)), None)
    assert not calls and "queue-held" in lines[0]
    with pytest.raises(TriageError, match="re-run"):
        load_facts(path)
