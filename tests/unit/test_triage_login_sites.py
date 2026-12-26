"""Every triage login trust check goes through `fr.triage.logins.matches` (spec
2026-11-30-forge-text-redaction R3).

Each site is checked with a listed `x[bot]` against the two GitHub spellings of that bot
(REST `x[bot]`, `gh --json` `app/x`, and GraphQL `x` with the record saying bot), and against
a plain user `x` that must not be trusted through the bot's entry."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.debt.render import MARKER
from fr.triage import admit, batch, claims, collect, debt, intake
from fr.triage.label_trust import TrustReader
from fr.triage.model import Facts, Issue, PullRequest, TriageConfig
from fr.triage.operator_entries import _preapprove
from fr.triage.queue_authority import ForgeLoginAuthority

REPO = "derio-net/super-fr"
LISTED = frozenset({"x[bot]"})
BOT = [("x[bot]", None), ("app/x", None), ("x", True), ("X[Bot]", True)]
NOT_BOT = [("x", False), ("x", None), ("y[bot]", True)]


def _comment(author: str, is_bot: bool | None, body: str = "hi") -> dict[str, Any]:
    return {"author": author, "is_bot": is_bot, "association": "NONE", "body": body,
            "created_at": "2026-11-01T00:00:00Z", "id": 1}  # fmt: skip


@pytest.mark.parametrize(("login", "is_bot"), BOT)
def test_admission_pinning_unpins_a_listed_bot_in_every_spelling(login, is_bot) -> None:
    assert not admit.pinned(_comment(login, is_bot), ["x[bot]"])


@pytest.mark.parametrize(("login", "is_bot"), NOT_BOT)
def test_admission_pinning_pins_an_account_not_known_to_be_the_listed_bot(login, is_bot) -> None:
    assert admit.pinned(_comment(login, is_bot), ["x[bot]"])


@pytest.mark.parametrize(("login", "is_bot"), BOT)
def test_claim_trust_takes_a_listed_bot_in_every_spelling(login, is_bot) -> None:
    assert claims.trusted_author(_comment(login, is_bot), LISTED)


@pytest.mark.parametrize(("login", "is_bot"), NOT_BOT)
def test_claim_trust_refuses_an_account_not_known_to_be_the_listed_bot(login, is_bot) -> None:
    assert not claims.trusted_author(_comment(login, is_bot), LISTED)


@pytest.mark.parametrize("login", ["x[bot]", "app/x"])
def test_intake_admits_a_listed_bot_in_either_issue_spelling(login: str) -> None:
    assert intake._admitted_otherwise(login, None, LISTED, "")
    assert not intake._admitted_otherwise("x", None, LISTED, "")


@pytest.mark.parametrize(
    "login", ["app/github-actions", "github-actions[bot]", "GitHub-Actions[bot]"]
)
def test_intake_admits_the_debt_bot_in_every_spelling_only_with_its_marker(login: str) -> None:
    assert intake._admitted_otherwise(login, None, frozenset(), f"{MARKER}\nbody")
    assert not intake._admitted_otherwise(login, None, frozenset(), "body")
    assert not intake._admitted_otherwise("github-actions-fan", None, frozenset(), MARKER)


@pytest.mark.parametrize("login", ["github-actions", "GitHub-Actions"])
def test_intake_never_takes_a_bare_github_actions_login_for_the_debt_bot(login: str) -> None:
    # super-fr#1853: a collected issue author keeps the bot's type in its spelling, so a
    # bare `github-actions` is an account not known to be the bot
    assert not intake._admitted_otherwise(login, None, frozenset(), f"{MARKER}\nbody")


@pytest.mark.parametrize(
    ("login", "is_bot", "stored"),
    [
        ("github-actions", True, "github-actions[bot]"),
        ("github-actions", False, "github-actions"),
        ("github-actions", None, "github-actions"),
        ("github-actions[bot]", True, "github-actions[bot]"),
        ("github-actions[bot]", None, "github-actions[bot]"),
        ("app/github-actions", True, "app/github-actions"),
        ("alice", False, "alice"),
    ],
)
def test_collect_stores_an_issue_s_bot_author_with_its_type(login, is_bot, stored) -> None:
    raw = {"number": 1, "title": "t", "url": "u", "author": {"login": login, "is_bot": is_bot}}
    assert collect._issue(REPO, raw, [], state="open").author == stored


@pytest.mark.parametrize(("login", "is_bot"), BOT)
def test_collect_s_association_shortcut_takes_a_listed_bot(login, is_bot) -> None:
    assert collect._admitted({"author": {"login": login, "is_bot": is_bot}}, LISTED)


@pytest.mark.parametrize(("is_bot", "read"), [(True, False), (False, True), (None, True)])
def test_the_debt_bot_s_digest_needs_no_admit_read_only_when_it_is_a_bot(is_bot, read) -> None:
    raw = {"author": {"login": "github-actions", "is_bot": is_bot}, "body": f"{MARKER}\nbody",
           "authorAssociation": "NONE", "labels": [{"name": "ready-fr"}]}  # fmt: skip
    assert collect._comment_needs(raw, frozenset()) == (False, read)


@pytest.mark.parametrize(("login", "is_bot"), NOT_BOT)
def test_collect_s_association_shortcut_refuses_another_account(login, is_bot) -> None:
    assert not collect._admitted({"author": {"login": login, "is_bot": is_bot}}, LISTED)


def _pr(number: int, author: str) -> PullRequest:
    return PullRequest(
        repo=REPO, number=number, title=f"pr {number}", state="OPEN", is_draft=False,
        url=f"https://github.com/{REPO}/pull/{number}", head_ref=f"b{number}", head_oid="h" * 40,
        author=author, cross_repo=False, created_at="2026-11-20T09:30:00Z",
    )  # fmt: skip


def _issue(author: str, body: str = "") -> Issue:
    return Issue(repo=REPO, number=1, title="t", state="open", body=body, author=author,
                 url=f"https://github.com/{REPO}/issues/1")  # fmt: skip


def _facts(**over: Any) -> Facts:
    return Facts(
        viewer="operator", schema=3, scope="derio-net--super-fr", kind="repo",
        collected_at="2026-11-20T12:00:00+00:00", repos=[REPO],
        config={REPO: TriageConfig(pr_authors=["x[bot]"])}, **{"issues": [], "prs": [], **over},
    )  # fmt: skip


def test_pr_title_withholding_keeps_a_listed_bot_s_titles_in_either_spelling() -> None:
    facts = _facts(prs=[_pr(1, "x[bot]"), _pr(2, "app/x"), _pr(3, "x")])
    kept = {p.number: p.title for p in collect._withhold_untrusted_pr_titles(facts).prs}
    assert kept == {1: "pr 1", 2: "pr 2", 3: ""}


@pytest.mark.parametrize(("login", "trusted"), [("x[bot]", True), ("app/x", True), ("x", False)])
def test_the_debt_digest_trusts_a_listed_bot_in_either_spelling(login: str, trusted: bool) -> None:
    issue = _issue(login, f"{MARKER}\ndigest")
    assert debt.is_trusted_digest(issue, _facts(issues=[issue])) is trusted


@pytest.mark.parametrize(
    ("login", "trusted"),
    [("github-actions[bot]", True), ("app/github-actions", True), ("github-actions", False)],
)
def test_the_debt_digest_knows_the_workflow_bot_by_its_type(login: str, trusted: bool) -> None:
    issue = _issue(login, f"{MARKER}\ndigest")
    assert debt.is_trusted_digest(issue, _facts(issues=[issue])) is trusted


@pytest.mark.parametrize(("login", "trusted"), [("x[bot]", True), ("app/x", True), ("x", False)])
def test_batch_pr_authorship_trusts_a_listed_bot_in_either_spelling(login, trusted) -> None:
    assert (batch.distrust(login, False, LISTED) is None) is trusted


SUPERSEDE = [(*b, True) for b in BOT] + [(*n, False) for n in NOT_BOT]


@pytest.mark.parametrize(("login", "is_bot", "noted"), SUPERSEDE)
def test_the_supersede_comment_counts_only_by_an_allowed_author(login, is_bot, noted) -> None:
    from fr.triage.batch_adopt import _supersede_noted

    comments = [_comment(login, is_bot, "Superseded by #7 (batch a)")]
    assert _supersede_noted(comments, 7, LISTED) is noted
    assert not _supersede_noted(comments, 8, LISTED)


@pytest.mark.parametrize(("by", "allowed"), [("x[bot]", True), ("app/x", True), ("x", False)])
def test_an_operator_entry_preapproval_trusts_a_listed_bot_adder(by: str, allowed: bool) -> None:
    reports: list[str] = []
    driver = SimpleNamespace(
        _fetched_reader=lambda repo: SimpleNamespace(default_branch=lambda: "main"),
        _report_once=lambda key, line: reports.append(line),
        _patch_id_of=lambda facts, repo: lambda n, head: "",
        trust=lambda facts, repo: TrustReader(None, repo),
        ports=SimpleNamespace(authority=ForgeLoginAuthority(lambda repo: None)),  # type: ignore[arg-type,return-value]
    )
    view = {"labels": [], "head_oid": "h" * 40, "base_ref": "main"}
    _preapprove(driver, _facts(), REPO, 5, view, by=by, conflicted=False,
                checks="green", events=(), record=lambda head, pid: None)  # fmt: skip
    (line,) = reports
    assert ("not an allowed author" in line) is not allowed, line


@pytest.mark.parametrize(("login", "warned"), [("x[bot]", False), ("app/x", False), ("x", True)])
def test_the_queue_preapproval_warns_only_for_an_adder_not_allowed(
    monkeypatch: Any, tmp_path: Path, login: str, warned: bool
) -> None:
    from tests.unit.test_triage_queue_cmd import FakeClient, _run, _state

    _state(tmp_path)
    facts = json.loads((tmp_path / "facts.json").read_text("utf-8"))
    facts["config"] = {REPO: {"pr_authors": ["x[bot]", "operator"]}}
    (tmp_path / "facts.json").write_text(json.dumps(facts), "utf-8")

    code, out = _run(monkeypatch, tmp_path, FakeClient(login=login), "add", "--pr", "10",
                     "--preapproved")  # fmt: skip

    assert code == 0, out
    assert ("not an allowed author" in out) is warned, out


@pytest.mark.parametrize(("login", "eligible"), [("x[bot]", True), ("app/x", True), ("x", False)])
def test_fr_triage_admit_reads_a_listed_bot_author_as_already_eligible(
    monkeypatch: Any, login: str, eligible: bool
) -> None:
    from tests.unit.test_triage_admit import FakeClient, _admit

    client = FakeClient(author=login, config="pr_authors: ['x[bot]']\n")
    out = _admit(monkeypatch, client, "derio-net/x#5")
    assert ("already eligible" in out.output) is eligible, out.output
