"""`fr triage drive pass` and `fr triage drive record`: the cloud driver's pass per wake
(spec 2026-10-07-cloud-triage R9, R12, R13, §E, Test Plan 9).

The world, clone and runner fakes are `test_triage_batch_drive_cmd`'s; the cloud runner
is a `FakeRunner` that also keeps a mailbox (`fr.triage.driver.Mailbox`), as
`claude-cloud` will. Every state ref is pushed to a bare repo under `tmp_path`.
"""

from __future__ import annotations

import json
import subprocess
from datetime import timedelta
from pathlib import Path
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
import yaml
from fr.cli import app
from fr.commands import triage_batch_cmd, triage_cmd, triage_drive_cmd
from fr.triage import batch_drive
from fr.triage.lease import driver_identity, holder_of, lease_duration, load_lease, take_or_renew
from fr.triage.model import Scope, legacy_state_dir, load_judgements
from fr.triage.scope_config import scope_id
from fr.triage.state_ref import StateRefConflict, StateRefPushRefused, ref_name
from typer.testing import CliRunner

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    NOW,
    REPO,
    DriveCheckout,
    World,
    _state,
    checkout_fixture,
    world_fixture,
)
from tests.unit.triage_writer import confirm_writer

SCOPE = Scope(kind="repo", target=REPO)
HOST_ID = "0123456789abcdef"
CONFIG = {"defaults": {"launch": {"runner": "herdr", "harness": "claude", "model": "m"}}}


class MailboxRunner(FakeRunner):
    """A cloud runner: each dispatch is a pending request until the agent records it."""

    def __init__(self) -> None:
        super().__init__()
        self.opened: list[tuple[Path, Any]] = []
        self.requests: list[dict[str, Any]] = []
        self.recorded: list[dict[str, Any]] = []

    def open_mailbox(self, state_dir: Any, statuses: Any, *, read_only: bool = False) -> None:
        self.opened.append((Path(state_dir), statuses))

    def dispatch(self, item: Any) -> str | None:
        super().dispatch(item)
        rid = f"{item.id}:dispatch:1"
        self.requests.append({"id": rid, "kind": "dispatch", "item": item.id})
        return f"pending:{rid}"

    def outbox(self) -> list[dict[str, Any]]:
        return list(self.requests)

    def record_results(self, results: list[dict[str, Any]]) -> list[str]:
        mine = {r["id"] for r in self.requests}
        applied = [r for r in results if r.get("id") in mine]
        self.recorded += applied
        state = self.opened[-1][0]
        (state / "sessions.yaml").write_text(
            yaml.safe_dump({"sessions": [dict(r) for r in self.recorded]})
        )
        return [r["id"] for r in applied]


class Runners:
    def __init__(self) -> None:
        self.by_name: dict[str, FakeRunner] = {"claude-cloud": MailboxRunner()}
        self.asked: list[str] = []

    def __call__(self, name: str) -> FakeRunner:
        self.asked.append(name)
        return self.by_name.setdefault(name, FakeRunner())

    def dispatched_any(self) -> bool:
        return any(r.dispatched for r in self.by_name.values())

    @property
    def cloud(self) -> MailboxRunner:
        runner = self.by_name["claude-cloud"]
        assert isinstance(runner, MailboxRunner)
        return runner


class _Private:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def repo_visibility(self, repo: str) -> str:
        self.asked.append(repo)
        return "private"


@pytest.fixture
def runners(monkeypatch: pytest.MonkeyPatch) -> Runners:
    found = Runners()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", found)
    return found


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    now = [NOW]
    monkeypatch.setattr(triage_batch_cmd, "_now", lambda: now[0])
    monkeypatch.setattr(triage_drive_cmd, "_now", lambda: now[0])
    monkeypatch.setenv("FR_HOST_ID", HOST_ID)
    return now


@pytest.fixture
def visibility(monkeypatch: pytest.MonkeyPatch) -> _Private:
    client = _Private()
    monkeypatch.setattr(triage_cmd, "make_visibility_client", lambda: client)
    return client


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def remote(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bare = tmp_path / "state.git"
    _git(tmp_path, "init", "--quiet", "--bare", str(bare))
    monkeypatch.setattr(triage_cmd, "state_remote", lambda state_repo: str(bare))
    return bare


def _ref(remote: Path) -> str:
    out = _git(remote, "for-each-ref", "--format=%(objectname)", ref_name(scope_id(SCOPE)))
    return out.strip()


def _workspace(tmp_path: Path, name: str) -> tuple[Path, Path]:
    ws = tmp_path / name
    _git(tmp_path, "init", "--quiet", str(ws))
    return ws, ws / ".fr" / "triage-state" / SCOPE.name


def _batch(bid: str, n: int, *, events: str = "") -> str:
    ev = f"    events:\n{events}" if events else ""
    return f'  - id: {bid}\n    title: {bid}\n    ids: ["super-fr#{n}"]\n    wave: 1\n{ev}'


def _world(world: World, state: Path) -> None:
    """Two proposed batches and one whose PR is green and ready to merge."""
    world.config = CONFIG
    world.issues.update({1: "open", 2: "open", 3: "open"})
    world.pr(103, "feat/batch-b3", [3])
    dispatched = ("      - {kind: dispatch, at: 2026-10-01T10:00:00Z, runner: claude-cloud, "
                  "handle: h, branch: feat/batch-b3}\n")  # fmt: skip
    state.mkdir(parents=True, exist_ok=True)
    _state(state, world, _batch("b1", 1), _batch("b2", 2), _batch("b3", 3, events=dispatched))


def _pass(state: Path, outbox: Path, *extra: str) -> Any:
    return CliRunner().invoke(
        app,
        ["triage", "drive", "pass", "--repo", REPO, "--dir", str(state),
         "--outbox", str(outbox), *extra],
    )  # fmt: skip


def _record(state: Path, outbox: Path, results: Path) -> Any:
    return CliRunner().invoke(
        app,
        ["triage", "drive", "record", "--repo", REPO, "--dir", str(state),
         "--outbox", str(outbox), "--result", str(results)],
    )  # fmt: skip


# ------------------------------------------------- one policy, two adapters (R13)


def test_the_pass_makes_the_decisions_the_host_loop_makes_for_the_same_facts(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plans: list[list[batch_drive.Action]] = []
    real = triage_batch_cmd.drive_pass

    def spy(snap: Any) -> Any:
        plan = real(snap)
        plans.append(list(plan.actions))
        return plan

    monkeypatch.setattr(triage_batch_cmd, "drive_pass", spy)
    host, cloud = tmp_path / "host", tmp_path / "cloud"
    _world(world, host)
    _world(world, cloud)

    hosted = CliRunner().invoke(
        app, ["triage", "batch", "drive", "--once", "--repo", REPO, "--dir", str(host)]
    )
    passed = _pass(cloud, tmp_path / "outbox.json")

    assert hosted.exit_code == 0, hosted.output
    assert passed.exit_code == 0, passed.output
    host_plan, cloud_plan = plans
    assert [a.kind for a in host_plan].count("dispatch") == 2
    assert [a.kind for a in host_plan].count("merge") == 0  # R22: the queue merges, no action does
    assert cloud_plan == host_plan


def test_a_pass_acts_writes_the_runners_requests_to_the_outbox_and_exits_0(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    statuses = tmp_path / "statuses.json"
    statuses.write_text(json.dumps({"derio-net/super-fr/run/batch-b3": "working"}))
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--statuses", str(statuses))

    assert result.exit_code == 0, result.output
    assert any(a.kind == "queue-build" for a in world.queue_plans)  # forge actions: fr's own
    cloud = runners.cloud
    assert cloud.opened[0] == (state, {"derio-net/super-fr/run/batch-b3": "working"})
    requests = json.loads(outbox.read_text())["requests"]
    assert [r["item"] for r in requests] == [
        "derio-net/super-fr/run/batch-b1",
        "derio-net/super-fr/run/batch-b2",
    ]
    assert set(runners.asked) == {"claude-cloud"}
    lease = load_lease(state)
    assert lease is not None
    assert lease.holder == holder_of(scope_id(SCOPE), driver_identity("cloud", HOST_ID))
    assert lease.last_pass == NOW and lease.expires == NOW + lease_duration()


def test_nothing_left_but_waiting_exits_3(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    state = tmp_path / "state"
    world.config = CONFIG
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1], draft=True, labels=[])  # an unapproved draft waits
    dispatched = ("      - {kind: dispatch, at: 2026-10-01T10:00:00Z, runner: claude-cloud, "
                  "handle: h, branch: feat/batch-b1}\n")  # fmt: skip
    state.mkdir()
    _state(state, world, _batch("b1", 1, events=dispatched))

    result = _pass(state, tmp_path / "outbox.json")

    assert result.exit_code == 3, result.output
    assert json.loads((tmp_path / "outbox.json").read_text()) == {"requests": []}


def test_a_wake_within_the_interval_only_renews_the_lease(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    assert _pass(state, tmp_path / "o1.json").exit_code == 0
    passes = len(world.passes)  # type: ignore[attr-defined]
    clock[0] = NOW + timedelta(minutes=2)

    result = _pass(state, tmp_path / "o2.json", "--interval", "5")

    assert result.exit_code == 3, result.output
    assert len(world.passes) == passes, "no collect, no pass"  # type: ignore[attr-defined]
    assert "renewed" in result.output
    lease = load_lease(state)
    assert lease is not None and lease.expires == clock[0] + lease_duration()
    assert lease.last_pass == NOW
    assert json.loads((tmp_path / "o2.json").read_text()) == {"requests": []}

    clock[0] = NOW + timedelta(minutes=6)
    assert _pass(state, tmp_path / "o3.json", "--interval", "5").exit_code in (0, 3)
    assert len(world.passes) == passes + 1  # type: ignore[attr-defined]


def test_another_drivers_live_lease_refuses_the_pass_naming_holder_and_expiry(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    other = driver_identity("host", "fedcba9876543210")
    take_or_renew(state, other, NOW, scope_id=scope_id(SCOPE))
    before = (state / "judgements.yaml").read_bytes()

    result = _pass(state, tmp_path / "outbox.json")

    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    assert holder_of(scope_id(SCOPE), other) in flat
    assert (NOW + lease_duration()).isoformat() in flat
    assert world.passes == []  # type: ignore[attr-defined]
    assert runners.cloud.dispatched == [] and world.merged == []
    assert (state / "judgements.yaml").read_bytes() == before


# ----------------------------------------------------- the ref: restore and push


def test_a_fresh_workspace_restores_from_the_ref_renews_the_lease_and_pushes(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
) -> None:
    _, seeded = _workspace(tmp_path, "a")
    _world(world, seeded)
    (seeded / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    assert triage_cmd.push_now(SCOPE, seeded) is not None
    before = _ref(remote)
    ws, _ = _workspace(tmp_path, "b")
    fresh = legacy_state_dir(SCOPE)  # spec 2026-11-19 R17: the fresh host's state is its cache

    result = CliRunner().invoke(
        app,
        ["triage", "drive", "pass", "--repo", REPO, "--workspace", str(ws),
         "--state-repo", REPO, "--outbox", str(tmp_path / "outbox.json")],
    )  # fmt: skip

    assert result.exit_code == 0, result.output
    assert load_judgements(fresh / "judgements.yaml").batches[0].id == "b1"
    after = _ref(remote)
    assert after and after != before
    pushed = yaml.safe_load(_git(remote, "show", f"{after}:lease.yaml"))
    assert pushed["holder"] == holder_of(scope_id(SCOPE), driver_identity("cloud", HOST_ID))
    assert REPO in visibility.asked  # the privacy guard read the state repo before the push
    assert "b1" in _git(remote, "show", f"{after}:judgements.yaml")


def test_a_pass_that_restored_the_state_says_so_and_a_warm_pass_does_not(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
) -> None:
    """gh#1100: after a container restart a restore was indistinguishable from a warm
    pass; the pass names the ref it restored from."""
    _, seeded = _workspace(tmp_path, "a")
    _world(world, seeded)
    (seeded / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    assert triage_cmd.push_now(SCOPE, seeded) is not None
    ws, _ = _workspace(tmp_path, "b")
    argv = ["triage", "drive", "pass", "--repo", REPO, "--workspace", str(ws),
            "--state-repo", REPO, "--outbox", str(tmp_path / "outbox.json")]  # fmt: skip

    restored = CliRunner().invoke(app, argv)
    clock[0] = NOW + timedelta(hours=1)
    warm = CliRunner().invoke(app, argv)

    assert restored.exit_code == 0, restored.output
    assert "restored the scope's state from" in " ".join(restored.output.split())
    assert "restored" not in warm.output, warm.output


def test_record_applies_every_result_empties_the_outbox_and_pushes_the_ref(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
) -> None:
    ws, state = _workspace(tmp_path, "a")
    _world(world, state)
    (state / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox).exit_code == 0
    after_pass = _ref(remote)
    requests = json.loads(outbox.read_text())["requests"]
    results = tmp_path / "results.json"
    results.write_text(
        json.dumps([{"id": r["id"], "session": f"session-{i}"} for i, r in enumerate(requests)])
    )

    result = _record(state, outbox, results)

    assert result.exit_code == 0, result.output
    assert [r["id"] for r in runners.cloud.recorded] == [r["id"] for r in requests]
    assert json.loads(outbox.read_text()) == {"requests": []}
    assert _ref(remote) != after_pass
    assert "session-0" in _git(remote, "show", f"{_ref(remote)}:sessions.yaml")


def test_record_refuses_a_result_no_request_names_and_a_foreign_lease(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox).exit_code == 0
    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": "nobody:dispatch:9", "session": "s"}]))

    result = _record(state, outbox, results)

    assert result.exit_code == 2, result.output
    assert "nobody:dispatch:9" in result.output

    take_or_renew(
        state, driver_identity("host", "fedcba9876543210"), NOW, scope_id=scope_id(SCOPE),
        force=True,
    )  # fmt: skip
    results.write_text("[]")
    result = _record(state, outbox, results)
    assert result.exit_code == 2, result.output
    assert "host:fedcba9876543210" in " ".join(result.output.split())


def test_the_host_loop_takes_and_releases_the_lease_with_a_state_repo(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
) -> None:
    """R9: the lease replaces drive.lock as the cross-host check; the host renews it every
    pass (each pass pushed) and releases it on a clean stop."""
    _, state = _workspace(tmp_path, "a")
    _world(world, state)
    (state / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    other = driver_identity("cloud", "fedcba9876543210")
    take_or_renew(state, other, NOW, scope_id=scope_id(SCOPE))

    held = CliRunner().invoke(
        app,
        [
            "triage",
            "batch",
            "drive",
            "--once",
            "--yes",
            "--repo",
            REPO,
            "--dir",
            str(state),
        ],
    )
    assert held.exit_code == 2, held.output
    assert holder_of(scope_id(SCOPE), other) in " ".join(held.output.split())
    assert world.passes == []  # type: ignore[attr-defined]

    (state / "lease.yaml").unlink()
    done = CliRunner().invoke(
        app,
        [
            "triage",
            "batch",
            "drive",
            "--once",
            "--yes",
            "--single-pass",
            "--repo",
            REPO,
            "--dir",
            str(state),
        ],
    )
    assert done.exit_code == 0, done.output
    assert load_lease(state) is None, "released on a clean stop"
    log = _git(remote, "log", "--format=%H", _ref(remote))
    shas = log.split()
    leases = [
        _git(remote, "show", f"{sha}:lease.yaml") if "lease.yaml" in _git(
            remote, "ls-tree", "--name-only", sha) else ""
        for sha in shas
    ]  # fmt: skip
    assert any(f"host:{HOST_ID}" in text for text in leases), "the lease was pushed"
    assert leases[0] == "", "the release was pushed last"


# ------------------------------------------- review fixes (p4-r2, r5, r6, r9)


@pytest.mark.parametrize(
    ("after", "renews_only"),
    [
        (timedelta(minutes=2, seconds=29), True),  # under half the interval: renew only
        (timedelta(minutes=2, seconds=30), False),  # half the interval: a full pass
        (timedelta(minutes=4), False),  # a minute-truncated self-wake, still a pass
    ],
)
def test_only_a_wake_within_half_an_interval_of_the_last_pass_only_renews(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    after: timedelta,
    renews_only: bool,
) -> None:
    """p4-r2 (§E): `send_later` truncates to the minute, so a strict "within the interval"
    would skip every other self-wake; only a wake under HALF an interval only renews."""
    state = tmp_path / "state"
    _world(world, state)
    assert _pass(state, tmp_path / "o1.json", "--interval", "5").exit_code == 0
    passes = len(world.passes)  # type: ignore[attr-defined]
    clock[0] = NOW + after

    result = _pass(state, tmp_path / "o2.json", "--interval", "5")

    ran = len(world.passes) - passes  # type: ignore[attr-defined]
    if renews_only:
        assert result.exit_code == 3 and "renewed" in result.output, result.output
        assert ran == 0
    else:
        assert "renewed" not in result.output, result.output
        assert ran == 1


def test_a_pass_refuses_when_the_cloud_runner_cannot_be_loaded(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p4-r6 (§E): no runner, no outbox to write: refuse (exit 2) before any action,
    rather than warn and emit an empty outbox."""

    def unloadable(name: str) -> Any:
        raise RuntimeError("no adapter named claude-cloud is installed")

    monkeypatch.setattr(triage_batch_cmd, "load_runner", unloadable)
    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox)

    assert result.exit_code == 2, result.output
    assert "claude-cloud" in result.output and "no adapter" in " ".join(result.output.split())
    assert world.merged == [] and not outbox.exists()


def test_a_pass_refuses_when_the_cloud_runner_keeps_no_mailbox(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    runners.by_name["claude-cloud"] = FakeRunner()  # dispatches, but keeps no mailbox
    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox)

    assert result.exit_code == 2, result.output
    assert "mailbox" in result.output
    assert world.merged == [] and not outbox.exists()


def test_the_pass_hands_out_commands_with_the_full_scope_arguments(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p4-r9 (§E): every command the pass hands the agent reads the same state, so it
    carries `--dir`/`--workspace` too, as the board's copied commands do."""
    seen: list[list[str]] = []
    real = triage_batch_cmd.build_driver

    def spy(*args: Any, **kw: Any) -> Any:
        seen.append(list(kw["scope_args"]))
        return real(*args, **kw)

    monkeypatch.setattr(triage_batch_cmd, "build_driver", spy)
    state = tmp_path / "state"
    _world(world, state)

    assert _pass(state, tmp_path / "outbox.json").exit_code == 0

    assert seen == [["--repo", REPO, "--dir", str(state.resolve())]]


def test_record_refuses_without_this_drivers_live_lease(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    """p4-r5 (§E): only the current, UNEXPIRED holder of the scope's lease records: no
    lease and an expired lease of its own are refusals too."""
    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox).exit_code == 0
    results = tmp_path / "results.json"
    results.write_text("[]")

    clock[0] = NOW + lease_duration() + timedelta(minutes=1)
    expired = _record(state, outbox, results)
    assert expired.exit_code == 2, expired.output
    assert "expired" in expired.output

    (state / "lease.yaml").unlink()
    free = _record(state, outbox, results)
    assert free.exit_code == 2, free.output
    assert "no drive lease" in " ".join(free.output.split())
    assert runners.cloud.recorded == []


def test_record_takes_the_same_host_drive_lock(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    import os

    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox).exit_code == 0
    requests = json.loads(outbox.read_text())["requests"]
    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": requests[0]["id"], "session": "s"}]))
    (state / "drive.lock").write_text(json.dumps({"pid": os.getpid(), "started": "t"}))

    result = _record(state, outbox, results)

    assert result.exit_code == 2, result.output
    assert "another driver holds" in " ".join(result.output.split())
    assert runners.cloud.recorded == []


# --------------------------------------------- the host driver's lease (p4-r3, r4)


def test_a_host_drive_whose_state_is_in_no_clone_refuses_naming_workspace(
    tmp_path: Path, world: World, checkout: DriveCheckout, runners: Runners, clock: list[Any]
) -> None:
    """p4-r3 (§E): a scope with a `state_repo` whose state sits outside any clone cannot
    sync the ref, so it cannot hold the lease: it refuses with --yes, naming --workspace,
    rather than drive unleased beside a cloud driver."""
    state = tmp_path / "state"
    _world(world, state)
    (state / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")

    result = CliRunner().invoke(
        app, ["triage", "batch", "drive", "--once", "--yes", "--repo", REPO, "--dir", str(state)]
    )

    assert result.exit_code == 2, result.output
    assert "--workspace" in result.output
    assert world.passes == [] and world.merged == []  # type: ignore[attr-defined]
    assert runners.dispatched_any() is False
    assert load_lease(state) is None


def _interrupted_loop(
    tmp_path: Path, world: World, monkeypatch: pytest.MonkeyPatch, interrupt: Any
) -> tuple[Any, Path]:
    _, state = _workspace(tmp_path, "a")
    _world(world, state)
    (state / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    leased: list[Any] = []

    def nap(seconds: float) -> None:
        leased.append(load_lease(state))
        interrupt()

    monkeypatch.setattr(triage_batch_cmd, "_sleep", nap)
    result = CliRunner().invoke(
        app, ["triage", "batch", "drive", "--yes", "--repo", REPO, "--dir", str(state)]
    )
    assert leased and leased[0] is not None, "the loop held the lease while it napped"
    return result, state


def test_ctrl_c_releases_the_host_drivers_lease(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p4-r4 (§E): a clean stop releases the lease, Ctrl-C included."""

    def ctrl_c() -> None:
        raise KeyboardInterrupt

    result, state = _interrupted_loop(tmp_path, world, monkeypatch, ctrl_c)

    assert result.exit_code != 0
    assert load_lease(state) is None, "released on Ctrl-C"
    assert "lease.yaml" not in _git(remote, "ls-tree", "--name-only", _ref(remote))


def test_sigterm_releases_the_host_drivers_lease_and_restores_the_handler(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os
    import signal

    before = signal.getsignal(signal.SIGTERM)

    def term() -> None:
        os.kill(os.getpid(), signal.SIGTERM)

    result, state = _interrupted_loop(tmp_path, world, monkeypatch, term)

    assert result.exit_code != 0
    assert load_lease(state) is None, "released on SIGTERM"
    assert signal.getsignal(signal.SIGTERM) == before


# ------------------------------------- the pass's one boundary (batch-train-truth R6)


@pytest.mark.parametrize(
    ("failure", "code", "cause"),
    [
        (lambda: StateRefConflict("another writer moved the ref"), 2, "state-ref-conflict"),
        (lambda: StateRefPushRefused("the remote refused the push"), 2, "push-refused"),
        (lambda: ValueError("an fr bug"), 1, "unexpected:ValueError"),
        (
            lambda: triage_batch_cmd.ForgeReadError("the forge timed out", code=2),
            2,
            "forge-read",
        ),
    ],
)
def test_a_failed_pass_writes_its_outbox_and_exits_with_the_carried_code(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    failure: Any,
    code: int,
    cause: str,
) -> None:
    from fr.triage.driver_record import load_ledger

    state = tmp_path / "state"
    _world(world, state)
    outbox = tmp_path / "outbox.json"
    real = triage_batch_cmd.one_pass

    def failing(driver: Any, **kw: Any) -> Any:
        real(driver, **kw)  # the pass asked the runner for sessions, then failed
        raise failure()

    monkeypatch.setattr(triage_batch_cmd, "one_pass", failing)
    result = _pass(state, outbox)

    assert result.exit_code == code, result.output
    if cause.startswith("unexpected:"):  # R6: an fr bug keeps its traceback and exit 1
        from fr.triage.drive_log import TRACEBACK_FILE

        assert isinstance(result.exception, ValueError)
        assert "an fr bug" in (state / TRACEBACK_FILE).read_text()
    else:
        assert str(failure()) in " ".join(result.output.split())
    requests = json.loads(outbox.read_text())["requests"]
    assert [r["item"] for r in requests] == [
        "derio-net/super-fr/run/batch-b1",
        "derio-net/super-fr/run/batch-b2",
    ]
    entry = load_ledger(state).causes[cause]
    assert entry.count == 1
    assert entry.message == str(failure())
    refused = cause == "state-ref-conflict"
    assert entry.kind == ("refusal" if refused else "transient")
    flat = " ".join(result.output.split())
    if refused:  # R10: a refusal's exit output names how to track it, and how to resume
        assert "fr triage drive failures --file --yes" in flat
        assert "resume:" in flat


# ------------------------------- the state-write lock (queue-followups-2 R12, R13, §F)


class _LockedDriver:
    """A driver whose every step records whether the state-write lock was held then."""

    def __init__(self, target: Path, *, yes: bool) -> None:
        from types import SimpleNamespace

        self.target, self.yes = target, yes
        self.said: list[str] = []
        self.ports = SimpleNamespace(say=self.said.append)
        self.held: dict[str, bool] = {}

    def _held(self) -> bool:
        from fr.triage.operation_lock import StateLockTimeout, state_write_lock

        try:
            with state_write_lock(self.target, wait=0, say=print, what="probe"):
                return False
        except StateLockTimeout:
            return True

    def take_lease(self) -> None:
        self.held["lease"] = self._held()

    def run_pass(self) -> tuple[bool, Any, list[str]]:
        self.held["pass"] = self._held()
        return True, None, []

    def save_pass(self) -> None:
        self.held["save"] = self._held()


@pytest.fixture
def lock_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "locks"
    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(root))
    return root


def test_one_pass_holds_the_state_lock_across_lease_pass_and_save(
    tmp_path: Path, lock_dir: Path
) -> None:
    driver = _LockedDriver(tmp_path / "state", yes=True)
    triage_batch_cmd.one_pass(driver)  # type: ignore[arg-type]
    assert driver.held == {"lease": True, "pass": True, "save": True}
    assert not driver._held()  # released after the pass
    assert [p.parent for p in lock_dir.iterdir()] == [lock_dir]  # outside the state dir


def test_a_plan_pass_takes_no_lock(tmp_path: Path, lock_dir: Path) -> None:
    driver = _LockedDriver(tmp_path / "state", yes=False)
    triage_batch_cmd.one_pass(driver)  # type: ignore[arg-type]
    assert driver.held == {"pass": False}


def test_a_lock_timeout_is_a_transient_state_lock_failure(
    tmp_path: Path, lock_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import operation_lock
    from fr.triage.drive_errors import TransientPassFailure

    monkeypatch.setattr(operation_lock, "PASS_WAIT", 1.0)
    clock = [0.0]
    monkeypatch.setattr(operation_lock, "_clock", lambda: clock[0])
    monkeypatch.setattr(operation_lock, "_sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    driver = _LockedDriver(tmp_path / "state", yes=True)
    with operation_lock.state_write_lock(driver.target, wait=0, say=print, what="state import"):
        with pytest.raises(TransientPassFailure) as raised:
            triage_batch_cmd.one_pass(driver)  # type: ignore[arg-type]
    assert raised.value.cause == "state-lock"
    assert "state import" in raised.value.message
    assert driver.held == {}  # nothing ran
    assert len(driver.said) == 1 and "state import" in driver.said[0]


def test_an_unenforced_lock_is_a_driver_refusal(
    tmp_path: Path, lock_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import contextmanager

    from fr.file_lock import FileLockError
    from fr.triage import operation_lock
    from fr.triage.drive_errors import DriverRefusal

    @contextmanager
    def unenforced(path: Path) -> Any:
        raise FileLockError("filesystem does not enforce lock")
        yield  # pragma: no cover

    monkeypatch.setattr(operation_lock, "exclusive_file_lock", unenforced)
    monkeypatch.setattr(operation_lock, "_sleep", lambda s: pytest.fail("waited"))
    driver = _LockedDriver(tmp_path / "state", yes=True)
    with pytest.raises(DriverRefusal) as raised:
        triage_batch_cmd.one_pass(driver)  # type: ignore[arg-type]
    assert raised.value.cause == "state-lock" and driver.held == {}


# ------------------------------------- the writer: an empty directory, a copy (gh#2417 R9)


def test_a_pass_into_an_empty_directory_confirms_it_and_a_copy_of_it_is_refused(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
) -> None:
    import shutil

    from fr.triage.state_writer import refusal

    _, seeded = _workspace(tmp_path, "a")
    _world(world, seeded)
    confirm_writer(seeded, SCOPE)
    (seeded / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    assert triage_cmd.push_now(SCOPE, seeded) is not None
    ws, empty = _workspace(tmp_path, "b")

    result = _pass(empty, tmp_path / "outbox.json", "--state-repo", REPO)

    assert result.exit_code == 0, result.output
    assert refusal(empty, scope_id(SCOPE)) is None
    assert load_judgements(empty / "judgements.yaml").batches[0].id == "b1"
    shutil.copytree(ws, tmp_path / "c", symlinks=True)
    copy = tmp_path / "c" / empty.relative_to(ws)
    before = _ref(remote)

    refused = _pass(copy, tmp_path / "outbox2.json", "--state-repo", REPO)

    assert refused.exit_code == 2, refused.output
    assert "fr triage state writer" in " ".join(refused.output.split())
    assert _ref(remote) == before


@pytest.mark.parametrize("held", ["judgements", "base"])
def test_a_pass_into_a_filled_directory_with_no_record_is_refused_and_confirms_nothing(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
    held: str,
) -> None:
    """A copy taken before the upgrade holds no `.state-writer`: one carried file, or only a
    recorded base, is not the empty directory R9 confirms."""
    from fr.triage.state_ref import BASE_FILE
    from fr.triage.state_writer import WRITER_FILE

    _, seeded = _workspace(tmp_path, "a")
    _world(world, seeded)
    confirm_writer(seeded, SCOPE)
    (seeded / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    assert triage_cmd.push_now(SCOPE, seeded) is not None
    _, state = _workspace(tmp_path, "b")
    state.mkdir(parents=True)
    if held == "judgements":
        (state / "judgements.yaml").write_bytes((seeded / "judgements.yaml").read_bytes())
    else:
        (state / BASE_FILE).write_bytes((seeded / BASE_FILE).read_bytes())
    before = _ref(remote)

    result = _pass(state, tmp_path / "outbox.json", "--state-repo", REPO)

    assert result.exit_code == 2, result.output
    assert "fr triage state writer" in " ".join(result.output.split())
    assert not (state / WRITER_FILE).exists()
    assert _ref(remote) == before


def test_a_pass_into_an_empty_directory_with_a_stale_record_confirms_it(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
) -> None:
    """R9: empty is no carried file and no recorded base; a `.state-writer` left there (it
    names a directory that is gone) is rewritten, not a refusal."""
    import json

    from fr.triage.state_writer import WRITER_FILE, refusal

    _, seeded = _workspace(tmp_path, "a")
    _world(world, seeded)
    confirm_writer(seeded, SCOPE)
    (seeded / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    assert triage_cmd.push_now(SCOPE, seeded) is not None
    _, state = _workspace(tmp_path, "b")
    state.mkdir(parents=True)
    (state / WRITER_FILE).write_text(json.dumps({"path": "/gone", "scope": scope_id(SCOPE)}))

    result = _pass(state, tmp_path / "outbox.json", "--state-repo", REPO)

    assert result.exit_code == 0, result.output
    assert refusal(state, scope_id(SCOPE)) is None
    assert load_judgements(state / "judgements.yaml").batches[0].id == "b1"


def test_a_pass_whose_record_cannot_be_written_exits_2_with_the_reason(
    tmp_path: Path,
    world: World,
    checkout: DriveCheckout,
    runners: Runners,
    clock: list[Any],
    remote: Path,
    visibility: _Private,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.triage import state_writer

    def full(path: Path, text: str, **_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(state_writer, "write_text_atomic", full)
    _, empty = _workspace(tmp_path, "b")
    before = _ref(remote)

    result = _pass(empty, tmp_path / "outbox.json", "--state-repo", REPO)

    assert result.exit_code == 2, result.output
    assert isinstance(result.exception, SystemExit)  # a reason, never a traceback
    assert "No space left on device" in result.output
    assert not (empty / state_writer.WRITER_FILE).exists()
    assert _ref(remote) == before
