"""The driver's one failure boundary and the one dependency gate (spec
2026-12-batch-prerequisite-ancestry R6, R9-R11, R14, R15; Phase 2 review).

Every test here runs the real `WaveDriver` (`make_driver`) or the real command over real
throwaway clones: a prerequisite whose repository has no usable clone, or a start git cannot
read, holds that batch alone and never ends the pass; the idle restart leaves out only the
session whose start lacks a recorded landing; and hand dispatch and adopt ask the same rule
the pass does (`ops-post`, partial and unread typed obligations).
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.commands import triage_batch_cmd
from fr.gh import GhError
from fr.ghclient import UnsupportedForgeOperation
from fr.isolation.requires import Landing, record
from fr.triage import prerequisites
from fr.triage.batch_drive import drive_pass
from fr.triage.batch_drive_types import Action
from fr.triage.gitseam import Checkout
from fr.triage.model import Batch, Facts, Issue, Judgements, PullRequest
from fr.triage.prerequisites import (
    adopt_proof,
    dependency_gate,
)
from fr.triage.views import drive_snapshot

from tests.unit.test_triage_batch_drive_restart import RestartingRunner
from tests.unit.test_triage_prerequisites import (
    OTHER,
    REPO,
    Forge,
    batch,
    facts,
    git,
    merged,
    origin,
)
from tests.unit.test_triage_prerequisites import _hermetic as _hermetic  # an autouse fixture
from tests.unit.triage_driver_helpers import make_driver


def _judgements(*batches: Batch) -> Judgements:
    return Judgements.model_validate(
        {
            "schema": 21,
            "tiers": [{"n": 1, "title": "Now"}],
            "issues": {k: {"tier": 1} for b in batches for k in b.ids},
            "batches": [b.model_dump(mode="json", exclude_defaults=True) for b in batches],
        }
    )


def _open(world_: Facts, repo: str, n: int) -> None:
    world_.issues.append(
        Issue(
            repo=repo,
            number=n,
            title=f"i{n}",
            state="open",
            author_association="OWNER",
            url=f"https://github.com/{repo}/issues/{n}",
        )
    )


def _driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: Any, clones: dict, known: Any = None
) -> Any:
    """The real driver of the org scope, `--checkout` naming *clones*; a clone is the repo
    *known* (default: *clones*) names it, and the working directory is no clone at all."""
    names = {p: r for r, p in (clones if known is None else known).items()}

    class Named(Checkout):
        def origin_repo(self) -> str | None:
            return names.get(self.path)

    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: forge)
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda p: Named(p or tmp_path / "cwd"))
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return make_driver(
        triage_batch_cmd._scope(None, "example-org"), state, named=None,
        checkouts={r.lower(): p for r, p in clones.items()}, max_inflight=4, yes=True,
        scope_args=["--org", "example-org"],
    )  # fmt: skip


def _pass(driver: Any, world_: Facts, batches: list[Batch]) -> dict[str, tuple[str, str]]:
    """One pass's plan, with the proofs the driver reads for it."""
    snap = drive_snapshot(world_, _judgements(*batches))
    chosen = [b for b in batches if snap.stages.get(b.id) == "proposed"]
    proofs = driver._proofs(
        world_, batches, chosen, snap.stages, snap.dep_labels, snap.dep_lifecycle
    )
    plan = drive_pass(replace(snap, proofs=proofs, proofs_read=True))
    return {a.batch: (a.kind, a.detail) for a in plan.actions}


@pytest.mark.parametrize("clone", ["none", "refused"])
def test_a_prerequisite_whose_repo_has_no_usable_clone_holds_its_dependent_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clone: str
) -> None:
    """p2a-r1: no `--checkout` for the prerequisite's repo (the working directory is another
    repository's clone, never read as it), or one the command refuses: the dependent is held
    with the way on, and an unrelated batch still starts in the same pass."""
    o = origin(tmp_path)
    forge = Forge()
    forge.merged(OTHER, 1, "f" * 40)
    clones: dict[str, Path] = {REPO: o.clone}
    if clone == "refused":  # a path the command refuses: not a clone of the repo
        clones[OTHER] = tmp_path / "not-a-clone"
    driver = _driver(tmp_path, monkeypatch, forge, clones, known={REPO: o.clone})
    world_ = facts((OTHER, 1, "pre"), open_=(2, 3))
    batches = [
        merged("pre", 1, repo="other"),
        batch("dep", 2, after=["pre"], wave=1),
        batch("free", 3, wave=1),
    ]
    acts = _pass(driver, world_, batches)
    assert acts["free"][0] == "dispatch"
    kind, detail = acts["dep"]
    assert kind == "held"
    assert f"--checkout {OTHER}=<path>" in detail and "fr triage batch waive dep" in detail


def test_a_start_git_cannot_read_holds_its_batch_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2a-r3: an `OSError` from the start's read (a workspace with mode 000) is a
    `start-unread` hold for that batch; the pass goes on."""
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    forge = Forge()
    forge.merged(REPO, 1, landing)

    def denied(root: Path, branch: str, **_: Any) -> Any:
        raise PermissionError(13, "Permission denied", str(tmp_path / "ws"))

    monkeypatch.setattr(prerequisites, "start_of", denied)
    driver = _driver(tmp_path, monkeypatch, forge, {REPO: o.clone})
    world_ = facts((REPO, 1, "pre"), open_=(2, 3))
    batches = [merged("pre", 1), batch("dep", 2, after=["pre"], wave=1), batch("free", 3, wave=1)]
    acts = _pass(driver, world_, batches)
    assert acts["free"][0] == "dispatch"
    kind, detail = acts["dep"]
    assert kind == "held" and "(start-unread)" in detail and "Permission denied" in detail


def test_the_idle_restart_leaves_out_the_stale_session_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2a-r6, p2b-r3: through `_restart_sessions`, the session whose start lacks a recorded
    landing is excluded; a live batch of a repository the driver has no clone of is no reason
    to stop the restart (it can carry no record this driver wrote), and nothing raises."""
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/batch-stale", "main")
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    record(o.clone, "feat/batch-stale", [Landing(landing, "pre")])
    git(o.clone, "branch", "feat/batch-fine", "origin/main")
    record(o.clone, "feat/batch-fine", [Landing(landing, "pre")])
    runner = RestartingRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    driver = _driver(tmp_path, monkeypatch, Forge(), {REPO: o.clone})
    driver._restart = {"herdr": object()}
    world_ = facts((REPO, 1, "pre"), open_=(2, 4))
    _open(world_, OTHER, 5)
    batches = [
        merged("pre", 1),
        merged("stale", 2),
        merged("fine", 4),
        merged("far", 5, repo="other"),
    ]
    judged = _judgements(*batches)
    data = {**judged.model_dump(mode="json", by_alias=True, exclude_defaults=True), "schema": 21}
    (tmp_path / "state" / "judgements.yaml").write_text(json.dumps(data))
    driver._restart_sessions(world_, drive_snapshot(world_, judged))
    assert runner.restarts and "stale" in runner.restarts[0], (driver.warned, runner.calls)
    assert not {"fine", "far"} & set(runner.restarts[0])
    assert [k for k in driver.warned if k.startswith("restart-requires\0")] == [
        next(k for k in driver.warned if k.startswith("restart-requires\0stale\0"))
    ]


# ---------------------------------------------------------------- the one gate, by hand


def test_adopt_asks_the_rule_the_pass_asks(tmp_path: Path) -> None:
    """p2a-r2: `adopt_proof` holds an `ops-post` prerequisite before any read of a clone."""
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    forge = Forge()
    forge.merged(REPO, 10, landing)
    f = facts((REPO, 10, "pre"), open_=(2,))
    pr: PullRequest = f.prs[0]
    f = f.model_copy(update={"prs": [pr.model_copy(update={"labels": ["gate:ops-post"]})]})
    batches = [merged("pre", 10), batch("dep", 2, after=["pre"])]
    proof = adopt_proof(batches[1], batches, f, Checkout(o.clone), REPO, forge, at=None, scope=())
    assert proof is not None and proof.gate is not None
    assert proof.gate[0] == "waiting" and "post-merge ops" in (proof.reason or "")


def test_adopt_reads_an_unsupported_comment_list_as_unread(tmp_path: Path) -> None:
    """p2-r1: `adopt_proof` on a forge that cannot list comments refuses with the plain
    reason and the way out; it never raises."""
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    forge = Forge()
    forge.merged(REPO, 10, landing)

    def unsupported(repo: str, number: int) -> Any:
        raise UnsupportedForgeOperation("list_issue_comments", "gitlab")

    forge.list_issue_comments = unsupported  # type: ignore[method-assign]
    f = facts((REPO, 10, "pre"), open_=(2,))
    batches = [merged("pre", 10), batch("dep", 2, after=["pre"])]
    proof = adopt_proof(batches[1], batches, f, Checkout(o.clone), REPO, forge, at=None, scope=())
    assert proof is not None and proof.gate is not None and proof.gate[0] == "waiting"
    assert "cannot list a PR's comments" in (proof.reason or "")


def test_the_gate_reason_is_clean_where_it_is_made() -> None:
    """p2-r4: a malformed gate label's control characters never reach the gate's reason."""
    pre, dep = merged("pre", 1), batch("dep", 2, after=["pre"])
    label = "gate:Ops-Post@\x1b[31m\u202e"
    gate = dependency_gate(dep, {"pre": pre, "dep": dep}, {"pre": "merged"},
                           {"pre": (label,)}, {"pre": ""})  # fmt: skip
    assert gate is not None and gate[0] == "waiting" and "Ops-Post" in gate[1]
    assert "\x1b" not in gate[1] and "\u202e" not in gate[1]


# ------------------------------------------------------ the reissued review (p2-r11, p2-r17)


def test_a_forge_answer_that_is_not_json_holds_its_dependent_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r11: a merged PR's view that raises `ValueError` (JSON the forge garbled) holds the
    dependent; the pass goes on and starts an unrelated batch."""
    o = origin(tmp_path)
    forge = Forge()
    forge.merged(REPO, 1, "f" * 40)
    forge.error = ValueError("Expecting value: line 1 column 1 (char 0)")
    driver = _driver(tmp_path, monkeypatch, forge, {REPO: o.clone})
    world_ = facts((REPO, 1, "pre"), open_=(2, 3))
    batches = [merged("pre", 1), batch("dep", 2, after=["pre"], wave=1), batch("free", 3, wave=1)]
    acts = _pass(driver, world_, batches)
    assert acts["free"][0] == "dispatch" and acts["dep"][0] == "held"
    assert "(landing-unread)" in acts["dep"][1]
    # p2-r23: the waive it prints carries the driver's own options
    assert (
        "fr triage batch waive dep --after pre --reason '<why>' --org example-org`"
        in acts["dep"][1]
    )


def test_a_failed_merged_pr_read_is_asked_once_per_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r17: three dependents of one PR whose view fails: one view in the pass; the next
    pass asks again."""
    o = origin(tmp_path)
    forge = Forge()
    forge.merged(REPO, 1, "f" * 40)
    forge.error = GhError("HTTP 404: Not Found")
    driver = _driver(tmp_path, monkeypatch, forge, {REPO: o.clone})
    world_ = facts((REPO, 1, "pre"), open_=(2, 3, 4))
    batches = [merged("pre", 1), *(batch(f"d{n}", n, after=["pre"], wave=1) for n in (2, 3, 4))]
    _pass(driver, world_, batches)
    assert forge.calls == [(REPO, 1)]
    _pass(driver, world_, batches)
    assert forge.calls == [(REPO, 1), (REPO, 1)]


def _cross(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, landed: bool) -> tuple[Any, Any]:
    """`dep` (demo) after `pre` (other), the driver given both clones: its real dispatch, the
    runner it launches through, and the landing (None: the forge names no PR of `pre`)."""
    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_triage_batch_dispatch import FakeRunner

    o, other = origin(tmp_path), origin(tmp_path, "other")
    _, landing = other.land("feat/batch-pre")
    forge = FakeGhClient()
    if landed:
        forge.add_pr(OTHER, 1, state="MERGED", merge_commit=landing, head_ref="feat/batch-pre")
    for repo, n in ((OTHER, 1), (REPO, 2)):
        forge.add_issue(repo, n)
    runner = FakeRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    driver = _driver(tmp_path, monkeypatch, forge, {REPO: o.clone, OTHER: other.clone})
    world_ = facts((OTHER, 1, "pre"), open_=(2,))
    launch = {"runner": "fake", "harness": "claude", "model": "claude-opus-5-5"}
    batches = [merged("pre", 1, repo="other"), batch("dep", 2, after=["pre"], wave=1,
                                                     launch=launch)]  # fmt: skip
    data = _judgements(*batches).model_dump(mode="json", by_alias=True, exclude_defaults=True)
    (tmp_path / "state" / "judgements.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    driver._label_seen, driver._unstarted, driver._planned = set(), set(), {"dep"}  # a pass's
    monkeypatch.setattr(driver, "_slot_hold", lambda judgements: None)  # both limits have room
    return driver._act(Action("dispatch", "dep", ""), world_), runner


def test_the_drivers_dispatch_proves_a_cross_repository_dependent_in_its_own_clones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r13, l-tests-r6: the real dispatch reads the other repository's landing in the
    driver's clone of it, and its own start in its own, and launches."""
    (line, did), runner = _cross(tmp_path, monkeypatch, landed=True)
    assert did and line.startswith("dispatched to fake as "), line
    assert [i.id for i in runner.dispatched] == [f"{REPO}/run/batch-dep"]


def test_a_hold_at_the_drivers_dispatch_prints_the_drivers_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r6: a hold the dispatch finds carries the driver's own scope in the commands
    it prints, not the facts' with `--dir`."""
    (line, did), runner = _cross(tmp_path, monkeypatch, landed=False)
    assert not did and runner.dispatched == [], line
    assert "fr triage batch waive dep --after pre --reason '<why>' --org example-org`" in line


def test_a_cloud_dependents_start_is_never_read_so_a_stale_local_branch_holds_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r7, R3: `dep` runs on `claude-cloud`; the driver's clone has a local
    `feat/batch-dep` cut before the landing, which is no start of the cloud session's. The
    pass proves the landing on origin's default branch alone and plans the dispatch, and the
    driver launches it."""
    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_triage_batch_dispatch import FakeRunner

    o = origin(tmp_path)
    before = git(o.clone, "rev-parse", "HEAD")
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    git(o.clone, "branch", "feat/batch-dep", before)  # stale, and not the session's start
    forge = FakeGhClient()
    forge.add_pr(REPO, 1, state="MERGED", merge_commit=landing, head_ref="feat/batch-pre")
    forge.add_issue(REPO, 2)
    runner = FakeRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    driver = _driver(tmp_path, monkeypatch, forge, {REPO: o.clone})
    world_ = facts((REPO, 1, "pre"), open_=(2,))
    launch = {"runner": "claude-cloud", "harness": "claude", "model": "claude-opus-5-5"}
    batches = [merged("pre", 1), batch("dep", 2, after=["pre"], wave=1, launch=launch)]
    data = _judgements(*batches).model_dump(mode="json", by_alias=True, exclude_defaults=True)
    (tmp_path / "state" / "judgements.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    assert _pass(driver, world_, batches)["dep"][0] == "dispatch"
    driver._label_seen, driver._unstarted, driver._planned = set(), set(), {"dep"}  # a pass's
    monkeypatch.setattr(driver, "_slot_hold", lambda judgements: None)  # both limits have room
    line, did = driver._act(Action("dispatch", "dep", ""), world_)
    assert did and [i.id for i in runner.dispatched] == [f"{REPO}/run/batch-dep"], line
