"""Version drift: re-home a run on an incompatible major (spec 2026-10-07-cloud-triage
R17, R18, §G; Test Plan 12).

`fr.triage.drift` is pure (cursors, the latest release and the ledger in; requests
out); the drive pass reads each active batch's run cursor from its branch head and
the latest release through the forge client, and asks the batch's runner to re-home.
The pass tests reuse `test_triage_driver_pass`'s world, clone and state-ref fakes,
with the real `claude-cloud` runner and its mailbox.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import timedelta
from pathlib import Path
from typing import Any

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import triage_batch_cmd
from fr.gh import GhError
from fr.real_ghrestclient import RealGhRestClient
from fr.triage import drift, state_ref
from fr.triage.drift import Ledger, RunVersion
from fr_claude_cloud.runner import ClaudeCloudRunner
from typer.testing import CliRunner

from tests.unit.fake_view import FakeView
from tests.unit.github_rest_support import FixtureGh
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    NOW,
    REPO,
    DriveCheckout,
    World,
    _dispatch_event,
    _state,
    checkout_fixture,
    world_fixture,
)
from tests.unit.test_triage_driver_pass import (  # noqa: F401 - fixtures
    CONFIG,
    HOST_ID,
    Runners,
    _batch,
    _pass,
    _record,
    _workspace,
    clock,
    remote,
    visibility,
)
from tests.unit.test_triage_prerequisite_loop import _git, _merged
from tests.unit.test_triage_prerequisite_loop import clones as clones  # a real clone

pytestmark = pytest.mark.own_artifacts

ITEM = f"{REPO}/run/batch-b3"
RUNS_DIR = f"{ARTIFACT_ROOT}/runs"
CURSOR_PATH = f"{RUNS_DIR}/2026-10-08-feat-batch-b3.yaml"


def _rv(run: str | None = "r1", version: str | None = "5.17.1", status: str = "idle") -> RunVersion:
    return RunVersion(
        batch="b3",
        item=ITEM,
        branch="feat/batch-b3",
        run=run,
        fr_version=version,
        status=status,
    )


# ------------------------------------------------------------------ the pure part


@pytest.mark.parametrize(
    ("version", "expected"),
    [("5.17.1", 5), ("v6.0.0", 6), ("10.2", 10), (None, None), ("", None), ("main", None)],
)
def test_major_reads_a_version_or_tag(version: str | None, expected: int | None) -> None:
    assert drift.major(version) == expected


def test_the_cursors_are_found_among_the_features_run_files() -> None:
    """The view's run files of a branch, as the diff-based reader found them in the PR's."""
    files = {
        "x.records/implement.yaml": "run: nested\nbranch: feat/batch-b3\n",
        "archive/old/y.yaml": "run: old\nbranch: feat/batch-b3\n",
        "2026-10-08-feat-batch-b3.yaml": "run: r1\nbranch: feat/batch-b3\n",
        "README.md": "not a run",
    }
    view = FakeView({"c": {f"{RUNS_DIR}/{n}": t for n, t in files.items()}})
    assert list(drift.branch_cursors(view, "feat/batch-b3", "c")) == [CURSOR_PATH]
    assert drift.branch_cursors(FakeView({"c": {}}), "feat/batch-b3", "c") == {}


def test_the_batchs_cursor_is_the_one_whose_branch_is_the_batchs() -> None:
    """p6-r3: a feature holding several cursors (`fr migrate artifacts` touches every live
    one) never lends another run's; none or several matching is no cursor."""
    other = f"{RUNS_DIR}/2026-01-01-feat-other.yaml"  # sorts first
    mine = "run: 2026-10-08-feat-batch-b3\nbranch: feat/batch-b3\nfr_version: 6.0.2\n"
    theirs = "run: r0\nbranch: feat/other\nfr_version: 5.17.1\n"

    def view(tree: dict[str, str]) -> FakeView:
        return FakeView({"c": tree})

    assert drift.cursor_for(view({other: theirs, CURSOR_PATH: mine}), "feat/batch-b3", "c") == (
        "2026-10-08-feat-batch-b3",
        "6.0.2",
    )
    # #2055: a cursor whose run: names another run is re-homed under its own file's name.
    misnamed = mine.replace("run: 2026-10-08-feat-batch-b3", "run: r1")
    assert drift.cursor_for(view({CURSOR_PATH: misnamed}), "feat/batch-b3", "c") == (
        "2026-10-08-feat-batch-b3",
        "6.0.2",
    )
    assert drift.cursor_for(view({other: theirs}), "feat/batch-b3", "c") is None
    assert drift.cursor_for(view({other: mine, CURSOR_PATH: mine}), "feat/batch-b3", "c") is None
    assert drift.cursor_for(
        view({CURSOR_PATH: "branch: feat/batch-b3\n"}), "feat/batch-b3", "c"
    ) == (
        "2026-10-08-feat-batch-b3",
        None,
    )


def test_a_cursor_reads_its_run_and_fr_version() -> None:
    assert drift.read_cursor("run: r1\nfr_version: 5.17.1\n") == ("r1", "5.17.1")
    assert drift.read_cursor("run: r1\n") == ("r1", None)
    assert drift.read_cursor(":\n- not yaml: [") == (None, None)


def test_the_same_major_requests_nothing() -> None:
    plan = drift.plan_drift([_rv(version="6.0.3")], "v6.1.0", Ledger())
    assert plan.rehomes == () and plan.unknown == ()


def test_a_different_major_requests_one_rehome_at_the_sessions_idle() -> None:
    plan = drift.plan_drift([_rv()], "v6.0.0", Ledger())

    assert [(r.item, r.run, r.recorded, r.release) for r in plan.rehomes] == [
        (ITEM, "r1", "5.17.1", "v6.0.0")
    ]
    brief = plan.rehomes[0].brief
    assert "feat/batch-b3" in brief and "fr pickup --run r1" in brief


@pytest.mark.parametrize(
    ("status", "rehomed"),
    [("idle", True), ("done", True), ("working", False), ("blocked", False), ("absent", False),
     ("unknown", False)],
)  # fmt: skip
def test_a_drifted_session_is_rehomed_only_when_it_takes_a_message(
    status: str, rehomed: bool
) -> None:
    """#1827: `done` is a finished turn, as `idle` is; never one mid-turn or not there."""
    plan = drift.plan_drift([_rv(status=status)], "v6.0.0", Ledger())
    assert bool(plan.rehomes) is rehomed


def test_a_run_already_rehomed_for_this_release_is_never_rehomed_twice() -> None:
    ledger = Ledger().with_rehomes(drift.plan_drift([_rv()], "v6.0.0", Ledger()).rehomes, at="t")

    assert drift.plan_drift([_rv()], "v6.0.0", ledger).rehomes == ()
    # a later release is a new (run, release) pair
    assert len(drift.plan_drift([_rv()], "v7.0.0", ledger).rehomes) == 1


def test_a_run_rehomed_onto_a_major_is_never_rehomed_for_its_later_patches_or_minors() -> None:
    """p6-r2: the ledger keys on (run, release MAJOR); an entry written by the exact
    release (before this keying) reads as its major."""
    old_entry = {"run": "r1", "release": "v6.0.0", "item": ITEM, "recorded": "5.17.1", "at": "t"}
    for ledger in (
        Ledger(rehomes=(old_entry,)),
        Ledger().with_rehomes(drift.plan_drift([_rv()], "v6.0.0", Ledger()).rehomes, at="t"),
    ):
        assert drift.plan_drift([_rv()], "v6.0.1", ledger).rehomes == ()
        assert drift.plan_drift([_rv()], "v6.1.0", ledger).rehomes == ()
        assert len(drift.plan_drift([_rv()], "v7.0.0", ledger).rehomes) == 1


def test_a_run_with_no_recorded_version_is_reported_once_and_never_rehomed() -> None:
    plan = drift.plan_drift([_rv(version=None)], "v6.0.0", Ledger())
    assert plan.rehomes == ()
    assert [u.run for u in plan.unknown] == ["r1"]

    again = drift.plan_drift([_rv(version=None)], "v6.0.0", Ledger().with_reported(plan.unknown))
    assert again.rehomes == () and again.unknown == ()


def test_no_release_known_plans_nothing() -> None:
    plan = drift.plan_drift([_rv(), _rv(run="r2", version=None)], None, Ledger())
    assert plan.rehomes == () and plan.unknown == ()


def test_the_ledger_travels_in_the_ref_so_a_restore_never_rehomes_twice(tmp_path: Path) -> None:
    assert drift.REHOMES_FILE in state_ref.REF_FILES
    first = tmp_path / "first"
    first.mkdir()
    plan = drift.plan_drift([_rv(), _rv(run="r2", version=None)], "v6.0.0", Ledger())
    drift.save_ledger(first, drift.load_ledger(first).with_rehomes(plan.rehomes, at="t")
                      .with_reported(plan.unknown))  # fmt: skip

    restored = tmp_path / "restored"  # a fresh container: only the ref's files
    restored.mkdir()
    shutil.copy(first / drift.REHOMES_FILE, restored / drift.REHOMES_FILE)

    again = drift.plan_drift([_rv(), _rv(run="r2", version=None)], "v6.0.0",
                             drift.load_ledger(restored))  # fmt: skip
    assert again.rehomes == () and again.unknown == ()


def test_an_absent_ledger_is_empty_and_a_corrupt_one_refuses(tmp_path: Path) -> None:
    assert drift.load_ledger(tmp_path) == Ledger()
    (tmp_path / drift.REHOMES_FILE).write_text("rehomes: 3\n")
    with pytest.raises(drift.TriageError):
        drift.load_ledger(tmp_path)


# ----------------------------------------------------- the forge's releases route


def test_the_rest_client_reads_the_latest_releases_tag_from_the_capture() -> None:
    gh = FixtureGh()
    assert RealGhRestClient(run=gh).latest_release(REPO) == "v5.17.1"
    assert gh.calls == [["api", f"repos/{REPO}/releases/latest"]]


def test_a_repo_with_no_release_has_none() -> None:
    def missing(argv: list[str]) -> GhError:
        return GhError("gh: Not Found (HTTP 404)")

    assert RealGhRestClient(run=FixtureGh(fail=missing)).latest_release(REPO) is None


# ------------------------------------------------------------------- the pass


def _cursor(version: str | None) -> str:
    text = "schema_version: 10\nrun: r-b3\nbranch: feat/batch-b3\n"
    return text + (f"fr_version: {version}\n" if version else "")


def _drifting(
    world: World,
    state: Path,
    *,
    cursors: dict[int, str | None],
    release: str | None = "v6.0.0",
    session_state: str = "completed",
) -> None:
    """Batches b3.. dispatched through claude-cloud, each with an open PR whose files
    carry its run cursor (recording `cursors[n]`) and a recorded idle session."""
    world.config = CONFIG
    batches, sessions = [], []
    for n, version in cursors.items():
        world.issues[n] = "open"
        world.pr(100 + n, f"feat/batch-b{n}", [n],
                 files=[f"{ARTIFACT_ROOT}/runs/r-b{n}.yaml"])  # fmt: skip
        ev = ("      - {kind: dispatch, at: 2026-10-01T10:00:00Z, runner: claude-cloud, "
              f"handle: h, branch: feat/batch-b{n}}}\n")  # fmt: skip
        batches.append(_batch(f"b{n}", n, events=ev))
        sessions.append({"item": f"{REPO}/run/batch-b{n}", "session": f"s-b{n}",
                         "state": session_state, "branch": f"feat/batch-b{n}"})  # fmt: skip

    texts = {
        f"sha-{100 + n}": _cursor(v).replace("r-b3", f"r-b{n}").replace("-b3", f"-b{n}")
        for n, v in cursors.items()
    }

    for n in cursors:  # each PR's head holds its own run cursor (read through the view)
        sha = f"sha-{100 + n}"
        VIEW_TREES[sha] = {f"{RUNS_DIR}/r-b{n}.yaml": texts[sha]}
    world.latest_release = lambda repo: release  # type: ignore[attr-defined]
    state.mkdir(parents=True, exist_ok=True)
    _state(state, world, *batches)
    (state / "sessions.yaml").write_text(yaml.safe_dump({"sessions": sessions}))


VIEW_TREES: dict[str, dict[str, str]] = {}
VIEW = FakeView(VIEW_TREES)  # records every read the drive makes (`asked`)
"""Each PR head's files, as the drive's view of the clone reads them (`_drifting` fills it)."""


@pytest.fixture(autouse=True)
def _views(monkeypatch: pytest.MonkeyPatch) -> None:
    """The drive reads a run cursor through its clone's artifact view: a fake one, by head."""
    VIEW_TREES.clear()
    VIEW.asked.clear()
    monkeypatch.setattr("fr.triage.wave_driver.WaveDriver.view_of_repo", lambda self, repo: VIEW)


@pytest.fixture
def cloud(runners: Runners) -> ClaudeCloudRunner:
    real = ClaudeCloudRunner()
    runners.by_name["claude-cloud"] = real  # type: ignore[assignment]
    return real


@pytest.fixture
def runners(monkeypatch: pytest.MonkeyPatch) -> Runners:
    found = Runners()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", found)
    return found


@pytest.fixture
def drive(
    request: pytest.FixtureRequest, cloud: ClaudeCloudRunner, monkeypatch: pytest.MonkeyPatch
) -> list[Any]:
    """A cloud drive pass's world: the clone, the state remote, a private repo and the
    clock (returned, so a test can move it). The driver runs fr 6.0.0, so a `v6.0.0`
    release leaves it alone (`selfupdate` overrides that)."""
    from fr.commands import triage_drive_cmd

    for name in ("checkout", "remote", "visibility"):
        request.getfixturevalue(name)
    monkeypatch.setattr(triage_drive_cmd, "_installed_version", lambda: "6.0.0")
    now: list[Any] = request.getfixturevalue("clock")
    return now


def _requests(outbox: Path, kind: str) -> list[dict[str, Any]]:
    return [r for r in json.loads(outbox.read_text())["requests"] if r["kind"] == kind]


# ------------------------------------------- re-homes and the worker limit (p1-r10)

B9 = (
    '  - id: b9\n    title: b9\n    ids: ["super-fr#9"]\n    wave: 1\n'
    "    launch: {runner: claude-cloud, harness: claude, model: claude-opus-5-5}\n"
)


def _rehoming(world: World, state: Path) -> None:
    """b3 is re-homed by the next pass; b9 waits to start on the same runner."""
    world.issues[9] = "open"
    _drifting(world, state, cursors={3: "5.17.1"})
    with (state / "judgements.yaml").open("a", encoding="utf-8") as f:
        f.write(B9)


def _workers(driver: Any, state: Path) -> dict[str, str]:
    from fr.triage.model import load_judgements, load_scope_facts

    scope = triage_batch_cmd._scope(REPO, None)
    facts = load_scope_facts(state / "facts.json", scope)
    return driver._read_workers(facts, load_judgements(state / "judgements.yaml"))


def _limited(tmp_path: Path) -> tuple[Path, Any]:
    ws, state = _workspace(tmp_path, "ws")
    return state, ("--workspace", str(ws), "--state-repo", REPO, "--max-workers", "1")


def test_a_rehome_takes_a_worker_slot_before_a_start_of_the_same_pass(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    state, args = _limited(tmp_path)
    _rehoming(world, state)
    outbox = tmp_path / "outbox.json"
    result = _pass(state, outbox, *args)
    assert result.exit_code in (0, 3), result.output
    assert [r["item"] for r in _requests(outbox, "rehome")] == [ITEM]
    held = "held b9: the worker limit (--max-workers 1) is full: b3 (just started)"
    assert held in result.output, result.output
    assert _requests(outbox, "dispatch") == []


def test_a_rehome_holds_its_slot_on_the_next_pass_from_the_ledger(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    from tests.unit.triage_driver_helpers import make_driver

    state, args = _limited(tmp_path)
    _rehoming(world, state)
    assert _pass(state, tmp_path / "outbox.json", *args).exit_code in (0, 3)
    assert drift.load_ledger(state).rehomes
    fresh = make_driver(
        triage_batch_cmd._scope(REPO, None), state, named=None, checkouts={}, max_inflight=3,
        yes=False,
    )  # fmt: skip
    assert _workers(fresh, state)["b3"] == "just started"


def test_a_rehome_the_ledger_could_not_keep_holds_its_slot_from_memory(
    tmp_path: Path, world: World, drive: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    state, args = _limited(tmp_path)
    _rehoming(world, state)
    built: list[Any] = []
    real_build, real_save = triage_batch_cmd.build_driver, drift.save_ledger

    def build(*a: Any, **k: Any) -> Any:
        built.append(real_build(*a, **k))
        return built[-1]

    def save(state_dir: Path, ledger: Ledger) -> None:
        if ledger.rehomes:
            raise OSError(28, "No space left on device")
        real_save(state_dir, ledger)

    monkeypatch.setattr(triage_batch_cmd, "build_driver", build)
    monkeypatch.setattr(drift, "save_ledger", save)
    result = _pass(state, tmp_path / "outbox.json", *args)
    assert "not written" in result.output, result.output
    assert not drift.load_ledger(state).rehomes
    (driver,) = built
    assert _workers(driver, state)["b3"] == "just started"


def test_a_pending_rehome_takes_no_hand_back_and_holds_its_slot_until_recorded(
    tmp_path: Path, world: World, drive: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r13: through the real mailbox, while the re-home asked in pass 1 is pending, a red
    hand-back sends nothing and records nothing, and b3 holds its worker slot; once the
    re-home is recorded, the hand-back goes to the new session."""
    from dataclasses import replace

    from fr.triage import batch_drive
    from fr.triage.batch_drive_types import Action
    from fr.triage.model import load_judgements

    state, args = _limited(tmp_path)
    _rehoming(world, state)
    outbox = tmp_path / "outbox.json"
    assert _pass(state, outbox, *args).exit_code in (0, 3)
    (rehome,) = _requests(outbox, "rehome")
    real = batch_drive.drive_pass

    def plan(snap: Any) -> Any:
        red = Action("warn", "b3", "CI failing", pr=103, head="sha-103", red=True)
        got = real(snap)
        return replace(got, actions=(red, *got.actions))

    monkeypatch.setattr(triage_batch_cmd, "drive_pass", plan)
    drive[0] = drive[0] + timedelta(minutes=10)  # past the 5 minutes of the re-home's time
    second = _pass(state, outbox, *args)
    assert "held b9: the worker limit (--max-workers 1) is full: b3 (being re-homed)" in (
        second.output
    ), second.output
    assert "its session is being re-homed: nothing sent, retried later" in second.output
    assert _requests(outbox, "message") == []
    (b3,) = [b for b in load_judgements(state / "judgements.yaml").batches if b.id == "b3"]
    assert "red_handback" not in [e.kind for e in b3.events]

    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": rehome["id"], "session": "s-b3-new"}]))
    assert _record(state, outbox, results).exit_code == 0
    drive[0] = drive[0] + timedelta(minutes=10)
    statuses = tmp_path / "statuses.json"
    statuses.write_text(json.dumps({"s-b3-new": "completed"}))  # the new session, done
    third = _pass(state, outbox, *args, "--statuses", str(statuses))
    messages = [(r["item"], r["session"]) for r in _requests(outbox, "message")]
    assert messages == [(ITEM, "s-b3-new")], third.output


def test_a_rehome_of_a_dependent_enters_by_its_landings_and_waits_until_they_land(
    tmp_path: Path, world: World, drive: list[Any], clones: tuple[Path, Path]
) -> None:
    """2026-12-batch-prerequisite-ancestry R7, R14: a re-homed session starts in a new clone
    that holds no record, so its brief enters with `--requires` and the landing, as the
    dispatch's did; while the landing is not on origin nothing is asked, said once, and the
    pass after it lands asks the re-home."""
    _clone, dev = clones
    landing = _merged(dev)
    ws, state = _workspace(tmp_path, "ws")
    world.issues[2] = "closed"
    _drifting(world, state, cursors={3: "5.17.1"})
    world.pr(102, "feat/batch-b2", [2], state="MERGED", merged_at=NOW.isoformat(),
             merge_commit=landing)  # fmt: skip
    path = state / "judgements.yaml"
    text = path.read_text(encoding="utf-8").replace(
        'ids: ["super-fr#3"]\n    wave: 1\n', 'ids: ["super-fr#3"]\n    wave: 1\n    after: [b2]\n'
    )
    path.write_text(text + _batch("b2", 2, events=_dispatch_event("b2")), encoding="utf-8")
    outbox, args = tmp_path / "outbox.json", ("--workspace", str(ws), "--state-repo", REPO)

    first = _pass(state, outbox, *args)
    flat = " ".join(first.output.split())
    assert "rehome b3: not asked yet" in flat and "(not-landed)" in flat, first.output
    assert _requests(outbox, "rehome") == []

    _git(dev, "push", "-q", "origin", "main")  # b2 lands
    drive[0] = drive[0] + timedelta(minutes=10)
    second = _pass(state, outbox, *args)
    (rehome,) = _requests(outbox, "rehome")
    brief = rehome["prompt"]
    enter = f"`fr isolation up --branch feat/batch-b3 --requires {landing}`"
    assert enter in brief, second.output
    assert brief.index(enter) < brief.index("Check out `feat/batch-b3`")


def test_the_rehomed_drivers_command_keeps_both_limits() -> None:
    brief = drift.driver_brief(
        scope_args=["--repo", REPO], state_repo=None, host_id="h", release="v7.0.0",
        generation=2, limits=(3, 2),
    )  # fmt: skip
    assert (
        f"fr triage drive pass --repo {REPO} --max-inflight 3 --max-workers 2 --generation 2"
        in brief
    )


def test_a_retired_repo_never_rehomes_an_idle_session_on_major_change(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"})
    world.config = {**CONFIG, "queue": {"release": "workflow", "ci": "push"}}
    outbox = tmp_path / "outbox.json"
    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)
    assert "release: workflow" in " ".join(result.output.split()), result.output
    assert _requests(outbox, "rehome") == []
    assert not drift.load_ledger(state).rehomes


def test_a_pass_rehomes_only_the_run_on_another_major_once(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1", 4: "6.0.2", 5: None})
    outbox = tmp_path / "outbox.json"

    first = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert first.exit_code in (0, 3), first.output
    # the cursors are read from the clone's view, each at its own PR's head, by its branch
    assert {(b, c) for k, b, c in VIEW.asked if k == "run"} >= {
        ("feat/batch-b3", "sha-103"),
        ("feat/batch-b4", "sha-104"),
    }
    # review p2-r7: one listing of a batch's run cursors per pass, not three
    assert [b for k, b, c in VIEW.asked if k == "run" and c == "sha-103"].count(
        "feat/batch-b3"
    ) == 1
    rehomes = _requests(outbox, "rehome")
    assert [(r["item"], r["session"]) for r in rehomes] == [(ITEM, "s-b3")]
    assert "fr pickup --run r-b3" in rehomes[0]["prompt"]
    assert "r-b5" in first.output and "no recorded fr version" in first.output
    ledger = drift.load_ledger(state)
    assert [(e["run"], e["release"]) for e in ledger.rehomes] == [("r-b3", "v6.0.0")]
    assert ledger.reported == ("r-b5",)

    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": rehomes[0]["id"], "session": "s-b3-new"}]))
    recorded = _record(state, outbox, results)
    assert recorded.exit_code == 0, recorded.output

    drive[0] = drive[0] + timedelta(minutes=10)
    second = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert second.exit_code in (0, 3), second.output
    assert _requests(outbox, "rehome") == []
    assert "r-b5" not in second.output, "an unknown version is reported once"


def test_a_view_that_cannot_be_made_is_said_with_its_reason_not_as_no_clone(
    tmp_path: Path, world: World, drive: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r8: a placement fr cannot tell is a refusal naming why; drift is retried next pass."""
    from fr.triage.errors import TriageError

    def refuse(self: Any, repo: str) -> Any:
        raise TriageError(f"the artifacts of {repo} cannot be located: marker unreadable")

    monkeypatch.setattr("fr.triage.wave_driver.WaveDriver.view_of_repo", refuse)
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"})
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert result.exit_code in (0, 3), result.output
    assert "marker unreadable" in result.output and "no clone" not in result.output
    assert _requests(outbox, "rehome") == []


def test_a_working_session_is_not_rehomed_until_it_is_idle(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"}, session_state="working")
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert result.exit_code in (0, 3), result.output
    assert _requests(outbox, "rehome") == []
    assert drift.load_ledger(state).rehomes == ()


def test_a_batch_whose_launch_no_longer_resolves_is_still_checked(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    """Drift never resolves a launch: the dispatch already happened, and a repo whose
    `defaults.launch` names no model must not make the pass refuse."""
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"})
    world.config = None  # every later collect reads no `.fr/triage.yaml`
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert result.exit_code in (0, 3), result.output
    assert [r["item"] for r in _requests(outbox, "rehome")] == [ITEM]


def test_a_pr_carrying_another_runs_cursor_is_judged_by_its_own_branchs_cursor(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    """p6-r3: the other run's cursor sorts first and records another major; the batch's
    own (its `branch` is the batch's) records the release's, so nothing is asked. A PR
    with no cursor of its branch is reported, not judged."""
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "6.0.2", 4: "6.0.2"})
    other = f"{ARTIFACT_ROOT}/runs/2026-01-01-feat-other.yaml"
    own = f"{ARTIFACT_ROOT}/runs/r-b3.yaml"
    world.prs[103]["files"] = [other, own]
    world.prs[104]["files"] = [other]
    VIEW_TREES["sha-103"] = {
        other: "run: r-other\nbranch: feat/other\nfr_version: 5.17.1\n",
        own: _cursor("6.0.2"),
    }
    VIEW_TREES["sha-104"] = {other: VIEW_TREES["sha-103"][other]}
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert result.exit_code in (0, 3), result.output
    assert _requests(outbox, "rehome") == []
    assert drift.load_ledger(state).rehomes == ()
    assert "b4" in result.output and "no run cursor of branch feat/batch-b4" in result.output


# ------------------------------------------------- the driver updates itself (R18)


def test_self_update_plans_from_the_installed_fr_the_release_and_the_sessions_start() -> None:
    plan = drift.plan_self_update
    assert plan("5.17.1", "v5.17.1", Ledger()).action == "none"
    assert plan("5.16.0", "v5.17.1", Ledger()).action == "reinstall"
    assert plan("5.17.1", "v6.0.0", Ledger()).action == "rehome"
    # the session's start, not the installed fr, is what a new major is held to
    started = Ledger().with_driver(start="5.16.0")
    assert plan("6.0.0", "v6.0.0", started).action == "rehome"
    assert plan("6.0.0", "v6.0.0", Ledger().with_driver(start="6.0.0")).action == "none"
    # a dev build newer than every release never re-homes onto an older one
    assert plan("6.0.0", "v5.17.1", Ledger()).action == "none"
    assert plan("5.17.1", None, Ledger()).action == "none"
    assert plan("5.16.0", "v5.17.1", Ledger()).start == "5.16.0"


@pytest.fixture
def selfupdate(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The installed fr, the installer and the re-exec, injected (R18)."""
    from fr.commands import triage_drive_cmd

    seen: dict[str, Any] = {"installed": "5.17.1", "installs": [], "reexecs": [], "fail": None}

    def install(release: str) -> None:
        seen["installs"].append(release)
        if seen["fail"]:
            raise RuntimeError(seen["fail"])

    def reexec(release: str) -> None:
        seen["reexecs"].append(release)
        raise SystemExit(0)

    monkeypatch.setattr(triage_drive_cmd, "_installed_version", lambda: seen["installed"])
    monkeypatch.setattr(triage_drive_cmd, "_install_release", install)
    monkeypatch.setattr(triage_drive_cmd, "_reexec", reexec)
    monkeypatch.delenv(drift.REEXEC_ENV, raising=False)
    return seen


def test_an_older_installed_fr_is_reinstalled_and_the_pass_rerun_on_it(
    tmp_path: Path, world: World, drive: list[Any], selfupdate: dict[str, Any]
) -> None:
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"}, release="v5.17.1")
    selfupdate["installed"] = "5.16.0"
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert result.exit_code == 0, result.output
    assert selfupdate["installs"] == ["v5.17.1"]
    assert selfupdate["reexecs"] == ["v5.17.1"]
    assert not outbox.exists(), "the pass runs on the new fr, not on this one"


def test_a_reexec_that_still_finds_an_older_fr_runs_the_pass_without_looping(
    tmp_path: Path,
    world: World,
    drive: list[Any],
    selfupdate: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"}, release="v5.17.1")
    selfupdate["installed"] = "5.16.0"
    monkeypatch.setenv(drift.REEXEC_ENV, "v5.17.1")
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert result.exit_code in (0, 3), result.output
    assert selfupdate["installs"] == [] and selfupdate["reexecs"] == []
    assert "still runs on 5.16.0" in result.output
    assert outbox.exists()


def test_a_failed_reinstall_is_reported_and_the_pass_runs_on_the_installed_fr(
    tmp_path: Path, world: World, drive: list[Any], selfupdate: dict[str, Any]
) -> None:
    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"}, release="v5.17.1")
    selfupdate["installed"], selfupdate["fail"] = "5.16.0", "no network"
    outbox = tmp_path / "outbox.json"

    result = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)

    assert result.exit_code in (0, 3), result.output
    assert selfupdate["reexecs"] == []
    assert "no network" in result.output
    assert outbox.exists()


def _driver_requests(outbox: Path) -> list[dict[str, Any]]:
    return [r for r in json.loads(outbox.read_text())["requests"] if r["item"] == "driver"]


def test_a_new_major_rehomes_the_driver_itself_and_its_lease_carries_over(
    tmp_path: Path,
    world: World,
    drive: list[Any],
    selfupdate: dict[str, Any],
) -> None:
    from fr.triage.lease import load_lease

    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"}, release="v6.0.0")
    outbox = tmp_path / "outbox.json"

    first = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO,
                  "--max-workers", "2")  # fmt: skip

    assert first.exit_code == 0, first.output
    requests = json.loads(outbox.read_text())["requests"]
    assert [(r["id"], r["kind"], r["session"]) for r in _driver_requests(outbox)] == [
        ("driver:rehome:v6.0.0", "rehome", "self")
    ], "the pass stops: no batch re-home"
    assert requests[-1]["item"] == "driver", "the session stops after everything else"
    # p6-r5: the pending worker requests ride in the same outbox
    assert [(r["kind"], r["item"]) for r in requests[:-1]] == [("status", ITEM)]
    stop = requests[-1]
    assert stop["request_tag"] == "driver:rehome:v6.0.0"
    assert HOST_ID in stop["prompt"] and "fr triage drive pass" in stop["prompt"]
    assert "--generation 1" in stop["prompt"]
    assert "--max-workers 2" in stop["prompt"]  # l-tests-r2
    assert selfupdate["installs"] == []
    holder = load_lease(state)
    assert holder is not None and holder.holder.endswith(f"cloud:{HOST_ID}")
    assert holder.generation == 1, "bumped before the new session is created (p6-r4)"

    drive[0] = drive[0] + timedelta(minutes=10)  # the old session wakes once more
    again = _pass(state, outbox, "--workspace", str(ws), "--interval", "0")
    assert _driver_requests(outbox) == [stop], "the same request, never a second one"
    assert again.exit_code == 0, again.output
    assert load_lease(state).generation == 1  # type: ignore[union-attr]

    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": "driver:rehome:v6.0.0", "session": "s-driver-2"}]))
    recorded = _record(state, outbox, results)  # the old session records what it asked
    assert recorded.exit_code == 0, recorded.output
    assert drift.load_ledger(state).driver == {"start": "6.0.0"}

    selfupdate["installed"] = "6.0.0"  # the fresh session installed the release
    drive[0] = drive[0] + timedelta(minutes=10)
    resumed = _pass(state, outbox, "--workspace", str(ws), "--interval", "0",
                    "--generation", "1")  # fmt: skip

    assert resumed.exit_code in (0, 3), resumed.output
    assert _driver_requests(outbox) == []
    after = load_lease(state)
    assert after is not None and after.holder == holder.holder and after.generation == 1

    drive[0] = drive[0] + timedelta(minutes=10)  # the old session, should it wake again
    stale = _pass(state, outbox, "--workspace", str(ws), "--interval", "0")
    assert stale.exit_code == 0, stale.output
    assert "superseded by generation 1" in stale.output
    assert json.loads(outbox.read_text())["requests"] == []


def test_an_old_generation_pass_or_record_drives_nothing(
    tmp_path: Path, world: World, drive: list[Any]
) -> None:
    """p6-r4: a driver whose brief names an older generation than the lease's stops: no
    collect, no request, no record, no further wake; exit 0."""
    from fr.triage.lease import load_lease

    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "5.17.1"})
    outbox = tmp_path / "outbox.json"
    first = _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO,
                  "--generation", "2")  # fmt: skip
    assert first.exit_code in (0, 3), first.output
    assert load_lease(state).generation == 2  # type: ignore[union-attr]
    asked = json.loads(outbox.read_text())["requests"]
    assert asked, "the current generation drives"
    before = (state / "requests.yaml").read_bytes()

    drive[0] = drive[0] + timedelta(minutes=10)
    old = _pass(state, outbox, "--workspace", str(ws), "--generation", "1")

    assert old.exit_code == 0, old.output
    assert "superseded by generation 2" in old.output
    assert "no further wake" in old.output
    assert json.loads(outbox.read_text())["requests"] == []
    assert (state / "requests.yaml").read_bytes() == before

    results = tmp_path / "results.json"
    results.write_text(json.dumps([{"id": asked[0]["id"], "session": "s-x"}]))
    rec = CliRunner().invoke(
        app,
        ["triage", "drive", "record", "--repo", REPO, "--dir", str(state), "--outbox",
         str(outbox), "--result", str(results), "--generation", "1"],
    )  # fmt: skip
    assert rec.exit_code == 0, rec.output
    assert "superseded by generation 2" in rec.output
    assert (state / "requests.yaml").read_bytes() == before, "nothing recorded"


def test_a_replayed_self_rehome_creates_one_session(
    tmp_path: Path, world: World, drive: list[Any], selfupdate: dict[str, Any]
) -> None:
    """p6-r4: the old session's record was lost. Its replay re-emits the same request
    (same request tag, so the agent finds the session it created), the generation moves
    once, and the new session adopts the re-home rather than asking for another."""
    from fr.triage.lease import load_lease

    ws, state = _workspace(tmp_path, "ws")
    _drifting(world, state, cursors={3: "6.0.2"}, release="v6.0.0")
    outbox = tmp_path / "outbox.json"

    _pass(state, outbox, "--workspace", str(ws), "--state-repo", REPO)
    stop = _driver_requests(outbox)
    drive[0] = drive[0] + timedelta(minutes=10)
    _pass(state, outbox, "--workspace", str(ws), "--interval", "0")  # the replay
    assert _driver_requests(outbox) == stop and len(stop) == 1
    assert stop[0]["request_tag"] == stop[0]["id"]
    assert "list_sessions" in stop[0]["execute"] and "request_tag" in stop[0]["execute"]
    assert load_lease(state).generation == 1  # type: ignore[union-attr]

    selfupdate["installed"] = "6.0.0"  # the one session it created, never recorded
    drive[0] = drive[0] + timedelta(minutes=10)
    new = _pass(state, outbox, "--workspace", str(ws), "--interval", "0", "--generation", "1")

    assert new.exit_code in (0, 3), new.output
    assert _driver_requests(outbox) == [], "the new session never asks for a third"
    assert drift.load_ledger(state).driver == {"start": "6.0.0"}
    assert load_lease(state).generation == 1  # type: ignore[union-attr]


def _release_remote(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, market: Path):
    """A work repo + bare remote carrying the REAL bootstrap.sh and a stub install.sh
    that (like the real one) carries the channel marker, refuses anything but a clean
    checkout detached at a v* tag, drops the marketplace dir's `.git` and records the
    VERSION it installed. uv/jq/rsync are stubs on PATH; HOME is a tmp dir."""
    import subprocess

    def git(cwd: Path, *argv: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *argv],
            cwd=cwd, check=True, capture_output=True,
        )  # fmt: skip

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("uv", "jq", "rsync"):
        (bin_dir / name).write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    marker = tmp_path / "installed.txt"
    monkeypatch.setenv("FR_TEST_MARKER", str(marker))
    work, bare = tmp_path / "work", tmp_path / "super-fr.git"
    (work / "scripts").mkdir(parents=True)
    git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    (work / "scripts" / "bootstrap.sh").write_text(
        (Path(__file__).parents[2] / "scripts" / "bootstrap.sh").read_text()
    )
    stub = (
        "#!/bin/bash\nset -e\n# fr-install-channels: 1\n"
        'root="$(cd "$(dirname "$0")/.." && pwd)"\n'
        'git -C "$root" symbolic-ref -q HEAD >/dev/null '
        '&& { echo "preflight: on a branch, expected a tag" >&2; exit 1; }\n'
        '[ -z "$(git -C "$root" status --porcelain)" ] '
        '|| { echo "preflight: dirty tree" >&2; exit 1; }\n'
        f'mkdir -p "{market}" && rm -rf "{market}/.git"\n'
        'cat "$root/VERSION" >> "$FR_TEST_MARKER"\n'
    )
    (work / "scripts" / "install.sh").write_text(stub)
    (work / "scripts" / "install.sh").chmod(0o755)
    return git, work, bare, marker


def test_install_release_keeps_its_source_clone_outside_the_marketplace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p6-r1: the REAL installer path, twice, against a local remote. HOME is a tmp dir."""
    from fr.commands import triage_drive_cmd

    market = Path.home() / ".claude" / "plugins" / "marketplaces" / "derio-net--super-fr"
    git, work, bare, marker = _release_remote(tmp_path, monkeypatch, market)
    for version in ("6.0.0", "6.0.1"):
        (work / "VERSION").write_text(version + "\n")
        git(work, "add", "-A")
        git(work, "commit", "--quiet", "-m", version)
        git(work, "tag", f"v{version}")
        if version == "6.0.0":
            git(tmp_path, "clone", "--quiet", "--bare", str(work), str(bare))
            triage_drive_cmd._install_release("v6.0.0", remote=str(bare))
            # an untracked leftover in the clone must not trip the next preflight
            clone = Path.home() / ".cache" / "fr" / "src" / "super-fr"
            (clone / "leftover.txt").write_text("x")
        else:
            git(work, "push", "--quiet", "--tags", str(bare), "HEAD:refs/heads/main")
    triage_drive_cmd._install_release("v6.0.1", remote=str(bare))

    assert marker.read_text().split() == ["6.0.0", "6.0.1"]
    assert (Path.home() / ".cache" / "fr" / "src" / "super-fr" / ".git").is_dir()
    assert not (market / ".git").exists()

    (work / "scripts" / "install.sh").write_text(
        "#!/bin/bash\n# fr-install-channels: 1\necho boom-on-stderr >&2\nexit 3\n"
    )
    (work / "VERSION").write_text("6.0.2\n")
    git(work, "add", "-A")
    git(work, "commit", "--quiet", "-m", "6.0.2")
    git(work, "tag", "v6.0.2")
    git(work, "push", "--quiet", "--tags", str(bare), "HEAD:refs/heads/main")
    with pytest.raises(RuntimeError, match="boom-on-stderr") as failed:
        triage_drive_cmd._install_release("v6.0.2", remote=str(bare))
    assert "bootstrap.sh --version v6.0.2" in str(failed.value)
    assert "set -euo pipefail" not in str(failed.value)  # never the script's text


def test_install_release_installs_the_release_not_mains_newer_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """main moves past the release (the release bot commits `release: vX.Y.Z-rc.N` onto
    it while a gate is pending). Reinstalling the release installed main, i.e. the RC."""
    from fr.commands import triage_drive_cmd

    market = Path.home() / ".claude" / "plugins" / "marketplaces" / "derio-net--super-fr"
    git, work, bare, marker = _release_remote(tmp_path, monkeypatch, market)
    (work / "VERSION").write_text("6.0.0\n")
    git(work, "add", "-A")
    git(work, "commit", "--quiet", "-m", "6.0.0")
    git(work, "tag", "v6.0.0")
    (work / "VERSION").write_text("6.1.0rc1\n")
    git(work, "commit", "--quiet", "-am", "release: v6.1.0-rc.1")
    git(work, "tag", "v6.1.0-rc.1")
    git(tmp_path, "clone", "--quiet", "--bare", str(work), str(bare))

    triage_drive_cmd._install_release("v6.0.0", remote=str(bare))
    assert marker.read_text().split() == ["6.0.0"]


def test_install_release_refuses_a_tag_bootstrap_cannot_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import triage_drive_cmd

    market = Path.home() / ".claude" / "plugins" / "marketplaces" / "derio-net--super-fr"
    git, work, bare, marker = _release_remote(tmp_path, monkeypatch, market)
    (work / "VERSION").write_text("6.0.0\n")
    git(work, "add", "-A")
    git(work, "commit", "--quiet", "-m", "6.0.0")
    git(work, "tag", "v6.0.0")
    git(tmp_path, "clone", "--quiet", "--bare", str(work), str(bare))

    with pytest.raises(RuntimeError, match=r"v6\.0\.9.*not installable"):
        triage_drive_cmd._install_release("v6.0.9", remote=str(bare))
    assert not marker.exists()
