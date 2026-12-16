"""Synthetic durable-state tests; herdr wire captures are tested separately."""

import json
import subprocess
import sys

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr_herdr import managed


@pytest.fixture
def descriptor(tmp_path, monkeypatch, native_herdr_cache):
    monkeypatch.setenv("HERDR_SOCKET_PATH", str(tmp_path / "herdr.sock"))
    return managed.Descriptor(
        server=managed.server_identity(),
        pane="w1:p1",
        name="b-test",
        item="example/alpha/run/batch-test",
        role="batch",
        branch="feat/test",
        checkout=str(tmp_path),
        model="openai/test",
    )


def test_atomic_descriptor_roundtrip_and_corruption(descriptor):
    assert managed.load(descriptor.pane) is None
    managed.save(descriptor)
    assert managed.load(descriptor.pane) == descriptor
    managed.path_for(descriptor.pane).write_text("broken")
    with pytest.raises(managed.ManagedError):
        managed.load(descriptor.pane)


def test_server_identity_separates_same_pane(descriptor, monkeypatch):
    managed.save(descriptor)
    monkeypatch.setenv("HERDR_SOCKET_PATH", "/other/server.sock")
    assert managed.load(descriptor.pane) is None


def test_missing_checkpoint_is_not_active(descriptor):
    managed.save(descriptor)
    path = managed.path_for(descriptor.pane)
    raw = json.loads(path.read_text())
    del raw["checkpoint"]
    path.write_text(json.dumps(raw))
    with pytest.raises(managed.ManagedError, match="checkpoint"):
        managed.load(descriptor.pane)


def test_pane_lock_is_exclusive_and_released(descriptor):
    with managed.pane_lock(descriptor.pane):
        with pytest.raises(managed.ManagedError, match="locked"):
            with managed.pane_lock(descriptor.pane):
                pytest.fail("loser entered")
    with managed.pane_lock(descriptor.pane):
        pass


def test_pane_lock_excludes_an_independent_process(descriptor):
    script = (
        "import sys; from fr_herdr import managed\n"
        "try:\n"
        " with managed.pane_lock(sys.argv[1]): sys.exit(0)\n"
        "except managed.ManagedError: sys.exit(3)\n"
    )
    with managed.pane_lock(descriptor.pane):
        result = subprocess.run([sys.executable, "-c", script, descriptor.pane], timeout=20)
        assert result.returncode == 3
    result = subprocess.run([sys.executable, "-c", script, descriptor.pane], timeout=20)
    assert result.returncode == 0


def test_unenforced_os_lock_is_refused_before_entering(descriptor, monkeypatch):
    """Synthetic probe result models the actually observed host-share flock defect."""
    monkeypatch.setattr(
        managed.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0)
    )
    with pytest.raises(managed.ManagedError, match="does not enforce"):
        with managed.pane_lock(descriptor.pane):
            pytest.fail("unsafe filesystem admitted an owner")


def test_delivered_hold_and_unfinished_cursor(descriptor, monkeypatch, tmp_path):
    monkeypatch.setattr(managed, "branch_workspace", lambda d: tmp_path)
    runs = tmp_path / f"{ARTIFACT_ROOT}/runs"
    runs.mkdir(parents=True)
    (runs / "run.yaml").write_text(
        "run: run\nbranch: feat/test\ncursor: deliver\nsteps:\n  deliver:\n    state: done\n"
    )
    assert "HOLD" in managed.reconstruct(descriptor)
    (runs / "run.yaml").write_text(
        "run: run\nbranch: feat/test\ncursor: implement-phase\n"
        "steps:\n  implement-phase:\n    state: running\n"
    )
    brief = managed.reconstruct(descriptor)
    assert "reconcile" in brief and "implement-phase" in brief
    assert "/fr-goal" not in brief


def test_current_handback_precedes_hold_but_obsolete_does_not(descriptor, monkeypatch, tmp_path):
    monkeypatch.setattr(managed, "branch_workspace", lambda d: tmp_path)
    current = descriptor.model_copy(update={"conflict_head": "abc", "conflict_brief": "six steps"})
    monkeypatch.setattr(managed, "conflict_current", lambda d: True)
    assert "six steps" in managed.reconstruct(current)
    monkeypatch.setattr(managed, "conflict_current", lambda d: False)
    assert "six steps" not in managed.reconstruct(current)


def test_closeout_reuses_pickup_gate(descriptor, monkeypatch):
    d = descriptor.model_copy(update={"role": "closeout", "brief": "pickup original"})
    monkeypatch.setattr(managed, "pickup", lambda d: "merge-gated pickup")
    assert managed.reconstruct(d) == "merge-gated pickup"

    def refuse(d):
        raise managed.ManagedError("not merged")

    monkeypatch.setattr(managed, "pickup", refuse)
    with pytest.raises(managed.ManagedError, match="not merged"):
        managed.reconstruct(d)


@pytest.mark.parametrize(
    "state,mergeable,expected",
    [
        ("OPEN", "CONFLICTING", True),
        ("OPEN", "MERGEABLE", False),
        ("MERGED", "CONFLICTING", False),
    ],
)
def test_live_conflict_reads_the_forge_adapter(descriptor, monkeypatch, state, mergeable, expected):
    """Synthetic GhClient protocol answers, not fabricated wire captures."""
    d = descriptor.model_copy(update={"conflict_head": "abc"})
    monkeypatch.setattr(managed, "_git", lambda d, *args: "abc")

    class Client:
        def list_prs_by_head(self, repo, branch):
            assert repo == "example/alpha" and branch == "feat/test"
            return [{"number": 1}]

        def pr_view(self, repo, number):
            return {"state": state, "mergeable": mergeable, "head_oid": "abc"}

    monkeypatch.setattr(managed, "client_for", lambda root: Client())
    assert managed.conflict_current(d) is expected


@pytest.mark.parametrize(
    "prefix",
    ["Merge conflict on batch b1 (t): PR #1", "Archive PR conflict on batch b1 (t): PR #2"],
)
def test_handback_recognises_batch_and_archive_conflict_briefs(descriptor, prefix):
    """p2-r1: a managed archive-conflict session saves its head and brief too, so a
    restart reconstructs the brief rather than the generic HOLD."""
    text = f"{prefix} on feat/x, at head abc123, conflicts with origin/main."
    saved = managed.handback(descriptor, text)
    assert (saved.conflict_head, saved.conflict_brief) == ("abc123", text)


def test_handback_ignores_other_prompts(descriptor):
    text = "Something else at head abc123, conflicts with origin/main."
    assert managed.handback(descriptor, text) == descriptor


def test_restarted_archive_conflict_session_reconstructs_its_brief(descriptor, monkeypatch):
    d = descriptor.model_copy(update={"role": "conflict", "branch": "chore/archive-p1"})
    brief = "Archive PR conflict on batch b1 (t): archive PR #2 on x, at head abc, conflicts with m"
    saved = managed.handback(d.model_copy(update={"brief": brief}), brief)
    monkeypatch.setattr(managed, "conflict_current", lambda d: True)
    assert managed.reconstruct(saved) == brief


def test_the_pane_lock_probe_never_imports_from_the_cwd(descriptor, tmp_path, monkeypatch):
    """R5: the probe runs `python -P`, so a planted fcntl.py in the cwd is never imported."""
    planted = tmp_path / "cwd"
    planted.mkdir()
    marker = tmp_path / "marker"
    (planted / "fcntl.py").write_text(f"open({str(marker)!r}, 'w').write('x')\n")
    monkeypatch.chdir(planted)
    with managed.pane_lock(descriptor.pane):
        pass
    assert not marker.exists()


# --- hc host (spec 2026-12-herdr-core-runner R4, Test Plan 8) ---------------------------


def _hc_core(monkeypatch, core_id="540fb6ee4af4e72d3f3e19c2c3977705"):
    from fr_herdr import _hc

    def fake(args, *, timeout=60):
        assert args == ["server", "status"]
        return {"core": {"id": core_id, "name": "machine"}}

    monkeypatch.setattr(_hc, "_run_hc", fake)


def test_a_classic_key_is_unchanged(descriptor):
    import hashlib

    socket = str(
        __import__("pathlib").Path(__import__("os").environ["HERDR_SOCKET_PATH"]).resolve()
    )
    want = hashlib.sha256(f"{socket}\0{descriptor.pane}".encode()).hexdigest()
    assert managed.path_for(descriptor.pane).name == f"{want}.json"
    assert managed.path_for(descriptor.pane, "herdr").name == f"{want}.json"


def test_an_hc_identity_starts_with_hc_and_never_equals_a_classic_key(descriptor, monkeypatch):
    _hc_core(monkeypatch)
    assert managed.server_identity("hc").startswith("hc:")
    assert managed.path_for("t7", "hc") != managed.path_for("t7")
    assert managed.path_for(descriptor.pane, "hc") != managed.path_for(descriptor.pane)


def test_an_hc_descriptor_roundtrips_under_its_own_key(tmp_path, monkeypatch, native_herdr_cache):
    _hc_core(monkeypatch)
    monkeypatch.delenv("HERDR_SOCKET_PATH", raising=False)
    d = managed.Descriptor(
        server=managed.server_identity("hc"),
        host="hc",
        pane="t7",
        name="b-test",
        item="example/alpha/run/batch-test",
        role="batch",
        branch="feat/test",
        checkout=str(tmp_path),
        model="haiku",
        harness="claude",
        session="93b3cfff-ea14-410a-b541-59c12d8edc8d",
    )
    managed.save(d)
    assert managed.load("t7", "hc") == d
    with managed.pane_lock("t7", "hc"):
        pass


def test_a_descriptor_written_before_host_existed_reads_as_herdr(descriptor):
    managed.save(descriptor)
    path = managed.path_for(descriptor.pane)
    raw = json.loads(path.read_text())
    raw.pop("host", None)
    path.write_text(json.dumps(raw))
    assert managed.load(descriptor.pane).host == "herdr"


def test_a_classic_caller_keys_as_herdr_even_with_hc_terminal_id_set(descriptor, monkeypatch):
    before = managed.path_for(descriptor.pane)
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    assert managed.path_for(descriptor.pane) == before
    managed.save(descriptor)
    assert managed.load(descriptor.pane) == descriptor


def test_an_hc_identity_without_a_core_is_refused(monkeypatch):
    from fr_herdr import _hc

    def fake(args, *, timeout=60):
        raise _hc.HcError("hc is not on PATH")

    monkeypatch.setattr(_hc, "_run_hc", fake)
    with pytest.raises(managed.ManagedError, match="hc"):
        managed.server_identity("hc")


def test_an_hc_recovery_intent_key_never_equals_a_classic_one(descriptor, monkeypatch):
    from fr_herdr import recovery

    _hc_core(monkeypatch)
    classic = recovery.intent_path("example/alpha/run/batch-x", "w1:p1")
    assert recovery.intent_path("example/alpha/run/batch-x", "w1:p1", "herdr") == classic
    assert recovery.intent_path("example/alpha/run/batch-x", "t7", "hc") != classic
