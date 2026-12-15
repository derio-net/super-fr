"""An `fr ops` record is committed by the command that wrote it (gh#1990, gh#1978, gh#2001).

The records used to stay uncommitted until the gate's stage finished, so the gate's own next
step refused on them: a `fr placement move` (its R27), the stage-3 rebase, or the next
stage's clean-start check.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.ops import record_commit

from tests.unit.hermetic_git import apply_hermetic_git
from tests.unit.settings_repo import feature_id_of, feature_path, git
from tests.unit.test_ops_prove import PLAN_REL, Prompt, runner
from tests.unit.test_ops_prove import prompt as prompt  # noqa: F401
from tests.unit.test_ops_prove import repo as repo  # noqa: F401

JOURNAL = f"{ARTIFACT_ROOT}/journals/plans/p.md"


@pytest.fixture(autouse=True)
def _identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@example.invalid")


def _prove(note: str = "seen") -> object:
    return runner.invoke(app, ["ops", "prove", "rehearse", "--note", note, "--plan", PLAN_REL])


@pytest.fixture
def committed(repo: Path) -> Path:  # noqa: F811
    """The plan fixture with its own setup (a grant's audit entry) committed."""
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "setup")
    return repo


def test_prove_commits_its_record(committed: Path) -> None:
    res = _prove()
    assert res.exit_code == 0, res.output  # type: ignore[attr-defined]
    assert git(committed, "status", "--porcelain") == ""
    assert git(committed, "show", "--name-only", "--format=", "HEAD").split() == [JOURNAL]
    assert "op-rehearse-1" in git(committed, "log", "-1", "--format=%s")


def test_attest_commits_its_record(committed: Path) -> None:
    res = runner.invoke(app, ["ops", "attest", "click-ui", "--note", "clicked", "--plan", PLAN_REL])
    assert res.exit_code == 0, res.output
    assert git(committed, "status", "--porcelain") == ""


def test_apply_commits_each_record_before_the_next_op_runs(
    committed: Path,
    tmp_path: Path,
    prompt: Prompt,  # noqa: F811
) -> None:
    """gh#1990: an op that needs a clean tree runs after one that recorded something."""
    (committed / PLAN_REL / "ops.yaml").write_text(
        f"""schema_version: 1
ops:
  - id: first
    summary: records something
    phase: post-merge
    check: test -f {tmp_path}/one
    apply: touch {tmp_path}/one
  - id: second
    summary: refuses a dirty tree, as a placement move does
    phase: post-merge
    needs: [first]
    check: test -f {tmp_path}/two
    apply: test -z "$(git status --porcelain)" && touch {tmp_path}/two
"""
    )
    git(committed, "add", "-A")
    git(committed, "commit", "-qm", "ops")
    _trust(committed)
    git(committed, "add", "-A")
    git(committed, "commit", "-qm", "trust", "--allow-empty")
    res = runner.invoke(app, ["ops", "apply", "--phase", "post-merge", "--yes", "--plan", PLAN_REL])
    assert res.exit_code == 0, res.output
    assert git(committed, "status", "--porcelain") == ""


def _trust(root: Path) -> None:
    from fr.ops.load import load_ops, load_ops_config
    from fr.ops.trust import fingerprint, grant_trust, head_tree, tree_digest

    tree = head_tree(root)
    fp = fingerprint(
        load_ops(root / PLAN_REL, root).ops,
        load_ops_config(root),
        root,
        code_tree=tree_digest(tree),
    )
    grant_trust(root, "p", fp, tree=tree)


def test_trust_commits_its_audit_entry(committed: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """gh#1978: the entry records a real grant, whatever the stage does next."""
    (committed / PLAN_REL / "ops.yaml").write_text("schema_version: 1\nops: []\n")
    git(committed, "add", "-A")
    git(committed, "commit", "-qm", "ops changed")
    monkeypatch.setattr("fr.commands.ops_cmd._interactive", lambda: True)
    res = runner.invoke(app, ["ops", "trust", "--plan", PLAN_REL], input="y\n")
    assert res.exit_code == 0, res.output
    assert git(committed, "status", "--porcelain") == ""
    assert "op-trust-2" in git(committed, "log", "-1", "--format=%s")
    # the commit changes nothing the grant covers
    again = runner.invoke(app, ["ops", "trust", "--plan", PLAN_REL])
    assert "already trusted" in again.output


def test_a_journal_someone_else_left_dirty_is_never_committed_as_evidence(
    committed: Path,
) -> None:
    """The stage's clean-start check refuses a stray edit (R14); this must not launder it."""
    path = committed / JOURNAL
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        fh.write("\nstray\n")
    before = git(committed, "rev-parse", "HEAD")
    res = _prove()
    assert res.exit_code == 0, res.output  # type: ignore[attr-defined]
    assert git(committed, "rev-parse", "HEAD") == before
    assert "op-rehearse-1" in path.read_text()  # recorded, left for a person to commit
    assert "already had uncommitted changes" in res.output  # type: ignore[attr-defined]


def test_a_container_with_no_git_identity_still_commits(
    committed: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.delenv(f"GIT_{who}_NAME")
        monkeypatch.delenv(f"GIT_{who}_EMAIL")
    monkeypatch.setenv("HOME", str(tmp_path))
    apply_hermetic_git(monkeypatch)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "user.useConfigOnly")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "true")
    res = _prove()
    assert res.exit_code == 0, res.output  # type: ignore[attr-defined]
    assert git(committed, "status", "--porcelain") == ""
    assert "fr ops" in git(committed, "log", "-1", "--format=%an")
    import os

    assert "GIT_AUTHOR_NAME" not in os.environ  # put back


# ------------------------------------------------------------------------ quiet

PLAN = f"{feature_id_of('x')}--x"


def _quiet_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    from tests.unit.test_isolation_acts_for import _quiet, _up

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr("fr.commands.isolation_cmd._gc_spawner", lambda _root: None)
    repo_, fr_wt = _quiet(tmp_path)
    plan = fr_wt / feature_path("x") / "plans/x"
    plan.mkdir(parents=True)
    (plan / "ops.yaml").write_text("schema_version: 1\nops: []\n")
    git(fr_wt, "add", "-A")
    git(fr_wt, "commit", "-qm", "feature")
    git(fr_wt, "push", "-q", "origin", "fr")
    assert _up(repo_, "chore/ops-x", "--acts-for", "feat/x").exit_code == 0  # type: ignore[attr-defined]
    from fr.isolation.types import load_state

    state = load_state(repo_, "chore/ops-x")
    assert state is not None
    return repo_, fr_wt, state.worktree


@pytest.mark.parametrize(("phase", "pushed"), [("post-merge", True), ("pre-merge", False)])
def test_quiet_evidence_is_committed_on_fr_and_pushed_once_the_pr_merged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, pushed: bool
) -> None:
    """gh#2001. A pre-merge op's record is not pushed: nothing of a stage is, before the
    gate's first pushed stage."""
    from fr.ops.evidence import record_op

    repo_, fr_wt, ws = _quiet_workspace(tmp_path, monkeypatch)
    with record_commit.recording(ws, PLAN) as rec:
        rec.write(lambda: record_op(ws, PLAN, op="cut", result="proof", phase=phase), phase=phase)
    assert git(fr_wt, "status", "--porcelain") == ""
    assert git(ws, "log", "--format=%s", "origin/main..HEAD") == ""  # never the product branch
    origin = git(repo_, "ls-remote", "origin", "refs/heads/fr").split()[0]
    assert (origin == git(fr_wt, "rev-parse", "HEAD").strip()) is pushed


def test_a_refused_push_keeps_the_record_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.ops.evidence import record_op

    repo_, fr_wt, ws = _quiet_workspace(tmp_path, monkeypatch)
    git(repo_, "remote", "set-url", "--push", "origin", str(tmp_path / "nowhere.git"))
    with record_commit.recording(ws, PLAN) as rec:
        rec.write(lambda: record_op(ws, PLAN, op="cut", result="proof"), phase="post-merge")
    assert git(fr_wt, "status", "--porcelain") == ""
    assert "not pushed" in capsys.readouterr().err


# ------------------------------------------- review: a failure never hides a result


def test_a_push_that_times_out_never_replaces_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Review d-r3."""
    import subprocess

    from fr.ops.evidence import record_op

    def slow(*_a: object, **_k: object) -> None:
        raise subprocess.TimeoutExpired("git push", 120)

    _, fr_wt, ws = _quiet_workspace(tmp_path, monkeypatch)
    monkeypatch.setattr("fr.git_policy.push.atomic_push", slow)
    with record_commit.recording(ws, PLAN) as rec:
        rec.write(lambda: record_op(ws, PLAN, op="cut", result="proof"), phase="post-merge")
    assert "not pushed" in capsys.readouterr().err
    assert git(fr_wt, "status", "--porcelain") == ""


def test_a_git_that_cannot_name_its_identity_never_loses_the_result(
    committed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.git import GitUnavailableError, git_answer

    def broken(root: Path, *args: str, **kw: object) -> object:
        if args[:1] == ("var",):
            raise GitUnavailableError("git hung")
        return git_answer(root, *args, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr("fr.git.git_answer", broken)
    res = _prove()
    assert res.exit_code == 0, res.output  # type: ignore[attr-defined]
    assert "recorded but not committed" in res.output  # type: ignore[attr-defined]


def test_the_next_record_commits_what_a_failed_commit_left(
    committed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r7: the journal is dirty by this command's own hand."""
    from fr import records_commit
    from fr.artifacts.commit import CommitOutcome
    from fr.ops.evidence import record_op

    real = records_commit.commit_records
    fails = [True]

    def once(*a: object, **k: object) -> CommitOutcome:
        if fails.pop() if fails else False:
            return CommitOutcome(committed=False, reason="index.lock")
        return real(*a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(records_commit, "commit_records", once)
    with record_commit.recording(committed, "p") as rec:
        for op in ("one", "two"):
            rec.write(lambda op=op: record_op(committed, "p", op=op, result="done"))  # type: ignore[misc]
    assert git(committed, "status", "--porcelain") == ""
    shown = git(committed, "show", f"HEAD:{JOURNAL}")
    assert "op-one-1" in shown and "op-two-1" in shown


@pytest.mark.parametrize("error", ["SettingsError", "StealthPushError", "ValueError"])
def test_an_apply_whose_record_is_refused_still_says_what_ran(
    committed: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: str
) -> None:
    """Review d-r4 (the op moved the placement under its workspace) and d-r6 (a stealth push
    took the entry back)."""
    from fr.artifacts.commit import StealthPushError
    from fr.ops import evidence
    from fr.settings import SettingsError

    (committed / PLAN_REL / "ops.yaml").write_text(
        f"""schema_version: 1
ops:
  - id: first
    summary: works
    phase: post-merge
    check: test -f {tmp_path}/one
    apply: touch {tmp_path}/one
  - id: move
    summary: moves the placement
    phase: post-merge
    needs: [first]
    check: test -f {tmp_path}/two
    apply: touch {tmp_path}/two
"""
    )
    git(committed, "add", "-A")
    git(committed, "commit", "-qm", "ops")
    _trust(committed)
    git(committed, "add", "-A")
    git(committed, "commit", "-qm", "trust")
    real = evidence.record_op
    exc = {
        "SettingsError": SettingsError,
        "StealthPushError": StealthPushError,
        "ValueError": ValueError,  # review d-r10: the op removed its own plan directory
    }[error]

    def record(*a: object, **kw: object) -> object:
        if kw["op"] == "move":
            raise exc("the placement moved")
        return real(*a, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(evidence, "record_op", record)
    res = runner.invoke(app, ["ops", "apply", "--phase", "post-merge", "--yes", "--plan", PLAN_REL])
    assert res.exit_code == 2, res.output
    assert "first: applied" in res.output
    assert "op 'move': the result 'done'" in res.output and "NOT recorded" in res.output
