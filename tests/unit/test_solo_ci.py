"""Schema 2 proof binds the actual PR base, not only the feature's code tree."""

import pytest
from fr.run import ci_evidence as ci
from fr.run.evidence.suite import reuse_tests_witness
from fr.run.model import load_run_state, run_path

from tests.unit.test_run_ci_evidence import REPO, _base_declares, _git, _with, _world
from tests.unit.test_solo_publication import advance, wait, workspace
from tests.unit.test_solo_tickets import SHAPE, start, status


def checked(tmp_path):
    root, client, head = _world(tmp_path)
    _base_declares(root, "gate_checks: [ci-ok]\n# base\n")
    base = _git(root, "rev-parse", "origin/main")
    _git(root, "remote", "set-head", "origin", "main")
    client.prs[REPO, 7]["head_oid"] = head
    client.commit_checks_by_sha[REPO, head] = _with("green-head", "ci-ok", base_sha=base)
    return root, client, head, base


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
    from tests.unit.test_run_ci_evidence import BRANCH

    # Conflict handling belongs to settle (the driver for managed PRs).
    client.prs[REPO, 7]["mergeable"] = "CONFLICTING"
    assert ci.delivery_pr(root, client, "main", BRANCH) == client.prs[REPO, 7]["url"]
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


def test_failed_local_suite_cannot_close_a_ticket(tmp_path):
    _, _, run = start(
        tmp_path, SHAPE.replace("skill: [read, correct]", "skill: check, evidence: [tests]")
    )
    assert run("run", "advance", "r").exit_code == 0
    ticket = status(run)["ticket"]
    log = tmp_path / "suite"
    log.write_text("test failed\nexit=1\n")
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
    assert result.exit_code == 2 and "exit=1" in result.output
    assert status(run)["ticket"] == ticket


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
