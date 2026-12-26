"""The lens reviews of the landing reads (spec 2026-12-batch-landing-evidence R4-R7): what a
landing holds of another feature's edited fragment, what a failed read says, and that no report
carries a secret, a host file or a changing text. Every repo here is a local sandbox with a bare
origin; nothing reaches a network."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.gh import GhError
from fr.placement.pushlog import PushLog, PushLogReadError
from fr.run.model import RunState, StepRecord, dump_run_state
from fr.triage.baseline import Unknown, find_baseline
from fr.triage.batch_drive_types import GateLedger
from fr.triage.gitseam import Checkout
from fr.triage.ledger import read_into
from fr.triage.model import load_judgements
from fr.triage.pr_gates import gate_actions

from tests.unit.landing_support import (
    LandingDriver,
    SandboxForge,
    facts_of,
    merged_after,
    merged_pr,
)
from tests.unit.placement_product import Product, _home, quiet, stealthy
from tests.unit.settings_repo import git
from tests.unit.test_triage_landing_gates import (
    LABELS,
    LATER,
    RAN,
    ROUTES,
    Landed,
    _clones,
    _entry,
    _held,
    _passes,
    _quiet_landed,
    _repo_commit,
    _repo_landed,
)
from tests.unit.test_triage_landing_routes import MERGED, _judgements, _read
from tests.unit.test_triage_ledger_baseline import OTHER_WALK
from tests.unit.test_triage_ledger_quiet import BRANCH, SPEC, quiet_feature

__all__ = ["_clones", "_home", "quiet", "stealthy"]


def _plan(route: str, landed: Landed, tmp_path: Path) -> tuple[Any, list[Any]]:
    """What one pass of *route* reads of PR #9 (rows or an unknown), and what it plans."""
    pr = merged_pr(9, BRANCH, landed.merged_at)
    driver = LandingDriver(landed.checkout, landed.forge, tmp_path)
    read = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)
    assert read is not None, driver.reported
    owner = "b1" if route == "batch" else ""
    return read, gate_actions(owner, "t/t", read_into(GateLedger(9, LABELS), read), (), set())


# --- l-security-r1: every version of a fragment the landing reaches -------------------------


WALKED = {"row": "r-live", "op": "set-status", "base": 0, "status": "walked", "notes": "n",
          "why": "w", "walk": OTHER_WALK}  # fmt: skip


def _dropped(doc: dict[str, Any]) -> None:
    doc["amendments"] = []


def _reworded(doc: dict[str, Any]) -> None:
    doc["amendments"][0]["walk"] = {**OTHER_WALK, "evidence": "it spun, said again"}


@ROUTES
@pytest.mark.parametrize("edit", [_dropped, _reworded], ids=["dropped", "reworded"])
def test_a_walk_another_feature_recorded_before_the_landing_counts_nothing_once_edited(
    route: str, edit: Any, quiet: Product, tmp_path: Path
) -> None:
    """Feature b merged with a walk of a's row in its own fragment, then that fragment was
    edited, before a's PR landed: the fold reads b as it merged, so the walk is a's evidence
    from before the landing all the same."""

    def b_walks_it_then_edits() -> None:
        quiet.feature("b")
        frag = quiet.feature_root("b") / KIND_DIRS["acceptance-fragment"] / "b.yaml"
        frag.parent.mkdir(parents=True, exist_ok=True)
        doc = {"schema_version": 1, "feature": "b", "repo": "t/t", "rows": [],
               "amendments": [WALKED]}  # fmt: skip
        frag.write_text(yaml.safe_dump(doc, sort_keys=False))
        quiet.fr_commit("b", "chore(fr): b walks a's row")
        quiet.merge("b")
        edit(doc)
        frag.write_text(yaml.safe_dump(doc, sort_keys=False))
        quiet.fr_commit("b", "chore(fr): b's fragment edited")

    landed = _quiet_landed(quiet, walk=False, outcome=None, before=b_walks_it_then_edits)
    landed.outcome(RAN)

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == [], (actions, read.rows)
    assert [r.walked for r in read.rows] == [False], read.rows


# --- l-security-r2: no credential in a report -------------------------------------------------


def test_a_tracking_remote_on_no_forge_is_named_without_its_credentials() -> None:
    from fr.triage.wave_driver_landing import _no_forge

    with pytest.raises(PushLogReadError) as caught:
        _no_forge("https://bob:s3cret@git.example.com/track.git")()

    assert "s3cret" not in str(caught.value) and "git.example.com" in str(caught.value)


# --- l-security-r3: the landing cursor's spec stays below the specs ----------------------------


@ROUTES
def test_a_landing_cursor_whose_spec_is_outside_the_specs_is_unreadable(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Under `repo` the landing's cursor may differ from the tip's; its spec is checked too."""

    def outside(repo: Path) -> None:
        steps = {"brainstorm": StepRecord(state="done", emitted={"spec": "/etc/hosts"})}
        state = RunState(run="r1", workflow="fr-goal@1", branch=BRANCH,
                         started="2026-10-01T00:00:00Z", cursor="deliver", steps=steps)  # fmt: skip
        (repo / KIND_DIRS["run"] / "r1.yaml").write_text(dump_run_state(state))

    landed = _repo_landed(tmp_path / "repo", "squash", walk=False, outcome=None, extra=outside)
    steps = {"brainstorm": StepRecord(state="done", emitted={"spec": SPEC})}
    state = RunState(run="r1", workflow="fr-goal@1", branch=BRANCH,
                     started="2026-10-01T00:00:00Z", cursor="deliver", steps=steps)  # fmt: skip
    (landed.root / KIND_DIRS["run"] / "r1.yaml").write_text(dump_run_state(state))
    _repo_commit(landed.root, "chore: the cursor names its spec again")
    landed.walk(LATER)
    landed.outcome(RAN)

    read, actions = _plan(route, landed, tmp_path)

    assert isinstance(read, Unknown) and "outside" in read.why, read
    assert all(a.kind == "gate-held" for a in actions) and actions, actions


# --- l-errors-r1: stealth's origin, never the product's log ----------------------------------


def test_under_stealth_an_unreadable_origin_reads_no_log_and_keeps_nothing(
    stealthy: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import stealth

    checkout = quiet_feature(stealthy)
    tracking = checkout.view().repo
    pr = merged_pr(9, BRANCH, merged_after(tracking, "refs/remotes/origin/main"))
    forge = SandboxForge(tracking, "refs/remotes/origin/main", {9: MERGED})
    driver = LandingDriver(checkout, forge, tmp_path)
    monkeypatch.setattr(stealth, "origin_url", lambda root: None)

    got = driver._landing(facts_of(pr), load_judgements(_judgements(tmp_path)), checkout, pr)

    assert isinstance(got, Unknown) and "origin cannot be read" in got.why, got
    assert forge.asked("branch_moves") == [] and driver._found_baselines == {}


# --- l-errors-r2: unreadable at the landing is held with the way out ---------------------------


def _cursor(product: Product, **steps: str) -> Path:
    """a's run cursor with the given steps' emitted paths (`spec`, `plan`) replaced."""
    path = product.feature_root("a") / KIND_DIRS["run"] / "r1.yaml"
    doc = yaml.safe_load(path.read_text())
    for step, rel in steps.items():
        doc["steps"]["brainstorm" if step == "spec" else "plan"]["emitted"][step] = rel
    path.write_text(yaml.safe_dump(doc))
    return path


def _drop_workflow(product: Product) -> None:
    path = _cursor(product)
    doc = yaml.safe_load(path.read_text())
    del doc["workflow"]
    path.write_text(yaml.safe_dump(doc))


def _journal(product: Product, data: bytes) -> None:
    from fr.journal.model import journal_path

    path = journal_path(product.feature_root("a"), "spec", "s")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _spec_gate(product: Product) -> None:
    spec = product.feature_root("a") / SPEC
    spec.write_text(spec.read_text() + "gate: nonsense\n")


def _fragment(product: Product) -> None:
    (frag,) = (product.feature_root("a") / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    frag.write_text("rows: [ {id: r-live\n")


LANDED_UNREADABLE = {
    "cursor-malformed": _drop_workflow,
    "cursor-spec-outside": lambda p: _cursor(p, spec="/etc/hosts"),
    "plan-outside": lambda p: _cursor(p, plan="/etc"),
    "spec-malformed": _spec_gate,
    "journal-malformed": lambda p: _journal(
        p, b"# s\n\n<!-- fr:journal kind=nonsense -->\n### x\n"
    ),
    "journal-not-utf8": lambda p: _journal(p, b"# s\n\n\xff\xfe not text\n"),
    "fragment-malformed": _fragment,
}


@ROUTES
@pytest.mark.parametrize("kind", sorted(LANDED_UNREADABLE))
def test_whatever_the_landing_holds_that_cannot_be_read_holds_each_gate_with_the_way_out(
    route: str, kind: str, quiet: Product, tmp_path: Path
) -> None:
    """l-errors-r2, l-errors-r5: the landing commit never changes, so a file it holds that
    cannot be read is reported per gate, as the PR landed it, with the walker and the pass by
    hand; never as the default branch's rows. (Ops that cannot be read there stop only the ops
    gate: `test_ops_unreadable_at_the_landing_stop_only_the_ops_gate_and_say_so_alike`.)"""
    landed = _quiet_landed(quiet, walk=False, outcome=None,
                           before=lambda: LANDED_UNREADABLE[kind](quiet))  # fmt: skip

    read, actions = _plan(route, landed, tmp_path)

    assert isinstance(read, Unknown), read
    (held,) = actions
    assert held.kind == "gate-held" and "as PR #9 landed them" in held.detail, held
    assert "default branch" not in held.detail
    assert "fr tester gate" in held.detail and "fr gate pass --pr 9 --gate tester" in held.detail


# --- l-errors-r3: a git that could not answer says so ------------------------------------------


@pytest.mark.parametrize(
    ("answer", "said"),
    [(None, "did not finish within 30s"), (128, "fatal: bad object")],
    ids=["unavailable", "exit-128"],
)
def test_a_git_that_cannot_answer_is_said_so_never_a_missing_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: int | None, said: str
) -> None:
    """l-errors-r3, l-tests-r10: git that could not run, and git that ran and failed."""
    import subprocess

    from fr import git as frgit
    from fr.git import GitUnavailableError
    from fr.triage.baseline import LandedPr

    from tests.unit.test_triage_baseline import _land, _repo_product

    repo = _repo_product(tmp_path)
    merge = _land(repo, "merge")
    checkout = Checkout(repo)

    def stalled(*a: Any, **k: Any) -> Any:
        if answer is None:
            raise GitUnavailableError("git did not finish within 30s")
        return subprocess.CompletedProcess(a, answer, "", "fatal: bad object\n")

    monkeypatch.setattr(frgit, "git_answer", stalled)
    pr = LandedPr("t/t", 9, BRANCH, "h" * 40, merge, "2026-12-20T10:00:00Z")
    got = find_baseline(checkout, checkout.view(), pr, kept=None, log=lambda: PushLog([]))

    assert isinstance(got, Unknown) and got.record is None, got
    assert "git could not check" in got.why and said in got.why, got
    assert "not in the clone" not in got.why and "not on" not in got.why


# --- l-errors-r4: one report per stable cause --------------------------------------------------


def test_a_forge_error_whose_text_changes_is_reported_once(quiet: Product, tmp_path: Path) -> None:
    from fr.triage.batch_drive_types import Action

    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    actions: list[Action] = []
    for request in ("A1", "B2"):
        error = GhError(f"HTTP 403: rate limit exceeded (request {request})")
        driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: error}),
                               tmp_path)  # fmt: skip
        got = driver._landing(facts_of(pr), load_judgements(_judgements(tmp_path)), checkout, pr)
        assert isinstance(got, Unknown) and request in got.why, got  # the full text is said
        actions += gate_actions("", "t/t", read_into(GateLedger(9, LABELS), got), (), set())

    keys = {(a.pr, a.gate, a.key or a.detail) for a in actions}
    assert len(actions) == 2 and len(keys) == 1, actions


class _FailingLog(SandboxForge):
    """A forge whose push log fails, each time with another text."""

    def __init__(self, *a: Any, text: str) -> None:
        super().__init__(*a)
        self.text = text

    def branch_moves(self, repo: str, branch: str) -> Any:
        text = self.text if self.text.startswith("HTTP") else f"HTTP 502: bad gateway ({self.text})"
        raise GhError(text)


def test_a_push_log_failure_whose_text_changes_has_one_cause(
    quiet: Product, tmp_path: Path
) -> None:
    """l-tests-r5: the push log's failure keys on its kind, never its changing text."""
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    got = []
    for text in ("A1", "B2"):
        forge = _FailingLog(quiet.root, "origin/fr", {9: MERGED}, text=text)
        driver = LandingDriver(checkout, forge, tmp_path)
        got.append(
            driver._landing(facts_of(pr), load_judgements(_judgements(tmp_path)), checkout, pr)
        )

    assert all(isinstance(u, Unknown) and u.record is None for u in got), got
    assert got[0].why != got[1].why and got[0].cause == got[1].cause != "", got


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [("HTTP 403: rate limit exceeded (request A1)", "HTTP 403: rate limit exceeded (request B2)",
      True),
     ("HTTP 502: bad gateway", "HTTP 403: Resource not accessible by personal access token",
      False)],
    ids=["same-kind", "another-kind"],
)  # fmt: skip
def test_a_forge_failure_keys_on_its_kind_never_its_words(
    first: str, second: str, same: bool, quiet: Product, tmp_path: Path
) -> None:
    """l-errors-r6: a lasting failure after a passing one is a new cause, reported again."""
    checkout = quiet_feature(quiet)
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    causes = []
    for text in (first, second):
        for forge in (SandboxForge(quiet.root, "origin/fr", {9: GhError(text)}),
                      _FailingLog(quiet.root, "origin/fr", {9: MERGED}, text=text)):  # fmt: skip
            got = LandingDriver(checkout, forge, tmp_path)._landing(
                facts_of(pr), load_judgements(_judgements(tmp_path)), checkout, pr
            )
            assert isinstance(got, Unknown) and got.cause, got
            causes.append(got.cause)

    assert (causes[:2] == causes[2:]) is same, causes


def test_the_once_only_key_is_the_text_itself_when_no_cause_is_named() -> None:
    got = Unknown("the merge time is not known")
    (action,) = gate_actions("", "t/t", read_into(GateLedger(9, LABELS), got), (), set())
    assert action.key == "the merge time is not known"


# --- lens l-tests ------------------------------------------------------------------------------


@ROUTES
def test_a_landing_read_that_failed_once_is_read_again(
    route: str, quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r1: a passing failure is never remembered as the PR's answer."""
    from fr.triage import ledger
    from fr.triage.baseline import LandingReadError

    landed = _quiet_landed(quiet, walk=False, outcome=None)
    real, calls = ledger.landed_evidence, []

    def once(*a: Any, **k: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise LandingReadError("Too many open files")
        return real(*a, **k)

    monkeypatch.setattr(ledger, "landed_evidence", once)
    pr = merged_pr(9, BRANCH, landed.merged_at)
    driver = LandingDriver(landed.checkout, landed.forge, tmp_path)
    facts, judgements = facts_of(pr), load_judgements(_judgements(tmp_path))

    first = _read(route, driver, facts, judgements, pr)
    driver._push_logs, driver._found_baselines = {}, {}  # a new pass
    second = _read(route, driver, facts, judgements, pr)

    assert isinstance(first, Unknown) and "Too many open files" in first.why, first
    assert not isinstance(second, Unknown) and second is not None, second


def test_two_landings_at_the_same_tips_are_two_reads(
    quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r11: the landing's commit is part of the memo's key."""
    from fr.triage import wave_driver_snapshot
    from fr.triage.ledger import LedgerRead
    from fr.triage.wave_driver_snapshot import SnapshotMixin

    from tests.unit.test_triage_exit_gates_drive import landed_at

    checkout = quiet_feature(quiet)
    landings = iter([landed_at("1" * 40, BRANCH), landed_at("2" * 40, BRANCH)])
    asked: list[Any] = []

    def rows(*a: Any, baseline: Any, **k: Any) -> LedgerRead:
        asked.append(baseline.commit)
        return LedgerRead((), run_gate="none", run_gate_inherited=False)

    monkeypatch.setattr(wave_driver_snapshot, "gated_rows_at", rows)
    driver = LandingDriver(checkout, SandboxForge(quiet.root, "origin/fr", {9: MERGED}), tmp_path)
    driver._landing = lambda *a, **k: next(landings)  # type: ignore[method-assign]
    pr = merged_pr(9, BRANCH, merged_after(quiet.root, "origin/fr"))
    for _ in range(2):
        SnapshotMixin._gated_rows(driver, facts_of(pr), None, pr, BRANCH, "b1")  # type: ignore[arg-type]

    assert asked == ["1" * 40, "2" * 40]


def _online(product: Product, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stealth's tracking repository on a forge host, and the product's own `.fr/` read: the
    sandbox has no configuration branch. Done after every push, which needs the local origin."""
    from fr.config import space

    real = space.config_space

    class _Here:
        ref = None

        def __init__(self, root: Path) -> None:
            self._real = real(root)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._real, name)

    monkeypatch.setattr(space, "config_space", _Here)
    tracking = Checkout(product.root).view().repo
    git(tracking, "remote", "set-url", "origin", "https://ghe.example.com/o/track.git")


@ROUTES
@pytest.mark.parametrize("after", [False, True], ids=["brought", "after"])
def test_under_stealth_evidence_from_before_the_landing_holds_and_after_it_passes(
    route: str, after: bool, stealthy: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r9: R7 under stealth, whose report names the walker alone."""
    landed = _quiet_landed(stealthy, walk=True, outcome=RAN)
    if after:
        landed.walk(LATER)
        landed.outcome(_entry("test-plan-step-1-2"))
    _online(stealthy, monkeypatch)

    read, actions = _plan(route, landed, tmp_path)

    if after:
        assert _passes(actions) == ["tester"], (actions, read)
        return
    assert [(r.walked, r.left_out) for r in read.rows] == [(False, True)], read
    (held,) = actions
    assert held.kind == "gate-held" and "fr tester gate" in held.detail, held


@ROUTES
def test_under_stealth_a_landing_that_cannot_be_read_names_the_walker_alone(
    route: str, stealthy: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r9: `fr gate pass` is refused under stealth, so the report never names it."""
    from fr.journal.model import journal_path

    def broken() -> None:
        path = journal_path(stealthy.feature_root("a"), "spec", "s")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# s\n\n<!-- fr:journal kind=nonsense -->\n### x\n")

    landed = _quiet_landed(stealthy, walk=True, outcome=None, before=broken)
    _online(stealthy, monkeypatch)

    read, actions = _plan(route, landed, tmp_path)

    assert isinstance(read, Unknown) and read.by_hand is False, read
    (held,) = actions
    assert "as PR #9 landed them" in held.detail and "fr gate pass --pr" not in held.detail, held


def test_the_walks_of_a_landing_are_read_once_and_never_changed(
    quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-security-r4: what a commit holds never changes, so its fragment history is read once
    in a process, whatever reads it."""
    from fr.placement.view import PlacementView
    from fr.triage.baseline import landed_evidence

    from tests.unit.test_triage_ledger_baseline import _landed_now

    checkout = quiet_feature(quiet)
    baseline = _landed_now(quiet, checkout)
    real, reads = PlacementView.fragment_versions, []

    def counted(self: Any) -> Any:
        reads.append(self.ref)
        return real(self)

    monkeypatch.setattr(PlacementView, "fragment_versions", counted)
    got = [landed_evidence(checkout, checkout.view(), baseline, branch=BRANCH, spec=SPEC,
                           plan=None) for _ in range(2)]  # fmt: skip

    assert reads.count(baseline.commit) == 1, reads
    assert got[0].walks == got[1].walks and all(
        isinstance(w, frozenset) for w in got[1].walks.values()
    )


def test_two_landings_of_one_repository_hold_their_own_walks(quiet: Product) -> None:
    """l-tests-r15: the walks kept per landing are its own; a later PR of the same repository
    is never judged by an earlier landing's."""
    from fr.triage.baseline import landed_evidence

    from tests.unit.test_triage_landing_gates import WALK, _fetch, _push
    from tests.unit.test_triage_ledger_baseline import _landed_now

    checkout = quiet_feature(quiet)
    first = _landed_now(quiet, checkout)
    (frag,) = (quiet.feature_root("a") / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    doc = yaml.safe_load(frag.read_text())
    doc["rows"][0] |= {"status": "walked", "walks": [WALK]}
    frag.write_text(yaml.safe_dump(doc, sort_keys=False))
    _push(quiet)
    _fetch(quiet)
    second = _landed_now(quiet, checkout)
    assert first.commit != second.commit
    got = [landed_evidence(checkout, checkout.view(), b, branch=BRANCH, spec=SPEC, plan=None)
           for b in (first, second)]  # fmt: skip

    assert not got[0].every_walk and len(got[1].every_walk) == 1, got


@ROUTES
def test_under_repo_a_spec_broken_at_the_tip_is_the_default_branchs(
    route: str, tmp_path: Path
) -> None:
    """l-tests-r16: under `repo` the run is read at the tip, where a repair helps: a file
    broken there is the default branch's, never the landing's."""
    landed = _repo_landed(tmp_path / "repo", "squash", walk=False, outcome=None)
    spec = landed.root / SPEC
    spec.write_text(
        spec.read_text().replace("## Verification\n", "## Verification\n\ngate: nonsense\n")
    )
    _repo_commit(landed.root, "docs: a broken spec")
    pr = merged_pr(9, BRANCH, landed.merged_at)
    driver = LandingDriver(landed.checkout, landed.forge, tmp_path)

    read = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)

    assert read is None and "default branch" in driver.reported[0], (read, driver.reported)
