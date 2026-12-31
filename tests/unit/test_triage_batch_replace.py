"""Replacement CLI uses fake forge/checkout/runner; never touches live panes."""

import subprocess
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from fr.cli import app
from fr.commands import triage_batch_cmd as cmd
from fr.triage.batch import last_dispatch, save_batches
from fr.triage.model import DispatchEvent, load_judgements
from fr_dispatch.protocols import ReplacementRequest, ReplacementResult
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_triage_batch_dispatch import JUDGEMENTS, REPO, FakeCheckout, _state


class FakeOperation:
    name = "b-lifecycle-test"

    def __init__(self):
        self.calls = []
        self.failure = None
        self.result = ReplacementResult(True, "uptake-confirmed", "target")

    @contextmanager
    def ownership(self):
        self.calls.append("pane-lock")
        yield
        self.calls.append("unlock")

    def inspect(self):
        self.calls.append("inspect")
        if self.failure:
            raise ValueError(self.failure)

    def prepare(self):
        self.calls.append("prepare")

    def execute(self):
        self.calls.append("execute")
        return self.result

    def reconcile(self):
        self.calls.append("reconcile")
        if self.failure:
            raise ValueError(self.failure)
        return self.result

    def activate(self, *, success):
        self.calls.append("activate")


@pytest.fixture
def env(tmp_path, monkeypatch):
    target = _state(tmp_path, judgements=JUDGEMENTS.replace("runner: fake", "runner: herdr"))
    j = load_judgements(target / "judgements.yaml")
    b = j.batches[0].model_copy(
        update={
            "events": [
                DispatchEvent(
                    kind="dispatch",
                    at=datetime(2026, 9, 26, tzinfo=UTC),
                    runner="herdr",
                    handle="p1",
                    branch="feat/original",
                    reserved_version="6.0.0",
                )
            ]
        }
    )
    save_batches(target / "judgements.yaml", [b], read=j.batches)
    # a clone: replace reads its branch's record of landings (prerequisite-ancestry R14)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    checkout = FakeCheckout(tmp_path)
    monkeypatch.setattr(cmd, "make_checkout", lambda p: checkout)
    gh = FakeGhClient()
    monkeypatch.setattr(cmd, "make_client", lambda url: gh)
    op = FakeOperation()

    class FakeRunner:
        def replacement_pending(self, item, pane):
            return None

        def replacement_session(self, request):
            self.request = request
            return op

    runner = FakeRunner()
    monkeypatch.setattr(cmd, "load_runner", lambda name: runner)

    @contextmanager
    def scope_lock(path):
        op.calls.append("scope-lock")
        yield

    monkeypatch.setattr(cmd, "replacement_scope_lock", scope_lock)
    return target, gh, runner, op


def invoke(env, *args):
    target = env[0]
    return CliRunner().invoke(
        app,
        [
            "triage",
            "batch",
            "replace",
            "lifecycle",
            "--repo",
            REPO,
            "--dir",
            str(target),
            "--checkout",
            str(target),
            *args,
        ],
    )


def test_preview_no_writes_or_keys(env):
    path = env[0] / "judgements.yaml"
    before = path.read_bytes()
    result = invoke(env, "--model", "new", "--reason", "cost")
    assert result.exit_code == 0, result.output
    assert path.read_bytes() == before
    assert env[3].calls == ["inspect"]


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--reason", " "],
        ["--harness", "opencode", "--reason", "change"],
        ["--harness", "unknown", "--model", "new", "--reason", "change"],
        ["--reason", "noop"],
        ["--model", "", "--reason", "blank"],
    ],
)
def test_required_reason_model_noop_and_unsupported_refused(env, args):
    result = invoke(env, *args, "--yes")
    assert result.exit_code == 2, result.output
    assert "execute" not in env[3].calls


def test_success_preserves_dispatch_identity_and_lock_order(env):
    path = env[0] / "judgements.yaml"
    original = last_dispatch(load_judgements(path).batches[0])
    result = invoke(
        env, "--harness", "opencode", "--model", "openai/new", "--reason", "change", "--yes"
    )
    assert result.exit_code == 0, result.output
    b = load_judgements(path).batches[0]
    assert last_dispatch(b) == original
    assert b.launch.harness == "opencode" and b.launch.model == "openai/new"
    assert [e.result for e in b.events[1:]] == ["attempt", "success"]
    assert env[3].calls == [
        "scope-lock",
        "pane-lock",
        "inspect",
        "prepare",
        "execute",
        "activate",
        "unlock",
    ]
    assert [name for name, _ in env[1].calls] == ["list_prs_by_head"]


@pytest.mark.parametrize("status", ["MERGED", "CLOSED", "UNKNOWN"])
def test_live_pr_gate_overrides_dispatched_cache(env, monkeypatch, status):
    monkeypatch.setattr(
        env[1],
        "list_prs_by_head",
        lambda repo, branch: [
            {"number": 42, "state": status, "headRefName": branch, "isCrossRepository": False}
        ],
    )
    monkeypatch.setattr(
        env[1], "pr_view", lambda repo, n: {"state": status, "head_ref": "feat/original"}
    )
    result = invoke(env, "--model", "new", "--reason", "change", "--yes")
    assert result.exit_code == 2, result.output
    assert "prepare" not in env[3].calls


@pytest.mark.parametrize(
    "reason",
    ["working", "blocked", "unknown", "absent", "ambiguous", "draft", "self", "unreadable"],
)
def test_source_refusal_writes_no_attempt(env, reason):
    env[3].failure = reason
    before = (env[0] / "judgements.yaml").read_bytes()
    result = invoke(env, "--model", "new", "--reason", "change", "--yes")
    assert result.exit_code == 2, result.output
    assert (env[0] / "judgements.yaml").read_bytes() == before


def test_failure_stays_pending_until_explicit_repair(env):
    env[3].result = ReplacementResult(
        False, "source-exited", "shell", "startup failure; repair owed"
    )
    args = ["--model", "new", "--reason", "change", "--yes"]
    assert invoke(env, *args).exit_code == 1
    b = load_judgements(env[0] / "judgements.yaml").batches[0]
    assert b.launch.model == "claude-opus-5-5"
    assert invoke(env, *args).exit_code == 2
    assert invoke(env, "--repair", "--reason", "inspected shell", "--yes").exit_code == 0
    b = load_judgements(env[0] / "judgements.yaml").batches[0]
    assert b.events[-1].reconciled
    assert env[3].calls.count("execute") == 1


def test_batch_commit_failure_then_repair_never_executes_twice(env, monkeypatch):
    original = cmd.save_batches

    def fail_success(path, batches, **kwargs):
        if (
            batches[0].events[-1].kind == "replacement"
            and batches[0].events[-1].result == "success"
        ):
            raise OSError("disk failure")
        return original(path, batches, **kwargs)

    monkeypatch.setattr(cmd, "save_batches", fail_success)
    result = invoke(env, "--model", "new", "--reason", "change", "--yes")
    assert result.exit_code == 1 and "--repair" in result.output
    monkeypatch.setattr(cmd, "save_batches", original)
    assert invoke(env, "--repair", "--reason", "verified target", "--yes").exit_code == 0
    assert env[3].calls.count("execute") == 1
    assert load_judgements(env[0] / "judgements.yaml").batches[0].launch.model == "new"


def test_activation_failure_repairs_both_stores_without_second_success(env, monkeypatch):
    op = env[3]

    def fail(**kwargs):
        raise OSError("descriptor write")

    activate = op.activate
    monkeypatch.setattr(op, "activate", fail)
    result = invoke(env, "--model", "new", "--reason", "change", "--yes")
    assert result.exit_code == 1 and "--repair" in result.output
    monkeypatch.setattr(op, "activate", activate)
    before = (env[0] / "judgements.yaml").read_bytes()
    assert invoke(env, "--repair", "--reason", "verified target", "--yes").exit_code == 0
    assert (env[0] / "judgements.yaml").read_bytes() == before
    assert op.calls.count("execute") == 1


def test_scope_loser_cannot_inspect_or_write(env, monkeypatch):
    @contextmanager
    def loser(path):
        raise ValueError("scope locked")
        yield

    monkeypatch.setattr(cmd, "replacement_scope_lock", loser)
    before = (env[0] / "judgements.yaml").read_bytes()
    assert invoke(env, "--model", "new", "--reason", "change", "--yes").exit_code == 2
    assert not env[3].calls
    assert (env[0] / "judgements.yaml").read_bytes() == before


@pytest.mark.parametrize("raw", [None, {}, [{"number": "42"}]])
def test_unreadable_live_forge_refuses_even_without_cached_pr(env, monkeypatch, raw):
    monkeypatch.setattr(env[1], "list_prs_by_head", lambda *a: raw)
    result = invoke(env, "--model", "new", "--reason", "change", "--yes")
    assert result.exit_code == 2
    assert "inspect" not in env[3].calls


def test_prepared_before_attempt_write_can_be_reconciled_without_input(env, monkeypatch):
    pending = ReplacementRequest(
        f"{REPO}/run/batch-lifecycle",
        "p1",
        "b-lifecycle-test",
        "feat/original",
        str(env[0]),
        "claude",
        "claude-opus-5-5",
        "opencode",
        "openai/new",
        "orphan-prepared",
    )
    monkeypatch.setattr(env[2], "replacement_pending", lambda *a: pending)
    env[3].result = ReplacementResult(False, "prepared", "source", "aborted before input")
    result = invoke(env, "--repair", "--reason", "source inspected", "--yes")
    assert result.exit_code == 0, result.output
    assert "execute" not in env[3].calls and "prepare" not in env[3].calls
    b = load_judgements(env[0] / "judgements.yaml").batches[0]
    assert b.events[-1].attempt == "orphan-prepared" and b.events[-1].reconciled


def test_dispatch_repair_selects_real_dispatch_after_audit(env, monkeypatch):
    assert invoke(env, "--model", "new", "--reason", "change", "--yes").exit_code == 0
    j = load_judgements(env[0] / "judgements.yaml")
    from fr.triage import batch_dispatch

    monkeypatch.setattr(cmd, "_tracking_gate", lambda *a, **k: None)
    monkeypatch.setattr(cmd, "claim_env", lambda *a: None)
    monkeypatch.setattr(cmd, "_refuse_held", lambda *a: None)
    # R9 (#1520 step 5): dispatch_batch now reads these from its own module
    monkeypatch.setattr(batch_dispatch, "_tracking_gate", lambda *a, **k: None)
    monkeypatch.setattr(batch_dispatch, "_refuse_held", lambda *a: None)
    seen = []
    monkeypatch.setattr(
        batch_dispatch, "_repair", lambda ports, b, *a, **k: seen.append(last_dispatch(b))
    )
    from tests.unit.test_triage_batch_dispatch import _facts

    cmd.dispatch_batch(env[0], _facts(), j, j.batches[0], repair=True)
    assert seen == [last_dispatch(j.batches[0])]


@pytest.mark.parametrize("model", ["gpt-model", "/model", "provider/", "provider/a model"])
@pytest.mark.parametrize("yes", [False, True])
def test_malformed_opencode_model_refuses_before_operation_or_audit(env, model, yes):
    before = (env[0] / "judgements.yaml").read_bytes()
    result = invoke(
        env,
        "--harness",
        "opencode",
        "--model",
        model,
        "--reason",
        "change",
        *(["--yes"] if yes else []),
    )
    assert result.exit_code == 2, result.output
    assert "provider/model" in result.output
    assert (env[0] / "judgements.yaml").read_bytes() == before
    assert not hasattr(env[2], "request"), "runner operation/descriptor construction was reached"
    assert env[3].calls == (["scope-lock"] if yes else [])


def test_failure_activation_retry_finishes_both_stores_without_duplicate_event(env, monkeypatch):
    op = env[3]
    op.result = ReplacementResult(False, "source-exited", "shell", "startup failure")
    assert invoke(env, "--model", "new", "--reason", "change", "--yes").exit_code == 1
    request = env[2].request
    monkeypatch.setattr(env[2], "replacement_pending", lambda *a: request)
    writes = []

    def fail(*, success):
        assert not success
        writes.append("failed descriptor activation")
        raise OSError("descriptor write failed")

    monkeypatch.setattr(op, "activate", fail)
    args = ["--repair", "--reason", "inspected shell", "--yes"]
    first = invoke(env, *args)
    assert first.exit_code == 1 and "--repair" in first.output
    path = env[0] / "judgements.yaml"
    committed = path.read_bytes()
    assert load_judgements(path).batches[0].events[-1].reconciled

    def activate(*, success):
        assert not success
        writes.append("descriptor aborted")
        monkeypatch.setattr(env[2], "replacement_pending", lambda *a: None)

    monkeypatch.setattr(op, "activate", activate)
    retry = invoke(env, *args)
    assert retry.exit_code == 0, retry.output
    assert writes == ["failed descriptor activation", "descriptor aborted"]
    assert path.read_bytes() == committed
    assert op.calls.count("execute") == 1


@pytest.mark.placement_strict
@pytest.mark.parametrize("placement", ["repo", "unread: settings.yaml is not YAML"])
def test_replace_refuses_a_repo_the_engine_does_not_serve_before_any_session_call(
    env, monkeypatch, placement
):
    """p4-r11 (gates-and-queue R30): `batch replace` starts a session in a batch's repo, so a
    repo on the `repo` placement, or one whose placement cannot be read, is refused before the
    runner is asked anything, preview or not; nothing is written."""
    from fr.triage import placement_gate

    monkeypatch.setattr(placement_gate, "read_placement", lambda root: placement)
    path = env[0] / "judgements.yaml"
    before = path.read_bytes()
    for extra in ((), ("--yes",)):
        result = invoke(env, "--model", "new", "--reason", "cost", *extra)
        out = " ".join(result.output.split())
        assert result.exit_code == 2, out
        assert "placement" in out and "nothing written" in out, out
    assert env[3].calls in ([], ["scope-lock"]), env[3].calls  # the runner was never asked
    assert not hasattr(env[2], "request")
    assert path.read_bytes() == before


@pytest.mark.placement_strict
def test_replace_serves_a_quiet_repo(env, monkeypatch):
    from fr.triage import placement_gate

    monkeypatch.setattr(placement_gate, "read_placement", lambda root: "quiet")
    result = invoke(env, "--model", "new", "--reason", "cost")
    assert result.exit_code == 0, result.output
    assert env[3].calls == ["inspect"]


# --- the worker is shown once the event is saved (visible-workers R9) -------------------


def _presents(env):
    """Make the env's runner a `SessionPresenter`; each show records the batch's last event."""
    from fr_dispatch.protocols import SessionView

    shown = []

    def show_sessions(items):
        events = load_judgements(env[0] / "judgements.yaml").batches[0].events
        shown.append(([(i.id, i.payload["tab"]) for i in items], events[-1].kind,
                      getattr(events[-1], "result", None)))  # fmt: skip
        return {i.id: SessionView(i.id, "t9", True, tab="lifecycle", space="main") for i in items}

    env[2].show_sessions = show_sessions
    return shown


ITEM = f"{REPO}/run/batch-lifecycle"


def test_a_successful_replacement_shows_its_worker_after_the_event(env):
    shown = _presents(env)
    result = invoke(env, "--model", "new", "--reason", "change", "--yes")
    assert result.exit_code == 0, result.output
    assert shown == [([(ITEM, "lifecycle #577 #575")], "replacement", "success")]
    assert "shown: batch lifecycle in tab 'lifecycle'" in result.output


def test_a_recovery_into_a_new_terminal_shows_it(env):
    shown = _presents(env)
    env[3].result = ReplacementResult(True, "uptake-confirmed", "target", pane="t9", session="s9")
    result = invoke(
        env, "--recover", "--harness", "omp", "--model", "anthropic/claude-haiku-4-5", "--reason",
        "gone", "--yes",
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    assert [s[0] for s in shown] == [[(ITEM, "lifecycle #577 #575")]]


def test_a_failed_replacement_shows_nothing_and_a_repair_shows_it(env):
    shown = _presents(env)
    env[3].result = ReplacementResult(False, "source-exited", "shell", "startup failure")
    assert invoke(env, "--model", "new", "--reason", "change", "--yes").exit_code == 1
    assert shown == []
    env[3].result = ReplacementResult(True, "uptake-confirmed", "target")
    assert invoke(env, "--repair", "--reason", "inspected", "--yes").exit_code == 0
    assert [s[0] for s in shown] == [[(ITEM, "lifecycle #577 #575")]]
