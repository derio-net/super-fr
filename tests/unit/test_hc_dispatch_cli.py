"""`fr triage batch dispatch --to herdr-core --yes` end to end over a fake hc (spec
2026-12-herdr-core-runner R3, R5, R6, R12; review p1-r8).

The forge, the clone and the judgements are test_triage_batch_dispatch's fakes; the runner
is the REAL `HerdrCoreRunner`, and hc is the capture-backed `FakeHc` of test_hc_runner. So
`DispatchEvent.runner`/`handle` are what the real CLI wrote, and the status, message and
close reads go through the same runner the batch's event names.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.commands import triage_batch_cmd
from fr.triage.model import DispatchEvent, load_judgements
from fr_dispatch.testing import run_item
from fr_herdr import hc_runner as hcr
from fr_herdr.hc_runner import HerdrCoreRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_hc_runner import FakeHc, hc  # noqa: F401  (the `hc` fixture)
from tests.unit.test_triage_batch_dispatch import (  # noqa: F401  (fixtures and helpers)
    JUDGEMENTS,
    REPO,
    FakeCheckout,
    _dispatch,
    _isolate_models_config,
    _state,
    checkout,
    gh,
)


@pytest.fixture
def hc_runner(monkeypatch: pytest.MonkeyPatch, hc: FakeHc) -> HerdrCoreRunner:  # noqa: F811
    runner = HerdrCoreRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    monkeypatch.setattr(hcr.shutil, "which", lambda name: "/bin/hc")
    return runner


def test_the_cli_dispatches_to_herdr_core_and_writes_the_runner_and_handle(
    tmp_path: Path,
    gh: FakeGhClient,  # noqa: F811
    checkout: FakeCheckout,  # noqa: F811
    hc: FakeHc,  # noqa: F811
    hc_runner: HerdrCoreRunner,
) -> None:
    _state(tmp_path, judgements=JUDGEMENTS.replace("runner: fake", "runner: herdr-core"))
    hc.warmup = 2
    code, out = _dispatch(tmp_path, "lifecycle", "--to", "herdr-core", "--yes")
    assert code == 0, out
    (batch,) = [b for b in load_judgements(tmp_path / "judgements.yaml").batches]
    (event,) = [e for e in batch.events if isinstance(e, DispatchEvent)]
    assert event.runner == "herdr-core"
    (address,) = hc.created
    assert event.handle == address
    # the brief is the launch command's last argument, read from a file: one send, no brief
    assert len(hc.sent) == 1 and "fr-goal" not in hc.sent[0]
    assert "fr-goal" in hc.launches[0][-1]
    # the terminal carries the item the CLI built; status, message and close read it
    item = run_item(REPO, "batch-lifecycle")
    assert hc.terminals[address]["labels"]["fr_item"] == item.id
    assert hc_runner.session_statuses([item]) == {item.id: "working"}
    assert hc_runner.close(item) == "busy"
    hc.never_works = True  # the harness now reads idle (the fake's ready answer)
    hc_runner.message(item, "carry on")
    assert hc.send_args[-1][-2:] == ["--if", "idle"]
    assert hc_runner.close(item) == "closed"
    assert hc_runner.session_statuses([item]) == {item.id: "absent"}
