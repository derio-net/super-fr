"""`fr release protection --from-json` (spec 2026-12-09-quiet-cutover R55, review p5-sec-6):
release.py reads the `fr-config` branch's effective rules with its own token and hands them
to fr, which judges them credential-free by the one rule check (`fr.config.protection`)."""

from __future__ import annotations

import json
from pathlib import Path

from fr.cli import app
from typer.testing import CliRunner

runner = CliRunner()

GOOD = [
    {"type": "pull_request", "parameters": {"required_approving_review_count": 1,
                                            "dismiss_stale_reviews_on_push": True}},
    {"type": "non_fast_forward"},
    {"type": "deletion"},
]  # fmt: skip


def _ask(tmp_path: Path, rules: object) -> tuple[int, dict[str, object]]:
    facts = tmp_path / "rules.json"
    facts.write_text(json.dumps(rules))
    res = runner.invoke(app, ["release", "protection", "--from-json", str(facts), "--json"])
    return res.exit_code, json.loads(res.stdout)


def test_an_enforced_rule_set_passes(tmp_path: Path) -> None:
    code, doc = _ask(tmp_path, GOOD)
    assert code == 0 and doc == {"enforced": True, "reason": None}


def test_a_missing_rule_names_why(tmp_path: Path) -> None:
    code, doc = _ask(tmp_path, [r for r in GOOD if r["type"] != "deletion"])
    assert code == 1 and doc["enforced"] is False and "deletion" in str(doc["reason"])


def test_no_rules_and_a_non_list_are_not_enforced(tmp_path: Path) -> None:
    assert _ask(tmp_path, [])[0] == 1
    assert _ask(tmp_path, {"message": "Not Found"})[0] == 1


def test_a_stale_approval_is_not_enforced(tmp_path: Path) -> None:
    rules = [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}},
             {"type": "non_fast_forward"}, {"type": "deletion"}]  # fmt: skip
    code, doc = _ask(tmp_path, rules)
    assert code == 1 and "later push" in str(doc["reason"])
