"""The wave driver judges a merged PR's gates by the commit it landed with, on both routes (spec
2026-12-batch-landing-evidence R5, R6, R8): a batch's PR and one outside every batch. An unknown
landing holds every gate with its walker; a found one is what the rows are read at, and is kept
in `judgements.yaml` with `--yes`."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.ghclient import HeadChange
from fr.triage import wave_driver_snapshot
from fr.triage.baseline import Baseline, Unknown
from fr.triage.batch_drive_types import GatedRow
from fr.triage.ledger import LedgerRead
from fr.triage.model import BaselineRecord, load_judgements
from fr.triage.wave_driver_landing import LandingMixin

from tests.unit.test_triage_batch_drive_cmd import REPO, _drive, _lines
from tests.unit.test_triage_drive_loose import LOOSE, WALKED, _loose, lworld_fixture
from tests.unit.test_triage_exit_gates_drive import (
    ISSUE,
    GatedWorld,
    _gated,
    gworld_fixture,
    landed_at,
)

__all__ = ["gworld_fixture", "lworld_fixture"]

WHY = "the push log does not reach back to the merge"


def _unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(LandingMixin, "_landing", lambda *a, **k: Unknown(WHY))


def _route(name: str, world: GatedWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> int:
    """A merged PR holding `gate:tester` whose rows read walked, on route *name*; its number."""
    if name == "batch":
        _gated(world, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
        return 101
    _loose(world, tmp_path, monkeypatch, WALKED)
    return LOOSE


@pytest.mark.parametrize("route", ["batch", "loose"])
@pytest.mark.parametrize("yes", [False, True])
def test_an_unknown_landing_labels_nothing_passes_nothing_and_says_so_once(
    route: str, yes: bool, tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    pr = _route(route, lworld, tmp_path, monkeypatch)
    _unknown(monkeypatch)

    code, out = _drive(tmp_path, "--once", *(["--yes"] if yes else []))

    assert code == 0, out
    assert _lines(out, "awaiting-live") == [] and _lines(out, "gate-pass") == []
    assert not [c for c in lworld.calls if c.startswith("pr labels") or "awaiting-live" in c]
    (held,) = _lines(out, "gate-held")
    assert f"PR #{pr}: gate:tester not passed" in held and WHY in held
    assert "fr tester gate --run" in held and f"fr gate pass --pr {pr} --gate tester" in held
    assert out.count(WHY) == 1, out


@pytest.mark.parametrize("route", ["batch", "loose"])
def test_a_known_landing_is_what_the_rows_are_read_at(
    route: str, tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import triage_drive_loose

    _route(route, lworld, tmp_path, monkeypatch)
    landing = landed_at("2" * 40)
    monkeypatch.setattr(LandingMixin, "_landing", lambda *a, **k: landing)
    asked: list[Any] = []

    def _rows(checkout: Any, ref: str, branch: str, **kw: Any) -> LedgerRead:
        asked.append(kw.get("baseline"))
        return LedgerRead((), run_gate="none", run_gate_inherited=False)

    module = wave_driver_snapshot if route == "batch" else triage_drive_loose
    monkeypatch.setattr(module, "gated_rows_at", _rows)

    code, out = _drive(tmp_path, "--once")

    assert code == 0, out
    assert asked == [landing]


def _found(monkeypatch: pytest.MonkeyPatch) -> None:
    """`_landing` that finds each PR's landing, as the real one remembers it."""

    def landing(self: Any, facts: Any, judgements: Any, checkout: Any, pr: Any) -> Baseline:
        record = landed_at().record.model_copy(update={"pr": pr.number})
        self._found_baselines[pr.repo, pr.number] = record
        return Baseline(record)

    monkeypatch.setattr(LandingMixin, "_landing", landing)


@pytest.mark.parametrize("route", ["batch", "loose"])
def test_with_yes_the_landing_found_is_kept_and_a_plan_keeps_nothing(
    route: str, tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    pr = _route(route, lworld, tmp_path, monkeypatch)
    _found(monkeypatch)

    code, out = _drive(tmp_path, "--once")
    assert code == 0, out
    assert load_judgements(tmp_path / "judgements.yaml").baselines == []

    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    (kept,) = load_judgements(tmp_path / "judgements.yaml").baselines
    assert (kept.repo, kept.pr, kept.commit) == (REPO, pr, landed_at().commit)


# --- the push log, once per repository in a pass ------------------------------------------


class _Driver(LandingMixin):
    """The driver surface `LandingMixin` reads."""

    def __init__(self, target: Path | None = None) -> None:
        self._push_logs, self._found_baselines, self._unread = {}, {}, {}
        self.target = target or Path(".")
        self.asked: list[tuple[str, str]] = []
        self.saved: list[Any] = []
        self.ports = SimpleNamespace(
            make_client=lambda url: self,
            save_baselines=lambda path, records, read: self.saved.append(records),
        )

    def client(self, facts: Any, repo: str) -> Any:
        return self

    def branch_moves(self, repo: str, branch: str) -> Iterator[HeadChange]:
        self.asked.append((repo, branch))
        yield HeadChange("2026-12-20T10:00:00Z", "0" * 40, "a" * 40, False)


def test_a_repositorys_push_log_is_read_once_for_all_its_prs() -> None:
    driver = _Driver()
    view = SimpleNamespace(placement="quiet", ref="refs/remotes/origin/fr", repo=Path("."))

    one = driver._push_log(None, REPO, view)  # type: ignore[arg-type]
    two = driver._push_log(None, REPO, view)  # type: ignore[arg-type]
    one.at("2026-12-20T11:00:00Z", "a" * 40)
    two.at("2026-12-20T12:00:00Z", "a" * 40)

    assert one is two and driver.asked == [(REPO, "fr")]


# --- what is kept, and when a record goes ---------------------------------------------------


def _record(pr: int, repo: str = REPO) -> BaselineRecord:
    return landed_at().record.model_copy(update={"pr": pr, "repo": repo})


def _gated_pr(pr: int, labels: list[str], repo: str = REPO) -> Any:
    return SimpleNamespace(repo=repo, number=pr, labels=labels)


def test_a_record_goes_once_its_pr_holds_no_gate_and_stays_while_its_repo_was_not_read() -> None:
    driver = _Driver()
    other = "example-org/other"
    facts = SimpleNamespace(
        skipped=[], warnings=[], gated_unread=[SimpleNamespace(repo=other)],
        gated_prs=[_gated_pr(1, ["gate:tester"]), _gated_pr(2, ["gate:tester-passed"])],
    )  # fmt: skip
    kept = [_record(1), _record(2), _record(3, other)]
    driver._found_baselines[REPO, 4] = _record(4)  # a PR the facts no longer hold gated

    driver._keep_baselines(facts, SimpleNamespace(baselines=kept))  # type: ignore[arg-type]

    (saved,) = driver.saved
    assert [(r.repo, r.pr) for r in saved] == [(REPO, 1), (other, 3)]


def test_nothing_is_written_when_nothing_changed() -> None:
    driver = _Driver()
    facts = SimpleNamespace(skipped=[], warnings=[], gated_unread=[],
                            gated_prs=[_gated_pr(1, ["gate:tester"])])  # fmt: skip

    driver._keep_baselines(facts, SimpleNamespace(baselines=[_record(1)]))  # type: ignore[arg-type]

    assert driver.saved == []


def test_the_boards_phrase_for_a_held_gate_holds_for_both_causes() -> None:
    from fr.triage.kanban import _ACTION_PHRASES

    phrase = _ACTION_PHRASES["gate-held"]
    assert "walked" not in phrase and "fr gate pass" in phrase


# --- review p1-r11, p1-r13: what the held report says ---------------------------------------


def _held(**over: Any) -> list[str]:
    from fr.triage.batch_drive_types import GateLedger
    from fr.triage.pr_gates import gate_actions

    over = {"labels": frozenset({"gate:tester"}), **over}
    ledger = GateLedger(pr=9, unknown=WHY, **over)
    return [a.detail for a in gate_actions("", REPO, ledger, (), set())]


def _commands(line: str) -> list[str]:
    import re

    return re.findall(r"`(fr [^`]*)`", line)


def test_the_held_reports_pass_command_takes_only_options_fr_gate_pass_has() -> None:
    import re

    from fr.cli import app
    from typer.testing import CliRunner

    (line,) = _held()
    walker, passing = _commands(line)
    assert walker == "fr tester gate --run <id>"
    assert '--notes "<what you walked>"' in passing and "--run" not in passing
    helped = CliRunner().invoke(app, ["gate", "pass", "--help"], env={"COLUMNS": "200"}).output
    assert set(re.findall(r"--[a-z][a-z-]*", passing)) <= set(re.findall(r"--[a-z][a-z-]*", helped))


def test_with_several_runs_the_commands_name_the_run_to_choose() -> None:
    (line,) = _held(unknown_runs=("r1", "r2"))
    walker, passing = _commands(line)
    assert walker == "fr tester gate --run <r1 or r2>"
    assert "--run <r1 or r2>" in passing


def test_under_stealth_the_walker_alone_is_named() -> None:
    (line,) = _held(by_hand=False)
    assert _commands(line) == ["fr tester gate --run <id>"] and "gate pass" not in line


def test_a_mistyped_gate_label_is_reported_while_the_landing_is_unknown() -> None:
    lines = _held(labels=frozenset({"gate:Devops"}))
    assert any("gate:Devops is not a gate instance" in x for x in lines), lines
