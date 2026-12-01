"""`fr.ci_request` — requesting CI on a PR (spec 2026-11-29-run-state-ci-cost R7, R8).

Each test runs over the CI-witness fixture world (`test_run_ci_evidence._world`: a tmp repo
whose `origin` is a bare repo at `../derio-net/super-fr.git`) and a `FakeGhClient` serving
check records read from the CAPTURED fixtures (`tests/fixtures/github_rest/commit_checks/`)
through the real REST client. A cancelled gate is DERIVED from the captured green head, as
the witness tests derive it, and says so.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr import gh as _gh
from fr.ci_request import (
    CiRequestError,
    RequestReport,
    request_at_call_site,
    request_ci,
    stranded_runs,
)
from fr.ghclient import GhClient, UnsupportedBatchOps, UnsupportedForgeOperation
from fr.real_ghclient import RealGhClient
from fr.real_ghrestclient import RealGhRestClient
from fr.settings.model import parse_settings

from tests.unit.config_paths import profiles_file
from tests.unit.fakes import FakeGhClient
from tests.unit.github_rest_support import FixtureGh, R, parse_api
from tests.unit.test_run_ci_evidence import BRANCH, REPO, _captured, _commit, _git, _with, _world

pytestmark = pytest.mark.own_artifacts

DECLARED = 'gate_checks: [ci-ok]\nrequest_label: "ci:run"\n'
CI_RUN = 37794967352
"""The captured green head's `CI` Actions run, the one holding `ci-ok`."""


def _pr_world(
    tmp_path: Path, *, ci_yaml: str | None = DECLARED, labels: tuple[str, ...] = ()
) -> tuple[Path, FakeGhClient, str]:
    repo, client, head = _world(tmp_path, ci_yaml=ci_yaml)
    with_default_branch(repo)
    client.prs[(REPO, 7)].update({"head_oid": head, "draft": True, "labels": list(labels)})
    return repo, client, head


def with_default_branch(repo: Path) -> None:
    """Give the fixture's origin a `main` and `origin/HEAD`, which the settings read."""
    _git(repo, "push", "-q", "origin", f"{BRANCH}:main")
    _git(repo, "fetch", "-q", "origin")
    _git(repo, "remote", "set-head", "origin", "main")


def _cancelled(client: FakeGhClient, head: str) -> None:
    """DERIVED: the captured green head with `ci-ok` cancelled (a deferred run)."""
    client.commit_checks_by_sha[(REPO, head)] = _with("green-head", "ci-ok", conclusion="cancelled")


def _writes(client: FakeGhClient) -> list[str]:
    return [
        n for n, _ in client.calls if n in {"ensure_labels", "edit_pr_labels", "rerun_workflow_run"}
    ]


# --- the forge seams --------------------------------------------------------------------


def test_the_rest_client_posts_the_rerun_route() -> None:
    fake = FixtureGh(writes={("POST", f"{R}/actions/runs/{CI_RUN}/rerun"): ""})
    assert RealGhRestClient(run=fake).rerun_workflow_run(REPO, CI_RUN) is None
    assert [parse_api(a)[:3] for a in fake.calls] == [
        ("POST", None, f"{R}/actions/runs/{CI_RUN}/rerun")
    ]


def test_the_gh_client_posts_the_rerun_route(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(_gh, "_run_gh", lambda argv: calls.append(list(argv)) or "")
    RealGhClient().rerun_workflow_run(REPO, CI_RUN)
    assert calls == [["api", "-X", "POST", f"repos/{REPO}/actions/runs/{CI_RUN}/rerun"]]


def test_the_rerun_is_on_the_protocol_and_unsupported_elsewhere() -> None:
    assert "rerun_workflow_run" in GhClient.__dict__

    class _Ops(UnsupportedBatchOps):
        backend = "gitlab"

    with pytest.raises(UnsupportedForgeOperation, match="rerun_workflow_run"):
        _Ops().rerun_workflow_run(REPO, 1)


def test_the_rest_pr_view_names_the_head_repository() -> None:
    """l-security-r2: the captured PR #1080's head is in this repo."""
    assert RealGhRestClient(run=FixtureGh()).pr_view(REPO, 1080)["head_repo"] == REPO


@pytest.mark.parametrize(
    ("payload", "want"),
    [({"headRepository": {"name": "super-fr"}, "headRepositoryOwner": {"login": "derio-net"}},
      REPO), ({}, "")],
    ids=["named", "deleted-fork"],
)  # fmt: skip
def test_the_gh_pr_view_names_the_head_repository(
    monkeypatch: pytest.MonkeyPatch, payload: dict[str, Any], want: str
) -> None:
    import json

    calls: list[list[str]] = []

    def run(argv: list[str]) -> str:
        calls.append(list(argv))
        return json.dumps({"state": "OPEN", "headRefOid": "abc", **payload})

    monkeypatch.setattr(_gh, "_run_gh", run)
    assert RealGhClient().pr_view(REPO, 7)["head_repo"] == want
    fields = calls[0][calls[0].index("--json") + 1].split(",")
    assert {"headRepository", "headRepositoryOwner"} <= set(fields)


# --- the label --------------------------------------------------------------------------


def test_a_pr_without_the_label_gets_it_created_and_added(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path)

    report = request_ci(repo, 7, client)

    assert report == RequestReport(label="added", rerun=None)
    assert report.did_something and not report.changed  # a label alone starts no run
    assert "ci:run" in client.repo_labels[REPO]
    assert client.pr_labels[(REPO, 7)] == {"ci:run"}
    assert _writes(client) == ["ensure_labels", "edit_pr_labels"]


def test_a_labelled_pr_with_a_green_gate_is_left_alone(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path, labels=("ci:run", "gate:tester"))

    report = request_ci(repo, 7, client)

    assert report == RequestReport(label="present", rerun=None)
    assert not report.changed
    assert _writes(client) == []


def test_the_label_is_never_removed(tmp_path: Path) -> None:
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    _cancelled(client, head)

    request_ci(repo, 7, client)

    edits = [c for n, c in client.calls if n == "edit_pr_labels"]
    assert all(not c["remove"] for c in edits)


# --- the re-run -------------------------------------------------------------------------


def test_an_unreplaced_cancelled_gate_is_re_run(tmp_path: Path) -> None:
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    _cancelled(client, head)

    report = request_ci(repo, 7, client)

    assert report == RequestReport(label="present", rerun=CI_RUN)
    assert report.changed
    assert ("rerun_workflow_run", {"repo": REPO, "run_id": CI_RUN}) in client.calls


def test_the_label_goes_on_before_the_re_run(tmp_path: Path) -> None:
    """R7's order: a re-run on an unlabelled draft would defer again."""
    repo, client, head = _pr_world(tmp_path)
    _cancelled(client, head)

    assert request_ci(repo, 7, client) == RequestReport(label="added", rerun=CI_RUN)
    assert _writes(client) == ["ensure_labels", "edit_pr_labels", "rerun_workflow_run"]


def test_a_cancelled_gate_a_green_one_replaces_is_not_re_run(tmp_path: Path) -> None:
    """DERIVED: the captured green head plus a cancelled copy of `ci-ok`."""
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    records = _captured("green-head")
    gate = next(r for r in records if r["name"] == "ci-ok")
    client.commit_checks_by_sha[(REPO, head)] = [{**gate, "conclusion": "cancelled"}, *records]

    assert request_ci(repo, 7, client).rerun is None


@pytest.mark.parametrize(
    "fields",
    [{"status": "in_progress", "conclusion": ""}, {"conclusion": "success"}],
    ids=["running", "green"],
)
def test_a_running_or_green_gate_is_not_re_run(tmp_path: Path, fields: dict[str, Any]) -> None:
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    client.commit_checks_by_sha[(REPO, head)] = _with("green-head", "ci-ok", **fields)

    assert request_ci(repo, 7, client).rerun is None
    assert "rerun_workflow_run" not in _writes(client)


def test_a_cancelled_gate_whose_run_still_runs_is_not_re_run() -> None:
    """DERIVED: the captured green head, `ci-ok` cancelled and another job of its run going."""
    records = _with("green-head", "ci-ok", conclusion="cancelled")
    lint = next(r for r in records if r["name"] == "lint")
    lint.update(status="in_progress", conclusion="")
    assert stranded_runs(records, ["ci-ok"]) == []


def test_the_witness_sha_overrides_the_head(tmp_path: Path) -> None:
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    client.commit_checks_by_sha[(REPO, "f" * 40)] = _with(
        "green-head", "ci-ok", conclusion="cancelled"
    )

    assert request_ci(repo, 7, client, sha="f" * 40).rerun == CI_RUN


# --- manual: fr writes nothing ------------------------------------------------------------


def _assert_manual(report: RequestReport, client: FakeGhClient) -> None:
    assert report.label == "manual" and report.rerun is None and not report.changed
    assert len(report.manual_lines) == 2
    assert "ci:run" in report.manual_lines[0] and "#7" in report.manual_lines[0]
    assert "gh run rerun" in report.manual_lines[1]
    assert _writes(client) == []


def test_labels_off_writes_nothing_and_names_the_run(tmp_path: Path) -> None:
    repo, client, head = _pr_world(tmp_path)
    _cancelled(client, head)
    settings = parse_settings({"forge": {"labels": "off"}}, source="test")

    report = request_ci(repo, 7, client, settings=settings)

    _assert_manual(report, client)
    assert "forge.labels: off" in report.manual_lines[0]
    assert f"gh run rerun {CI_RUN}" in report.manual_lines[1]


@pytest.mark.parametrize("placement", ["quiet", "stealth"])
def test_quiet_and_stealth_write_nothing(tmp_path: Path, placement: str) -> None:
    """The checkout's own `.fr/ci.yaml` names the label shown (what `ci.yml` reads)."""
    repo, client, _ = _pr_world(tmp_path)
    settings = parse_settings({"placement": placement}, source="test")

    report = request_ci(repo, 7, client, settings=settings)

    _assert_manual(report, client)
    assert f"placement {placement}" in report.manual_lines[0]


def test_a_real_quiet_checkout_writes_nothing(tmp_path: Path) -> None:
    from tests.unit.test_config_protection_executors import _quiet_with_config

    root = _quiet_with_config(tmp_path, {".fr/ci.yaml": DECLARED})
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "ci.yaml").write_text(DECLARED)
    client = FakeGhClient()

    report = request_ci(root, 7, client)

    assert report.label == "manual" and len(report.manual_lines) == 2
    assert "placement quiet" in report.manual_lines[0]
    assert _writes(client) == []


def test_a_gitlab_remote_writes_nothing_and_reads_nothing(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path)
    (repo / ".devcontainer").mkdir()
    profiles_file(repo).write_text(
        "schema_version: 2\nforge: {type: gitlab, host: gitlab.example.com}\n"
    )
    _commit(repo, "gitlab")
    client.calls.clear()

    report = request_ci(repo, 7, client)

    _assert_manual(report, client)
    assert "the forge is gitlab" in report.manual_lines[0]
    assert "<the cancelled run's id>" in report.manual_lines[1]
    assert client.calls == []


def test_no_declared_label_requests_nothing(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path, ci_yaml="gate_checks: [ci-ok]\n")
    client.calls.clear()

    report = request_ci(repo, 7, client)

    assert report == RequestReport(label="manual")
    assert report.manual_lines == () and not report.changed
    assert client.calls == []


def test_a_forge_refusal_is_a_request_error(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path)
    client.fail_on_mutation = 0

    with pytest.raises(CiRequestError, match="configured failure"):
        request_ci(repo, 7, client)


def test_the_report_prints_label_rerun_and_manual_lines() -> None:
    assert RequestReport(label="added", rerun=5).lines() == ["label: added", "rerun: 5"]
    manual = RequestReport(label="manual", manual_lines=("a", "b"))
    assert manual.lines() == ["label: manual", "rerun: none", "a", "b"]


# --- the call sites' wrapper (R8) ---------------------------------------------------------


def test_the_call_site_finds_the_branchs_pr_and_says_what_changed(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path)
    said: list[str] = []

    report = request_at_call_site(repo, said.append, branch=BRANCH, client=client)

    assert report is not None and report.label == "added"
    assert said == ["requested CI on PR #7: label added"]


def test_the_call_site_warns_on_a_failed_request_and_returns_none(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path)
    client.fail_on_mutation = 0
    said: list[str] = []

    assert request_at_call_site(repo, said.append, pr=7, client=client) is None
    assert len(said) == 1 and said[0].startswith("warning: fr could not request CI")


def test_the_call_site_does_nothing_without_an_open_pr(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path)
    _git(repo, "checkout", "-q", "-b", "other")
    said: list[str] = []

    assert request_at_call_site(repo, said.append, branch="other", client=client) is None
    assert said == [] and _writes(client) == []


# --- a reserved label is refused before any write (security review of phase 3) -------------


@pytest.mark.parametrize(
    "label",
    ["approved-fr", "Approved-FR", "ready-fr", "gate:tester", "verification:live",
     "fr:ready", "fr-queue:release", "runner:herdr", "manual", "spec:x"],
)  # fmt: skip
def test_a_reserved_request_label_is_refused_with_no_forge_write(
    tmp_path: Path, label: str
) -> None:
    repo, client, head = _pr_world(
        tmp_path, ci_yaml=f"gate_checks: [ci-ok]\nrequest_label: {label!r}\n"
    )
    _cancelled(client, head)
    client.calls.clear()

    with pytest.raises(CiRequestError, match="fr will not add it"):
        request_ci(repo, 7, client)

    assert _writes(client) == [] and client.calls == []


def test_a_reserved_label_at_a_call_site_warns_and_writes_nothing(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(
        tmp_path, ci_yaml="gate_checks: [ci-ok]\nrequest_label: approved-fr\n"
    )
    client.calls.clear()
    said: list[str] = []

    assert request_at_call_site(repo, said.append, branch=BRANCH, client=client) is None
    assert len(said) == 1 and "fr will not add it" in said[0]
    assert client.calls == []


def test_reserved_label_names_only_frs_own_labels() -> None:
    from fr.ci_request import reserved_label

    assert reserved_label("ci:run") is None
    assert reserved_label("needs-ci") is None
    assert reserved_label("approved-fr") is not None


# --- review p3: the branch's label, a label alone, case, which runs -------------------------


def _branch_declares(repo: Path, body: str) -> None:
    """The branch's own `.fr/ci.yaml` (what `ci.yml`'s `classify` reads) departs from the
    default branch's."""
    (repo / ".fr" / "ci.yaml").write_text(body)
    _commit(repo, "branch ci.yaml")


def test_a_branch_label_the_default_branch_lacks_refuses_before_any_write(
    tmp_path: Path,
) -> None:
    """p3-r1: the default branch declares no label, the branch does (as on the PR that
    adopts the key): a re-run would only defer again, so fr says why and writes nothing."""
    from fr.ci_request import CiRequestMismatchError

    repo, client, head = _pr_world(tmp_path, ci_yaml="gate_checks: [ci-ok]\n")
    _branch_declares(repo, DECLARED)
    _cancelled(client, head)
    client.calls.clear()

    with pytest.raises(CiRequestMismatchError) as exc:
        request_ci(repo, 7, client)

    assert str(exc.value) == (
        "this branch's .fr/ci.yaml defers on `ci:run`, which the default branch does not "
        "declare: add `ci:run` to the PR by hand and run `fr pr request-ci`, mark the PR ready, "
        "or merge the default branch if it renamed the label"
    )
    assert _writes(client) == []


def test_a_renamed_branch_label_refuses_while_the_pr_lacks_it(tmp_path: Path) -> None:
    """p3-r1: the branch renames the label; the default's label would not lift deferral."""
    from fr.ci_request import CiRequestMismatchError

    repo, client, head = _pr_world(tmp_path)
    _branch_declares(repo, 'gate_checks: [ci-ok]\nrequest_label: "ci:go"\n')
    _cancelled(client, head)
    client.prs[(REPO, 7)]["head_oid"] = _git(repo, "rev-parse", "HEAD")  # the PR's head

    with pytest.raises(CiRequestMismatchError, match="defers on `ci:go`"):
        request_ci(repo, 7, client)
    assert _writes(client) == []


def test_a_renamed_branch_label_the_pr_carries_is_re_run(tmp_path: Path) -> None:
    """p3-r1 and p3-r4: the PR carries the branch's label (in another case): its runs do
    not defer, so the cancelled run is re-run."""
    repo, client, head = _pr_world(tmp_path, labels=("CI:Go",))
    _branch_declares(repo, 'gate_checks: [ci-ok]\nrequest_label: "ci:go"\n')
    _cancelled(client, head)

    assert request_ci(repo, 7, client).rerun == CI_RUN


def test_the_label_is_present_whatever_its_case(tmp_path: Path) -> None:
    """p3-r4: GitHub compares label names case-insensitively."""
    repo, client, _ = _pr_world(tmp_path, labels=("CI:Run",))

    assert request_ci(repo, 7, client) == RequestReport(label="present", rerun=None)
    assert _writes(client) == []


def test_a_label_added_with_no_re_run_is_not_a_change(tmp_path: Path) -> None:
    """p3-r2: a `labeled` event starts no run, so a label alone puts no run on its way."""
    repo, client, _ = _pr_world(tmp_path)

    report = request_ci(repo, 7, client)

    assert report == RequestReport(label="added", rerun=None)
    assert not report.changed
    assert RequestReport(label="present", rerun=5).changed


def test_no_rerun_adds_only_the_label(tmp_path: Path) -> None:
    """p3-r3: a push about to move the head would cancel the re-run with its own run."""
    repo, client, head = _pr_world(tmp_path)
    _cancelled(client, head)

    assert request_ci(repo, 7, client, rerun=False) == RequestReport(label="added", rerun=None)
    assert _writes(client) == ["ensure_labels", "edit_pr_labels"]


def test_only_ci_yml_pull_request_runs_are_re_run() -> None:
    """p3-r5 (DERIVED): a cancelled gate in another workflow's run, or in a `ci.yml` run of
    another event, is never re-run."""
    records = _with("green-head", "ci-ok", conclusion="cancelled")
    matrix = next(r for r in records if r["name"] == "matrix")
    matrix.update(conclusion="cancelled")
    assert matrix["run_path"] == ".github/workflows/acceptance-report.yml"
    assert stranded_runs(records, ["ci-ok", "matrix"]) == [CI_RUN]

    pushed = _with("green-head", "ci-ok", conclusion="cancelled", run_event="push")
    assert stranded_runs(pushed, ["ci-ok"]) == []


def test_a_head_declared_gate_in_another_workflow_is_not_re_run(tmp_path: Path) -> None:
    """p3-r5: the branch adds a gate named after another workflow's check; the re-run's
    gates are the base's, and only `ci.yml`'s pull_request runs are re-run."""
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    _branch_declares(repo, 'gate_checks: [ci-ok, matrix]\nrequest_label: "ci:run"\n')
    records = _captured("green-head")
    for r in records:
        if r["name"] == "matrix":
            r.update(conclusion="cancelled")
    client.commit_checks_by_sha[(REPO, head)] = records

    assert request_ci(repo, 7, client).rerun is None
    assert "rerun_workflow_run" not in _writes(client)


@pytest.mark.parametrize(
    ("witness", "want"),
    [(True, "the CI witness asks again"), (False, "run `fr pr request-ci --pr 7`")],
)
def test_the_call_site_warning_names_who_asks_again(
    tmp_path: Path, witness: bool, want: str
) -> None:
    """p3-r6: where no witness follows, the warning names the command that asks again."""
    repo, client, _ = _pr_world(tmp_path)
    client.fail_on_mutation = 0
    said: list[str] = []

    request_at_call_site(repo, said.append, pr=7, client=client, witness=witness)

    assert len(said) == 1 and want in said[0]
    assert ("witness" in said[0]) is witness


def test_the_call_site_warns_on_a_branch_label_mismatch(tmp_path: Path) -> None:
    repo, client, _ = _pr_world(tmp_path, ci_yaml="gate_checks: [ci-ok]\n")
    _branch_declares(repo, DECLARED)
    said: list[str] = []

    assert request_at_call_site(repo, said.append, pr=7, client=client) is None
    assert len(said) == 1 and "defers on `ci:run`" in said[0]
    assert _writes(client) == []


# --- p3-absent-ci-ok-not-requested: a deferred run reports no gate at all -------------------

DEFERRED_RUN = 46358251278
"""PR 1807's deferred `CI` run (`commit_checks/deferred-head/`)."""


def _deferred() -> list[dict[str, Any]]:
    """The captured deferred head's records (commit 8a5d0c746)."""
    from tests.unit.test_commit_checks import MomentGh, _sha

    return RealGhRestClient(run=MomentGh("deferred-head")).commit_checks(
        REPO, _sha("deferred-head")
    )


def test_a_deferred_run_with_no_gate_check_is_found_to_re_run() -> None:
    records = _deferred()
    assert not any(r["name"] == "ci-ok" for r in records)

    assert stranded_runs(records, ["ci-ok"]) == [DEFERRED_RUN]


def test_a_gate_absent_from_a_run_that_was_not_cancelled_is_not_re_run() -> None:
    """DERIVED from the captured deferred head: the `CI` run finished, nothing cancelled."""
    records = _deferred()
    for r in records:
        if r["run_id"] == DEFERRED_RUN:
            r.update(run_conclusion="success")
            if r["name"] == "defer":
                r.update(conclusion="success")

    assert stranded_runs(records, ["ci-ok"]) == []


def test_a_present_gate_keeps_a_cancelled_run_without_one_from_a_re_run() -> None:
    """DERIVED: a gate check on the sha means the absent rule does not apply."""
    records = [*_deferred(), *_captured("green-head")]

    assert stranded_runs(records, ["ci-ok"]) == []


def test_no_gate_re_runs_nothing() -> None:
    """l-errors-r7: with no gate to answer, nothing is re-run, as the docstring says."""
    records = _deferred()
    assert stranded_runs(records, []) == []
    from fr.ci_request import deferred_runs

    assert deferred_runs(records, []) == []


# --- lens review: the label CI sees, a loop with no bound, the PR's own file -------------------


def _default_renames(repo: Path, label: str) -> None:
    """Another clone moves the default branch's `request_label` to *label*; this clone has
    not fetched it, so its `origin/main` is stale."""
    other = repo.parent / "other"
    _git(repo.parent, "clone", "-q", "-b", "main", str(repo.parent / "derio-net" / "super-fr.git"),
         str(other))  # fmt: skip
    _git(other, "config", "user.email", "t@example.com")
    _git(other, "config", "user.name", "T")
    (other / ".fr" / "ci.yaml").write_text(f'gate_checks: [ci-ok]\nrequest_label: "{label}"\n')
    _commit(other, "rename the request label")
    _git(other, "push", "-q", "origin", "main")


def test_the_request_label_is_read_from_a_freshly_fetched_default(tmp_path: Path) -> None:
    """l-errors-r4 (a): `ci.yml` reads the merge with the base as it is now, not this clone's
    stale `origin/main`."""
    from fr.run.ci_evidence import declared_request_label

    repo, _client, _ = _pr_world(tmp_path)
    _default_renames(repo, "ci:go")

    assert declared_request_label(repo) == "ci:go"


def test_a_default_branch_fr_cannot_fetch_refuses(tmp_path: Path) -> None:
    """l-errors-r4 (a): a failed fetch is a refusal, never a silent stale read."""
    from fr.run.ci_evidence import CiEvidenceRefused, declared_request_label

    repo, _client, _ = _pr_world(tmp_path)
    _git(repo, "remote", "set-url", "origin", str(tmp_path / "gone.git"))

    with pytest.raises(CiEvidenceRefused, match="could not fetch origin/main"):
        declared_request_label(repo)


def test_a_branch_that_kept_the_old_label_is_no_mismatch(tmp_path: Path) -> None:
    """l-errors-r4 (b): the default renamed the label after the branch forked. The PR's merge
    result holds the new one, so the branch's older value is no mismatch and fr re-runs."""
    repo, client, head = _pr_world(tmp_path, labels=("ci:go",))
    _default_renames(repo, "ci:go")
    _cancelled(client, head)

    assert request_ci(repo, 7, client).rerun == CI_RUN


def test_a_re_run_that_deferred_again_is_not_re_run_once_more(tmp_path: Path) -> None:
    """l-errors-r4 (c): a run on its second attempt that still deferred would defer again on a
    third: fr refuses, naming the label, and re-runs nothing."""
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    records = _deferred()
    for r in records:
        if r["run_id"] == DEFERRED_RUN:
            r["run_attempt"] = 2  # DERIVED: the captured deferred head, re-run once
    client.commit_checks_by_sha[(REPO, head)] = records

    with pytest.raises(CiRequestError, match="deferred again") as exc:
        request_ci(repo, 7, client)

    assert "ci:run" in str(exc.value)
    assert "rerun_workflow_run" not in _writes(client)


def test_a_first_deferral_is_re_run(tmp_path: Path) -> None:
    repo, client, head = _pr_world(tmp_path, labels=("ci:run",))
    client.commit_checks_by_sha[(REPO, head)] = _deferred()

    assert request_ci(repo, 7, client).rerun == DEFERRED_RUN


def test_the_mismatch_reads_the_prs_own_head_not_the_local_one(tmp_path: Path) -> None:
    """l-security-r3: `--pr N` names another PR; its head's file decides, not this HEAD's."""
    repo, client, head = _pr_world(tmp_path)
    _branch_declares(repo, 'gate_checks: [ci-ok]\nrequest_label: "ci:go"\n')
    _cancelled(client, head)  # the PR's head is still `head`, which declares ci:run

    report = request_ci(repo, 7, client)

    assert report.rerun == CI_RUN and report.notes == ()


def test_a_pr_head_this_clone_cannot_read_skips_the_mismatch_and_says_so(tmp_path: Path) -> None:
    repo, client, head = _pr_world(tmp_path)
    _branch_declares(repo, 'gate_checks: [ci-ok]\nrequest_label: "ci:go"\n')
    absent = "0123456789abcdef0123456789abcdef01234567"
    client.prs[(REPO, 7)]["head_oid"] = absent
    client.commit_checks_by_sha[(REPO, absent)] = _with(
        "green-head", "ci-ok", conclusion="cancelled"
    )

    report = request_ci(repo, 7, client)

    assert report.rerun == CI_RUN
    assert len(report.notes) == 1 and "did not check PR #7's own .fr/ci.yaml" in report.notes[0]
    assert report.notes[0] in report.lines()


def test_a_fork_pr_gets_the_manual_lines_and_no_write(tmp_path: Path) -> None:
    """l-security-r2: fr labels and re-runs only a PR whose head is in this repo."""
    repo, client, head = _pr_world(tmp_path)
    client.prs[(REPO, 7)]["cross_repo"] = True
    _cancelled(client, head)

    report = request_ci(repo, 7, client)

    assert report.label == "manual" and "not in this repository" in report.manual_lines[0]
    assert _writes(client) == []


def test_the_rest_client_posts_the_rerun_failed_jobs_route() -> None:
    fake = FixtureGh(writes={("POST", f"{R}/actions/runs/{CI_RUN}/rerun-failed-jobs"): ""})
    assert RealGhRestClient(run=fake).rerun_failed_jobs(REPO, CI_RUN) is None
    assert [parse_api(a)[:3] for a in fake.calls] == [
        ("POST", None, f"{R}/actions/runs/{CI_RUN}/rerun-failed-jobs")
    ]


def test_the_gh_client_posts_the_rerun_failed_jobs_route(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(_gh, "_run_gh", lambda argv: calls.append(list(argv)) or "")
    RealGhClient().rerun_failed_jobs(REPO, CI_RUN)
    assert calls == [["api", "-X", "POST", f"repos/{REPO}/actions/runs/{CI_RUN}/rerun-failed-jobs"]]


def test_rerun_failed_jobs_is_on_the_protocol_and_unsupported_elsewhere() -> None:
    assert "rerun_failed_jobs" in GhClient.__dict__

    class _Ops(UnsupportedBatchOps):
        backend = "gitlab"

    with pytest.raises(UnsupportedForgeOperation, match="rerun_failed_jobs"):
        _Ops().rerun_failed_jobs(REPO, 1)
