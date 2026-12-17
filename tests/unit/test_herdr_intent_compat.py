"""A recovery intent written before herdr-core (fr 9.4) still loads (review p3-r1).

The intent's request carried `discard_omp_draft`; herdr-core renamed it `discard_draft` and
added `from_runner` and `source_gone`. `Intent` is closed-world, so an intent file of the old
shape must be read by mapping the old key, never refused: classic replace, recover and repair
read it for any item ever recovered.
"""

import json

import pytest
from fr_herdr import managed, recovery


def _hc_core(monkeypatch, core_id="540fb6ee4af4e72d3f3e19c2c3977705"):
    from fr_herdr import _hc

    monkeypatch.setattr(managed, "_hc_core", None, raising=False)
    monkeypatch.setattr(
        _hc, "_run_hc", lambda args, *, timeout=60: {"core": {"id": core_id, "name": "m"}}
    )


def _v94_request(discard=True):
    # The pre-rename shape of `ReplacementRequest` (origin/main before herdr-core).
    return {
        "item": "derio-net/super-fr#b1",
        "pane": "p-src",
        "name": "fr-derio-net-super-fr-b1",
        "branch": "feat/x",
        "checkout": "/tmp/x",
        "old_harness": "omp",
        "old_model": "m-old",
        "harness": "omp",
        "model": "m-new",
        "attempt": "a1",
        "recover": True,
        "target_pane": None,
        "discard_omp_draft": discard,
    }


def _write(host, checkpoint="allocation-pending", request=None, target=None):
    body = {
        "server": managed.server_identity(host),
        "request": request or _v94_request(),
        "checkpoint": checkpoint,
        "target": target,
    }
    path = recovery.intent_path("derio-net/super-fr#b1", "p-src", host)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2) + "\n")
    return path


@pytest.fixture
def env(tmp_path, monkeypatch, native_herdr_cache):
    monkeypatch.setenv("HERDR_SOCKET_PATH", str(tmp_path / "server"))
    _hc_core(monkeypatch)


@pytest.mark.parametrize("host", ["herdr", "hc"])
def test_a_v94_intent_loads_in_both_stores(env, host):
    _write(host)
    intent = recovery.load_intent("derio-net/super-fr#b1", "p-src", host)
    assert intent is not None
    assert intent.request.discard_draft is True
    assert intent.request.from_runner is None and intent.request.source_gone is False


def test_the_old_key_false_maps_to_false(env):
    _write("herdr", request=_v94_request(discard=False))
    intent = recovery.load_intent("derio-net/super-fr#b1", "p-src")
    assert intent is not None and intent.request.discard_draft is False


def test_both_keys_disagreeing_is_refused(env):
    request = _v94_request(discard=True) | {"discard_draft": False}
    _write("herdr", request=request)
    with pytest.raises(managed.ManagedError, match="unreadable recovery intent"):
        recovery.load_intent("derio-net/super-fr#b1", "p-src")


def test_both_keys_agreeing_loads(env):
    request = _v94_request(discard=True) | {"discard_draft": True}
    _write("herdr", request=request)
    intent = recovery.load_intent("derio-net/super-fr#b1", "p-src")
    assert intent is not None and intent.request.discard_draft is True


def test_pending_reads_a_v94_intent_in_both_stores(env):
    from fr_herdr import hc_replacement

    _write("herdr")
    found = recovery.pending("derio-net/super-fr#b1", "p-src")
    assert found is not None and found.attempt == "a1" and found.discard_draft is True
    _write("hc")
    found = hc_replacement.pending("derio-net/super-fr#b1", "p-src")
    assert found is not None and found.attempt == "a1"


@pytest.mark.parametrize("host", ["herdr", "hc"])
def test_keep_history_rewrites_a_v94_intent_in_the_new_shape(env, host):
    path = _write(host)
    recovery.keep_history("derio-net/super-fr#b1", "p-src", host)
    kept = json.loads(path.with_suffix(".a1.history").read_text())
    assert kept["request"]["discard_draft"] is True
    assert "discard_omp_draft" not in kept["request"]


def test_repair_admission_reads_a_v94_active_intent(env):
    """`restart_admission` (the repair/restart gate) reads the intent of a recovered pane."""
    target = {
        "pane": "p-new",
        "item": "derio-net/super-fr#b1",
        "name": "fr-derio-net-super-fr-b1",
        "role": "batch",
        "branch": "feat/x",
        "checkout": "/tmp/x",
        "harness": "omp",
        "model": "m-new",
        "server": managed.server_identity(),
        "recovery_hold": True,
        "source_pane": "p-src",
        "checkpoint": "active",
    }
    _write("herdr", checkpoint="active", target=target)
    intent = recovery.load_intent("derio-net/super-fr#b1", "p-src")
    assert intent is not None and intent.target is not None
    managed.restart_admission(intent.target)
