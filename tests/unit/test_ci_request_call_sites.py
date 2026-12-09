"""Where fr requests CI (spec 2026-11-29-run-state-ci-cost R8, R10): `fr push` at `deliver`,
`fr pr create`, the debt sweep's PR opener and `fr pr request-ci`.

The push and PR tests run `fr` against a real clone of a local bare origin (the
`test_git_policy_push` harness); the forge is a `FakeGhClient`.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ci_request import RequestReport, reached_deliver
from fr.cli import app
from fr.debt import sweep as _sweep
from fr.git_policy import push as push_mod
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.settings_repo import git, make_repo
from tests.unit.test_git_policy_push import (
    ASK,
    _answered,
    _approve,
    _commit,
    _feature,
    _push,
    _request_id,
    _seed_run,
)

pytestmark = pytest.mark.own_artifacts

runner = CliRunner()
SLUG = "derio-net/demo"
DECLARED = 'gate_checks: [ci-ok]\nrequest_label: "ci:run"\n'


def _declare(repo: Path, settings: str | None = None) -> None:
    """`.fr/ci.yaml` (and optionally settings) on the default branch, as a merge put it."""
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "ci.yaml").write_text(DECLARED)
    if settings is not None:
        (repo / ".fr" / "settings.yaml").write_text(settings)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "ci")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    git(repo, "remote", "set-head", "origin", "main")


def _at(repo: Path, cursor: str) -> None:
    runs = repo / ARTIFACT_ROOT / "runs" / "r1.yaml"
    runs.write_text(runs.read_text().replace("cursor: implement", f"cursor: {cursor}"))
    git(repo, "commit", "-qam", f"chore(fr): run r1 — at {cursor}")


def _repo(tmp_path: Path, cursor: str | None = "deliver", settings: str | None = None) -> Path:
    repo = make_repo(tmp_path)
    _declare(repo, settings)
    _feature(repo)
    if cursor is not None:
        _seed_run(repo)
        if cursor != "implement":
            _at(repo, cursor)
    _commit(repo, "a", "feat(x): a")
    return repo


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """`request` when fr requests CI, `push` when git pushes, in order."""
    seen: list[str] = []
    real = push_mod.run_git

    def recording(cwd: Path, args: Sequence[str], env=None, stdin=None):  # type: ignore[no-untyped-def]
        if args and args[0] == "push":
            seen.append("push")
        return real(cwd, args, env, stdin)

    def request(repo_root: Path, say: Any, **kw: Any) -> RequestReport:
        seen.append("request")
        return RequestReport(label="added")

    monkeypatch.setattr(push_mod, "run_git", recording)
    monkeypatch.setattr("fr.ci_request.request_at_call_site", request)
    return seen


# --- the cursor -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cursor", "want"),
    [("implement", False), ("lens-review", False), ("deliver", True), ("nope", False)],
)
def test_reached_deliver_reads_the_shapes_step_order(
    tmp_path: Path, cursor: str, want: bool
) -> None:
    from fr.run.model import parse_run_state

    repo = _repo(tmp_path, cursor="implement")
    text = (repo / ARTIFACT_ROOT / "runs" / "r1.yaml").read_text()
    state = parse_run_state(text.replace("cursor: implement", f"cursor: {cursor}"))
    assert reached_deliver(repo, state) is want


# --- fr push ----------------------------------------------------------------------------


def test_push_at_deliver_requests_ci_before_the_push(tmp_path: Path, events: list[str]) -> None:
    result = _push(_repo(tmp_path))

    assert result.exit_code == 0, result.output
    assert events == ["request", "push"]


def test_push_before_deliver_requests_nothing(tmp_path: Path, events: list[str]) -> None:
    result = _push(_repo(tmp_path, cursor="implement"))

    assert result.exit_code == 0, result.output
    assert events == ["push"]


def test_push_with_no_run_requests_nothing(tmp_path: Path, events: list[str]) -> None:
    result = _push(_repo(tmp_path, cursor=None))

    assert result.exit_code == 0, result.output
    assert events == ["push"]


def test_push_requests_only_after_the_approval(
    tmp_path: Path, events: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R8: after the `git.push: ask` approval. A push the ask refuses requests nothing."""
    repo = _repo(tmp_path, settings=ASK)
    _answered(monkeypatch, True)

    refused = _push(repo)
    assert refused.exit_code == 2, refused.output
    assert events == []

    _approve(repo, _request_id(refused.output))
    result = _push(repo)
    assert result.exit_code == 0, result.output
    assert events == ["request", "push"]


def test_push_requests_only_after_the_subject_check(tmp_path: Path, events: list[str]) -> None:
    repo = _repo(tmp_path)
    _commit(repo, "b", "not a conventional subject")

    result = _push(repo)

    assert result.exit_code == 2, result.output
    assert events == []


def test_a_failed_request_warns_and_the_push_happens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    forge = FakeGhClient()
    forge.add_pr(SLUG, 7, head_ref="feat/x")
    forge.fail_on_mutation = 0  # the label write fails
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: forge)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)
    pushes: list[list[str]] = []
    real = push_mod.run_git

    def recording(cwd: Path, args: Sequence[str], env=None, stdin=None):  # type: ignore[no-untyped-def]
        if args and args[0] == "push":
            pushes.append(list(args))
        return real(cwd, args, env, stdin)

    monkeypatch.setattr(push_mod, "run_git", recording)

    result = _push(repo)

    assert result.exit_code == 0, result.output
    assert "warning: fr could not request CI" in result.output
    assert "configured failure" in result.output
    assert pushes == [["push", "-u", "origin", "feat/x"]]


def test_a_raising_request_warns_and_the_push_happens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    forge = FakeGhClient()
    forge.add_pr(SLUG, 7, head_ref="feat/x")
    monkeypatch.setattr("fr.hostclient.client_for", lambda root: forge)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)

    def boom(*a: Any, **kw: Any) -> RequestReport:
        raise FakeGhError("HTTP 502")

    monkeypatch.setattr("fr.ci_request.request_ci", boom)

    result = _push(repo)

    assert result.exit_code == 0, result.output
    assert "warning: fr could not request CI" in result.output and "HTTP 502" in result.output
    assert "pushed" in result.output


# --- fr pr create -----------------------------------------------------------------------


def _create(repo: Path, tmp_path: Path):
    (tmp_path / "body.md").write_text("Body.\n")
    return runner.invoke(
        app,
        ["pr", "create", "--title", "t", "--body-file", str(tmp_path / "body.md")],
        env={"FR_REPO_ROOT": str(repo)},
    )


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch) -> FakeGhClient:
    from fr.commands import pr_cmd

    fake = FakeGhClient()
    monkeypatch.setattr(pr_cmd, "client_for", lambda root: fake)
    monkeypatch.setattr(pr_cmd, "origin_slug", lambda root: SLUG)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)
    return fake


@pytest.mark.parametrize(
    ("cursor", "labelled"), [("deliver", True), (None, True), ("implement", False)]
)
def test_pr_create_labels_at_deliver_and_outside_a_run(
    tmp_path: Path, forge: FakeGhClient, cursor: str | None, labelled: bool
) -> None:
    repo = _repo(tmp_path, cursor=cursor)
    git(repo, "push", "-q", "origin", "feat/x")

    result = _create(repo, tmp_path)

    assert result.exit_code == 0, result.output
    names = [c[0] for c in forge.calls]
    assert names[0] == "create_pr"
    assert ("edit_pr_labels" in names) is labelled
    if labelled:
        assert forge.pr_labels[(SLUG, 100)] == {"ci:run"}
        assert "requested CI on PR #100: label added" in result.output


def test_pr_create_warns_when_the_request_fails_and_the_pr_stays_open(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    repo = _repo(tmp_path, cursor=None)
    forge.fail_on_mutation = 1  # create_pr is mutation 0; the label write fails
    result = _create(repo, tmp_path)

    assert result.exit_code == 0, result.output
    assert "warning: fr could not request CI" in result.output
    assert "opened draft PR" in result.output


# --- the debt sweep's opener ------------------------------------------------------------


def test_the_debt_sweep_pr_is_labelled_at_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.commands import debt_cmd

    repo = _repo(tmp_path, cursor=None)
    fake = FakeGhClient()
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)
    monkeypatch.setattr("fr.debt.sweep.pr_body", lambda result, **kw: "body")

    debt_cmd._open_or_refresh(
        repo,
        fake,
        SLUG,
        "main",
        object(),
        30,
        False,
        existing=fake.open_pr_in_repo(SLUG, _sweep.BRANCH),
    )

    names = [c[0] for c in fake.calls]
    assert names[:2] == ["open_pr_in_repo", "create_pr"] or names[0] == "create_pr"
    assert fake.pr_labels[(SLUG, 100)] == {"ci:run"}


def test_the_debt_sweep_warns_when_the_label_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.commands import debt_cmd

    repo = _repo(tmp_path, cursor=None)
    fake = FakeGhClient()
    fake.fail_on_mutation = 1
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)
    monkeypatch.setattr("fr.debt.sweep.pr_body", lambda result, **kw: "body")

    debt_cmd._open_or_refresh(
        repo,
        fake,
        SLUG,
        "main",
        object(),
        30,
        False,
        existing=fake.open_pr_in_repo(SLUG, _sweep.BRANCH),
    )

    err = capsys.readouterr().err
    assert "fr debt: warning: fr could not request CI" in err


# --- fr pr request-ci (R10) -------------------------------------------------------------


def _request_ci(repo: Path, *args: str):
    return runner.invoke(app, ["pr", "request-ci", *args], env={"FR_REPO_ROOT": str(repo)})


def test_request_ci_finds_the_branchs_pr_and_prints_the_report(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    repo = _repo(tmp_path, cursor="implement")
    forge.add_pr(SLUG, 7, head_ref="feat/x")

    result = _request_ci(repo)

    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[:2] == ["label: added", "rerun: none"]


def test_request_ci_takes_a_pr_number(tmp_path: Path, forge: FakeGhClient) -> None:
    repo = _repo(tmp_path, cursor="implement")
    forge.add_pr(SLUG, 9, head_ref="other", labels=["ci:run"])

    result = _request_ci(repo, "--pr", "9")

    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[:2] == ["label: present", "rerun: none"]


def test_request_ci_with_no_pr_for_the_branch_exits_2_naming_pr(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    result = _request_ci(_repo(tmp_path, cursor="implement"))

    assert result.exit_code == 2, result.output
    assert "--pr" in result.output


def test_request_ci_refuses_a_forge_failure(tmp_path: Path, forge: FakeGhClient) -> None:
    repo = _repo(tmp_path, cursor="implement")
    forge.add_pr(SLUG, 7, head_ref="feat/x")
    forge.fail_on_mutation = 0

    result = _request_ci(repo)

    assert result.exit_code == 2, result.output
    assert "configured failure" in result.output


# --- review p3: re-run only what the push will not replace; who asks again ------------------


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The keyword arguments of every call-site request, in order."""
    seen: list[dict[str, Any]] = []

    def request(repo_root: Path, say: Any, **kw: Any) -> RequestReport:
        seen.append(kw)
        return RequestReport(label="added")

    monkeypatch.setattr("fr.ci_request.request_at_call_site", request)
    return seen


def test_a_push_that_moves_the_head_adds_only_the_label(
    tmp_path: Path, asked: list[dict[str, Any]]
) -> None:
    """p3-r3: the push's own `synchronize` run would cancel a re-run of the old head."""
    result = _push(_repo(tmp_path))

    assert result.exit_code == 0, result.output
    assert [kw.get("rerun") for kw in asked] == [False]


def test_a_push_with_nothing_to_push_may_re_run(
    tmp_path: Path, asked: list[dict[str, Any]]
) -> None:
    repo = _repo(tmp_path)
    assert _push(repo).exit_code == 0

    result = _push(repo)

    assert result.exit_code == 0, result.output
    assert [kw.get("rerun") for kw in asked] == [False, True]
    assert all(kw.get("witness", True) for kw in asked)  # a run at deliver: its witness asks


@pytest.mark.parametrize(("cursor", "witness"), [("deliver", True), (None, False)])
def test_pr_create_says_whether_a_witness_follows(
    tmp_path: Path, forge: FakeGhClient, asked: list[dict[str, Any]], cursor: str | None,
    witness: bool,
) -> None:  # fmt: skip
    """p3-r6: outside a run no CI witness follows, so the warning names `fr pr request-ci`."""
    repo = _repo(tmp_path, cursor=cursor)
    git(repo, "push", "-q", "origin", "feat/x")

    assert _create(repo, tmp_path).exit_code == 0
    assert [kw.get("witness") for kw in asked] == [witness]


def test_the_debt_sweep_warning_names_request_ci(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.commands import debt_cmd

    repo = _repo(tmp_path, cursor=None)
    fake = FakeGhClient()
    fake.fail_on_mutation = 1
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)
    monkeypatch.setattr("fr.debt.sweep.pr_body", lambda result, **kw: "body")

    debt_cmd._open_or_refresh(
        repo,
        fake,
        SLUG,
        "main",
        object(),
        30,
        False,
        existing=fake.open_pr_in_repo(SLUG, _sweep.BRANCH),
    )

    err = capsys.readouterr().err
    assert "run `fr pr request-ci --pr 100` to ask again" in err
    assert "witness" not in err


def test_the_debt_sweep_requests_again_when_it_refreshes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p3-r6: the refresh force-pushed the branch; its PR is asked again, not left deferred."""
    from fr.commands import debt_cmd
    from fr.debt import sweep as sw

    repo = _repo(tmp_path, cursor=None)
    fake = FakeGhClient()
    fake.add_pr(SLUG, 12, head_ref=sw.BRANCH)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: SLUG)
    monkeypatch.setattr("fr.debt.sweep.pr_body", lambda result, **kw: "body")

    debt_cmd._open_or_refresh(
        repo,
        fake,
        SLUG,
        "main",
        object(),
        30,
        False,
        existing=fake.open_pr_in_repo(SLUG, _sweep.BRANCH),
    )

    assert fake.pr_labels[(SLUG, 12)] == {"ci:run"}


def test_request_ci_explains_a_branch_label_the_default_lacks(
    tmp_path: Path, forge: FakeGhClient
) -> None:
    """p3-r1: the explanation, never a bare `label: manual` / `rerun: none`."""
    repo = make_repo(tmp_path)
    _feature(repo)
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "ci.yaml").write_text(DECLARED)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "ci: adopt the request label")
    git(repo, "fetch", "-q", "origin")
    git(repo, "remote", "set-head", "origin", "main")
    forge.add_pr(SLUG, 7, head_ref="feat/x")

    result = _request_ci(repo)

    assert result.exit_code == 2, result.output
    assert "defers on `ci:run`, which the default branch does not declare" in result.output
    assert "label: manual" not in result.output
    assert [c[0] for c in forge.calls if c[0] in {"edit_pr_labels", "rerun_workflow_run"}] == []


# --- lens review: request-ci's own PR lookup -------------------------------------------------


@pytest.mark.parametrize("error", ["unsupported", "host"])
def test_request_ci_names_the_manual_steps_when_the_lookup_cannot_run(
    tmp_path: Path, forge: FakeGhClient, monkeypatch: pytest.MonkeyPatch, error: str
) -> None:
    """l-errors-r6: a forge that cannot look the PR up, or a refused host, is exit 2 with the
    lines a person would run, never a traceback."""
    from fr.ghclient import HostRefusedError, UnsupportedForgeOperation

    def lookup(repo: str, branch: str) -> Any:
        if error == "unsupported":
            raise UnsupportedForgeOperation("open_pr_in_repo", "gitlab")
        raise HostRefusedError("host example.invalid is not logged in")

    monkeypatch.setattr(forge, "open_pr_in_repo", lookup)
    result = _request_ci(_repo(tmp_path, cursor="implement"))

    assert result.exit_code == 2, result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)
    words = " ".join(result.output.split())
    assert "add the label ci:run" in words and "gh run rerun" in words


def test_request_ci_skips_a_fork_pr_on_the_branch_name(tmp_path: Path, forge: FakeGhClient) -> None:
    """l-security-r2: a fork's PR with this branch's name is not this branch's PR."""
    forge.add_pr(SLUG, 7, head_ref="feat/x", cross_repo=True)

    result = _request_ci(_repo(tmp_path, cursor="implement"))

    assert result.exit_code == 2, result.output
    assert "--pr" in result.output
    assert not any(n in {"ensure_labels", "edit_pr_labels"} for n, _ in forge.calls)


def test_request_ci_on_a_fork_pr_number_writes_nothing(tmp_path: Path, forge: FakeGhClient) -> None:
    """l-security-r2: `--pr N` naming a fork's PR gets the manual lines, and no write."""
    forge.add_pr(SLUG, 9, head_ref="other", cross_repo=True)

    result = _request_ci(_repo(tmp_path, cursor="implement"), "--pr", "9")

    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[0] == "label: manual"
    assert "not in this repository" in " ".join(result.output.split())
    assert not any(
        n in {"ensure_labels", "edit_pr_labels", "rerun_workflow_run"} for n, _ in forge.calls
    )
