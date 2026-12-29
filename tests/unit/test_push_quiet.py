"""`fr push` under quiet: one atomic push of the code branch and `fr`, a bounded replay
when another feature moved `fr`, bookkeeping pushed alone, and never a force flag
(spec 2026-11-04 R23 "pushing", R12-R14; plan phase 3, task 4).

Every origin is a LOCAL bare repo; a second clone of it plays "another feature".
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

import pytest
import yaml
from fr.cli import app
from fr.git_policy import push as push_mod
from fr.isolation.hostworktree import HostWorktreeTarget
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_path, git, make_repo, plant
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

Q = feature_path("q")
OTHER = feature_path("other")
FORCE = ("-f", "--force", "--force-with-lease", "--force-if-includes", "--mirror")


class Recorder:
    def __init__(self) -> None:
        self.argvs: list[list[str]] = []
        self._real = push_mod.run_git

    def __call__(self, cwd: Path, args: Sequence[str], env=None, stdin=None):  # type: ignore[no-untyped-def]
        self.argvs.append(list(args))
        return self._real(cwd, args, env, stdin)

    def pushes(self) -> list[list[str]]:
        return [a for a in self.argvs if a and a[0] == "push"]


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    rec = Recorder()
    monkeypatch.setattr(push_mod, "run_git", rec)
    return rec


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    """(product worktree, fr worktree, bare origin) of a quiet repo on feat/q."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    return state.worktree, fr_root, tmp_path / "origin.git"


def _code_commit(wt: Path, subject: str = "feat(q): a change") -> None:
    (wt / "code.txt").write_text(subject + "\n")
    git(wt, "add", "code.txt")
    git(wt, "commit", "-qm", subject)


def _fr_commit(fr_root: Path, name: str = "note.md", text: str = "x\n", subject: str = "") -> None:
    plant(fr_root, "q", "feat/q", {f"evidence/{name}": text})
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", subject or "chore(fr): note")


def _other_feature_pushes(
    tmp_path: Path, origin: Path, name: str, rel: str = "evidence/x.md", text: str = "y\n"
) -> None:
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr", str(origin), str(other))
    plant(other, name, f"feat/{name}", {rel: text})
    git(other, "add", "-A")
    git(other, "-c", "user.name=o", "-c", "user.email=o@example.invalid", "commit", "-qm", "o")
    git(other, "push", "-q", "origin", "fr")


def _push(wt: Path) -> object:
    env = {**os.environ, "FR_REPO_ROOT": str(wt)}
    return CliRunner().invoke(app, ["push"], env=env)


def _remote(origin: Path, ref: str) -> str:
    return git(origin, "rev-parse", ref).strip()


def _heads(origin: Path) -> list[str]:
    """What the pushed `fr` says was pushed for feature `q`."""
    return yaml.safe_load(git(origin, "show", f"fr:{Q}/feature.yaml")).get("heads", [])


def _no_force(rec: Recorder) -> None:
    for argv in rec.argvs:
        assert not any(a in FORCE or a.startswith("--force") for a in argv), argv
        if argv and argv[0] == "push":
            assert not any(a.startswith("+") for a in argv[1:]), argv


def test_code_and_fr_go_in_one_atomic_push(ws, recorder: Recorder) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root)
    result = _push(wt)
    assert result.exit_code == 0, result.output
    pushes = recorder.pushes()
    assert len(pushes) == 1
    tip = git(fr_root, "rev-parse", "HEAD").strip()
    # the vetted sha, never the branch by name (gh#2057, t8-4)
    assert pushes[0][:2] == ["push", "--atomic"]
    assert pushes[0][-2:] == ["feat/q", f"{tip}:refs/heads/fr"]
    assert _remote(origin, "refs/heads/feat/q") == git(wt, "rev-parse", "HEAD").strip()
    assert _remote(origin, "refs/heads/fr") == git(fr_root, "rev-parse", "HEAD").strip()
    _no_force(recorder)


def test_a_moved_fr_is_fetched_replayed_and_both_land(ws, recorder: Recorder, tmp_path) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root)
    _other_feature_pushes(tmp_path, origin, "other")
    result = _push(wt)
    assert result.exit_code == 0, result.output
    assert len(recorder.pushes()) == 2  # rejected once, replayed, retried
    tree = git(origin, "ls-tree", "-r", "--name-only", "refs/heads/fr").split()
    assert f"{OTHER}/evidence/x.md" in tree and f"{Q}/evidence/note.md" in tree
    assert _remote(origin, "refs/heads/feat/q") == git(wt, "rev-parse", "HEAD").strip()
    # append-only: the other feature's commit is an ancestor of the new tip
    log = git(origin, "log", "--format=%s", "refs/heads/fr").split("\n")
    assert "o" in log and "chore(fr): note" in log
    _no_force(recorder)


def test_a_conflict_on_this_features_path_refuses_naming_it(ws, recorder, tmp_path) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root, text="mine\n")
    _other_feature_pushes(tmp_path, origin, "q", "evidence/note.md", "theirs\n")
    before = _remote(origin, "refs/heads/fr")
    result = _push(wt)
    assert result.exit_code == 2
    assert f"{Q}/evidence/note.md" in " ".join(result.output.split())
    assert _remote(origin, "refs/heads/fr") == before
    assert not (Path(git(fr_root, "rev-parse", "--git-dir").strip()) / "rebase-merge").exists()
    _no_force(recorder)


def test_bookkeeping_alone_pushes_fr_alone(ws, recorder: Recorder) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    assert _push(wt).exit_code == 0
    recorder.argvs.clear()
    _fr_commit(fr_root, name="later.md")
    result = _push(wt)
    assert result.exit_code == 0, result.output
    pushes = recorder.pushes()
    tip = git(fr_root, "rev-parse", "HEAD").strip()
    assert len(pushes) == 1 and "feat/q" not in pushes[0]
    assert pushes[0][-1] == f"{tip}:refs/heads/fr"
    assert _remote(origin, "refs/heads/fr") == git(fr_root, "rev-parse", "HEAD").strip()


def test_the_subject_check_is_the_product_branchs_only(ws, recorder: Recorder) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root, subject="whatever the fr worktree said")
    assert _push(wt).exit_code == 0  # an fr commit is never subject-checked
    _code_commit(wt, "not a conforming subject")
    result = _push(wt)
    assert result.exit_code == 2
    assert "do not match the commit template" in " ".join(result.output.split())


def test_the_replay_is_bounded(ws, recorder, tmp_path, monkeypatch) -> None:
    """origin/fr moving on every attempt refuses after the bound, naming the ref."""
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root)
    n = {"i": 0}
    real = recorder._real

    def moving(cwd, args, env=None, stdin=None):  # type: ignore[no-untyped-def]
        if args and args[0] == "push":
            n["i"] += 1
            _other_feature_pushes(tmp_path / f"o{n['i']}", origin, f"o{n['i']}")
        return recorder(cwd, args, env, stdin)

    (tmp_path / "o1").mkdir()
    (tmp_path / "o2").mkdir()
    (tmp_path / "o3").mkdir()
    monkeypatch.setattr(push_mod, "run_git", moving)
    del real
    result = _push(wt)
    assert result.exit_code == 2
    assert len(recorder.pushes()) == push_mod.MAX_PUSH_ATTEMPTS == 3
    assert "refs/heads/fr" in " ".join(result.output.split())
    _no_force(recorder)


# --- p3-r8: one lock over the shared fr worktree, and honest refusals -----------------


def test_a_held_fr_worktree_lock_refuses_the_push_naming_it(ws, recorder, monkeypatch) -> None:
    from fr.placement import quiet

    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root)
    monkeypatch.setattr(quiet, "LOCK_WAIT_SECONDS", 0.2)
    with quiet.fr_worktree_lock(fr_root):
        result = _push(wt)
    assert result.exit_code == 2, result.output
    assert "fr-worktree.lock" in " ".join(result.output.split())
    assert recorder.pushes() == []


def test_a_held_fr_worktree_lock_refuses_an_artifact_commit(ws, monkeypatch) -> None:
    from fr.artifacts.commit import commit_paths
    from fr.placement import quiet

    wt, fr_root, _ = ws
    note = plant(fr_root, "q", "feat/q") / "evidence/n.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("x\n")
    monkeypatch.setattr(quiet, "LOCK_WAIT_SECONDS", 0.2)
    with quiet.fr_worktree_lock(fr_root):
        outcome = commit_paths(wt, [note], "chore(fr): note")
    assert not outcome.committed and "fr-worktree.lock" in outcome.reason
    assert commit_paths(wt, [note], "chore(fr): note").committed


def test_a_rebase_in_progress_on_the_fr_worktree_is_reported_as_such(ws, tmp_path) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root)
    _other_feature_pushes(tmp_path, origin, "other")
    (Path(git(fr_root, "rev-parse", "--absolute-git-dir").strip()) / "rebase-merge").mkdir()
    result = _push(wt)
    flat = " ".join(result.output.split())
    assert result.exit_code == 2, flat
    assert "rebase in progress" in flat and "changed the same path" not in flat


def test_a_replay_keeps_an_uncommitted_change_of_another_session(ws, tmp_path) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root)
    _other_feature_pushes(tmp_path, origin, "other")
    (fr_root / "settings.yaml").write_text("edited by hand\n")
    result = _push(wt)
    assert result.exit_code == 0, result.output
    assert (fr_root / "settings.yaml").read_text() == "edited by hand\n"
    assert _remote(origin, "refs/heads/fr") == git(fr_root, "rev-parse", "HEAD").strip()


def test_a_replay_refuses_an_uncommitted_file_that_the_new_tip_changes(ws, tmp_path) -> None:
    wt, fr_root, origin = ws
    _code_commit(wt)
    _fr_commit(fr_root)
    _other_feature_pushes(tmp_path, origin, "other")
    mine = fr_root / OTHER / "evidence/x.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("mine, nobody added it\n")
    before, tip = git(fr_root, "rev-parse", "HEAD"), _remote(origin, "refs/heads/fr")
    result = _push(wt)
    flat = " ".join(result.output.split())
    assert result.exit_code == 2, flat
    assert f"{OTHER}/evidence/x.md" in flat and "changed the same path" not in flat
    assert git(fr_root, "rev-parse", "HEAD") == before
    assert mine.read_text() == "mine, nobody added it\n"
    assert _remote(origin, "refs/heads/fr") == tip


def test_a_commit_is_not_blocked_by_an_unrelated_edit_in_the_fr_worktree(ws) -> None:
    from fr.artifacts.commit import commit_paths

    wt, fr_root, _ = ws
    (fr_root / "settings.yaml").write_text("edited by hand\n")
    note = plant(fr_root, "q", "feat/q") / "evidence/n.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("x\n")
    assert commit_paths(wt, [note], "chore(fr): note").committed
    assert "settings.yaml" in git(fr_root, "status", "--porcelain")


def test_a_code_push_records_its_head_in_the_feature_root(ws, recorder: Recorder) -> None:
    """Review p5-r3: `fr push` appends the head it pushes to the claimed feature root's
    `heads`, committed on `fr` and carried by the same atomic push."""
    wt, fr_root, origin = ws
    plant(fr_root, "q", "feat/q")
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "chore(fr): claim")
    _code_commit(wt)
    result = _push(wt)
    assert result.exit_code == 0, result.output
    head = git(wt, "rev-parse", "HEAD").strip()
    assert _heads(origin) == [head]
    assert _remote(origin, "refs/heads/feat/q") == head
    assert len(recorder.pushes()) == 1 and recorder.pushes()[0][:2] == ["push", "--atomic"]
    _code_commit(wt, "feat(q): another")
    assert _push(wt).exit_code == 0
    second = git(wt, "rev-parse", "HEAD").strip()
    assert _heads(origin) == [head, second]


def test_a_refused_push_leaves_no_unlanded_head_in_heads(ws, recorder: Recorder) -> None:
    """gh#1433: the head is recorded on `fr` before the atomic push. When the remote
    refuses the push, that record names a head that never landed, and the next `fr push`
    would publish it. A refused push leaves local `fr` as it found it."""
    wt, fr_root, origin = ws
    froot = plant(fr_root, "q", "feat/q")
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "chore(fr): claim")
    assert _push(wt).exit_code == 0  # the claim lands; nothing is pending on fr
    first = git(wt, "rev-parse", "HEAD").strip()
    before = git(fr_root, "rev-parse", "HEAD").strip()
    hook = origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'refused by policy' >&2\nexit 1\n")
    hook.chmod(0o755)
    _code_commit(wt)
    head = git(wt, "rev-parse", "HEAD").strip()
    result = _push(wt)
    assert result.exit_code == 2, result.output
    assert git(fr_root, "rev-parse", "HEAD").strip() == before
    assert head not in (froot / "feature.yaml").read_text()
    assert git(fr_root, "status", "--porcelain") == ""
    hook.unlink()
    assert _push(wt).exit_code == 0  # the retry records it, once, and it lands
    assert _heads(origin) == [first, head]
    _no_force(recorder)
