"""`approvers:` in `.fr/triage.yaml`: who may approve a merge (batch-only-operator-approves R1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr.config.protection import GUARDED_TRIAGE_KEYS, without_guarded
from fr.triage import config_trust
from fr.triage.collect import collect_facts
from fr.triage.model import Facts, Scope, TriageConfig, load_facts, parse_triage_config
from pydantic import ValidationError

from tests.unit.triage_fixtures import NOW, FakeForge, _issue

REPO = "example-org/beta"


def test_the_list_parses_and_an_absent_one_is_none() -> None:
    assert parse_triage_config({"approvers": ["Alice", "bob"]})[0].approvers == ["Alice", "bob"]
    assert parse_triage_config({})[0].approvers is None


@pytest.mark.parametrize("value", [[], "alice", None, [1], ["alice", "  "], {"a": 1}, [None]])
def test_a_list_that_names_no_login_refuses_the_file(value: Any) -> None:
    with pytest.raises(ValidationError, match="approvers"):
        parse_triage_config({"approvers": value})


def test_collect_skips_a_repo_whose_list_is_invalid_and_says_why() -> None:
    names = ["alpha", "beta"]
    forge = FakeForge(
        repos=[{"name": n, "isArchived": False} for n in names],
        issues={f"example-org/{n}": [_issue(1, title=n)] for n in names},
        prs={f"example-org/{n}": [] for n in names},
        file_bodies={(REPO, ".fr/triage.yaml", "HEAD"): "approvers: []\n"},
    )
    facts = collect_facts(forge, Scope(kind="org", target="example-org"), now=NOW)
    ((repo, reason),) = [(s.repo, s.reason) for s in facts.skipped]
    assert repo == REPO and "approvers" in reason and "at least one" in reason


def test_an_unprotected_configuration_branch_keeps_the_list() -> None:
    assert "approvers" not in GUARDED_TRIAGE_KEYS
    assert without_guarded({"approvers": ["alice"], "queue": {}}) == {"approvers": ["alice"]}


def test_the_list_survives_facts_of_a_repo_read_on_an_owners_grant(tmp_path: Path) -> None:
    config = TriageConfig(approvers=["Alice"], post_merge=["make"])
    config._owner_repo = REPO
    facts = Facts(scope=REPO, kind="repo", collected_at="2026-12-20T00:00:00Z", repos=[REPO],
                  issues=[], config={REPO: config})  # fmt: skip
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(facts.to_json()), encoding="utf-8")
    config_trust.forget()  # another process reads it
    stored = load_facts(path).config_for(REPO)
    assert stored.approvers == ["Alice"] and stored.post_merge == []


def test_a_facts_file_with_no_list_reads_none(tmp_path: Path) -> None:
    facts = Facts(scope=REPO, kind="repo", collected_at="2026-12-20T00:00:00Z", repos=[REPO],
                  issues=[], config={REPO: TriageConfig()})  # fmt: skip
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(facts.to_json()), encoding="utf-8")
    assert load_facts(path).config_for(REPO).approvers is None
