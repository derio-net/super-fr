"""Requesting CI under quiet (gh#2016): the label is `fr-config`'s, read at its fetched tip,
and fr writes it itself only while the forge enforces the approved-pull-request rule there.

The quiet repo is a real checkout with a local bare origin (`_quiet_with_config`); its origin
is given a forge slug, and the rules reply is the captured approved one.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr.ci_request import CiRequestError, request_at_call_site, request_ci
from fr.config import protection

from tests.unit.fakes import FakeGhClient
from tests.unit.settings_repo import git
from tests.unit.test_ci_request import CI_RUN, DECLARED, _assert_manual, _writes
from tests.unit.test_config_protection_executors import RULES, _quiet_with_config
from tests.unit.test_run_ci_evidence import _with

SLUG = "derio-net/super-fr"
BRANCH = "feat/q"
APPROVED = json.loads((RULES / "pull-request-approved-dismiss-stale.json").read_text())


@pytest.fixture(autouse=True)
def _world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)
    protection.forget()


def _quiet(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ci_yaml: str | None = DECLARED,
    rules: Any = APPROVED,
) -> tuple[Path, FakeGhClient, str]:
    """A quiet repo whose draft PR #7 was deferred: its `ci-ok` is cancelled (DERIVED from
    the captured green head)."""
    files = {".fr/settings.yaml": "schema: 1\nplacement: quiet\n"}  # `forge.labels` at its default
    root = _quiet_with_config(tmp_path, {**files, **({".fr/ci.yaml": ci_yaml} if ci_yaml else {})})
    head = git(root, "rev-parse", "HEAD").strip()
    client = FakeGhClient()
    client.prs[(SLUG, 7)] = {
        "number": 7, "url": "https://example.com/7", "state": "OPEN", "draft": True, "labels": [],
        "head_oid": head,
        "mergeable": "MERGEABLE", "title": "t", "body": "",
        "head_ref": BRANCH, "head_repo": SLUG, "base_ref": "main",
    }  # fmt: skip
    client.commit_checks_by_sha[(SLUG, head)] = _with("green-head", "ci-ok", conclusion="cancelled")
    client.branch_rule_replies = {(SLUG, "fr-config"): rules}  # type: ignore[attr-defined]
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: client)
    return root, client, head


def test_a_protected_fr_config_label_is_added_and_the_run_re_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch)

    report = request_ci(root, 7, client)

    assert (report.label, report.rerun, report.notes) == ("added", CI_RUN, ())
    assert _writes(client) == ["ensure_labels", "edit_pr_labels", "rerun_workflow_run"]
    assert client.pr_labels[(SLUG, 7)] == {"ci:run"}


def test_the_checkouts_own_copy_never_names_the_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch)
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "ci.yaml").write_text("request_label: branch:own\n")

    request_ci(root, 7, client)

    assert client.pr_labels[(SLUG, 7)] == {"ci:run"}


def test_a_moved_local_ref_never_names_the_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The label is the fetched tip's: a remote-tracking ref anyone moved locally is not."""
    root, client, _ = _quiet(tmp_path, monkeypatch)
    from fr.config.space import quiet_checkout

    where = quiet_checkout(root)
    (where / ".fr" / "ci.yaml").write_text("gate_checks: [ci-ok]\nrequest_label: deploy\n")
    git(where, "commit", "-qam", "never pushed")
    git(root, "update-ref", "refs/remotes/origin/fr-config", "refs/heads/fr-config")

    request_ci(root, 7, client)

    assert client.pr_labels[(SLUG, 7)] == {"ci:run"}


def test_an_unprotected_fr_config_writes_nothing_and_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch, rules=[])

    report = request_ci(root, 7, client)

    _assert_manual(report, client)
    assert "fr-config on derio-net/super-fr is not protected" in report.manual_lines[0]


def test_an_unreadable_rules_answer_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch, rules=RuntimeError("HTTP 502"))

    with pytest.raises(CiRequestError, match="could not be read"):
        request_ci(root, 7, client)
    assert _writes(client) == []


def test_labels_off_still_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.settings.model import parse_settings

    root, client, _ = _quiet(tmp_path, monkeypatch)
    off = parse_settings({"placement": "quiet", "forge": {"labels": "off"}}, source="test")

    report = request_ci(root, 7, client, settings=off)

    _assert_manual(report, client)
    assert "forge.labels: off" in report.manual_lines[0]


def test_frs_own_label_on_fr_config_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(
        tmp_path, monkeypatch, "gate_checks: [ci-ok]\nrequest_label: approved-fr\n"
    )

    with pytest.raises(CiRequestError, match="fr will not add it"):
        request_ci(root, 7, client)
    assert _writes(client) == []


@pytest.mark.parametrize("ci_yaml", [None, "gate_checks: [ci-ok]\n"])
def test_no_label_on_fr_config_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ci_yaml: str | None
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch, ci_yaml)

    lines = request_ci(root, 7, client).lines()

    assert lines[:2] == ["label: manual", "rerun: none"]
    assert "origin/fr-config" in lines[2] and "declares no usable request_label" in lines[2]
    assert _writes(client) == []


# --- the callers ------------------------------------------------------------------------


def test_the_push_and_create_call_site_requests_ci(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch)
    said: list[str] = []

    report = request_at_call_site(root, said.append, branch=BRANCH, client=client)

    assert report is not None and report.label == "added"
    assert said == [f"requested CI on PR #7: label added, re-run {CI_RUN} started"]


def test_the_witness_requests_ci_and_waits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.run.ci_evidence import CiPending, _request_or_refuse

    root, client, head = _quiet(tmp_path, monkeypatch)

    with pytest.raises(CiPending, match="label added"):
        _request_or_refuse(root, client, 7, head, ["ci-ok"], "plain", None)


def test_the_witness_names_why_fr_wrote_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.ci_evidence import CiEvidenceRefused, _request_or_refuse

    root, client, head = _quiet(tmp_path, monkeypatch, rules=[])

    with pytest.raises(CiEvidenceRefused, match="ci:run") as exc:
        _request_or_refuse(root, client, 7, head, ["ci-ok"], "plain", None)
    words = str(exc.value)
    assert words.count("is not protected") == 1  # the reason, once (d-r2)
    assert "fr pr request-ci" not in words  # it would write nothing either (d-r1)
    assert "gh run rerun" in words


@pytest.mark.parametrize("rules", [APPROVED, []], ids=["protected", "unprotected"])
def test_settle_requests_ci_or_says_why_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rules: Any
) -> None:
    from fr.settle.read import ci_requester

    root, client, _ = _quiet(tmp_path, monkeypatch, rules=rules)

    note = ci_requester(root, client, 7)()

    assert note is not None and note.label == "ci:run"
    assert note.changed is bool(rules)
    assert ("is not protected" in note.did) is not bool(rules)
    assert ("gh run rerun" in note.did) is not bool(rules)  # d-r1


def test_settles_manual_line_never_sends_the_reader_back_to_request_ci() -> None:
    """d-r1: where fr may not write, `fr pr request-ci` starts nothing either."""
    from fr.settle.evaluate import _HINTS, _stranded_hint
    from fr.settle.model import CiRequestNote

    note = CiRequestNote(label="ci:run", changed=False, did="add it by hand", manual=True)

    assert _stranded_hint("cancelled", [], note) == ("missing", "cancelled-mismatch")
    assert "request-ci" not in _HINTS[("ci", "cancelled-mismatch")]


def test_an_unprotected_label_is_to_be_checked_before_it_is_added(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch, rules=[])

    assert "check it before you add it" in request_ci(root, 7, client).manual_lines[0]


def test_a_label_of_more_than_one_line_is_never_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d-r3: fr prints the label inside its own steps, so a second line would read as one."""
    body = 'gate_checks: [ci-ok]\nrequest_label: "ci:run\\nthen run: something else"\n'
    root, client, _ = _quiet(tmp_path, monkeypatch, body, rules=[])

    words = "\n".join(request_ci(root, 7, client).lines())

    assert "something else" not in words and "no usable request_label" in words


def test_a_broken_ci_yaml_on_fr_config_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, client, _ = _quiet(tmp_path, monkeypatch, "a: [\n")

    with pytest.raises(CiRequestError, match="origin/fr-config is not valid YAML"):
        request_ci(root, 7, client)
