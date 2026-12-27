"""The wave driver judges a merged PR's gates by the commit it landed with, on both routes (spec
2026-12-batch-landing-evidence R5, R6, R8): a batch's PR and one outside every batch. An unknown
landing holds every gate with its walker; a found one is what the rows are read at, and is kept
in `judgements.yaml` with `--yes`."""

from __future__ import annotations

import re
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
from fr.triage.wave_driver_landing import LandingMixin, _merged_at
from fr.verification.labels import parse_gate_pass

from tests.unit.landing_support import facts_of
from tests.unit.placement_product import Product, _home, stealthy
from tests.unit.test_triage_batch_drive_cmd import REPO, _drive, _lines
from tests.unit.test_triage_drive_loose import LOOSE, WALKED, _loose, lworld_fixture
from tests.unit.test_triage_exit_gates_drive import (
    ISSUE,
    GatedWorld,
    _gated,
    gworld_fixture,
    landed_at,
)

__all__ = ["_home", "gworld_fixture", "lworld_fixture", "stealthy"]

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
        return Baseline(record, pr.head_ref)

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


def _gated_pr(
    pr: int, labels: list[str], repo: str = REPO, counted: list[str] | None = None
) -> Any:
    from tests.unit.landing_support import merged_pr

    got = merged_pr(pr, f"feat/{pr}", "2026-12-20T10:00:00Z", repo=repo, labels=labels)
    return got.model_copy(update={"passes_counted": counted})


def test_a_record_goes_once_its_pr_holds_no_gate_and_stays_while_its_repo_was_not_read() -> None:
    driver = _Driver()
    other = "example-org/other"
    facts = facts_of(
        _gated_pr(1, ["gate:tester"]),
        _gated_pr(2, ["gate:tester-passed"], counted=["gate:tester-passed"]),
        unread=(other,),
    )
    kept = [_record(1), _record(2), _record(3, other)]
    driver._found_baselines[REPO, 4] = _record(4)  # a PR the facts no longer hold gated

    driver._keep_baselines(facts, SimpleNamespace(baselines=kept))  # type: ignore[arg-type]

    (saved,) = driver.saved
    assert [(r.repo, r.pr) for r in saved] == [(REPO, 1), (other, 3)]


@pytest.mark.parametrize("counted", [[], None], ids=["swapped-by-hand", "not-counted-yet"])
def test_a_pr_whose_pass_label_does_not_count_keeps_its_landing(counted: list[str] | None) -> None:
    """only-operator-approves R8: its gate still holds, so the driver judges it by the same
    landing on every pass, with the merge time its pass-labelled copy holds."""
    driver = _Driver()
    swapped = _gated_pr(2, ["gate:tester-passed"], counted=counted)
    facts = facts_of().model_copy(update={"passed_prs": [swapped]})
    driver._found_baselines[REPO, 2] = _record(2)

    driver._keep_baselines(facts, SimpleNamespace(baselines=[]))  # type: ignore[arg-type]

    assert [[r.pr for r in saved] for saved in driver.saved] == [[2]]
    assert _merged_at(facts, swapped.model_copy(update={"merged_at": None})) == swapped.merged_at


def test_nothing_is_written_when_nothing_changed() -> None:
    driver = _Driver()
    facts = facts_of(_gated_pr(1, ["gate:tester"]))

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
    assert _commands(line) == ["fr tester gate --run <id>"] and "gate pass --pr" not in line
    # l-docs-accuracy-r8: the walker records the walk; only a person can change the label
    assert "walk it with" in line and "walk and pass" not in line
    assert "write access to the target changes `gate:tester` to `gate:tester-passed`" in line
    # only-operator-approves R7: the label alone would pass nothing, so the comment is named too
    (marker,) = re.findall(r"comments `([^`]+)` on the PR", line)
    read = parse_gate_pass(marker)
    assert read is not None and read.gate == "tester"


@pytest.mark.parametrize("by_hand", [True, False], ids=["quiet", "stealth"])
def test_an_ops_gate_of_an_unknown_landing_names_a_walker_for_each_kind_of_run(
    by_hand: bool,
) -> None:
    """l-security-r9: `fr ops gate` refuses a run with no plan, and which kind the run is
    cannot be told here; `fr tester gate` walks both, but under stealth neither walker serves
    a run with no plan."""
    ops, tester = _held(labels=frozenset({"gate:ops-post", "gate:tester"}), by_hand=by_hand)

    assert "`fr ops gate --run <id>` (a run with a plan" in ops, ops
    assert ("`fr ops apply <op> --run <id> --yes`" in ops) == by_hand, ops
    assert ("`fr tester gate --run <id>` (a run with a plan only)" in tester) != by_hand, tester


def test_a_mistyped_gate_label_is_reported_while_the_landing_is_unknown() -> None:
    lines = _held(labels=frozenset({"gate:Devops"}))
    assert any("gate:Devops is not a gate instance" in x for x in lines), lines


# --- lens l-tests: what a driver keeps across passes and repositories -----------------------


def _pass_driver(tmp_path: Path) -> Any:
    """A driver that runs passes in this process, as a looping `drive` does."""
    from fr.commands import triage_batch_cmd

    from tests.unit.triage_driver_helpers import make_driver

    return make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None, checkouts={REPO.lower(): None},
        max_inflight=4, yes=True, scope_args=["--repo", REPO, "--dir", str(tmp_path)],
    )  # fmt: skip


@pytest.mark.parametrize("route", ["batch", "loose"])
def test_each_pass_reads_its_push_logs_and_finds_its_landings_afresh(
    route: str, tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r2: a log that failed or lagged in one pass is read again in the next."""
    _route(route, lworld, tmp_path, monkeypatch)
    seen: list[tuple[int, object]] = []

    def landing(self: Any, facts: Any, judgements: Any, checkout: Any, pr: Any) -> Unknown:
        seen.append((len(self._found_baselines), self._push_logs.setdefault("log", object())))
        self._found_baselines[pr.repo, pr.number] = landed_at().record
        return Unknown(WHY)  # held: the next pass reads it again

    monkeypatch.setattr(LandingMixin, "_landing", landing)
    driver = _pass_driver(tmp_path)
    driver.run_pass()
    driver.run_pass()

    assert len({id(log) for _, log in seen}) == 2, seen
    assert sum(1 for found, _ in seen if found == 0) == 2, seen


@pytest.mark.parametrize("route", ["batch", "loose"])
def test_a_reason_whose_text_changes_is_reported_once_across_passes(
    route: str,
    tmp_path: Path,
    lworld: GatedWorld,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """l-tests-r4: through the report the pass makes, keyed on the stable cause."""
    _route(route, lworld, tmp_path, monkeypatch)
    texts = iter(["request A1", "request B2"])
    monkeypatch.setattr(
        LandingMixin, "_landing",
        lambda *a, **k: Unknown(f"HTTP 403 ({next(texts)})", cause="HTTP 403"),
    )  # fmt: skip
    driver = _pass_driver(tmp_path)
    driver.run_pass()
    driver.run_pass()

    seen = capsys.readouterr()
    assert (seen.out + seen.err).count("gate:tester not passed") == 1, seen.out


def test_a_lost_race_writing_the_landings_skips_the_pass() -> None:
    """l-tests-r7: another writer won; the loop skips this pass (`ForgeReadError`, code 2)."""
    from fr.triage.errors import TriageError
    from fr.triage.wave_driver_reach import ForgeReadError

    driver = _Driver()

    def lost(path: Any, records: Any, read: Any) -> None:
        raise TriageError("judgements.yaml changed under the write")

    driver.ports.save_baselines = lost
    driver._found_baselines[REPO, 1] = _record(1)

    with pytest.raises(ForgeReadError) as caught:
        driver._keep_baselines(
            facts_of(_gated_pr(1, ["gate:tester"])), SimpleNamespace(baselines=[])
        )  # type: ignore[arg-type]

    assert caught.value.code == 2


def test_two_repositories_read_two_push_logs() -> None:
    """l-tests-r8: one repository's PR is never judged by another's `fr` log."""
    driver = _Driver()
    view = SimpleNamespace(placement="quiet", ref="refs/remotes/origin/fr", repo=Path("."))

    one = driver._push_log(None, REPO, view)  # type: ignore[arg-type]
    two = driver._push_log(None, "example-org/other", view)  # type: ignore[arg-type]
    one.at("2026-12-20T11:00:00Z", "a" * 40)
    two.at("2026-12-20T11:00:00Z", "a" * 40)

    assert one is not two and driver.asked == [(REPO, "fr"), ("example-org/other", "fr")]


# --- l-errors-r12, l-docs-accuracy-r13, l-security-r8, l-tests-r17, l-tests-r18: refused writes


@pytest.mark.parametrize("route", ["batch", "loose"])
@pytest.mark.parametrize("checkout", [True, False], ids=["labels-off", "guard"])
def test_in_a_stealth_workspace_each_refused_write_is_said_once_and_ends_nothing(
    route: str, checkout: bool, stealthy: Product, tmp_path: Path, lworld: GatedWorld,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    """The real policy of a stealth workspace (`forge.labels: off`) when the driver is given its
    checkout, else the real forge guard: the awaiting-live label is refused, then the gate."""
    from fr.commands import triage_batch_cmd
    from fr.placement.forge_guard import guard

    _route(route, lworld, tmp_path, monkeypatch)
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: guard(lworld))
    monkeypatch.setattr(triage_batch_cmd, "_checkout_refusal", lambda path, repo: None)
    driver = _pass_driver(tmp_path)
    if checkout:
        driver.checkout_paths[REPO.lower()] = stealthy.root

    first, second = driver.run_pass(), driver.run_pass()

    seen = capsys.readouterr()
    out = seen.out + seen.err
    why = "forge.labels: off" if checkout else "placement stealth: refusing the forge write"
    (label,), (gate,) = _lines(out, "awaiting-live"), _lines(out, "gate-pass")
    assert "not labelled" in label and why in label, out
    assert "gate:tester not passed" in gate and why in gate, out
    assert not first[0] and not second[0], out
    # only the claim a batch owes is a failed write, reported for its member on each pass
    claims = _lines(out, "claim")
    assert len(claims) == (2 if route == "batch" else 0) and driver.failed_write == bool(claims)
    assert all("failed: " in c and why in c for c in claims), out
    assert not [c for c in lworld.calls if c.startswith(("pr labels", "pr comment", "issue lab"))]


@pytest.mark.parametrize("route", ["batch", "loose"])
def test_a_refusal_whose_reason_changes_is_said_again(
    route: str, tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    from fr.triage.wave_driver import WaveDriver

    _route(route, lworld, tmp_path, monkeypatch)
    now = ["forge.labels: off"]
    monkeypatch.setattr(WaveDriver, "forge_off", lambda *a: now[0])
    monkeypatch.setattr(WaveDriver, "ledger_off", lambda *a: now[0])
    driver = _pass_driver(tmp_path)
    for why in ("forge.labels: off", "forge.labels: off", "its forge policy is unknown"):
        now[0] = why
        driver.run_pass()

    out = capsys.readouterr().out
    assert len(_lines(out, "gate-pass")) == len(_lines(out, "awaiting-live")) == 2, out
    assert "its forge policy is unknown" in _lines(out, "gate-pass")[1], out
