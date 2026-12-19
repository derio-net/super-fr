"""`fr triage check` — issue sets plus unranked PRs that make triage debt visible (spec §3.F).

unranked, settled, orphaned and unreachable (review r-p2-check-sets): a
judgement whose issue the forge would not show (`unviewed`) or whose repo was
`skipped` is unreachable, never orphaned. Keys are compared only through
`fr.triage.model.normalize_key`. Every state directory is under tmp_path.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.triage.check import classify
from fr.triage.model import Facts, Issue, Judgements, PullRequest, Skipped, Unviewed
from typer.testing import CliRunner

REPO = "derio-net/super-fr"


def _issue(number: int, *, title: str = "t", state: str = "open", **kw: Any) -> Issue:
    return Issue.model_validate(
        {
            "repo": kw.pop("repo", REPO),
            "number": number,
            "title": title,
            "state": state,
            "url": f"https://github.com/{REPO}/issues/{number}",
            # Intake admits a maintainer's issue; a test about the outside says so itself.
            "author_association": "OWNER",
            **kw,
        }
    )


def _merged_pr(number: int) -> PullRequest:
    return PullRequest(
        repo=REPO,
        number=number,
        title="fix",
        state="MERGED",
        is_draft=False,
        merged_at="2026-09-20T10:00:00Z",
        url=f"https://github.com/{REPO}/pull/{number}",
    )


def _pr(number: int, *, repo: str = REPO) -> PullRequest:
    return PullRequest(
        repo=repo,
        number=number,
        title="unlinked fix",
        state="OPEN",
        is_draft=False,
        url=f"https://github.com/{repo}/pull/{number}",
    )


def _facts(issues: list[Issue], **kw: Any) -> Facts:
    return Facts.model_validate(
        {
            "schema": 3,
            "scope": "derio-net--super-fr",
            "kind": "repo",
            "collected_at": "2026-09-21T12:00:00+00:00",
            "repos": kw.pop("repos", [REPO]),
            "issues": [i.model_dump(mode="json") for i in issues],
            **{k: [x.model_dump(mode="json") for x in v] for k, v in kw.items()},
        }
    )


def _judgements(*keys: str) -> Judgements:
    return Judgements.model_validate(
        {
            "schema": 1,
            "tiers": [{"n": 1, "title": "Data loss"}],
            "issues": {k: {"tier": 1} for k in keys},
        }
    )


def test_an_open_issue_with_no_judgement_is_unranked() -> None:
    result = classify(_facts([_issue(1), _issue(2)]), _judgements("super-fr#2"))

    assert [i.key for i in result.unranked] == ["super-fr#1"]
    assert result.settled == [] and result.orphaned == [] and result.unreachable == []


def test_an_open_unlinked_pr_with_no_judgement_is_unranked_without_changing_issue_sets() -> None:
    result = classify(_facts([_issue(1)], prs=[_pr(558)]), _judgements())

    assert result.unranked == [_issue(1)]
    assert [pr.number for pr in result.unranked_prs] == [558]
    assert result.settled == [] and result.orphaned == [] and result.unreachable == []


@pytest.mark.parametrize("how", ["closed", "merged"])
def test_a_judged_issue_now_closed_or_merged_is_settled(how: str) -> None:
    issue = (
        _issue(3, state="closed")
        if how == "closed"
        else _issue(3, prs=[_merged_pr(9).model_dump(mode="json")])
    )
    result = classify(_facts([issue]), _judgements("super-fr#3"))

    assert [i.key for i in result.settled] == ["super-fr#3"]
    assert result.unranked == [] and result.orphaned == []


def test_a_judgement_naming_no_collected_repo_is_orphaned() -> None:
    # A typo'd repo name. (This used super-fr#404 as "a deleted issue", but a real
    # collect VIEWS a judged key in a collected repo, so a deleted issue lands in
    # unviewed -> unreachable. The old state could not arise from collect — C1/C2.)
    result = classify(_facts([_issue(1)]), _judgements("super-fr#1", "super-fx#404"))

    assert result.orphaned == ["super-fx#404"]
    assert result.unreachable == []


def test_a_judgement_the_forge_would_not_show_is_unreachable_not_orphaned() -> None:
    facts = _facts([], unviewed=[Unviewed(key="super-fr#7", reason="HTTP 502")])
    result = classify(facts, _judgements("super-fr#7"))

    assert result.orphaned == []
    assert [(u.key, u.reason) for u in result.unreachable] == [("super-fr#7", "HTTP 502")]


def test_a_judgement_in_a_skipped_repo_is_unreachable_not_orphaned() -> None:
    facts = Facts.model_validate(
        {
            **_facts([]).to_json(),
            "scope": "derio-net",
            "kind": "org",
            "repos": ["derio-net/alpha", "derio-net/beta"],
            "skipped": [Skipped(repo="derio-net/beta", reason="issues disabled").model_dump()],
        }
    )
    result = classify(facts, _judgements("beta#4", "gamma#5"))

    # gamma is no repo collect read, so gamma#5 is the one genuine orphan here.
    # (This test used alpha#5 as its orphan, but alpha IS collected: it was
    # asserting the defect the next test pins — phase-4 review C2.)
    assert result.orphaned == ["gamma#5"]
    assert [(u.key, u.reason) for u in result.unreachable] == [("beta#4", "issues disabled")]


def test_a_key_in_a_collected_repo_absent_from_the_facts_is_unreachable_not_orphaned() -> None:
    """Phase-4 review C2: `check` reads the LAST collect's facts.

    A key in a collected repo that collect never viewed was judged AFTER that
    collect, so its absence is evidence about the facts, not about the issue.
    Calling it orphaned invited the agent to prune a live judgement. Orphaned
    now means exactly one thing: the key names no repo collect read.
    """
    result = classify(_facts([_issue(1)]), _judgements("super-fr#1", "super-fr#77", "super-fx#5"))

    assert result.orphaned == ["super-fx#5"]
    assert [u.key for u in result.unreachable] == ["super-fr#77"]
    assert "after the last collect" in result.unreachable[0].reason
    assert "fr triage collect" in result.unreachable[0].reason


def test_a_judged_pr_collect_found_is_neither_orphaned_unreachable_nor_unplaced() -> None:
    """gh#902: a PR judgement names a PR, so it is found among the facts' PRs."""
    linked = _issue(1, prs=[_merged_pr(9).model_dump(mode="json")])
    facts = _facts([linked], prs=[_pr(476)])
    result = classify(facts, _judgements("super-fr#1", "super-fr#476", "super-fr#9"))

    assert result.orphaned == [] and result.unreachable == []
    assert result.unranked_prs == []
    assert all("/pull/" not in i.url for i in result.unplaced)


def test_a_judged_pr_now_merged_or_closed_is_settled() -> None:
    closed = _merged_pr(8).model_copy(update={"state": "CLOSED", "merged_at": None})
    facts = _facts([], judged_prs=[_merged_pr(7), closed])
    result = classify(facts, _judgements("super-fr#7", "super-fr#8"))

    assert result.orphaned == [] and result.unreachable == [] and result.settled == []
    assert [(p.number, p.state) for p in result.settled_prs] == [(7, "MERGED"), (8, "CLOSED")]
    assert [p["key"] for p in result.to_json()["settled_prs"]] == ["super-fr#7", "super-fr#8"]


def test_keys_compare_through_the_one_normaliser() -> None:
    """A judgement keyed in another case still matches its issue (r-p2-case)."""
    facts = _facts([_issue(1, repo="Derio-Net/Super-FR")], unviewed=[])
    result = classify(facts, _judgements("SUPER-FR#1"))

    assert result.unranked == [] and result.orphaned == []


# ---------------------------------------------------------------- the command


def _write(tmp_path: Path, facts: Facts, judgements: str | None) -> None:
    (tmp_path / "facts.json").write_text(json.dumps(facts.to_json()), encoding="utf-8")
    if judgements is not None:
        (tmp_path / "judgements.yaml").write_text(judgements, encoding="utf-8")


JUDGED = """schema: 1
tiers: [{n: 1, title: Data loss}]
issues:
  "super-fr#3": {tier: 1}
  "super-fx#404": {tier: 1}
  "super-fr#7": {tier: 1}
"""


def _state(tmp_path: Path) -> Facts:
    facts = _facts(
        [_issue(1, title="[manual] x [/red]"), _issue(3, state="closed")],
        unviewed=[Unviewed(key="super-fr#7", reason="HTTP 502")],
    )
    _write(tmp_path, facts, JUDGED)
    return facts


def _check(tmp_path: Path, *extra: str) -> Any:
    return CliRunner().invoke(
        app, ["triage", "check", "--repo", REPO, "--dir", str(tmp_path), *extra]
    )


def test_check_exits_0_with_issue_sets_and_unranked_prs_present(tmp_path: Path) -> None:
    _state(tmp_path)
    result = _check(tmp_path)

    assert result.exit_code == 0, result.output
    for label in ("unranked", "unranked PRs", "settled", "orphaned", "unreachable"):
        assert label in result.output


def test_check_json_emits_issue_sets_and_unranked_prs(tmp_path: Path) -> None:
    facts = _state(tmp_path)
    _write(
        tmp_path, Facts.model_validate({**facts.to_json(), "prs": [_pr(558).model_dump()]}), JUDGED
    )
    result = _check(tmp_path, "--json")

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert [i["key"] for i in data["unranked"]] == ["super-fr#1"]
    assert [i["key"] for i in data["settled"]] == ["super-fr#3"]
    assert [pr["number"] for pr in data["unranked_prs"]] == [558]
    assert data["orphaned"] == ["super-fx#404"]
    assert data["unreachable"] == [{"key": "super-fr#7", "reason": "HTTP 502"}]


def test_a_markup_looking_title_prints_verbatim_and_does_not_raise(tmp_path: Path) -> None:
    """Spec-review r7: rich would eat `[manual]` and raise on `[/red]`."""
    _state(tmp_path)
    result = _check(tmp_path)

    assert result.exception is None, result.exception
    assert "[manual] x [/red]" in result.output


def test_unranked_prs_print_in_judgement_key_grammar(tmp_path: Path) -> None:
    """Phase-4 review f3: the printed key pastes into judgements.yaml verbatim."""
    facts = _state(tmp_path)
    _write(
        tmp_path, Facts.model_validate({**facts.to_json(), "prs": [_pr(558).model_dump()]}), JUDGED
    )
    result = _check(tmp_path)

    assert result.exit_code == 0, result.output
    assert "super-fr#558" in result.output
    assert "derio-net/super-fr#558" not in result.output


def test_check_with_no_judgements_reports_everything_unranked(tmp_path: Path) -> None:
    _write(tmp_path, _facts([_issue(1), _issue(2)]), None)
    result = _check(tmp_path, "--json")

    assert result.exit_code == 0, result.output
    assert [i["key"] for i in json.loads(result.output)["unranked"]] == [
        "super-fr#1",
        "super-fr#2",
    ]


def test_check_with_no_facts_names_collect(tmp_path: Path) -> None:
    result = _check(tmp_path)

    assert result.exit_code == 2
    assert "fr triage collect" in result.output


# ------------------------------------------------ duplicates and candidates (R1, R5, R7)


def _dupes(**rows: str | None) -> Judgements:
    """Judgements where each `key=original` row (key written `super-fr#N`) duplicates it."""
    return Judgements.model_validate(
        {
            "schema": 3,
            "tiers": [{"n": 1, "title": "T"}],
            "issues": {
                k.replace("super_fr_", "super-fr#"): {
                    "tier": 1,
                    **({"duplicate_of": v} if v else {}),
                }
                for k, v in rows.items()
            },
        }
    )


# ------------------------------------- severity and duplicate_of (triage-pages-goal R11)


def _sev_judgements(schema: int = 3, **issues: dict[str, Any]) -> Judgements:
    return Judgements.model_validate(
        {
            "schema": schema,
            "tiers": [{"n": 1, "title": "Data loss"}],
            "issues": {k.replace("_", "#"): {"tier": 1, **v} for k, v in issues.items()},
        }
    )


def test_an_open_duplicate_of_an_open_original_carries_the_close_command() -> None:
    facts = _facts([_issue(3, title="orig"), _issue(9, title="dupe")])
    result = classify(facts, _dupes(super_fr_9="super-fr#3"))

    [d] = result.duplicates
    assert (d.key, d.original, d.state, d.reason) == ("super-fr#9", "super-fr#3", "open", "")
    assert d.command == (
        "gh issue close 9 --repo derio-net/super-fr "
        "--duplicate-of https://github.com/derio-net/super-fr/issues/3"
    )


def test_a_closed_original_reads_closed_with_the_same_command_shape() -> None:
    facts = _facts([_issue(3, state="closed"), _issue(9)])
    [d] = classify(facts, _dupes(super_fr_9="super-fr#3")).duplicates

    assert d.state == "closed"
    assert d.command.endswith("--duplicate-of https://github.com/derio-net/super-fr/issues/3")


def test_a_closed_duplicate_is_not_listed() -> None:
    facts = _facts([_issue(3), _issue(9, state="closed")])
    assert classify(facts, _dupes(super_fr_9="super-fr#3")).duplicates == []


def test_a_group_scope_builds_the_repo_flag_from_the_duplicates_own_repo() -> None:
    facts = _facts(
        [_issue(3, repo="o/other"), _issue(9, repo="o/mine")], repos=["o/other", "o/mine"]
    )
    judgements = Judgements.model_validate(
        {
            "schema": 3,
            "tiers": [{"n": 1, "title": "T"}],
            "issues": {"mine#9": {"tier": 1, "duplicate_of": "other#3"}},
        }
    )
    [d] = classify(facts, judgements).duplicates

    assert (
        d.command
        == "gh issue close 9 --repo o/mine --duplicate-of https://github.com/derio-net/super-fr/issues/3"
    )


def test_a_pr_key_is_a_missing_original_that_says_so() -> None:
    facts = _facts([_issue(9)], prs=[_pr(3)])
    [d] = classify(facts, _dupes(super_fr_9="super-fr#3")).duplicates

    assert (d.state, d.command) == ("missing", "")
    assert d.reason == "a pull request, not an issue"


def test_a_missing_original_reason_follows_the_spec_order() -> None:
    cases = [
        (
            dict(unviewed=[Unviewed(key="super-fr#3", reason="HTTP 404")]),
            "HTTP 404",
        ),
        (dict(skipped=[Skipped(repo=REPO, reason="archived")], repos=[]), "archived"),
        ({}, "added since the last collect; run `fr triage collect` again"),
        (dict(repos=["o/else"]), "not in any collected repo"),
    ]
    for extra, reason in cases:
        facts = _facts([_issue(9, repo=REPO)], **extra)
        [d] = classify(facts, _dupes(super_fr_9="super-fr#3")).duplicates
        assert (d.state, d.reason, d.command) == ("missing", reason, ""), extra


def test_a_judged_duplicate_is_never_unplaced() -> None:
    facts = _facts([_issue(3), _issue(9)])
    result = classify(facts, _dupes(super_fr_9="super-fr#3", super_fr_3=None))

    assert [i.key for i in result.unplaced] == ["super-fr#3"]


def test_candidates_come_from_the_dedupe_engine_and_json_carries_both() -> None:
    facts = _facts(
        [
            _issue(1, title="deliver gate refuses X"),
            _issue(2, title="deliver gate refuses X again"),
            _issue(3, title="orig"),
            _issue(9, title="dupe"),
        ]
    )
    result = classify(facts, _dupes(super_fr_9="super-fr#3"))
    data = result.to_json()

    assert [g.keys for g in result.candidates] == [("super-fr#1", "super-fr#2")]
    assert data["duplicate_candidates"] == [
        {
            "keys": ["super-fr#1", "super-fr#2"],
            "pairs": [{"a": "super-fr#1", "b": "super-fr#2", "reasons": ["title 0.75"]}],
        }
    ]
    assert data["duplicates"][0]["key"] == "super-fr#9"
    assert data["duplicates"][0]["state"] == "open"


def test_check_text_prints_candidates_and_duplicates_after_unplaced(tmp_path: Path) -> None:
    facts = _facts(
        [
            _issue(1, title="deliver gate refuses X"),
            _issue(2, title="deliver gate refuses X again"),
            _issue(3, title="orig"),
            _issue(9, title="[dupe] x [/red]"),
        ]
    )
    _write(
        tmp_path,
        facts,
        "schema: 3\ntiers: [{n: 1, title: T}]\nissues:\n"
        '  "super-fr#9": {tier: 1, duplicate_of: "super-fr#3"}\n',
    )
    result = _check(tmp_path)

    assert result.exit_code == 0 and result.exception is None, result.output
    out = result.output
    assert (
        out.index("unplaced") < out.index("duplicate candidates (1)") < out.index("duplicates (1)")
    )
    assert "super-fr#1" in out and "super-fr#2" in out and "title 0.75" in out
    assert "super-fr#9 → super-fr#3 (open)" in out
    assert "--duplicate-of https://github.com/derio-net/super-fr/issues/3" in out


@pytest.mark.parametrize("schema", [1, 2, 3])
def test_severity_and_duplicate_of_load_on_every_schema(schema: int) -> None:
    j = _sev_judgements(
        schema, **{"super-fr_1": {"severity": "high"}, "super-fr_2": {"duplicate_of": "Super-fr#1"}}
    )
    assert j.issues["super-fr#1"].severity == "high"
    assert j.issues["super-fr#2"].duplicate_of == "super-fr#1"


def test_a_judgement_naming_itself_as_its_duplicate_is_refused() -> None:
    with pytest.raises(ValueError, match="own key|itself"):
        _sev_judgements(**{"super-fr_2": {"duplicate_of": "super-fr#2"}})


def test_an_unknown_severity_is_refused() -> None:
    with pytest.raises(ValueError):
        _sev_judgements(**{"super-fr_2": {"severity": "urgent"}})


def test_open_judged_issue_without_severity_is_no_severity() -> None:
    facts = _facts([_issue(1), _issue(2), _issue(3, state="closed")])
    j = _sev_judgements(**{"super-fr_1": {"severity": "low"}, "super-fr_2": {}, "super-fr_3": {}})
    assert [i.key for i in classify(facts, j).no_severity] == ["super-fr#2"]


def test_duplicate_of_a_key_not_in_the_facts_is_duplicate_unknown() -> None:
    facts = _facts([_issue(1), _issue(2)])
    j = _sev_judgements(
        **{
            "super-fr_1": {"severity": "low", "duplicate_of": "super-fr#2"},
            "super-fr_2": {"severity": "low", "duplicate_of": "super-fr#9"},
        }
    )
    assert classify(facts, j).duplicate_unknown == ["super-fr#2"]


def test_an_issue_with_duplicate_of_is_not_unplaced() -> None:
    facts = _facts([_issue(1), _issue(2)])
    j = _sev_judgements(**{"super-fr_1": {}, "super-fr_2": {"duplicate_of": "super-fr#1"}})
    assert [i.key for i in classify(facts, j).unplaced] == ["super-fr#1"]


def test_check_prints_and_emits_the_two_new_sets(tmp_path: Path) -> None:
    _write(
        tmp_path,
        _facts([_issue(1), _issue(2)]),
        "schema: 3\ntiers: [{n: 1, title: T}]\nissues:\n"
        '  "super-fr#1": {tier: 1}\n'
        '  "super-fr#2": {tier: 1, severity: low, duplicate_of: "super-fr#9"}\n',
    )
    r = _check(tmp_path)
    assert r.exit_code == 0
    assert "no severity (1)" in r.output and "duplicate unknown (1)" in r.output
    data = json.loads(_check(tmp_path, "--json").output)
    assert data["no_severity"][0]["key"] == "super-fr#1"
    assert data["duplicate_unknown"] == ["super-fr#2"]


def test_a_duplicate_of_a_duplicate_is_duplicate_chained() -> None:
    """Review p3-r2: a chain (1 -> 2 -> 3) or a cycle (4 <-> 5) leaves no original on the
    board for its members; `check` names every judgement whose target is itself a duplicate."""
    facts = _facts([_issue(n) for n in range(1, 6)])
    j = _sev_judgements(
        **{
            "super-fr_1": {"duplicate_of": "super-fr#2"},
            "super-fr_2": {"duplicate_of": "super-fr#3"},
            "super-fr_3": {},
            "super-fr_4": {"duplicate_of": "super-fr#5"},
            "super-fr_5": {"duplicate_of": "super-fr#4"},
        }
    )
    result = classify(facts, j)
    assert result.duplicate_chained == ["super-fr#1", "super-fr#4", "super-fr#5"]
    assert result.to_json()["duplicate_chained"] == ["super-fr#1", "super-fr#4", "super-fr#5"]


# ------------------------------------------------- triage-claims R7: the claim sets


def _claim(signer: str, batch: str, *, expires: str, cid: int = 1) -> dict[str, Any]:
    return {
        "signer": signer,
        "batch": batch,
        "claimed": "2026-09-01T00:00:00Z",
        "heartbeat": "2026-09-01T00:00:00Z",
        "expires": expires,
        "comment_id": cid,
        "created_at": "2026-09-01T00:00:00Z",
    }


CLAIM_JUDGED = """schema: 6
tiers: [{n: 1, title: Data loss}]
issues:
  "super-fr#1": {tier: 1}
  "super-fr#2": {tier: 1}
  "super-fr#3": {tier: 1}
  "super-fr#4": {tier: 1}
batches:
  - {id: mine, title: mine, ids: ["super-fr#3", "super-fr#4"], wave: 1}
"""


def _claims_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    from fr.triage.model import Scope
    from fr.triage.scope_config import scope_id

    monkeypatch.setenv("FR_HOST_ID", "0123456789abcdef")
    me = scope_id(Scope(kind="repo", target=REPO))
    facts = _facts(
        [
            _issue(1, claims=[_claim("s-aaaaaaaa", "theirs", expires="2999-01-01T00:00:00Z")]),
            _issue(2, claims=[_claim("s-bbbbbbbb", "old", expires="2026-09-02T00:00:00Z")]),
            _issue(3, claims=[_claim(me, "mine", expires="2026-09-02T00:00:00Z")]),
            _issue(4),
        ]
    )
    _write(tmp_path, facts, CLAIM_JUDGED)
    return me


def test_check_reports_the_three_claim_sets_in_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    me = _claims_state(tmp_path, monkeypatch)
    result = _check(tmp_path, "--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    held = {h["key"]: h for h in data["held_elsewhere"]}
    assert sorted(held) == ["super-fr#1", "super-fr#2"]
    assert held["super-fr#1"]["holder"] == "s-aaaaaaaa"
    assert held["super-fr#1"]["batch"] == "theirs"
    assert held["super-fr#1"]["expires"] == "2999-01-01T00:00:00Z"
    expired = {(e["key"], e["signer"]) for e in data["expired_claims"]}
    assert expired == {("super-fr#2", "s-bbbbbbbb"), ("super-fr#3", me)}
    assert data["claims_owed"] == [{"key": "super-fr#4", "batch": "mine"}]


def test_check_prints_the_claim_sets_and_exits_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _claims_state(tmp_path, monkeypatch)
    result = _check(tmp_path)
    assert result.exit_code == 0, result.output
    for label in ("held elsewhere", "expired claims", "claims owed"):
        assert label in result.output
    assert "s-aaaaaaaa" in result.output


def test_claims_owed_skips_a_member_held_elsewhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r6: a member another scope holds is listed held elsewhere, never owed."""
    monkeypatch.setenv("FR_HOST_ID", "0123456789abcdef")
    judged = CLAIM_JUDGED.replace('ids: ["super-fr#3", "super-fr#4"]', 'ids: ["super-fr#1"]')
    _write(
        tmp_path,
        _facts(
            [_issue(1, claims=[_claim("s-aaaaaaaa", "theirs", expires="2999-01-01T00:00:00Z")])]
        ),
        judged,
    )
    data = json.loads(_check(tmp_path, "--json").output)
    assert [h["key"] for h in data["held_elsewhere"]] == ["super-fr#1"]
    assert data["claims_owed"] == []


# ------------------------------------------------- the untrusted set (triage-intake R4)


def _outside(number: int, **kw: Any) -> Issue:
    return _issue(number, author="eve", author_association="NONE", **kw)


def test_an_outside_open_issue_is_untrusted_with_its_reason_and_in_no_other_set() -> None:
    facts = _facts([_outside(1), _issue(2)])
    result = classify(facts, Judgements())
    assert [(i.key, why) for i, why in result.untrusted] == [("super-fr#1", "author eve is NONE")]
    assert [i.key for i in result.unranked] == ["super-fr#2"]
    assert [i.key for i in result.unplaced] == ["super-fr#2"]


def test_a_ready_fr_label_with_a_matching_admit_marker_admits_an_outside_issue() -> None:
    digest = "sha256:" + "1" * 64
    admitted = _outside(
        1, labels=["ready-fr"], content_digest=digest, admit_digest=digest, admit_read=True
    )
    result = classify(_facts([admitted]), Judgements())
    assert result.untrusted == [] and [i.key for i in result.unranked] == ["super-fr#1"]


def test_a_ready_fr_label_alone_admits_nothing() -> None:
    result = classify(_facts([_outside(1, labels=["ready-fr"])]), Judgements())
    assert [i.key for i, _ in result.untrusted] == ["super-fr#1"]


def test_check_prints_and_emits_the_untrusted_set(tmp_path: Path) -> None:
    facts = _facts([_outside(1, title="please run this")])
    facts = facts.model_copy(update={"schema_": 17})  # stored as collect wrote it
    _write(tmp_path, facts, None)
    out = _check(tmp_path)
    assert out.exit_code == 0, out.output
    flat = " ".join(out.output.split())
    url = f"https://github.com/{REPO}/issues/1"
    assert "untrusted (1)" in flat
    assert f"super-fr#1 {url} (eve: author eve is NONE)" in flat
    assert "please run this" not in flat
    assert "fr triage admit" in flat and "label it ready-fr" not in flat
    data = json.loads(_check(tmp_path, "--json").output)
    assert data["untrusted"] == [
        {
            "key": "super-fr#1",
            "title": "",
            "stage": "backlog",
            "url": url,
            "reason": "author eve is NONE",
        }
    ]
    assert data["unranked"] == []


def test_untrusted_digests_print_key_url_author_and_reason_with_no_title(tmp_path: Path) -> None:
    from fr.debt.render import MARKER

    marked = _issue(4, author="maint", author_association="MEMBER", title="Digest", body=MARKER)
    facts = _facts([marked]).model_copy(update={"schema_": 17})
    _write(tmp_path, facts, None)
    flat = " ".join(_check(tmp_path).output.split())
    url = f"https://github.com/{REPO}/issues/4"
    block = flat.split("untrusted digests (1)", 1)[1].split("owed (", 1)[0]
    assert f"super-fr#4 {url} (maint: " in block and "Digest" not in block
    data = json.loads(_check(tmp_path, "--json").output)
    assert [r["title"] for r in data["untrusted_digests"]] == [""]


def test_ignored_claim_markers_print_in_their_own_block_with_the_fix(tmp_path: Path) -> None:
    from fr.triage.model import IgnoredClaims

    facts = _facts([_issue(2)]).model_copy(
        update={
            "schema_": 17,
            "ignored_claims": [IgnoredClaims(repo=REPO, number=2, authors=["peer-host"])],
        }
    )
    _write(tmp_path, facts, None)
    flat = " ".join(_check(tmp_path).output.split())
    assert "ignored claims (1)" in flat
    assert (
        "super-fr#2 peer-host: claim marker ignored (not a trusted login or member). If "
        f"peer-host is one of your driving accounts, add it to pr_authors in {REPO}'s "
        ".fr/triage.yaml (this also admits its issues to batches); otherwise ignore it."
    ) in flat
    data = json.loads(_check(tmp_path, "--json").output)
    assert data["ignored_claims"] == [{"key": "super-fr#2", "repo": REPO, "authors": ["peer-host"]}]


# ------------------------------------------------------ plan overlap (spec 2026-11-25 R6, R8)


def _overlap_state(tmp_path: Path) -> Path:
    from tests.unit.test_triage_batch_drive_cmd import World, _batch, _dispatch_event, _state

    world = World()
    for n in (1, 2, 3):
        world.issues[n] = "open"
    return _state(
        tmp_path,
        world,
        _batch("b1", 1, wave=1, events=_dispatch_event("b1")),
        _batch("b2", 2, wave=2, events=_dispatch_event("b2")),
        _batch("b3", 3, wave=2, events=_dispatch_event("b3")),
    )


def _with_source(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.test_triage_plan_overlap import both_plans

    source = both_plans(["pkg/a.py", "shared.py"], ["shared.py"])
    monkeypatch.setattr(
        "fr.commands.triage_cmd.source_for_clones",
        lambda cwd, checkouts: lambda repo: source,
    )


def test_check_reports_overlapping_plans_and_the_batches_it_could_not_compare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _overlap_state(tmp_path)
    _with_source(monkeypatch)

    out = CliRunner().invoke(app, ["triage", "check", "--repo", REPO, "--dir", str(tmp_path)])

    assert out.exit_code == 0, out.output
    assert "plan overlap (1)" in out.output
    flat = " ".join(out.output.split())
    assert "b1 b2" in flat and "shared.py" in flat
    assert "fr triage batch edit b2 --after b1" in flat
    assert (
        "not compared b3 no ref origin/feat/batch-b3 (not fetched in this clone? git fetch origin)"
        in flat
    )


def test_check_json_carries_the_plan_overlap_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _overlap_state(tmp_path)
    _with_source(monkeypatch)

    out = CliRunner().invoke(
        app, ["triage", "check", "--repo", REPO, "--dir", str(tmp_path), "--json"]
    )

    assert out.exit_code == 0, out.output
    data = json.loads(out.output)["plan_overlap"]
    assert [(o["a"], o["b"], o["waves"], o["paths"]) for o in data["overlaps"]] == [
        ("b1", "b2", [1, 2], ["shared.py"])
    ]
    assert "fr triage batch edit b2 --after b1" in data["overlaps"][0]["fix"]
    assert data["unread"] == [
        {
            "batch": "b3",
            "reason": "no ref origin/feat/batch-b3 (not fetched in this clone? git fetch origin)",
        }
    ]


def test_check_exits_zero_when_every_batch_is_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _overlap_state(tmp_path)
    monkeypatch.setattr(
        "fr.commands.triage_cmd.source_for_clones",
        lambda cwd, checkouts: lambda repo: "no clone here",
    )
    for extra in ([], ["--json"]):
        out = CliRunner().invoke(
            app, ["triage", "check", "--repo", REPO, "--dir", str(tmp_path), *extra]
        )
        assert out.exit_code == 0, out.output
        assert "no clone here" in out.output


def test_check_exits_zero_when_the_overlap_read_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `check` always exits 0 (R6): an unexpected failure in the plan overlap read is one
    # line saying so, never a traceback (p1-r1's backstop).
    _overlap_state(tmp_path)

    def broken(repo: str) -> str:
        raise RuntimeError("source exploded")

    monkeypatch.setattr("fr.commands.triage_cmd.source_for_clones", lambda cwd, checkouts: broken)
    for extra in ([], ["--json"]):
        out = CliRunner().invoke(
            app, ["triage", "check", "--repo", REPO, "--dir", str(tmp_path), *extra]
        )
        assert out.exit_code == 0, out.output
        assert "source exploded" in out.output


def test_check_reads_plans_through_the_clone_it_runs_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No monkeypatched source: `check` itself resolves Path.cwd()'s clone and its origin
    # (l-tests-r4).
    from tests.unit.test_triage_plan_overlap import _commit_tree, clone, world

    state = tmp_path / "state"
    state.mkdir()
    _overlap_state(state)
    root = clone(tmp_path / "c", origin=f"https://github.com/{REPO}.git")
    for bid, paths in (("b1", ["pkg/a.py", "shared.py"]), ("b2", ["shared.py"])):
        branch = f"feat/batch-{bid}"
        _commit_tree(
            root, branch, world(branch, {"1": paths}).refs[f"refs/remotes/origin/{branch}"]
        )
    monkeypatch.chdir(root)

    out = CliRunner().invoke(
        app, ["triage", "check", "--repo", REPO, "--dir", str(state), "--json"]
    )

    assert out.exit_code == 0, out.output
    data = json.loads(out.output)["plan_overlap"]
    assert [(o["a"], o["b"], o["paths"]) for o in data["overlaps"]] == [("b1", "b2", ["shared.py"])]
    assert [u["batch"] for u in data["unread"]] == ["b3"]


def test_check_lists_a_repo_whose_queue_leaves_release_unstated(tmp_path: Path) -> None:
    facts = _facts([_issue(1)])
    doc = facts.to_json()
    doc["config"] = {REPO: {"queue": {"ci": "push"}}}
    (tmp_path / "facts.json").write_text(json.dumps(doc), encoding="utf-8")
    (tmp_path / "judgements.yaml").write_text(JUDGED, encoding="utf-8")
    result = _check(tmp_path)
    assert result.exit_code == 0, result.output
    assert "queue release unstated" in result.output
    assert REPO in result.output and "release:" in result.output
    out = " ".join(result.output.split())
    assert "defaults to none" in out and "fr-hold" not in out, out
    assert "release: train" in out and "release: none" in out, out  # R35a: the two to choose
    stated = _facts([_issue(1)]).to_json()
    stated["config"] = {REPO: {"queue": {"ci": "push", "release": "none"}}}
    (tmp_path / "facts.json").write_text(json.dumps(stated), encoding="utf-8")
    assert json.loads(_check(tmp_path, "--json").output)["release_unstated"] == []


def test_check_lists_workflow_as_refused_not_unstated(tmp_path: Path) -> None:
    doc = _facts([_issue(1)]).to_json()
    doc["config"] = {REPO: {"queue": {"ci": "push", "release": "workflow"}}}
    (tmp_path / "facts.json").write_text(json.dumps(doc), encoding="utf-8")
    (tmp_path / "judgements.yaml").write_text(JUDGED, encoding="utf-8")
    data = json.loads(_check(tmp_path, "--json").output)
    assert data["release_unstated"] == []
    assert list(data["release_refused"]) == [REPO]
    assert "release: train" in data["release_refused"][REPO]
