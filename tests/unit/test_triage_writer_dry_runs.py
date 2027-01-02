"""The dry run of every acting command still prints its plan from a copy of the state
directory (derio-net/super-fr#2417 R6). Each command gets a world in which its plan has
something to say: the forge and the runner answer reads, and any write fails the test (the
fakes record writes, and a state-branch push raises). The copy records a state repo and lies
in a clone of its own, as a copied home does.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_batch_cmd, triage_drive_cmd
from fr.triage import batch_adopt, gitseam
from fr.triage.claims import Marker, render_marker
from fr.triage.model import Scope, StaleInProgress
from fr.triage.scope_config import scope_id
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_triage_batch_adopt import OLD, TAB, AdoptCheckout, AdoptRunner, FakeRename
from tests.unit.test_triage_batch_dispatch import JUDGEMENTS, MEMBERS, FakeCheckout
from tests.unit.test_triage_batch_dispatch import _state as dispatch_state
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _queue_stub,
    _sandbox,
    checkout_fixture,
    runner_fixture,
    world_fixture,
)
from tests.unit.test_triage_batch_drive_cmd import _state as drive_state
from tests.unit.test_triage_batch_leave_wave import BLOCKED, HALT
from tests.unit.test_triage_batch_leave_wave import _state as queue_state
from tests.unit.test_triage_batch_replace import FakeOperation
from tests.unit.test_triage_driver_failures import FakeIssues

REFUSED = "fr does not sync or act from it"
OTHER = "s-22222222"
EXPIRED = datetime(2026, 9, 2, tzinfo=UTC)
LONG_AGO = datetime(2026, 9, 1, tzinfo=UTC)


@dataclass
class Ctx:
    tmp: Path
    mp: pytest.MonkeyPatch
    world: World
    writes: list[Callable[[], list[Any]]] = field(default_factory=list)


def _never(*_a: Any, **_k: Any) -> Any:
    raise AssertionError("a dry run pushed the state branch")


def _marker(n: int, signer: str, batch: str, expires: datetime) -> dict[str, Any]:
    m = Marker(signer=signer, batch=batch, claimed=LONG_AGO, heartbeat=LONG_AGO, expires=expires)
    return {"author": "operator", "body": render_marker(m), "created_at": LONG_AGO.isoformat(),
            "id": 900 + n}  # fmt: skip


def _drive(live: Path, c: Ctx) -> None:
    """The drive tests' world: b1 dispatched with an open PR, b2 proposed."""
    c.world.issues.update({1: "open", 2: "open", 3: "open"})
    c.world.pr(101, "feat/batch-b1", [1])
    drive_state(live, c.world, _batch("b1", 1, events=_dispatch_event("b1")), _batch("b2", 2))
    c.writes.append(lambda: [x for x in c.world.calls if x.startswith(_WORLD_WRITES)])
    comments = deepcopy(c.world.comments)  # claim markers and withdrawals are comments
    c.writes.append(lambda: [] if c.world.comments == comments else ["a comment was added"])


def _claimed(live: Path, c: Ctx) -> None:
    """The drive world, with this scope's live claim on #1 and another's expired one on #2."""
    mine = scope_id(Scope(kind="repo", target=REPO))
    c.world.comments[1] = [_marker(1, mine, "b1", datetime(2999, 1, 1, tzinfo=UTC))]
    c.world.comments[2] = [_marker(2, OTHER, "theirs", EXPIRED)]
    _drive(live, c)


def _stale(live: Path, c: Ctx) -> None:
    c.world.stale_in_progress = [
        StaleInProgress(key="super-fr#3", title="t", url="https://example.com/3", state="stale")
    ]
    _drive(live, c)


def _failures(live: Path, c: Ctx) -> None:
    from fr.triage.driver_record import record_failure

    _drive(live, c)
    record_failure(live, "refusal", "lease-held", "held", LONG_AGO, "8.3.0", exception="LeaseHeld")
    client = FakeIssues()
    c.mp.setattr(triage_drive_cmd, "make_failures_client", lambda repo, host="": client)
    c.writes.append(lambda: [*client.created, *client.comments])


def _gh(c: Ctx) -> FakeGhClient:
    gh = FakeGhClient()
    gh.comment_author = "operator"
    gh.visibility[REPO] = "private"
    for n in (*MEMBERS, 420):
        gh.add_issue(REPO, n)
    c.mp.setattr(triage_batch_cmd, "make_client", lambda url: gh)
    c.writes.append(lambda: [n for n, _ in gh.calls if not n.startswith(_GH_READS)])
    return gh


_GH_READS = ("list_", "view_", "read_", "pr_view", "repo_visibility", "file_exists",
             "parent_issue", "open_pr_for_head", "commit_checks", "prs_for_commit",
             "required_check_names", "branch_rules")  # fmt: skip
_WORLD_WRITES = ("pr_ready", "pr_merge", "pr_create", "label ", "comment_pr", "ensure_labels")


def _lifecycle(live: Path, c: Ctx) -> None:
    """The dispatch tests' world: batch `lifecycle` of #577 and #575, proposed."""
    dispatch_state(live)
    _gh(c)
    checkout = FakeCheckout(c.tmp / "clone2")
    checkout.path.mkdir()
    subprocess.run(["git", "init", "-q", str(checkout.path)], check=True)
    c.mp.setattr(triage_batch_cmd, "make_checkout", lambda path: checkout)


def _adopting(live: Path, c: Ctx) -> None:
    dispatch_state(live)
    gh = _gh(c)
    checkout = AdoptCheckout(c.tmp / "clone2", gh.remote_branches)
    checkout.path.mkdir()
    subprocess.run(["git", "init", "-q", str(checkout.path)], check=True)
    gh.remote_branches.add((REPO, OLD))
    gh.add_pr(REPO, 90, title="Lifecycle work", body="Closes #577", draft=True, head_ref=OLD,
              base_ref="main")  # fmt: skip
    runner = AdoptRunner()
    c.mp.setattr(triage_batch_cmd, "make_checkout", lambda path: checkout)
    c.mp.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    c.mp.setattr(batch_adopt, "rename_branch", FakeRename(checkout))
    c.writes.append(
        lambda: [*runner.adopted, *runner.messages, *runner.dispatched, *checkout.published]
    )


def _replacing(live: Path, c: Ctx) -> None:
    dispatch_state(live, judgements=JUDGEMENTS.replace("runner: fake", "runner: herdr"))
    doc = yaml.safe_load((live / "judgements.yaml").read_text())
    doc["batches"][0]["events"] = [{"kind": "dispatch", "at": "2026-09-26T00:00:00Z",
                                    "runner": "herdr", "handle": "p1",
                                    "branch": "feat/original"}]  # fmt: skip
    (live / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    _gh(c)
    checkout = FakeCheckout(c.tmp / "clone2")
    checkout.path.mkdir()
    subprocess.run(["git", "init", "-q", str(checkout.path)], check=True)
    c.mp.setattr(triage_batch_cmd, "make_checkout", lambda path: checkout)
    op = FakeOperation()

    class Runner:
        def replacement_pending(self, item: Any, pane: Any) -> None:
            return None

        def replacement_session(self, request: Any) -> FakeOperation:
            return op

    c.mp.setattr(triage_batch_cmd, "load_runner", lambda name: Runner())
    c.writes.append(lambda: [x for x in op.calls if x != "inspect"])


def _queues(live: Path, c: Ctx) -> None:
    queue_state(live, [{"repo": REPO, "base": "b" * 40, "events": [HALT, BLOCKED]}])
    path = live / "judgements.yaml"  # a blocked release needs schema 17
    path.write_text(path.read_text().replace("schema: 13", "schema: 17", 1))


@dataclass(frozen=True)
class Case:
    args: tuple[str, ...]
    setup: Callable[[Path, Ctx], None]
    exit: int
    plan: str
    local: bool = False
    """The command writes judgements.yaml whatever its options (`batch create` and `edit`:
    their `--yes` asks only for the claims); every other dry run leaves it byte for byte."""


CASES: dict[str, Case] = {
    "batch create": Case(
        ("batch", "create", "f-new", "--title", "t", "--issue", "super-fr#420", "--wave", "1"),
        _lifecycle,
        0,
        "claim super-fr#420 for f-new",
        local=True,
    ),
    "batch edit": Case(
        ("batch", "edit", "lifecycle", "--wave", "1"),
        _lifecycle,
        0,
        "claim super-fr#577 for lifecycle",
        local=True,
    ),
    "batch cancel": Case(("batch", "cancel", "b1"), _drive, 0, "cancel batch b1"),
    "batch dispatch": Case(("batch", "dispatch", "b2"), _drive, 0, "dispatch batch b2 as"),
    "batch replace": Case(
        ("batch", "replace", "lifecycle", "--model", "new", "--reason", "cost"),
        _replacing,
        0,
        "replace batch lifecycle: claude/claude-opus-5-5 → claude/new",
    ),
    "batch adopt": Case(
        ("batch", "adopt", "lifecycle", "--tab", TAB, "--branch", OLD),
        _adopting,
        0,
        f"rename tab {TAB}",
    ),
    "batch merge": Case(("batch", "merge"), _drive, 0, "queue-build derio-net/super-fr"),
    "batch drive": Case(("batch", "drive", "--once"), _drive, 0, "dispatch b2: wave 1"),
    "claim sync": Case(("claim", "sync"), _drive, 0, "claim super-fr#2 for b2"),
    "claim take": Case(
        ("claim", "take", "super-fr#2", "--batch", "b2"),
        _claimed,
        0,
        "take super-fr#2 from s-22222222",
    ),
    "claim release": Case(
        ("claim", "release", "super-fr#1"), _claimed, 0, "release this scope's claim on super-fr#1"
    ),
    "scope retire": Case(
        ("scope", "retire", OTHER), _claimed, 0, "release super-fr#2 (batch theirs) from s-22222222"
    ),
    "clean-labels": Case(
        ("clean-labels",), _stale, 0, "would remove fr:claimed and fr:in-progress from super-fr#3"
    ),
    "queue retry": Case(
        ("queue", "retry", REPO),
        _queues,
        0,
        "retry derio-net/super-fr's merge queue (held: GH013 push refused)",
    ),
    "queue release": Case(
        ("queue", "release", REPO, "--retry"),
        _queues,
        0,
        "lift derio-net/super-fr's blocked release 9.6.0",
    ),
    "lease take": Case(("lease", "take"), _drive, 2, "`fr triage lease take --yes` takes it for"),
    "drive failures --file": Case(
        ("drive", "failures", "--file"), _failures, 0, "nothing written: add --yes to file"
    ),
}


@pytest.mark.parametrize("name", list(CASES))
def test_the_dry_run_in_a_copy_prints_the_plan_and_writes_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Any, name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    case = CASES[name]
    c = Ctx(tmp_path, monkeypatch, world)
    monkeypatch.setattr(gitseam, "push_ref_cas", _never)
    ws = tmp_path / "live"
    subprocess.run(["git", "init", "-q", str(ws)], check=True)
    live = ws / "state"
    live.mkdir()
    case.setup(live, c)
    (live / "scope-durable.yaml").write_text(f"state_repo: {REPO}\n")
    shutil.copytree(ws, tmp_path / "copy", symlinks=True)
    copy = tmp_path / "copy" / "state"
    judged = (copy / "judgements.yaml").read_bytes()
    extra = ("--checkout", str(tmp_path / "clone2")) if name == "batch replace" else ()

    result = CliRunner().invoke(
        app, ["triage", *case.args, *extra, "--repo", REPO, "--dir", str(copy)]
    )

    flat = " ".join(result.output.split())
    assert REFUSED not in flat, result.output
    assert result.exit_code == case.exit, result.output
    assert case.plan in flat, result.output
    assert [w for seen in c.writes for w in seen()] == [], result.output
    assert runner.dispatched == [], result.output  # no runner session started
    assert ((copy / "judgements.yaml").read_bytes() == judged) is not case.local, result.output
