"""Schema 2 proof binds the actual PR base, not only the feature's code tree."""

import json

import pytest
from fr.real_glabclient import RealGlabClient
from fr.real_teaclient import RealTeaClient
from fr.run import ci_evidence as ci
from fr.run import units
from fr.run.evidence.suite import reuse_tests_witness
from fr.run.model import load_run_state, run_path
from fr.run.proof_recovery import revalidate
from fr.run.ticket_inputs import digest

from tests.unit.fakes import FakeGhClient
from tests.unit.test_run_ci_evidence import (
    BRANCH,
    REPO,
    _base_declares,
    _bookkeeping,
    _git,
    _with,
    _world,
)
from tests.unit.test_solo_publication import advance, reject, wait, workspace
from tests.unit.test_solo_tickets import SHAPE, start, status


def checked(tmp_path):
    root, client, head = _world(tmp_path)
    _base_declares(root, "gate_checks: [ci-ok]\n# base\n")
    base = _git(root, "rev-parse", "origin/main")
    _git(root, "remote", "set-head", "origin", "main")
    client.prs[REPO, 7]["head_oid"] = head
    green(root, client, base, head)
    return root, client, head, base


def green(root, client, base, head):
    merge = _git(root, "commit-tree", "HEAD^{tree}", "-p", base, "-p", head, "-m", "merge")
    _git(root, "push", "-qf", "origin", f"{merge}:refs/pull/7/merge")
    client.commit_checks_by_sha[REPO, head] = _with(
        "green-head",
        "ci-ok",
        base_sha=base,
        run_prs=[7],
        run_pr_bases={7: "main"},
        run_created_at=_git(root, "show", "-s", "--format=%cI", merge),
    )
    return next(c for c in client.commit_checks_by_sha[REPO, head] if c["name"] == "ci-ok")


def test_finished_red_or_missing_checks_are_not_pending(tmp_path):
    root, client, head, base = checked(tmp_path)
    client.commit_checks_by_sha[REPO, head] = _with(
        "green-head", "ci-ok", base_sha=base, conclusion="failure"
    )
    with pytest.raises(ci.CiEvidenceRefused, match="failure"):
        ci.verify_ci(root, client, expected_base="main")
    client.commit_checks_by_sha[REPO, head] = []
    with pytest.raises(ci.CiEvidenceRefused, match="no CI ran"):
        ci.verify_ci(
            root,
            client,
            expected_base="main",
            now=lambda: ci._committed_at(root) + ci.NO_CI_WAIT_SECONDS + 1,
        )


def test_delivery_checks_even_a_local_suites_actual_pushed_pr(tmp_path):
    root, client, head, _ = checked(tmp_path)

    # Conflict handling belongs to settle (the driver for managed PRs).
    client.prs[REPO, 7]["mergeable"] = "CONFLICTING"
    assert ci.delivery_pr(root, client, "main", BRANCH)["url"] == client.prs[REPO, 7]["url"]
    client.prs[REPO, 7]["head_oid"] = "0" * len(head)
    with pytest.raises(ci.CiEvidenceRefused, match="head"):
        ci.delivery_pr(root, client, "main", BRANCH)


@pytest.mark.parametrize("bad", ["", "f" * 40])
def test_missing_or_changed_base_never_passes(tmp_path, bad):
    root, client, head, base = checked(tmp_path)
    assert f"+{base};" in ci.verify_ci(root, client, expected_base="main")
    client.commit_checks_by_sha[REPO, head] = _with("green-head", "ci-ok", base_sha=bad)
    with pytest.raises(ci.CiEvidenceRefused, match="base"):
        ci.verify_ci(root, client, expected_base="main")


def test_gate_set_must_agree_on_base_and_head(tmp_path):
    root, client, head, _ = checked(tmp_path)
    gate = next(c for c in client.commit_checks_by_sha[REPO, head] if c["name"] == "ci-ok")
    client.commit_checks_by_sha[REPO, head].append(
        {**gate, "workflow": "independent", "base_sha": "f" * 40}
    )
    with pytest.raises(ci.CiEvidenceRefused, match="base"):
        ci.verify_ci(root, client, expected_base="main")
    client.commit_checks_by_sha[REPO, head].pop()
    client.prs[REPO, 7]["head_oid"] = "e" * 40
    with pytest.raises(ci.CiEvidenceRefused, match="head"):
        ci.verify_ci(root, client, expected_base="main")


def test_a_superseded_workflow_cannot_supply_a_green_gate(tmp_path):
    root, client, head, base = checked(tmp_path)
    client.commit_checks_by_sha[REPO, head] = _with(
        "green-head", "ci-ok", base_sha=base, run_conclusion="cancelled"
    )
    with pytest.raises(ci.CiEvidenceRefused, match="cancelled|superseded"):
        ci.verify_ci(root, client, expected_base="main")


def test_local_reuse_does_not_inherit_a_changed_base(tmp_path):
    root, run = workspace(
        tmp_path, shape=SHAPE.replace("skill: [read, correct]", "skill: check, evidence: [tests]")
    )
    assert advance(run).exit_code == 0
    ticket = wait(run)["ticket"]
    log = tmp_path / "suite"
    log.write_text("passed\nexit=0\n")
    result = run(
        "run",
        "resolve",
        "$run",
        "--step",
        "edit",
        "--ticket",
        ticket,
        "--state",
        "done",
        "--evidence",
        f"tests={log}",
    )
    assert result.exit_code == 0, (result.exception, result.output)
    state = load_run_state(root, "book")
    assert reuse_tests_witness("later", root, state).witness
    base = tmp_path / "work"
    _git(base, "commit", "--allow-empty", "-qm", "fix(book): target moved")
    _git(base, "push", "-q", "origin", "main")
    verdict = reuse_tests_witness("later", root, state)
    assert not verdict.witness and "base" in verdict.refusal[0].text


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("test failed\nexit=1\n", "exit=1"),
        ("1 failed\n", "exit=0"),
        ("collecting...\n", "exit=0"),
        ("exit=0\nanother run started\n", "exit=0"),
    ],
)
def test_failed_local_suite_cannot_close_a_ticket(tmp_path, text, reason):
    _, _, run = start(
        tmp_path, SHAPE.replace("skill: [read, correct]", "skill: check, evidence: [tests]")
    )
    assert run("run", "advance", "r").exit_code == 0
    ticket = status(run)["ticket"]
    log = tmp_path / "suite"
    log.write_text(text)
    result = run(
        "run",
        "resolve",
        "r",
        "--step",
        "edit",
        "--ticket",
        ticket,
        "--state",
        "done",
        "--evidence",
        f"tests={log}",
    )
    assert result.exit_code == 2 and reason in result.output
    assert status(run)["ticket"] == ticket


@pytest.mark.parametrize(
    "change",
    [
        {"run_event": "push"},
        {"run_prs": [8]},
        {"run_prs": [7, 8]},
        {"run_pr_bases": {7: "other"}},
        {"run_created_at": "2000-01-01T00:00:00Z"},
        {"run_created_at": ""},
        {"run_id": 0},
        {"run_conclusion": "failure"},
    ],
)
def test_current_base_on_an_unproven_or_stale_workflow_does_not_count(tmp_path, change):
    root, client, head, _ = checked(tmp_path)
    gate = next(c for c in client.commit_checks_by_sha[REPO, head] if c["name"] == "ci-ok")
    gate.update(change)
    with pytest.raises(ci.CiEvidenceRefused, match="base|workflow"):
        ci.verify_ci(root, client, expected_base="main")


def test_a_stale_merge_ref_cannot_corroborate_a_current_pr_association(tmp_path):
    root, client, head, _ = checked(tmp_path)
    _git(root, "push", "-qf", "origin", f"{head}:refs/pull/7/merge")
    with pytest.raises(ci.CiEvidenceRefused, match="base"):
        ci.verify_ci(root, client, expected_base="main")


def test_multiple_candidates_are_not_one_pr_even_if_only_one_is_open_now(tmp_path):
    root, client, head, _ = checked(tmp_path)
    other = client.add_pr(REPO, 8, head_ref=BRANCH, head_oid=head)
    with pytest.raises(ci.CiEvidenceRefused, match="multiple open PRs"):
        ci.verify_ci(root, client, expected_base="main")
    other["state"] = "CLOSED"
    with pytest.raises(ci.CiEvidenceRefused, match="uniquely"):
        ci.verify_ci(root, client, expected_base="main")


def test_lost_ack_rechecks_both_the_original_and_published_head(tmp_path):
    root, client, head, base = checked(tmp_path)
    witness = ci.verify_ci(root, client, expected_base="main")
    published = _bookkeeping(root, 1)
    client.prs[REPO, 7]["head_oid"] = published
    with pytest.raises(ci.CiPending):
        ci.verify_ci(root, client, expected_base="main", recovery=witness)
    green(root, client, base, published)
    assert ci.verify_ci(root, client, expected_base="main", recovery=witness) == witness
    original = next(c for c in client.commit_checks_by_sha[REPO, head] if c["name"] == "ci-ok")
    original.update(run_conclusion="cancelled")
    with pytest.raises(ci.CiEvidenceRefused, match="no longer passed"):
        ci.verify_ci(root, client, expected_base="main", recovery=witness)


def test_green_check_waits_for_the_parent_workflow(tmp_path):
    root, client, head, _ = checked(tmp_path)
    gate = next(c for c in client.commit_checks_by_sha[REPO, head] if c["name"] == "ci-ok")
    gate.update(run_status="in_progress", run_conclusion="")
    with pytest.raises(ci.CiPending):
        ci.verify_ci(root, client, expected_base="main")


@pytest.mark.parametrize("forge", ["gitlab", "gitea"])
def test_delivery_uses_native_pr_identity_without_batch_or_ci_reads(tmp_path, monkeypatch, forge):
    root, _, head, _ = checked(tmp_path)
    if forge == "gitlab":
        client = RealGlabClient()
        url = f"https://git.example.com/{REPO}/-/merge_requests/7"
        row = dict(
            iid=7,
            source_project_id=5,
            target_project_id=5,
            source_branch=BRANCH,
            target_branch="main",
            sha=head,
            web_url=url,
            state="opened",
            draft=True,
            title="Fix",
            description="Evidence",
        )
        monkeypatch.setattr(
            client,
            "_api",
            lambda endpoint: json.dumps([row] if endpoint.endswith("page=1") else []),
        )
    else:
        client = RealTeaClient()
        url = f"https://git.example.com/{REPO}/pulls/7"
        row = dict(
            number=7,
            head=dict(ref=BRANCH, sha=head, repo=dict(full_name=REPO)),
            base=dict(ref="main"),
            html_url=url,
            state="open",
            draft=True,
            title="Fix",
            body="Evidence",
        )
        monkeypatch.setattr("fr.tea.api_pages", lambda endpoint: [row])
    actual = ci.delivery_pr(root, client, "main", BRANCH)
    assert (actual["url"], actual["body"], actual["draft"]) == (url, "Evidence", True)
    with pytest.raises(ci.CiEvidenceRefused, match="base"):
        ci.delivery_pr(root, client, "wrong", BRANCH)
    if forge == "gitlab":
        row["source_project_id"] = 6
    else:
        row["head"]["repo"]["full_name"] = "fork/repo"
    with pytest.raises(ci.CiEvidenceRefused, match="head"):
        ci.delivery_pr(root, client, "main", BRANCH)


def test_rejected_return_does_not_release_local_proof_after_a_base_move(tmp_path):
    root, run = workspace(
        tmp_path, shape=SHAPE.replace("skill: [read, correct]", "skill: check, evidence: [tests]")
    )
    assert advance(run).exit_code == 0
    hook = reject(tmp_path / "origin.git")
    log = tmp_path / "suite"
    log.write_text("passed\nexit=0\n")
    result = run(
        "run",
        "resolve",
        "$run",
        "--step",
        "edit",
        "--ticket",
        wait(run)["ticket"],
        "--state",
        "done",
        "--evidence",
        f"tests={log}",
    )
    assert result.exit_code == 2 and "publication" in result.output, result.output
    hook.unlink()
    base = tmp_path / "work"
    _git(base, "commit", "--allow-empty", "-qm", "move target")
    _git(base, "push", "-q", "origin", "main")
    state = load_run_state(root, "book")
    ticket = units.attempts(state.steps["edit"], "step/edit")[-1].ticket
    with pytest.raises(ci.CiEvidenceRefused, match="base"):
        revalidate(root, state, digest((ticket.id, ticket.number, "return")))


def test_recovery_checks_the_issued_ci_run_before_publishing_its_receipt(tmp_path, monkeypatch):
    root, run = workspace(
        tmp_path, shape=SHAPE.replace("skill: [read, correct]", "skill: check, evidence: [tests]")
    )
    workflow = root / ".github/workflows/ci.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text("on: pull_request\n")
    _git(root, "add", ".github")
    _git(root, "commit", "-qm", "enable CI")
    assert advance(run).exit_code == 0
    ticket = wait(run)["ticket"]
    _git(root, "push", "-q", "origin", "feat/book")
    head = _git(root, "rev-parse", "HEAD")
    client = FakeGhClient()
    client.add_pr(REPO, 7, head_ref="feat/book", head_oid=head)
    client.required_names[REPO, "main"] = ["ci-ok"]
    gate = green(root, client, _git(root, "rev-parse", "origin/main"), head)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: REPO)
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: client)
    hook = reject(tmp_path / "origin.git")
    result = run(
        "run",
        "resolve",
        "$run",
        "--step",
        "edit",
        "--ticket",
        ticket,
        "--state",
        "done",
        "--evidence",
        "tests=ci",
    )
    assert result.exit_code == 2 and "publication" in result.output, result.output
    hook.unlink()
    gate.update(run_status="in_progress", run_conclusion="")
    held = advance(run)
    assert held.exit_code == 75, (held.exception, held.output)
    assert "boundary" in held.output and "fr run advance" in held.output, held.output
    with monkeypatch.context() as m:

        def unread(*args):
            raise ci.EnforcementUnread("a forge read failed: HTTP 502")

        m.setattr("fr.run.proof_recovery._check", unread)
        held = advance(run)
    assert held.exit_code == 75, (held.exception, held.output)
    assert "HTTP 502" in held.output and "boundary" in held.output, held.output
    assert "fr run advance" in held.output, held.output
    gate.update(run_status="completed", run_conclusion="success", run_attempt=2)
    changed = advance(run)
    assert changed.exit_code == 2 and "replaced" in changed.output, changed.output
    assert _git(tmp_path / "origin.git", "rev-parse", "feat/book") == head
    gate.update(run_attempt=1)
    resumed = advance(run)
    assert resumed.exit_code == 0, (resumed.exception, resumed.output)
    remote = _git(tmp_path / "origin.git", "rev-parse", "feat/book")
    assert remote == _git(root, "rev-parse", "HEAD")


def test_pending_ci_leaves_transient_bytes_for_same_return(tmp_path, monkeypatch):
    import yaml

    from tests.unit.test_solo_boundaries import record

    root, _, run = start(
        tmp_path, SHAPE.replace("skill: [read, correct]", "skill: check, evidence: [tests]")
    )
    path, args = record(root, run)
    data = yaml.safe_load(path.read_text())
    data["evidence"] = {"tests": "ci"}
    path.write_text(yaml.safe_dump(data))
    before = path.read_bytes(), run_path(root, "r").read_bytes()

    def pending(*args, **kwargs):
        raise ci.CiPending("a" * 40)

    monkeypatch.setattr(ci, "verify_ci", pending)
    result = run(*args)
    assert result.exit_code == 75, result.output
    assert before == (path.read_bytes(), run_path(root, "r").read_bytes())


def test_pending_ci_keeps_the_issued_ticket(tmp_path, monkeypatch):
    root, _, run = start(
        tmp_path, SHAPE.replace("skill: [read, correct]", "skill: check, evidence: [tests]")
    )
    assert run("run", "advance", "r").exit_code == 0
    ticket = status(run)["ticket"]
    before = run_path(root, "r").read_bytes()

    def pending(*args, **kwargs):
        raise ci.CiPending("a" * 40)

    monkeypatch.setattr(ci, "verify_ci", pending)
    result = run(
        "run",
        "resolve",
        "r",
        "--step",
        "edit",
        "--ticket",
        ticket,
        "--state",
        "done",
        "--evidence",
        "tests=ci",
    )
    assert result.exit_code == 75 and status(run)["ticket"] == ticket
    assert run_path(root, "r").read_bytes() == before


def test_quiet_metadata_push_requests_no_product_ci(tmp_path, monkeypatch):
    from fr.commands import push_cmd

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    _, run = workspace(tmp_path, "quiet")
    requests = []
    monkeypatch.setattr(
        push_cmd, "request_ci_before_push", lambda *args, **kw: requests.append(args)
    )
    assert advance(run).exit_code == 0
    assert not requests
