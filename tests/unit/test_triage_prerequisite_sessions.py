"""Sessions that continue keep their prerequisites (spec 2026-12-batch-prerequisite-ancestry R14,
R15).

`batch replace`, the driver's fresh start of a recovery session and its idle restart ask the
branch's record (`prerequisites.continuing`): a branch with no record passes each; one whose
start lacks a recorded landing is refused by the first two and left out of the third, said
once. `batch adopt` proves a batch with prerequisites before its first write and records the
landings on the batch's branch. Real throwaway repositories, fake forge and runners.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.commands import triage_batch_cmd as cmd
from fr.triage.batch_drive import Snapshot
from fr.triage.gitseam import Checkout
from fr.triage.model import Batch, DispatchEvent, Facts, Issue, PullRequest
from fr.triage.prerequisites import (
    StartProof,
    adopt_proof,
    continuing,
    ensure_start,
    record_landings,
)
from fr.triage.wave_driver_recovery import RecoveryMixin

from tests.unit.test_triage_batch_replace import FakeOperation, invoke
from tests.unit.test_triage_batch_replace import env as env  # the replace fixture
from tests.unit.test_triage_prerequisites import Forge, Origin, git, origin
from tests.unit.test_triage_prerequisites import _hermetic as _hermetic  # an autouse fixture

REPO = "derio-net/super-fr"


def _stale(o: Origin, branch: str) -> str:
    """*branch* made before a landing it records: the landing's sha."""
    git(o.clone, "branch", branch)
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    git(o.clone, "config", "--add", f"branch.{branch}.fr-requires", f"{landing} pre")
    return landing


# ------------------------------------------------------------------ continuing


def test_a_branch_with_no_record_continues(tmp_path: Path) -> None:
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/x")
    assert continuing(o.clone, "feat/x") is None


def test_a_branch_whose_start_lacks_a_recorded_landing_does_not(tmp_path: Path) -> None:
    o = origin(tmp_path)
    landing = _stale(o, "feat/x")
    why = continuing(o.clone, "feat/x")
    assert why is not None and why.startswith("prerequisite pre is not proven (stale-start)")
    assert landing in why and "To recover: 1." in why
    git(o.clone, "branch", "-f", "feat/x", "origin/main")  # holds it now
    assert continuing(o.clone, "feat/x") is None


def test_a_record_that_cannot_be_read_does_not_continue(tmp_path: Path) -> None:
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/x")
    git(o.clone, "config", "--add", "branch.feat/x.fr-requires", "nonsense")
    why = continuing(o.clone, "feat/x")
    assert why is not None and "cannot be read" in why


def _follow(why: str, after: str) -> None:
    """Run the command *why* prints in backticks right after *after*, as printed, in bash."""
    command = why.split(after, 1)[1].split("`")[1]
    subprocess.run(["bash", "-c", command], check=True, capture_output=True)


def test_a_malformed_record_value_prints_the_one_command_that_removes_it(tmp_path: Path) -> None:
    """l-errors-r6: rerunning never helps; the printed command removes that value alone."""
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/x")
    kept = f"{git(o.clone, 'rev-parse', 'feat/x')} pre"
    git(o.clone, "config", "--add", "branch.feat/x.fr-requires", kept)
    git(o.clone, "config", "--add", "branch.feat/x.fr-requires", "not a landing")
    why = continuing(o.clone, "feat/x")
    assert why is not None, why
    _follow(why, "remove it with ")
    assert _values(o, "feat/x") == [kept] and continuing(o.clone, "feat/x") is None


@pytest.mark.parametrize("value", ["abc123  pre", "abc123\tpre"])
def test_the_printed_command_removes_a_value_whose_spacing_it_keeps(
    tmp_path: Path, value: str
) -> None:
    """l-errors-r9: the command is printed as it is, so two spaces or a tab still match."""
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/x")
    git(o.clone, "config", "--add", "branch.feat/x.fr-requires", value)
    why = continuing(o.clone, "feat/x")
    assert why is not None, why
    _follow(why, "remove it with ")
    assert _values(o, "feat/x") == [] and continuing(o.clone, "feat/x") is None


def test_a_record_with_no_branch_or_workspace_says_how_to_go_on(tmp_path: Path) -> None:
    """l-errors-r6: fetched as printed, origin's branch is the start; a branch origin lacks
    too has a record no branch keeps, and the printed command clears it."""
    o = origin(tmp_path)
    git(o.dev, "push", "-q", "origin", "HEAD:refs/heads/feat/gone")  # not fetched here yet
    landing = git(o.dev, "rev-parse", "HEAD")
    for branch in ("feat/gone", "feat/never"):
        git(o.clone, "config", "--add", f"branch.{branch}.fr-requires", f"{landing} pre")
    why = continuing(o.clone, "feat/gone")
    assert why is not None and "no branch or workspace" in why, why
    _follow(why, "fetch it with ")
    assert continuing(o.clone, "feat/gone") is None
    why = continuing(o.clone, "feat/never")
    assert why is not None, why
    _follow(why, "remove the record with ")
    assert _values(o, "feat/never") == [] and continuing(o.clone, "feat/never") is None


def _values(o: Origin, branch: str) -> list[str]:
    res = subprocess.run(
        ["git", "-C", str(o.clone), "config", "--get-all", f"branch.{branch}.fr-requires"],
        capture_output=True,
        text=True,
    )
    return res.stdout.splitlines()


# ------------------------------------------------------------------ replace


@pytest.fixture
def stale_env(env: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The replace fixture, its clone a real one whose `feat/original` lacks a recorded landing."""
    from tests.unit.test_triage_batch_dispatch import FakeCheckout

    o = origin(tmp_path / "git")
    _stale(o, "feat/original")
    monkeypatch.setattr(cmd, "make_checkout", lambda p: FakeCheckout(o.clone))
    return env


def test_replace_refuses_a_session_whose_branch_lacks_a_recorded_landing(stale_env: Any) -> None:
    path = stale_env[0] / "judgements.yaml"
    before = path.read_bytes()
    result = invoke(stale_env, "--model", "new", "--reason", "cost", "--yes")
    assert result.exit_code == 2, result.output
    text = " ".join(result.output.split())
    assert "replacement refused: prerequisite pre is not proven (stale-start)" in text
    assert text.endswith("Then run the same command again.")  # a command: no pass comes (p2-r23)
    op: FakeOperation = stale_env[3]
    assert "execute" not in op.calls and path.read_bytes() == before


@pytest.mark.parametrize("value", ["abc123  pre", "abc123\tpre", "abc'123 pre", "abc\\123 pre"])
def test_the_command_replace_prints_removes_the_malformed_value(
    env: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """l-errors-r9: the line `batch replace` itself prints, run through bash as printed,
    removes the value, whatever its spacing, tab, quote or backslash."""
    from tests.unit.test_triage_batch_dispatch import FakeCheckout

    o = origin(tmp_path / "git")
    git(o.clone, "branch", "feat/original")
    git(o.clone, "config", "--add", "branch.feat/original.fr-requires", value)
    monkeypatch.setattr(cmd, "make_checkout", lambda p: FakeCheckout(o.clone))
    result = invoke(env, "--model", "new", "--reason", "cost", "--yes")
    assert result.exit_code == 2, result.output
    printed = result.output.split("remove it with `", 1)[1].split("`", 1)[0]
    subprocess.run(["bash", "-c", printed], check=True, capture_output=True)
    assert _values(o, "feat/original") == [], printed


def test_replace_of_a_branch_with_no_record_goes_ahead(
    env: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_triage_batch_dispatch import FakeCheckout

    o = origin(tmp_path / "git")
    git(o.clone, "branch", "feat/original")
    monkeypatch.setattr(cmd, "make_checkout", lambda p: FakeCheckout(o.clone))
    result = invoke(env, "--harness", "opencode", "--model", "openai/new", "--reason", "x", "--yes")
    assert result.exit_code == 0, result.output
    assert "execute" in env[3].calls


# ------------------------------------------------------------------ the driver


def _driver(o: Origin) -> Any:
    said: list[str] = []
    ports = SimpleNamespace(make_checkout=lambda path: Checkout(path))
    stub = SimpleNamespace(path_of=lambda repo: o.clone, ports=ports, said=said)
    stub._report_once = lambda key, line: said.append(line) if line not in said else None
    stub._continuing = lambda repo, branch: RecoveryMixin._continuing(stub, repo, branch)
    return stub


def _dispatched(bid: str, handle: str) -> Batch:
    event = DispatchEvent(
        kind="dispatch",
        at=datetime(2026, 12, 29, tzinfo=UTC),
        runner="herdr",
        handle=handle,
        branch=f"feat/batch-{bid}",
    )
    return Batch.model_validate(
        {
            "id": bid,
            "title": bid,
            "ids": [f"super-fr#{handle[-1]}"],
            "events": [event.model_dump(mode="json")],
        }
    )


def _snap(*batches: Batch) -> Snapshot:
    return Snapshot(
        batches=batches,
        stages={b.id: "dispatched" for b in batches},
        queue=(),
        live={},
        repos={b.id: REPO for b in batches},
        now=datetime(2026, 12, 30, tzinfo=UTC),
    )


def test_the_idle_restart_leaves_out_that_session_alone_and_says_so_once(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _stale(o, "feat/batch-held")
    git(o.clone, "branch", "feat/batch-free")  # no record: restarted as before
    driver = _driver(o)
    snap = _snap(_dispatched("held", "p1"), _dispatched("free", "p2"))
    assert RecoveryMixin._kept_sessions(driver, snap) == ["p1"]
    assert RecoveryMixin._kept_sessions(driver, snap) == ["p1"]  # the next pass, said once
    [line] = driver.said
    assert line.startswith("restart: the session of held is left out: prerequisite pre")


def test_the_fresh_start_of_a_recovery_session_is_refused_with_the_reason(tmp_path: Path) -> None:
    o = origin(tmp_path)
    _stale(o, "feat/batch-held")
    driver = _driver(o)
    line, did = RecoveryMixin._fresh_conflict(
        driver,
        None,
        "conflict",
        None,
        None,
        _dispatched("held", "p1"),
        REPO,  # type: ignore[arg-type]
        brief="b",
        name="herdr",
        launch=None,
        branch="feat/batch-held",  # type: ignore[arg-type]
    )
    assert not did and line.startswith("conflict; no fresh session: prerequisite pre")


def _here(monkeypatch: pytest.MonkeyPatch, cwd: Path) -> Any:
    """A driver given no `--checkout`, run in *cwd*: its clone is the working directory's."""
    monkeypatch.chdir(cwd)
    ports = SimpleNamespace(make_checkout=Checkout.at, is_refusal=lambda exc: False)
    return SimpleNamespace(path_of=lambda repo: None, ports=ports)


@pytest.fixture
def unreadable(tmp_path: Path) -> Any:
    """A clone whose git configuration git cannot read: not "no clone", a failure."""
    o = origin(tmp_path)
    config = o.clone / ".git" / "config"
    config.chmod(0)
    yield o
    config.chmod(0o644)


def test_a_working_directory_clone_git_cannot_read_is_a_reason_not_a_pass(
    unreadable: Origin, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r5: only "not a clone" or another origin means the driver dispatched nothing
    here; a clone git cannot read refuses the restart or fresh start, with git's words."""
    why = RecoveryMixin._continuing(_here(monkeypatch, unreadable.clone), REPO, "feat/x")
    assert why is not None and "Permission denied" in why, why


def test_a_working_directory_that_is_no_clone_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    assert RecoveryMixin._continuing(_here(monkeypatch, plain), REPO, "feat/x") is None


def test_a_working_directory_clone_with_no_origin_is_no_clone_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r8: a git repository with no `origin` remote is another repository's clone:
    the session continues, and the proof has no clone, so its hold names `--checkout`."""
    from fr.triage.prerequisites import NoCloneError
    from fr.triage.wave_driver_reads import ReadsMixin

    bare = tmp_path / "remoteless"
    subprocess.run(["git", "init", "-q", str(bare)], check=True)
    assert RecoveryMixin._continuing(_here(monkeypatch, bare), REPO, "feat/x") is None
    with pytest.raises(NoCloneError) as raised:
        ReadsMixin._proof_clone(_here(monkeypatch, bare), REPO)
    assert "--checkout" in str(raised.value)


def test_a_proofs_clone_git_cannot_read_holds_with_gits_words(
    unreadable: Origin, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r5: the proof's clone is not "no `--checkout`" when git cannot read it."""
    from fr.triage.gitseam import GitError
    from fr.triage.prerequisites import NoCloneError
    from fr.triage.wave_driver_reads import ReadsMixin

    with pytest.raises(GitError) as raised:
        ReadsMixin._proof_clone(_here(monkeypatch, unreadable.clone), REPO)
    assert not isinstance(raised.value, NoCloneError)
    assert "Permission denied" in str(raised.value)


def test_a_clone_the_driver_cannot_enter_keeps_the_session(tmp_path: Path) -> None:
    """l-tests-r9: its `--checkout` is no clone git can read: a reason, never a pass."""
    plain = tmp_path / "plain"
    plain.mkdir()
    ports = SimpleNamespace(make_checkout=lambda path: Checkout(path))
    driver = SimpleNamespace(path_of=lambda repo: plain, ports=ports)
    why = RecoveryMixin._continuing(driver, REPO, "feat/x")
    assert why is not None and why.startswith(f"{REPO}'s clone cannot be read: "), why


def test_a_branch_moved_between_the_proof_and_the_record_is_held(tmp_path: Path) -> None:
    """l-tests-r9, R13: the start is read back after the record is written; a branch that
    lost the landing meanwhile holds the batch, and nothing launches."""
    from fr.isolation.requires import Landing, Start
    from fr.triage.prerequisites import PrerequisiteHoldError

    o = origin(tmp_path)
    before = git(o.clone, "rev-parse", "HEAD")
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    tip = git(o.clone, "rev-parse", "origin/main")
    git(o.clone, "branch", "feat/batch-dep", tip)  # the start the proof read holds it
    proof = StartProof("dep", "feat/batch-dep", True, landings=(Landing(landing, "pre"),),
                       default=tip, start=Start(tip, "local", "feat/batch-dep"))  # fmt: skip
    git(o.clone, "branch", "-f", "feat/batch-dep", before)  # moved before the record
    with pytest.raises(PrerequisiteHoldError) as held:
        ensure_start(proof, Checkout(o.clone))
    assert "stale-start" in str(held.value) and landing in str(held.value)


# ------------------------------------------------------------------ adopt


def _facts() -> Facts:
    pr = PullRequest(
        repo=REPO,
        number=10,
        title="pre",
        state="MERGED",
        is_draft=False,
        url=f"https://github.com/{REPO}/pull/10",
        head_ref="feat/batch-pre",
        head_oid="0" * 40,
        author="operator",
        cross_repo=False,
        created_at="2026-12-29T11:00:00Z",
    )
    issues = [
        Issue(
            repo=REPO,
            number=n,
            title=f"i{n}",
            state=s,
            author_association="OWNER",
            url=f"https://github.com/{REPO}/issues/{n}",
        )
        for n, s in ((1, "closed"), (2, "open"))
    ]
    return Facts(
        viewer="operator",
        schema=22,
        scope="derio-net--super-fr",
        kind="repo",
        collected_at="2026-12-30T09:00:00+00:00",
        repos=[REPO],
        issues=issues,
        prs=[pr],
        config={},
    )


def _batches() -> list[Batch]:
    pre = Batch.model_validate(
        {
            "id": "pre",
            "title": "pre",
            "ids": ["super-fr#1"],
            "events": [
                {
                    "kind": "dispatch",
                    "at": "2026-12-29T10:00:00Z",
                    "runner": "herdr",
                    "handle": "h",
                    "branch": "feat/batch-pre",
                }
            ],
        }
    )
    return [
        pre,
        Batch.model_validate(
            {"id": "dep", "title": "dep", "ids": ["super-fr#2"], "after": ["pre"]}
        ),
    ]


def _adopt(o: Origin, landing: str, at: Path | None) -> StartProof | None:
    forge = Forge()
    forge.merged(REPO, 10, landing)
    batches = _batches()
    clone = Checkout(o.clone)
    return adopt_proof(batches[1], batches, _facts(), clone, REPO, forge, at=at, scope=())


def _record(o: Origin, branch: str) -> str:
    import subprocess

    res = subprocess.run(
        ["git", "-C", str(o.clone), "config", "--get-all", f"branch.{branch}.fr-requires"],
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


@pytest.mark.parametrize("branch", ["feat/batch-dep", "feat/hand-started"])
def test_adopting_a_session_whose_worktree_lacks_the_landing_is_refused_before_any_write(
    tmp_path: Path, branch: str
) -> None:
    o = origin(tmp_path)
    worktree = tmp_path / "wt"
    git(o.clone, "worktree", "add", "-q", "-b", branch, str(worktree))
    _, landing = o.land("feat/batch-pre")
    proof = _adopt(o, landing, worktree)
    assert proof is not None and proof.hold is not None and proof.hold.kind == "stale-start"
    assert str(worktree) in proof.hold.found and _record(o, "feat/batch-dep") == ""


def test_adopting_a_session_on_another_branch_records_on_the_batch_branch_after_the_rename(
    tmp_path: Path,
) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    git(o.clone, "fetch", "-q", "origin")
    worktree = tmp_path / "wt"
    git(o.clone, "worktree", "add", "-q", "-b", "feat/hand-started", str(worktree), "origin/main")
    proof = _adopt(o, landing, worktree)
    assert proof is not None and proof.hold is None
    git(worktree, "branch", "-m", "feat/batch-dep")  # what adopt's rename step does
    ensure_start(proof, Checkout(o.clone))
    assert _record(o, "feat/batch-dep") == f"{landing} pre"
    assert _record(o, "feat/hand-started") == ""


def test_adopting_a_session_on_the_default_branch_records_before_up_makes_the_branch(
    tmp_path: Path,
) -> None:
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    proof = _adopt(o, landing, None)
    assert proof is not None and proof.hold is None and proof.start is None
    record_landings(proof, Checkout(o.clone))
    assert _record(o, "feat/batch-dep") == f"{landing} pre"
    assert git(o.clone, "branch", "--list", "feat/batch-dep") == ""  # `up` makes it


def test_adopting_a_batch_with_no_prerequisites_proves_nothing(tmp_path: Path) -> None:
    o = origin(tmp_path)
    plain = Batch.model_validate({"id": "x", "title": "x", "ids": ["super-fr#2"]})
    assert (
        adopt_proof(plain, [plain], _facts(), Checkout(o.clone), REPO, Forge(), at=None, scope=())
        is None
    )
