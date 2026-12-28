"""Adopting a Cloud worker's own checkout with a grant (spec R6, R10, R12, R13, R14, R16).

The worker's only checkout is already on its branch. With a valid grant `fr isolation up`
records that checkout, in place, as the branch's workspace: no second product worktree, and
never a switch, checkout or reset. Every git call rides the RecordingRunner of the external
suite, so a stray `git worktree add` or `git switch` is caught structurally. The origin is a
local bare repo spelled as github.com (the placement walk's fake ssh) with a quiet `fr-config`
listing a throwaway key made in tmp_path.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fr.cli import app
from fr.commands import isolation_cmd
from fr.isolation import grant as g
from fr.isolation import granted
from fr.isolation.granted import GrantedTarget
from fr.isolation.marker import valid_workspace
from fr.isolation.types import load_state
from fr.run.workspace import RunWorkspaceError, ensure_run_workspace
from typer.testing import CliRunner

from tests.unit.test_isolation_external import RecordingRunner
from tests.unit.test_isolation_grant_signers import QUIET as QUIET_TEXT
from tests.unit.test_isolation_grant_signers import SLUG, Origin

SESSION = "cse_worker1"
BRANCH = "feat/x"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


class World:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        keys = tmp_path / "keys"
        keys.mkdir()
        self.key = keys / "operator"
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.key)], check=True
        )
        kind, blob = self.key.with_suffix(".pub").read_text().split()[:2]
        line = f'operator namespaces="fr-worker-grant" {kind} {blob}\n'
        self.origin = Origin(tmp_path, monkeypatch, signers=line)
        self.root = self.origin.root.resolve()
        _git(self.root, "checkout", "-q", "-b", BRANCH)
        (self.root / "work.txt").write_text("w\n")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "assigned")
        _git(self.root, "push", "-q", "-u", "origin", BRANCH)
        self.revision = _git(self.root, "rev-parse", "HEAD")
        monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
        monkeypatch.setenv("CLAUDE_CODE_REMOTE_SESSION_ID", SESSION)
        monkeypatch.delenv("FR_ISOLATION_TARGET", raising=False)
        monkeypatch.chdir(self.root)
        self.runner = RecordingRunner()
        monkeypatch.setattr(isolation_cmd, "_runner", self.runner)
        self.now = int(__import__("time").time())
        monkeypatch.setattr(granted, "_now", lambda: self.now)

    def word(self, *, session: str = SESSION, branch: str = BRANCH, hours: int = 24) -> str:
        req = g.Request(session, SLUG, str(self.root), self.revision, branch)
        grant = g.Grant.issue(req, hours=hours, now=self.now)
        return g.encode(g.sign_text(grant.text, self.key, "operator"))

    def fr(self, *args: str) -> tuple[int, str]:
        result = CliRunner().invoke(app, ["isolation", *args])
        return result.exit_code, result.stdout + result.stderr

    def marker(self) -> dict[str, object]:
        return json.loads((self.root / ".fr-isolation").read_text())

    def head(self) -> str:
        return _git(self.root, "symbolic-ref", "--short", "HEAD")

    def no_moves(self) -> None:
        for argv in self.runner.argv_for("git"):
            assert argv[1:2] not in (["switch"], ["checkout"], ["reset"]), argv
            if argv[1:3] == ["worktree", "add"]:
                assert str(self.root) not in argv and "fr" in Path(argv[-2]).name, argv


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(tmp_path, monkeypatch)


def _up(world: World, *extra: str) -> tuple[int, str]:
    return world.fr("up", "--branch", BRANCH, "--session", "s1", *extra)


def test_up_with_a_grant_adopts_the_checkout_in_place(world: World) -> None:
    code, out = _up(world, "--grant", world.word())
    assert code == 0, out
    marker = world.marker()
    assert marker["mode"] == "granted" and marker["branch"] == BRANCH
    assert marker["toplevel"] == str(world.root) and marker["placement"] == "quiet"
    held = marker["grant"]
    assert isinstance(held, dict) and set(held) == {"text", "signer", "signature"}
    state = load_state(world.root, BRANCH)
    assert state is not None
    assert (state.target, state.profile, state.worktree) == ("granted", "external", world.root)
    assert [b.session_id for b in state.sessions] == ["s1"]
    exclude = (world.root / ".git" / "info" / "exclude").read_text().splitlines()
    assert ".fr-isolation" in exclude
    assert world.head() == BRANCH
    world.no_moves()
    assert valid_workspace(world.root, BRANCH).ok


def test_a_refused_grant_writes_nothing(world: World) -> None:
    code, out = _up(world, "--grant", world.word(session="cse_someone_else"))
    assert code == 2 and "session" in out
    assert not (world.root / ".fr-isolation").exists()
    assert load_state(world.root, BRANCH) is None
    assert "fr-isolation" not in (world.root / ".git" / "info" / "exclude").read_text()


def test_a_grant_for_another_branch_refuses(world: World) -> None:
    code, out = _up(world, "--grant", world.word(branch="feat/other"))
    assert code == 2 and "feat/other" in out and world.head() == BRANCH


def test_a_resume_with_the_marker_needs_no_grant(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = _up(world)
    assert code == 0, out
    world.no_moves()


def test_a_rebuilt_machine_adopts_again_with_the_same_grant(world: World) -> None:
    word = world.word()
    assert _up(world, "--grant", word)[0] == 0
    (world.root / ".fr-isolation").unlink()
    code, out = _up(world, "--grant", word)
    assert code == 0, out
    assert world.marker()["mode"] == "granted"


def test_an_expired_marker_refuses_until_a_new_grant_replaces_it(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    old = world.marker()["grant"]
    world.now += 25 * 3600
    code, out = _up(world)
    assert code == 2 and "expired" in out
    code, out = _up(world, "--grant", world.word())
    assert code == 0, out
    assert world.marker()["grant"] != old


def test_p2_r7_the_original_request_signed_again_renews_over_unpushed_commits(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An expired worker with unpushed commits is renewed by the operator signing its first
    request word again: HEAD still descends from that revision, which origin holds. A new
    request names the unpushed HEAD, which `grant sign` refuses."""
    from fr.commands import isolation_grant_cmd

    from tests.unit.test_isolation_grant_cmd import PtyPrompt, Terminal

    first = CliRunner().invoke(app, ["isolation", "grant", "request"])
    assert first.exit_code == 0, first.output
    original = next(w for w in first.stdout.split() if w.startswith(g.REQUEST_PREFIX))
    assert _up(world, "--grant", world.word(hours=1))[0] == 0
    (world.root / "unpushed.txt").write_text("u\n")
    _git(world.root, "add", "unpushed.txt")
    _git(world.root, "commit", "-qm", "unpushed work")
    head = _git(world.root, "rev-parse", "HEAD")
    world.now += 2 * 3600
    code, out = _up(world)
    assert code == 2 and "expired" in out

    def sign(word: str) -> tuple[int, str]:
        terminal = Terminal()
        monkeypatch.setattr(isolation_grant_cmd, "_prompt", PtyPrompt(terminal.path))
        terminal.type("sign")
        done = CliRunner().invoke(
            app,
            ["isolation", "grant", "sign", "--request", word, "--key", str(world.key)]
            + ["--session", SESSION, "--branch", BRANCH],
        )
        terminal.close()
        return done.exit_code, done.stdout + done.stderr

    again = CliRunner().invoke(app, ["isolation", "grant", "request"])
    fresh = next(w for w in again.stdout.split() if w.startswith(g.REQUEST_PREFIX))
    code, out = sign(fresh)
    assert code != 0 and "origin" in out, out

    code, out = sign(original)
    assert code == 0, out
    renewed = next(w for w in out.split() if w.startswith(g.WORD_PREFIX))
    code, out = _up(world, "--grant", renewed)
    assert code == 0, out
    assert _git(world.root, "rev-parse", "HEAD") == head and world.head() == BRANCH
    assert (world.root / "unpushed.txt").is_file()
    world.no_moves()


def test_another_branch_is_refused_while_adopted(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = world.fr("up", "--branch", "feat/other")
    assert code == 2 and BRANCH in out
    assert world.head() == BRANCH
    world.no_moves()


def test_an_invalid_granted_marker_never_falls_through(world: World) -> None:
    (world.root / ".fr-isolation").write_text(
        json.dumps({"toplevel": str(world.root), "branch": BRANCH, "mode": "granted"})
    )
    assert isinstance(isolation_cmd._target(world.root), GrantedTarget)
    code, out = _up(world)
    assert code == 2 and "grant" in out
    assert not any(a[1:3] == ["worktree", "add"] for a in world.runner.argv_for("git"))
    assert not valid_workspace(world.root, BRANCH).ok


def test_exec_runs_in_the_checkout_and_refuses_once_the_grant_fails(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = world.fr("exec", "--branch", BRANCH, "--", "sh", "-c", "pwd > where.txt")
    assert code == 0, out
    assert Path((world.root / "where.txt").read_text().strip()).resolve() == world.root
    world.now += 25 * 3600
    code, out = world.fr("exec", "--branch", BRANCH, "--", "sh", "-c", "touch late.txt")
    assert code == 2 and "expired" in out and not (world.root / "late.txt").exists()


def test_down_removes_record_and_marker_and_leaves_the_checkout(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = world.fr("down", "--branch", BRANCH)
    assert code == 0, out
    assert load_state(world.root, BRANCH) is None
    assert not (world.root / ".fr-isolation").exists()
    assert world.head() == BRANCH and (world.root / "work.txt").is_file()
    assert _git(world.root, "rev-parse", "HEAD") == world.revision
    assert not any(a[1:3] == ["worktree", "remove"] for a in world.runner.argv_for("git"))


@pytest.mark.parametrize(
    "args",
    [
        ("restart", "--branch", BRANCH),
        ("stop", "--branch", BRANCH),
        ("rebuild", "--branch", BRANCH),
        ("status", "--stats"),
        ("status", "--push-check"),
        ("verify-merge", "--branch", BRANCH),
    ],
)
def test_operations_fr_cannot_do_there_are_refused_with_the_reason(
    world: World, args: tuple[str, ...]
) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = world.fr(*args)
    assert code == 2 and "granted" in out, out
    assert "Traceback" not in out


def test_gc_reports_the_checkout_and_never_removes_it(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = world.fr("gc", "--format", "json")
    assert code == 0, out
    actions = json.loads(out[out.index("[") :])
    assert [(a["verdict"], a["action"]) for a in actions] == [("granted", "skipped")]
    assert load_state(world.root, BRANCH) is not None and (world.root / "work.txt").is_file()


def test_the_worktree_sweep_skips_a_granted_record(world: World) -> None:
    from fr.isolation.hostworktree import HostWorktreeTarget

    assert _up(world, "--grant", world.word())[0] == 0
    actions = HostWorktreeTarget(world.root, runner=world.runner).gc(dry_run=False)
    mine = [a for a in actions if a.branch == BRANCH]
    assert [(a.verdict, a.action) for a in mine] == [("granted", "skipped")]
    assert load_state(world.root, BRANCH) is not None


def test_status_shows_the_signer_and_expiry_or_the_problem(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = world.fr("status")
    assert code == 0 and "signer=operator" in out and "expires=" in out
    world.now += 25 * 3600
    code, out = world.fr("status", "--format", "json")
    row = json.loads(out[out.index("[") :])[0]
    assert row["mode"] == "granted" and "expired" in row["grant"]


def test_a_shallow_clone_lacking_the_revision_deepens_once(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (world.root / "more.txt").write_text("m\n")
    _git(world.root, "add", "-A")
    _git(world.root, "commit", "-qm", "more")
    _git(world.root, "push", "-q", "origin", BRANCH)
    shallow = tmp_path / "shallow" / "widgets"
    subprocess.run(
        [
            "git",
            "clone",
            "-q",
            "--depth",
            "1",
            "-b",
            BRANCH,
            f"file://{world.origin.bare}",
            str(shallow),
        ],
        check=True,
    )
    _git(shallow, "remote", "set-url", "origin", f"git@github.com:{SLUG}.git")
    world.root = shallow.resolve()
    monkeypatch.chdir(world.root)
    code, out = _up(world, "--grant", world.word())
    assert code == 0, out
    deepen = [a for a in world.runner.argv_for("git") if "--unshallow" in a]
    assert len(deepen) == 1


def test_a_cloud_session_without_a_grant_is_asked_for_one(world: World) -> None:
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 2 and "grant" in out and g.REQUEST_PREFIX in out
    assert not any(a[1:2] == ["worktree"] for a in world.runner.argv_for("git"))
    with pytest.raises(RunWorkspaceError) as caught:
        ensure_run_workspace(world.root, BRANCH, no_fetch=True)
    assert g.REQUEST_PREFIX in str(caught.value)


def test_outside_a_cloud_session_nothing_asks_for_a_grant(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CLAUDE_CODE_REMOTE")
    granted.require_grant(world.root, BRANCH, world.runner, {})  # no refusal


def test_run_start_in_an_adopted_checkout_uses_it(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    assert ensure_run_workspace(world.root, BRANCH) == world.root


def test_drift_closes_the_workspace_check(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    _git(world.root, "checkout", "-q", "-b", "feat/elsewhere")
    verdict = valid_workspace(world.root, "feat/elsewhere")
    assert not verdict.ok and "drift" in (verdict.reason or "")
    with pytest.raises(RunWorkspaceError):
        ensure_run_workspace(world.root, BRANCH)


def test_usage_capture_records_a_granted_checkout_as_external(world: World) -> None:
    from fr.run.model import RunState
    from fr.usage.capture import isolation_mode

    assert _up(world, "--grant", world.word())[0] == 0
    state = RunState.model_construct(branch=BRANCH)
    assert isolation_mode(world.root, state) == "external"
    assert isolation_mode(world.root, RunState.model_construct(branch="feat/none")) == "external"


# ---------- phase 1 review ----------


def _fr_worktree(world: World) -> Path:
    from fr.placement.quiet import worktree_path

    path = worktree_path(world.root)
    assert path.is_dir(), path
    return path


def test_p1_r1_run_start_checks_the_grant_of_a_recorded_adoption(world: World) -> None:
    """A granted record is never trusted on its own: marker gone, another session, or the
    call made from the quiet `fr` worktree, `fr run start` checks the grant."""
    assert _up(world, "--grant", world.word())[0] == 0
    world.now += 25 * 3600
    with pytest.raises(RunWorkspaceError, match="expired"):
        ensure_run_workspace(_fr_worktree(world), BRANCH)
    (world.root / ".fr-isolation").unlink()
    with pytest.raises(RunWorkspaceError, match="--grant"):
        ensure_run_workspace(world.root, BRANCH)
    world.now -= 25 * 3600
    with pytest.raises(RunWorkspaceError, match="--grant"):
        ensure_run_workspace(world.root, BRANCH)


def test_p1_r1_another_session_gets_no_run(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    monkeypatch.setenv("CLAUDE_CODE_REMOTE_SESSION_ID", "cse_intruder")
    with pytest.raises(RunWorkspaceError, match="session"):
        ensure_run_workspace(_fr_worktree(world), BRANCH)


def _no_product_worktree(world: World) -> None:
    for argv in world.runner.argv_for("git"):
        if argv[1:3] == ["worktree", "add"]:
            assert Path(argv[-2]).name in ("fr", "fr-config") or "fr" in argv[-1:], argv
    listed = _git(world.root, "worktree", "list", "--porcelain")
    assert listed.count("branch refs/heads/feat/") == 1, listed


def test_p1_r2_another_branch_is_refused_from_the_fr_worktree(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    code, out = world.fr("up", "--branch", "feat/other", "--repo", str(_fr_worktree(world)))
    assert code == 2 and BRANCH in out, out
    _no_product_worktree(world)


def test_p1_r2_another_branch_is_refused_with_the_marker_gone(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    (world.root / ".fr-isolation").unlink()
    code, out = world.fr("up", "--branch", "feat/third")
    assert code == 2 and BRANCH in out, out
    _no_product_worktree(world)
    with pytest.raises(RunWorkspaceError, match=BRANCH):
        ensure_run_workspace(world.root, "feat/third")


def test_p1_r2_a_corrupt_marker_never_falls_through(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    (world.root / ".fr-isolation").write_text("{not json")
    for branch in (BRANCH, "feat/other"):
        code, out = world.fr("up", "--branch", branch)
        assert code == 2 and "remove" in out and "--grant" in out, out
    assert isinstance(isolation_cmd._target(world.root), GrantedTarget)
    _no_product_worktree(world)
    with pytest.raises(RunWorkspaceError, match="--grant"):
        ensure_run_workspace(world.root, BRANCH)


def test_p1_r6_a_failed_marker_write_leaves_nothing_trusted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*a: object, **k: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(granted, "write_text_atomic", full)
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "No space left" in out, out
    assert load_state(world.root, BRANCH) is None
    assert not (world.root / ".fr-isolation").exists()


def test_p1_r6_a_failed_record_write_leaves_no_marker(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*a: object, **k: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(granted, "save_state", full)
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "No space left" in out, out
    assert load_state(world.root, BRANCH) is None
    assert not (world.root / ".fr-isolation").exists()
    with pytest.raises(RunWorkspaceError):
        ensure_run_workspace(world.root, BRANCH)


def test_p1_r8_a_detached_head_is_not_adopted(world: World) -> None:
    _git(world.root, "checkout", "-q", "--detach")
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "detached" in out, out
    assert load_state(world.root, BRANCH) is None


def test_p1_r9_a_shallow_tip_of_another_branch_is_deepened(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(world.root, "push", "-q", "origin", f"{world.revision}:refs/heads/base")
    (world.root / "more.txt").write_text("m\n")
    _git(world.root, "add", "-A")
    _git(world.root, "commit", "-qm", "more")
    _git(world.root, "push", "-q", "origin", BRANCH)
    shallow = tmp_path / "rebuilt" / "widgets"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", "--no-single-branch", "-b", BRANCH]
        + [f"file://{world.origin.bare}", str(shallow)],
        check=True,
    )
    _git(shallow, "remote", "set-url", "origin", f"git@github.com:{SLUG}.git")
    world.root = shallow.resolve()
    monkeypatch.chdir(world.root)
    code, out = _up(world, "--grant", world.word())
    assert code == 0, out


def test_p1_r11_outside_quiet_no_request_is_offered(world: World) -> None:
    world.origin.push_config({"worker-signers": "# nobody\n"})
    _git(world.root, "fetch", "-q", "origin", "+refs/heads/fr-config:refs/remotes/origin/fr-config")
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 2 and "quiet" in out and g.REQUEST_PREFIX not in out, out


def test_p1_r12_a_marker_naming_another_branch_than_its_grant_fails(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    data = world.marker()
    data["branch"] = "feat/other"
    (world.root / ".fr-isolation").write_text(json.dumps(data))
    assert not valid_workspace(world.root, BRANCH).ok
    with pytest.raises(RunWorkspaceError):
        ensure_run_workspace(world.root, "feat/other")


def test_p1_r13_a_tag_named_like_the_branch(world: World) -> None:
    _git(world.root, "tag", BRANCH)
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 2 and g.REQUEST_PREFIX in out, out
    code, out = _up(world, "--grant", world.word())
    assert code == 0, out


def test_p1_r14_status_shows_a_corrupt_marker(world: World) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    (world.root / ".fr-isolation").write_text("{not json")
    result = CliRunner().invoke(app, ["isolation", "status", "--format", "json"])
    assert result.exception is None or isinstance(result.exception, SystemExit), result.exception
    assert "unreadable" in result.stdout


def test_p1_r14_a_missing_repo_is_a_clean_refusal(world: World, tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app,
        ["isolation", "up", "--repo", str(tmp_path / "nope"), "--branch", BRANCH, "--grant", "x"],
    )
    assert result.exit_code == 2, result.output
    assert not isinstance(result.exception, OSError)


def test_p1_r17_a_slug_held_by_another_branch_refuses(world: World) -> None:
    from fr.isolation.types import IsolationState, save_state

    other = IsolationState(
        repo_root=world.root,
        branch="feat__x",
        worktree=world.root.parent / "elsewhere",
        profile="host",
        created_at="2026-12-01T00:00:00Z",
    )
    save_state(other)
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "slug" in out, out
    assert load_state(world.root, "feat__x") == other
    assert not (world.root / ".fr-isolation").exists()


def test_p1_r18_a_clone_without_fr_config_still_gets_the_request(world: World) -> None:
    _git(world.root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    code, out = world.fr("up", "--branch", BRANCH, "--no-fetch")
    assert code == 2 and g.REQUEST_PREFIX in out, out
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 2 and g.REQUEST_PREFIX in out, out
    with pytest.raises(RunWorkspaceError, match=g.REQUEST_PREFIX):
        ensure_run_workspace(world.root, BRANCH, no_fetch=True)


def test_p1_r18_the_offline_reader_says_it_cannot_tell(world: World) -> None:
    from fr.isolation.grant_signers import fetched
    from fr.isolation.types import IsolationError

    _git(world.root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    with pytest.raises(IsolationError, match="never fetched"):
        fetched(world.root)


def test_p1_r19_an_undecodable_record_is_skipped_and_named(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.isolation.types import list_states, state_dir

    assert _up(world, "--grant", world.word())[0] == 0
    capsys.readouterr()
    bad = state_dir(world.root) / "feat__broken.json"
    bad.write_bytes(b'{"target": "granted", "branch": "\xff"}')
    assert [s.branch for s in list_states(world.root)] == [BRANCH]
    err = capsys.readouterr().err
    assert str(bad) in err and "worker grant" in err
    assert granted.adoption(world.root, world.runner) is not None
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 0, out


def test_p1_r20_only_a_granted_marker_satisfies_a_granted_record(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    world.now += 25 * 3600
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "1")
    marker = {"toplevel": str(world.root), "branch": "feat/zzz", "mode": "external"}
    (world.root / ".fr-isolation").write_text(json.dumps(marker))
    with pytest.raises(RunWorkspaceError, match="granted"):
        ensure_run_workspace(world.root, BRANCH)


def test_p1_r21_a_marker_with_no_branch_is_repaired_by_a_valid_grant(world: World) -> None:
    from fr.isolation.types import delete_state

    word = world.word()
    assert _up(world, "--grant", word)[0] == 0
    delete_state(world.root, BRANCH)
    data = world.marker()
    data["branch"] = ""
    (world.root / ".fr-isolation").write_text(json.dumps(data))
    with pytest.raises(RunWorkspaceError):
        ensure_run_workspace(world.root, BRANCH)
    code, out = _up(world, "--grant", word)
    assert code == 0, out
    assert world.marker()["branch"] == BRANCH


def _forge(world: World) -> None:
    """origin's fr-config now also lists mallory, with a key the test holds."""
    key = " ".join(world.key.with_suffix(".pub").read_text().split()[:2])
    mallory = f'mallory namespaces="fr-worker-grant" {key}'
    world.origin.push_config({"settings.yaml": QUIET_TEXT, "worker-signers": mallory + "\n"})


def _offline_signers(world: World) -> set[str]:
    from fr.isolation.grant_signers import fetched
    from fr.isolation.types import IsolationError

    try:
        return set(fetched(world.root))
    except IsolationError:
        return set()


def test_p1_r4_a_switch_fetch_that_fails_after_a_forged_fetch_adds_no_signer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`fetch_placement` moves the tracking ref and then refuses: the forged list it fetched
    still names no signer offline."""
    real = granted.fetch_placement

    def forged_then_refused(*args: object, **kw: object) -> str:
        _forge(world)
        real(*args, **kw)  # type: ignore[arg-type]
        raise granted.IsolationError("cannot create the `fr` worktree")

    monkeypatch.setattr(granted, "fetch_placement", forged_then_refused)
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "cannot create" in out, out
    assert "mallory" not in _offline_signers(world)
    assert not (world.root / ".fr-isolation").exists()


def test_p1_r4_the_r18_fetch_of_a_forged_origin_adds_no_signer(world: World) -> None:
    good = _git(world.origin.bare, "rev-parse", "fr-config")
    assert _up(world, "--grant", world.word())[0] == 0
    assert world.fr("down", "--branch", BRANCH)[0] == 0
    _git(world.root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    _forge(world)
    world.origin.tip = good  # github.com still reports the reviewed tip
    code, out = world.fr("up", "--branch", BRANCH)  # the r18 fetch stores the forged tip
    assert code == 2 and g.REQUEST_PREFIX in out, out
    assert "mallory" not in _offline_signers(world)
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "github.com reports" in out, out
    assert "mallory" not in _offline_signers(world)


# ---------- p1-r22: a broken or old-location switch is the reason given ----------


def test_p1_r22_an_invalid_switch_is_named_not_hidden(world: World) -> None:
    line = _git(world.root, "show", "refs/remotes/origin/fr-config:.fr/worker-signers")
    world.origin.push_config(
        {"settings.yaml": "schema: 1\nplacement: bogus\n", "worker-signers": line + "\n"}
    )
    _git(world.root, "fetch", "-q", "origin", "+refs/heads/fr-config:refs/remotes/origin/fr-config")
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 2 and "bogus" in out and g.REQUEST_PREFIX not in out, out


def test_p1_r22_an_old_location_switch_is_read_before_repo(world: World) -> None:
    seed = world.origin.seed
    _git(seed, "checkout", "-q", "--orphan", "fr-old")
    _git(seed, "rm", "-rfq", "--ignore-unmatch", ".")
    (seed / "settings.yaml").write_text("schema: 1\nplacement: quiet\n")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-qm", "old switch")
    _git(seed, "push", "-qf", "origin", "fr-old:fr")
    _git(seed, "checkout", "-q", "main")
    _git(world.origin.bare, "branch", "-D", "fr-config")
    _git(world.root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    _git(world.root, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 2 and "migrate artifacts" in out and "under 'repo'" not in out, out


def test_p1_r4_a_fetched_tag_after_a_refused_up_never_stands_in_for_fr_s_ref(
    world: World,
) -> None:
    from fr.isolation.grant_signers import OWN_REF

    good = _git(world.origin.bare, "rev-parse", "fr-config")
    _forge(world)
    forged = _git(world.origin.bare, "rev-parse", "fr-config")
    _git(world.origin.bare, "tag", OWN_REF, forged)
    world.origin.tip = good  # github.com still reports the reviewed tip
    _git(world.root, "fetch", "-q", "--tags", "origin")
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "github.com reports" in out, out
    assert _git(world.root, "for-each-ref", OWN_REF) == ""
    assert "mallory" not in _offline_signers(world)


# ---------- p1-r23: the old-location switch, fetched or local ----------


def _old_switch_only(world: World) -> None:
    seed = world.origin.seed
    _git(seed, "checkout", "-q", "--orphan", "fr-old")
    _git(seed, "rm", "-rfq", "--ignore-unmatch", ".")
    (seed / "settings.yaml").write_text("schema: 1\nplacement: quiet\n")
    _git(seed, "add", "-A")
    _git(seed, "commit", "-qm", "old switch")
    _git(seed, "push", "-qf", "origin", "fr-old:fr")
    _git(seed, "checkout", "-q", "main")
    _git(world.origin.bare, "branch", "-D", "fr-config")
    _git(world.root, "update-ref", "-d", "refs/remotes/origin/fr-config")


def test_p1_r23_a_narrow_clone_fetches_the_old_switch(world: World) -> None:
    _old_switch_only(world)
    _git(world.root, "update-ref", "-d", "refs/remotes/origin/fr")
    code, out = world.fr("up", "--branch", BRANCH)
    assert code == 2 and "migrate artifacts" in out and "under 'repo'" not in out, out


def test_p1_r23_no_fetch_names_a_local_old_switch(world: World) -> None:
    _old_switch_only(world)
    _git(world.root, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    code, out = world.fr("up", "--branch", BRANCH, "--no-fetch")
    assert code == 2 and "migrate artifacts" in out and g.REQUEST_PREFIX not in out, out


# ---------- l-tests-r2: what `up --grant` may take over ----------


def _external_marker(world: World) -> str:
    text = json.dumps({"toplevel": str(world.root), "mode": "external", "branch": BRANCH})
    (world.root / ".fr-isolation").write_text(text)
    return text


def test_a_grant_never_takes_over_a_preparers_external_marker(world: World) -> None:
    before = _external_marker(world)
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "mode: external" in out, out
    assert (world.root / ".fr-isolation").read_text() == before
    assert load_state(world.root, BRANCH) is None


def test_a_prepared_cloud_container_is_never_asked_for_a_grant(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R16: a preparer's external marker with container evidence adopts the checkout, as
    before; the Cloud session's R14 refusal does not apply."""
    _external_marker(world)
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    code, out = _up(world)
    assert "worker grant" not in out, out
    assert code == 0, out
    assert json.loads((world.root / ".fr-isolation").read_text())["mode"] == "external"


def test_a_renewal_whose_write_fails_restores_the_old_marker(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _up(world, "--grant", world.word())[0] == 0
    before = (world.root / ".fr-isolation").read_text()

    def full(*a: object, **k: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(granted, "save_state", full)
    code, out = _up(world, "--grant", world.word())
    assert code == 2 and "No space left" in out, out
    assert (world.root / ".fr-isolation").read_text() == before


@pytest.mark.parametrize(
    ("extra", "named"),
    [
        (("--base", "HEAD"), "--base"),
        (("--stealth", "derio-net/track@main"), "--stealth"),
    ],
)
def test_a_grant_refuses_the_options_of_other_modes(
    world: World, extra: tuple[str, str], named: str
) -> None:
    code, out = _up(world, "--grant", world.word(), *extra)
    assert code == 2 and named in out, out
    assert not (world.root / ".fr-isolation").exists()


def test_a_grant_refuses_to_act_for_another_feature(world: World) -> None:
    """The CLI's own --acts-for check refuses first for a feature branch; the target refuses
    on its own for whatever reaches it."""
    from fr.isolation.types import IsolationError

    target = GrantedTarget(world.root, grant_word=world.word())
    with pytest.raises(IsolationError, match="--acts-for"):
        target.up(None, BRANCH, acts_for="feat/other")
    assert not (world.root / ".fr-isolation").exists()


def test_records_for_several_branches_are_refused_with_the_way_out(world: World) -> None:
    from fr.isolation.types import carried_state, save_state

    assert _up(world, "--grant", world.word())[0] == 0
    save_state(carried_state(world.root, "feat/y", world.root, "external", "granted"))
    code, out = _up(world)
    assert code == 2 and "several branches" in out and "fr isolation down" in out, out
