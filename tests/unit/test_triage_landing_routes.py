"""Both routes of the driver through the real landing reads (spec 2026-12-batch-landing-evidence
R5, R6, R8; review p1-r3, p1-r8, p1-r10, p1-r14): a batch's PR (`SnapshotMixin._gated_rows`) and
one outside every batch (`triage_drive_loose._read`), over sandbox repositories under quiet,
stealth and `repo`, with a forge whose push log is the sandbox's own."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.gh import GhError
from fr.triage.baseline import Unknown
from fr.triage.batch_drive_types import GatedRow, GateLedger, LooseLedger
from fr.triage.gitseam import Checkout
from fr.triage.ledger import LedgerRead
from fr.triage.model import load_judgements
from fr.triage.wave_driver_snapshot import SnapshotMixin

from tests.unit.landing_support import (
    LandingDriver,
    SandboxForge,
    facts_of,
    merged_after,
    merged_pr,
)
from tests.unit.placement_product import Product, _home, quiet, stealthy
from tests.unit.settings_repo import git
from tests.unit.test_triage_exit_gates_drive import ISSUE
from tests.unit.test_triage_ledger_quiet import BRANCH, quiet_feature

__all__ = ["_home", "quiet", "stealthy"]

MERGED = {"head_oid": "h" * 40, "merge_commit": "m" * 40, "head_repo": "t/t"}
LIVE = (GatedRow("r-live", "tester", walked=False, issues=(ISSUE,)),)


@pytest.fixture(autouse=True)
def _clones(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.commands import triage_batch_cmd

    monkeypatch.setattr(triage_batch_cmd, "_checkout_refusal", lambda path, repo: None)


def _judgements(tmp_path: Path) -> Path:
    path = tmp_path / "judgements.yaml"
    path.write_text("schema: 18\ntiers:\n  - {n: 1, title: Now}\n", encoding="utf-8")
    return path


def _read(route: str, driver: LandingDriver, facts: Any, judgements: Any, pr: Any) -> Any:
    """*pr* through route *route*: a batch's, whose branch is the batch's own, or the loose
    route, whose `LooseLedger` carries the gated copy's head branch."""
    if route == "batch":
        return SnapshotMixin._gated_rows(driver, facts, judgements, pr, BRANCH, "b1")  # type: ignore[arg-type]
    from fr.commands import triage_drive_loose

    loose = LooseLedger(pr.repo, pr.number, pr.head_ref, GateLedger(pr.number, frozenset()))
    return triage_drive_loose._read(driver, loose, {}, facts, judgements)  # type: ignore[arg-type]


ROUTES = pytest.mark.parametrize("route", ["batch", "loose"])


@ROUTES
def test_under_quiet_the_landing_is_found_kept_and_used_on_the_next_pass(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    forge = SandboxForge(quiet.root, "origin/fr", {9: MERGED})
    path, facts = _judgements(tmp_path), facts_of(pr)

    first = LandingDriver(checkout, forge, tmp_path)
    read = _read(route, first, facts, load_judgements(path), pr)
    first._keep_baselines(facts, load_judgements(path))

    assert isinstance(read, LedgerRead) and read.rows == LIVE, read
    (kept,) = load_judgements(path).baselines
    assert kept.commit == checkout.rev_parse("origin/fr") and kept.run == "r1"
    again = LandingDriver(checkout, forge, tmp_path)
    assert _read(route, again, facts, load_judgements(path), pr) == read
    assert len(forge.asked("branch_moves")) == 1  # the second pass read no log


@ROUTES
@pytest.mark.parametrize(
    ("view", "word"),
    [(GhError("HTTP 502"), "HTTP 502"), ({}, "no merged head")],
    ids=["failed", "empty"],
)
def test_a_pr_view_that_fails_or_names_nothing_is_a_reason_that_may_pass(
    route: str, view: Any, word: str, quiet: Product, tmp_path: Path
) -> None:
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: view}), tmp_path)

    got = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)

    assert isinstance(got, Unknown) and word in got.why and got.record is None, got
    assert driver._found_baselines == {} and driver._merged_prs == {}


def test_a_merged_head_is_asked_of_the_forge_once_in_a_process(
    quiet: Product, tmp_path: Path
) -> None:
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    forge = SandboxForge(quiet.root, "origin/fr", {9: MERGED})
    driver = LandingDriver(checkout, forge, tmp_path)
    judgements = load_judgements(_judgements(tmp_path))

    for _ in range(2):
        driver._push_logs, driver._found_baselines = {}, {}  # a new pass
        driver._landing(facts_of(pr), judgements, checkout, pr)

    assert len(forge.asked("pr_view")) == 1


@pytest.mark.parametrize("unread", ["gated-unread", "skipped", "warning", "this-pass"])
def test_a_landing_found_while_the_gated_list_was_unread_is_kept(
    unread: str, quiet: Product, tmp_path: Path
) -> None:
    """R5, l-tests-r6: every way a repository's gated PRs can go unread this pass keeps it."""
    from fr.triage.model import Skipped, Truncation

    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: MERGED}), tmp_path)
    path = _judgements(tmp_path)
    driver._landing(facts_of(pr), load_judgements(path), checkout, pr)
    facts = facts_of(unread=("t/t",) if unread == "gated-unread" else ())
    if unread == "skipped":
        facts = facts.model_copy(update={"skipped": [Skipped(repo="t/t", reason="r")]})
    if unread == "warning":
        warned = Truncation(source="gated-prs", target="t/t", limit=100)
        facts = facts.model_copy(update={"warnings": [warned]})
    if unread == "this-pass":
        driver._unread["t/t"] = "its gated PRs could not be read"

    driver._keep_baselines(facts, load_judgements(path))

    assert [b.pr for b in load_judgements(path).baselines] == [9]


@ROUTES
def test_under_stealth_the_tracking_repositorys_log_is_read_through_its_own_host(
    route: str, stealthy: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.config import space

    real = space.config_space

    class _Here:
        """The sandbox has no configuration branch: the exit reads the product's `.fr/`."""

        ref = None

        def __init__(self, root: Path) -> None:
            self._real = real(root)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._real, name)

    monkeypatch.setattr(space, "config_space", _Here)
    checkout = quiet_feature(stealthy)
    tracking = checkout.view().repo
    merged = merged_after(tracking, "refs/remotes/origin/main")
    git(tracking, "remote", "set-url", "origin", "https://ghe.example.com/o/track.git")
    forge = SandboxForge(tracking, "refs/remotes/origin/main", {9: MERGED})
    driver = LandingDriver(checkout, forge, tmp_path)
    pr = merged_pr(9, BRANCH, merged)

    read = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)

    assert isinstance(read, LedgerRead) and read.rows == LIVE, driver.reported
    assert driver.made == ["https://ghe.example.com/o/track"]
    assert forge.asked("branch_moves") == [("branch_moves", "o/track", "main")]


@ROUTES
def test_under_repo_the_merge_commit_is_the_landing_and_no_log_is_read(
    route: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_triage_baseline import _land, _repo_product

    repo = _repo_product(tmp_path)
    merge = _land(repo, "merge")
    forge = SandboxForge(
        repo, "origin/main", {9: {"head_oid": "h" * 40, "merge_commit": merge, "head_repo": "t/t"}}
    )
    driver = LandingDriver(Checkout(repo), forge, tmp_path)
    pr = merged_pr(9, BRANCH, "2026-12-20T10:00:00Z")

    read = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)

    assert isinstance(read, LedgerRead) and read.run == "r1", read
    assert forge.asked("branch_moves") == []


@ROUTES
def test_a_formerly_that_matches_two_features_reads_nothing_and_says_so(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    from tests.unit.clean_product import to_clean

    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    forge = SandboxForge(quiet.root, "origin/fr", {9: MERGED})
    driver = LandingDriver(checkout, forge, tmp_path)
    path = _judgements(tmp_path)
    driver._landing(facts_of(pr), load_judgements(path), checkout, pr)
    driver._keep_baselines(facts_of(pr), load_judgements(path))
    to_clean(quiet)
    (one,) = quiet.space.root.rglob("feature.yaml")
    doc = yaml.safe_load(one.read_text())
    twin = one.parent.with_name(f"{one.parent.name}-twin") / "feature.yaml"
    twin.parent.mkdir()
    twin.write_text(yaml.safe_dump({**doc, "branch": "feat/twin", "heads": []}))
    git(quiet.wt, "add", "-A")
    git(quiet.wt, "commit", "-qm", "chore(fr): a twin")
    git(quiet.wt, "push", "-q", "origin", "HEAD:fr")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    again = LandingDriver(checkout, forge, tmp_path)
    got = _read(route, again, facts_of(pr), load_judgements(path), pr)

    assert isinstance(got, Unknown) and "cannot be told" in got.why, got  # held per gate
    assert again.reported == []


def test_under_stealth_a_failed_read_names_the_walker_alone(
    stealthy: Product, tmp_path: Path
) -> None:
    """Review p1-r20: a stealth target's forge takes no pass, also when the read failed."""
    checkout = quiet_feature(stealthy)
    tracking = checkout.view().repo
    pr = merged_pr(9, BRANCH, merged_after(tracking, "refs/remotes/origin/main"))
    forge = SandboxForge(tracking, "refs/remotes/origin/main", {9: GhError("HTTP 502")})

    got = LandingDriver(checkout, forge, tmp_path)._landing(
        facts_of(pr), load_judgements(_judgements(tmp_path)), checkout, pr
    )

    assert isinstance(got, Unknown) and "HTTP 502" in got.why and got.by_hand is False


# --- review p1-r21: the gate-labelled copy of a PR decides ------------------------------------


def test_a_gated_pr_also_filed_under_an_issue_keeps_its_landing(
    quiet: Product, tmp_path: Path
) -> None:
    """Collect files an issue's linked PR first, with no labels: the gated copy still holds."""
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    linked = pr.model_copy(update={"labels": None})
    facts = facts_of(pr, linked=(linked,))
    path = _judgements(tmp_path)
    driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: MERGED}), tmp_path)

    driver._landing(facts, load_judgements(path), checkout, linked)
    driver._keep_baselines(facts, load_judgements(path))
    (kept,) = load_judgements(path).baselines
    LandingDriver(checkout, driver.forge, tmp_path)._keep_baselines(facts, load_judgements(path))

    assert load_judgements(path).baselines == [kept]


@ROUTES
def test_the_merge_time_is_the_gated_copys_when_another_copy_lacks_it(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """A judgement's copy of a merged PR may carry no `mergedAt`; it is filed before the gated."""
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    facts = facts_of(pr, judged=(pr.model_copy(update={"merged_at": None, "labels": None}),))
    driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: MERGED}), tmp_path)
    first = facts.find_pr("t/t", 9)
    assert first is not None and first.merged_at is None

    read = _read(route, driver, facts, load_judgements(_judgements(tmp_path)), first)

    assert isinstance(read, LedgerRead) and read.rows == LIVE, read


# --- review p1-r24: the REST client's gated copy names no head branch -----------------------


@ROUTES
def test_a_gated_copy_with_no_head_branch_still_finds_the_landing(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """`list_merged_prs_by_label` under `forge.api: rest` answers `headRefName: ""`: the branch
    is `pr_view`'s."""
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    gated = pr.model_copy(update={"head_ref": ""})
    facts = facts_of(gated, linked=(pr.model_copy(update={"labels": None}),))
    forge = SandboxForge(quiet.root, "origin/fr", {9: {**MERGED, "head_ref": BRANCH}})
    driver = LandingDriver(checkout, forge, tmp_path)

    read = _read(route, driver, facts, load_judgements(_judgements(tmp_path)), gated)

    assert isinstance(read, LedgerRead) and read.rows == LIVE, (read, driver.reported)
    (found,) = driver._found_baselines.values()
    assert found.commit == checkout.rev_parse("origin/fr") and found.reason is None


@ROUTES
def test_no_head_branch_anywhere_is_a_reason_that_may_pass(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    checkout = quiet_feature(quiet)
    gated = merged_pr(9, "", merged_after(quiet.root, "origin/fr"))
    driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: MERGED}), tmp_path)

    got = _read(route, driver, facts_of(gated), load_judgements(_judgements(tmp_path)), gated)

    assert isinstance(got, Unknown) and got.record is None, got
    assert driver._found_baselines == {}


# --- a merged PR from a fork is never this repository's run ----------------------------------


@ROUTES
@pytest.mark.parametrize(
    ("head_repo", "word"),
    [("someone/super-fr", "fork someone/super-fr"), ("", "fork that is gone")],
    ids=["fork", "deleted-fork"],
)
def test_a_pr_from_another_repository_is_a_reason_that_may_pass(
    route: str, head_repo: str, word: str, quiet: Product, tmp_path: Path
) -> None:
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    view = {**MERGED, "head_ref": BRANCH, "head_repo": head_repo}
    forge = SandboxForge(quiet.root, "origin/fr", {9: view})
    driver = LandingDriver(checkout, forge, tmp_path)

    got = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)

    assert isinstance(got, Unknown) and f"PR #9 comes from the {word}" in got.why, got
    assert got.record is None and driver._found_baselines == {}
    assert forge.asked("branch_moves") == []


@ROUTES
def test_the_head_repository_is_compared_without_regard_to_case(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    view = {**MERGED, "head_ref": BRANCH, "head_repo": "T/T"}
    driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: view}), tmp_path)

    read = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)

    assert isinstance(read, LedgerRead) and read.rows == LIVE, read


def test_both_github_clients_name_the_head_repository_of_a_merged_pr_whose_branch_is_gone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Captured: PR 2078 merged and its branch was deleted (tests/fixtures/gh/README.md)."""
    import json

    from fr.real_ghclient import _head_repo

    from tests.unit.github_rest_support import FIXTURES

    gh = json.loads((FIXTURES.parent / "gh" / "pr-view-2078-head.json").read_text())
    rest = json.loads((FIXTURES / "repo_pulls_2078.json").read_text())

    assert gh["state"] == "MERGED" and _head_repo(gh) == "derio-net/super-fr"
    assert rest["merged_at"] and rest["head"]["repo"]["full_name"] == "derio-net/super-fr"


# --- review p1-r25: the second pass says what the first said ---------------------------------


@ROUTES
def test_two_passes_over_a_two_run_branch_say_the_same_gate_held_line(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    from fr.triage.batch_drive_types import GateLedger
    from fr.triage.ledger import read_into
    from fr.triage.pr_gates import gate_actions

    from tests.unit.test_triage_baseline import _second_run

    checkout = quiet_feature(quiet)
    _second_run(quiet, None)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    forge = SandboxForge(quiet.root, "origin/fr", {9: {**MERGED, "head_ref": BRANCH}})
    path, facts = _judgements(tmp_path), facts_of(pr)
    lines = []
    for _ in range(2):
        driver = LandingDriver(checkout, forge, tmp_path)
        got = _read(route, driver, facts, load_judgements(path), pr)
        driver._keep_baselines(facts, load_judgements(path))
        ledger = read_into(GateLedger(9, frozenset({"gate:tester"})), got)
        lines.append([a.detail for a in gate_actions("", "t/t", ledger, (), set())])

    assert len(load_judgements(path).baselines) == 1
    assert lines[0] == lines[1] and "--run <r1 or r2>" in lines[0][0], lines
