"""`fr ops gate` and the pieces it wires (spec 2026-10-22-fr-ops R15): the command's
refusals and preview, `fr ops status --ready`, the ops workspace's rebase, and the
terminal question stage 5 asks."""

from __future__ import annotations

import os
import pty
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import ops_gate_cmd
from fr.run.model import RunState, StepRecord, save_run_state
from typer.testing import CliRunner

from tests.unit.config_paths import profiles_file
from tests.unit.test_ops_cli import PLAN_REL, _git, _repo
from tests.unit.test_ops_gate import FakeForge

runner = CliRunner()


def _with_run(
    root: Path, *, pr: str | None = "https://github.com/derio-net/super-fr/pull/5"
) -> None:
    emitted = {"pr": pr} if pr else {}
    save_run_state(
        root,
        RunState(
            run="run-1",
            workflow="fr-goal@1",
            branch="feat/x",
            started="2026-10-22T00:00:00+00:00",
            cursor="deliver",
            steps={
                "plan": StepRecord(state="done", emitted={"plan": PLAN_REL}),
                "deliver": StepRecord(state="done", emitted=emitted),
            },
        ),
    )
    (root / ".devcontainer").mkdir(exist_ok=True)
    profiles_file(root).write_text(
        "profiles:\n  ops: {purpose: operate, secrets: [], ops: true}\ndefault: ops\n"
    )


@pytest.fixture
def gate_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _repo(tmp_path / "r")
    _with_run(root)
    monkeypatch.chdir(root)
    monkeypatch.setattr(ops_gate_cmd, "_interactive", lambda: True)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: "derio-net/super-fr")
    monkeypatch.setattr("fr._hosts.origin_hostname", lambda root: "github.com")
    forge = FakeForge()
    monkeypatch.setattr(ops_gate_cmd, "_forge", lambda url: forge)
    return root


def _gate(*args: str) -> Any:
    return runner.invoke(app, ["ops", "gate", *args])


def test_it_refuses_a_non_interactive_context(gate_repo: Path, monkeypatch) -> None:
    monkeypatch.setattr(ops_gate_cmd, "_interactive", lambda: False)
    preview = _gate("--run", "run-1")
    assert preview.exit_code == 0 and "PR #5" in preview.output
    for flags in (["--yes"], ["--artifact-pin", "a" * 40]):
        result = _gate("--run", "run-1", *flags)
        assert result.exit_code == 2
        assert "terminal" in result.output


def test_a_preview_names_a_forge_it_cannot_read(gate_repo: Path, monkeypatch) -> None:
    """A preview off a terminal reads the forge: a refused host is a named refusal (exit 2),
    never a traceback."""
    from fr.gh import GhHostRefusedError
    from fr.ops import gate as engine

    def refused(g: Any) -> Any:
        raise GhHostRefusedError("GitHub host 'localhost' is not one gh is logged into")

    monkeypatch.setattr(ops_gate_cmd, "_interactive", lambda: False)
    monkeypatch.setattr(engine, "preview", refused)
    result = _gate("--run", "run-1")
    assert result.exit_code == 2, result.output
    assert "cannot read PR #5 of derio-net/super-fr" in result.output
    assert "'localhost' is not one gh is logged into" in result.output
    assert not isinstance(result.exception, GhHostRefusedError)


def test_its_interactivity_is_the_artifact_gates_predicate(monkeypatch) -> None:
    monkeypatch.setattr("fr.artifacts.trigger.is_interactive", lambda: False)
    assert ops_gate_cmd._interactive() is False
    monkeypatch.setattr("fr.artifacts.trigger.is_interactive", lambda: True)
    assert ops_gate_cmd._interactive() is True


def test_without_yes_it_previews_the_eight_stages(gate_repo: Path) -> None:
    result = _gate("--run", "run-1")
    assert result.exit_code == 0, result.output
    for n in range(1, 9):
        assert f" {n}. " in result.output
    assert "PR #5" in result.output and "chore/ops-p" in result.output
    assert "nothing done" in result.output


def test_an_unknown_run_is_refused(gate_repo: Path) -> None:
    result = _gate("--run", "nope")
    assert result.exit_code == 2 and "nope" in result.output


def test_a_run_with_no_pr_is_refused(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path / "r")
    _with_run(root, pr=None)
    monkeypatch.chdir(root)
    monkeypatch.setattr(ops_gate_cmd, "_interactive", lambda: True)
    result = _gate("--run", "run-1")
    assert result.exit_code == 2 and "PR" in result.output


def test_a_delivered_planless_debug_run_is_not_an_ops_target(gate_repo: Path) -> None:
    save_run_state(
        gate_repo,
        RunState(
            run="debug-1",
            workflow="fr-debugging@1",
            branch="fix/x",
            started="2026-12-18T00:00:00Z",
            cursor="deliver",
            steps={
                "debug": StepRecord(state="done", emitted={"debug": "debug/x.md"}),
                "review": StepRecord(state="done"),
                "deliver": StepRecord(
                    state="done", emitted={"pr": "https://github.com/o/r/pull/5"}
                ),
            },
        ),
    )
    result = _gate("--run", "debug-1", "--gate", "ops-pre")
    assert result.exit_code == 2 and "run debug-1 recorded no plan" in result.output


def test_two_ops_profiles_need_profile(gate_repo: Path) -> None:
    profiles_file(gate_repo).write_text(
        "profiles:\n  a: {ops: true}\n  b: {ops: true}\ndefault: a\n"
    )
    result = _gate("--run", "run-1")
    assert result.exit_code == 2 and "--profile" in result.output
    assert _gate("--run", "run-1", "--profile", "b").exit_code == 0


def test_no_ops_profile_is_refused_naming_scaffold(gate_repo: Path) -> None:
    profiles_file(gate_repo).write_text("profiles:\n  dev: {}\n")
    result = _gate("--run", "run-1")
    assert result.exit_code == 2 and "fr init scaffold --ops" in result.output
    flat = " ".join(result.output.split())
    assert "fr init scaffold --ops --profile" in flat and "--purpose" in flat
    assert "new branch" in flat and "default branch" in flat


def test_seal_help_says_target_is_the_quoted_path() -> None:
    flat = " ".join(
        runner.invoke(app, ["ops", "seal", "--help"], env={"COLUMNS": "1000"}).output.split()
    )
    assert "target's name" not in flat
    assert "{target} the target's path, shell-quoted." in flat


def test_plan_rework_help_names_live_or_archived_parents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)  # not this repo, whose `fr` worktree fr would make
    flat = " ".join(
        runner.invoke(app, ["plan", "rework", "--help"], env={"COLUMNS": "1000"}).output.split()
    )
    assert "Complete + archived" not in flat
    assert (
        "Path to the parent plan folder: live under plans/, or archived under "
        "implemented/plans/ or archived-plans/. It may be complete or not." in flat
    )


# ------------------------------------------------------------- fr ops status --ready


READY_OPS = """schema_version: 1
ops:
  - {id: pre, summary: s, phase: pre-merge, check: 'true'}
  - {id: live, summary: s, phase: post-merge, check: 'false', ready: 'true'}
  - {id: later, summary: s, phase: post-merge, check: 'false', ready: 'echo not built; exit 1'}
"""


def test_status_ready_reports_each_ready_probe(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path, READY_OPS)
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["ops", "status", "--plan", PLAN_REL, "--ready"])
    assert result.exit_code == 1, result.output
    assert "READY" in result.stdout and "live" in result.stdout
    assert "NOT READY" in result.stdout and "not built" in result.stdout
    assert "pre" not in result.stdout.split()


def test_status_ready_exits_0_when_every_ready_passes(tmp_path: Path, monkeypatch) -> None:
    root = _repo(tmp_path, READY_OPS.replace("echo not built; exit 1", "true"))
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["ops", "status", "--plan", PLAN_REL, "--ready"])
    assert result.exit_code == 0, result.output


# ---------------------------------------------------------------- the gitseam pieces


def _commit(root: Path, name: str, msg: str) -> str:
    (root / name).write_text(msg)
    _git(root, "add", "-A")
    _git(root, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", msg)
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()


def test_rebase_onto_replays_only_the_ops_branch_commits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.gitseam import Worktree

    # `git rebase` writes commits: CI runners have no global identity to lend it.
    for var, value in (
        ("GIT_COMMITTER_NAME", "t"),
        ("GIT_COMMITTER_EMAIL", "t@t"),
        ("GIT_AUTHOR_NAME", "t"),
        ("GIT_AUTHOR_EMAIL", "t@t"),
    ):
        monkeypatch.setenv(var, value)

    root = tmp_path / "g"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    base = _commit(root, "a", "base")
    _git(root, "switch", "-q", "-c", "feat")
    pr_head = _commit(root, "f", "feature")
    _git(root, "switch", "-q", "-c", "ops")
    _commit(root, "evidence", "evidence")
    _git(root, "switch", "-q", "main")
    _git(root, "reset", "-q", "--hard", base)
    (root / "f").write_text("feature")  # the squash of the feature
    _commit(root, "f", "feature squashed")
    _git(root, "switch", "-q", "ops")
    Worktree(root).rebase_onto("main", pr_head)
    log = subprocess.run(
        ["git", "-C", str(root), "log", "--format=%s", "main..HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.split("\n")  # fmt: skip
    assert [s for s in log if s] == ["evidence"]


def test_ask_reads_one_line_from_the_terminal() -> None:
    from fr.ops.apply import TtyPrompt

    master, slave = pty.openpty()
    try:
        os.write(master, b"ran it worked\n")
        answer = TtyPrompt(tty=os.ttyname(slave)).ask("step 1?")
        assert answer == "ran it worked"
    finally:
        os.close(master)
        os.close(slave)


def test_confirm_reads_the_answer_from_the_terminal() -> None:
    """p4: `TtyPrompt.confirm` opened the tty in text "r+" mode and read nothing back, so
    every terminal confirmation (apply without --yes, attest, the merge) read as "no"."""
    from fr.ops.apply import TtyPrompt

    for typed, want in ((b"y\n", True), (b"n\n", False)):
        master, slave = pty.openpty()
        try:
            os.write(master, typed)
            assert TtyPrompt(tty=os.ttyname(slave)).confirm("go?") is want
        finally:
            os.close(master)
            os.close(slave)


def test_git_revisions_follow_end_of_options(monkeypatch, tmp_path: Path) -> None:
    """p4-gate-state-host-side: a revision is never read as a git option."""
    from fr.commands.ops_gate_cmd import HostCheckout
    from fr.triage import gitseam

    seen: list[list[str]] = []
    monkeypatch.setattr(gitseam, "git_ok", lambda args, cwd: seen.append(args) or True)
    monkeypatch.setattr(gitseam, "git", lambda args, cwd: seen.append(args) or "")
    gitseam.Worktree(tmp_path).rebase_onto("origin/main", "a" * 40)
    HostCheckout(tmp_path).changed_paths("origin/main", "a" * 40, [".devcontainer/ops"])
    for argv in seen:
        if "a" * 40 in argv:
            assert argv.index("--end-of-options") < argv.index("a" * 40), argv
    assert any(a[0] == "rebase" for a in seen) and any(a[0] == "diff" for a in seen)


def test_changed_paths_are_what_the_pr_changed_not_what_main_gained(tmp_path: Path) -> None:
    """gh#1266: stage 1 asks which pinned paths the PR changes. A profile change that
    merged to the default branch AFTER the PR forked is not the PR's, so the diff is
    from the merge base (`main...head`), never from main's tip (`main head`)."""
    from fr.commands.ops_gate_cmd import HostCheckout

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.email=t@t", "-c", "user.name=t", *args],
            check=True, capture_output=True, text=True,
        ).stdout.strip()  # fmt: skip

    git("init", "-q", "-b", "main")
    (tmp_path / "README").write_text("seed\n")
    git("add", "-A")
    git("commit", "-qm", "seed")
    git("checkout", "-qb", "feat")
    (tmp_path / "app.py").write_text("x = 1\n")
    git("add", "-A")
    git("commit", "-qm", "the PR's own change")
    head = git("rev-parse", "HEAD")
    git("checkout", "-q", "main")
    (tmp_path / ".devcontainer" / "ops").mkdir(parents=True)
    (tmp_path / ".devcontainer" / "ops" / "devcontainer.json").write_text("{}\n")
    git("add", "-A")
    git("commit", "-qm", "the ops profile, in its own PR")
    pinned = [".devcontainer/ops"]

    host = HostCheckout(tmp_path)
    assert host.changed_paths("main", head, pinned) == []
    # ...yet the PR head's copy is not main's: a workspace cut there would run it.
    assert host.differing_paths("main", head, pinned) == [".devcontainer/ops/devcontainer.json"]
    tip = git("rev-parse", "main")
    assert host.rev_parse("main") == tip
    assert host.differing_paths("main", tip, pinned) == []
    assert host.rev_parse("no-such-branch") is None

    git("checkout", "-q", "feat")
    (tmp_path / ".devcontainer" / "ops").mkdir(parents=True)
    (tmp_path / ".devcontainer" / "ops" / "devcontainer.json").write_text('{"x": 1}\n')
    git("add", "-A")
    git("commit", "-qm", "the PR rewrites the profile")
    head = git("rev-parse", "HEAD")
    assert HostCheckout(tmp_path).changed_paths("main", head, pinned) == [
        ".devcontainer/ops/devcontainer.json"
    ]


def test_the_ops_branch_push_is_leased(monkeypatch, tmp_path: Path) -> None:
    """p4-r11 correction: the first push creates the branch (refusing one that exists);
    every later one is leased on the sha fr last pushed, never a bare --force."""
    from fr.commands.ops_gate_cmd import OpsWorkspace
    from fr.triage import gitseam

    seen: list[list[str]] = []
    exists = [False]
    monkeypatch.setattr(gitseam, "git", lambda args, cwd: seen.append(args) or "")
    monkeypatch.setattr(gitseam, "git_ok", lambda args, cwd: exists[0])
    ws = OpsWorkspace(tmp_path)
    ws.push("chore/ops-p")
    ws.push("chore/ops-p", lease="a" * 40)
    assert seen == [
        ["push", "origin", "HEAD:refs/heads/chore/ops-p"],
        ["push", f"--force-with-lease=refs/heads/chore/ops-p:{'a' * 40}", "origin",
         "HEAD:refs/heads/chore/ops-p"],
    ]  # fmt: skip
    exists[0] = True
    with pytest.raises(gitseam.GitError, match="already has"):
        ws.push("chore/ops-p")


def test_the_host_materialises_the_head_paths_skipping_absent_ones(tmp_path: Path) -> None:
    """spec 2026-11-01-ops-gate-probes R5: the scratch tree stage 1 reads the gap from."""
    import shutil
    import subprocess

    from fr.commands.ops_gate_cmd import HostCheckout

    repo = tmp_path / "repo"
    (repo / f"{ARTIFACT_ROOT}/plans/p").mkdir(parents=True)
    (repo / f"{ARTIFACT_ROOT}/plans/p/ops.yaml").write_text("schema_version: 2\nnone: x\n")
    (repo / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (repo / f"{ARTIFACT_ROOT}/specs/s.md").write_text("# S\n")
    (repo / "other.txt").write_text("not asked for\n")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-qm", "x"],
        check=True,
    )  # fmt: skip
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    (repo / f"{ARTIFACT_ROOT}/specs/s.md").write_text("# changed after the commit\n")
    out = HostCheckout(repo).materialise(
        head, [f"{ARTIFACT_ROOT}/specs", f"{ARTIFACT_ROOT}/plans/p", ".fr"]
    )
    try:
        assert (out / f"{ARTIFACT_ROOT}/specs/s.md").read_text() == "# S\n"
        assert (out / f"{ARTIFACT_ROOT}/plans/p/ops.yaml").is_file()
        assert not (out / "other.txt").exists() and not (out / ".fr").exists()
    finally:
        shutil.rmtree(out)


def _committed_repo(tmp_path: Path, files: dict[str, str]) -> tuple[Path, str]:
    import subprocess

    repo = tmp_path / "repo"
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-qm", "x"],
        check=True,
    )  # fmt: skip
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    return repo, head


def test_the_host_materialises_a_non_ascii_path(tmp_path: Path) -> None:
    """review p1-r2: tar keeps names raw, so a C-quoted ls-tree name never reaches git show."""
    import shutil

    from fr.commands.ops_gate_cmd import HostCheckout

    repo, head = _committed_repo(tmp_path, {f"{ARTIFACT_ROOT}/specs/café-é.md": "# É\n"})
    out = HostCheckout(repo).materialise(head, [f"{ARTIFACT_ROOT}/specs"])
    try:
        assert (out / f"{ARTIFACT_ROOT}/specs/café-é.md").read_text() == "# É\n"
    finally:
        shutil.rmtree(out)


def test_the_host_removes_its_scratch_tree_when_git_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """review p1-r3: a git failure mid-materialise leaves no temporary directory behind."""
    import tempfile

    from fr.commands.ops_gate_cmd import HostCheckout
    from fr.triage import gitseam

    repo, head = _committed_repo(tmp_path, {f"{ARTIFACT_ROOT}/specs/s.md": "# S\n"})
    made: list[str] = []
    real = tempfile.mkdtemp

    def mkdtemp(**kw: str) -> str:
        made.append(real(**kw))
        return made[-1]

    def boom(*_a: object, **_k: object) -> bytes:
        raise gitseam.GitError("archive failed")

    monkeypatch.setattr(tempfile, "mkdtemp", mkdtemp)
    monkeypatch.setattr(gitseam, "git_bytes", boom)
    with pytest.raises(gitseam.GitError):
        HostCheckout(repo).materialise(head, [f"{ARTIFACT_ROOT}/specs"])
    assert made and not Path(made[0]).exists()


def test_the_host_refuses_an_archive_member_outside_its_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """review p1-r4: a crafted `..` entry never writes outside the scratch tree."""
    import io
    import tarfile

    from fr.commands.ops_gate_cmd import HostCheckout
    from fr.triage import gitseam

    repo, head = _committed_repo(tmp_path, {f"{ARTIFACT_ROOT}/specs/s.md": "# S\n"})
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        data = b"escaped\n"
        info = tarfile.TarInfo("../../escaped.txt")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    monkeypatch.setattr(gitseam, "git_bytes", lambda *_a, **_k: buf.getvalue())
    with pytest.raises(gitseam.GitError, match="outside the tree"):
        HostCheckout(repo).materialise(head, [f"{ARTIFACT_ROOT}/specs"])
    assert not (tmp_path / "escaped.txt").exists()


def _origin_with(tmp_path: Path, triage: str | None) -> Path:
    """A clone whose `origin/main` carries `.fr/triage.yaml` = *triage* (None: no file)."""

    def git(cwd: Path, *args: str) -> None:
        subprocess.run(
            ["git", "-C", str(cwd), "-c", "user.email=t@t", "-c", "user.name=t", *args],
            check=True, capture_output=True, text=True,
        )  # fmt: skip

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    seed = tmp_path / "seed"
    subprocess.run(["git", "clone", "-q", str(origin), str(seed)], check=True,
                   capture_output=True)  # fmt: skip
    git(seed, "checkout", "-qb", "main")
    (seed / "README").write_text("x\n")
    if triage is not None:
        (seed / ".fr").mkdir()
        (seed / ".fr" / "triage.yaml").write_text(triage)
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "seed")
    git(seed, "push", "-q", "origin", "main")
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True,
                   capture_output=True)  # fmt: skip
    return clone


def test_queue_configured_is_true_false_or_a_read_error(tmp_path: Path) -> None:
    """l-errors-r5: a config that cannot be read stops stage 2, never reads as "no queue"."""
    from fr.commands.ops_gate_cmd import HostCheckout
    from fr.ops.gate import StageFailed

    assert HostCheckout(_origin_with(tmp_path / "a", "queue:\n  ci: push\n")).queue_configured(
        "main") is True  # fmt: skip
    assert HostCheckout(_origin_with(tmp_path / "b", None)).queue_configured("main") is False
    assert HostCheckout(_origin_with(tmp_path / "c", "post_merge: []\n")).queue_configured(
        "main") is False  # fmt: skip
    with pytest.raises(StageFailed, match="cannot read .fr/triage.yaml"):
        HostCheckout(_origin_with(tmp_path / "d", "queue: [unclosed\n")).queue_configured("main")
    broken = _origin_with(tmp_path / "e", "queue:\n  ci: push\n")
    subprocess.run(["git", "-C", str(broken), "remote", "set-url", "origin",
                    str(tmp_path / "nowhere.git")], check=True)  # fmt: skip
    with pytest.raises(StageFailed, match="nothing released"):
        HostCheckout(broken).queue_configured("main")  # the fetch fails: not "merge by hand"


# ---------------------------------------------- the refresh's merge (ops-gate-truth R3)


def _out(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def origin_and_ops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """An origin whose main moves after an ops branch was cut from it in a clone."""
    for var, value in (
        ("GIT_COMMITTER_NAME", "t"),
        ("GIT_COMMITTER_EMAIL", "t@t"),
        ("GIT_AUTHOR_NAME", "t"),
        ("GIT_AUTHOR_EMAIL", "t@t"),
    ):
        monkeypatch.setenv(var, value)
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    _commit(origin, "ops.yaml", "apply: old\n")
    ops = tmp_path / "ops"
    _git(tmp_path, "clone", "-q", str(origin), str(ops))
    _git(ops, "switch", "-q", "-c", "chore/ops-p")
    _commit(ops, "evidence", "evidence\n")
    return origin, ops


def test_merge_commit_fetches_and_merges_with_a_two_parent_commit(
    origin_and_ops: tuple[Path, Path],
) -> None:
    from fr.commands.ops_gate_cmd import OpsWorkspace

    origin, ops = origin_and_ops
    fixed = _commit(origin, "ops.yaml", "apply: fixed\n")
    before = _out(ops, "rev-parse", "HEAD")
    head = OpsWorkspace(ops).merge_commit(fixed, "chore(ops): bring p up to date")
    assert head == _out(ops, "rev-parse", "HEAD")
    assert _out(ops, "rev-list", "--parents", "-n1", "HEAD").split()[1:] == [before, fixed]
    assert _out(ops, "log", "-1", "--format=%s") == "chore(ops): bring p up to date"
    assert (ops / "ops.yaml").read_text() == "apply: fixed\n"
    assert (ops / "evidence").is_file()


def test_a_conflicting_merge_is_aborted_and_names_the_paths(
    origin_and_ops: tuple[Path, Path],
) -> None:
    from fr.commands.ops_gate_cmd import OpsWorkspace
    from fr.ops.gate import MergeConflict

    origin, ops = origin_and_ops
    fixed = _commit(origin, "ops.yaml", "apply: fixed on main\n")
    _commit(ops, "ops.yaml", "apply: edited on the ops branch\n")
    before = _out(ops, "rev-parse", "HEAD")
    with pytest.raises(MergeConflict) as exc:
        OpsWorkspace(ops).merge_commit(fixed, "m")
    assert exc.value.paths == ("ops.yaml",)
    assert _out(ops, "rev-parse", "HEAD") == before
    assert _out(ops, "status", "--porcelain") == ""
    assert (ops / "ops.yaml").read_text() == "apply: edited on the ops branch\n"


def test_merge_commit_of_a_ref_already_merged_commits_nothing(
    origin_and_ops: tuple[Path, Path],
) -> None:
    from fr.commands.ops_gate_cmd import OpsWorkspace

    _, ops = origin_and_ops
    before = _out(ops, "rev-parse", "HEAD")
    assert OpsWorkspace(ops).merge_commit(_out(ops, "rev-parse", "origin/main"), "m") == before
    assert _out(ops, "rev-parse", "HEAD") == before


def test_merge_commit_merges_the_pinned_sha_not_a_moved_tip(
    origin_and_ops: tuple[Path, Path],
) -> None:
    """Review p1-sec-r1: origin moves after the refresh diffed it; the merge still takes the
    commit the operator confirmed, though its own fetch sees the newer tip."""
    from fr.commands.ops_gate_cmd import OpsWorkspace

    origin, ops = origin_and_ops
    confirmed = _commit(origin, "ops.yaml", "apply: fixed\n")
    _git(ops, "fetch", "-q", "origin")
    _commit(origin, "ops.yaml", "apply: moved after the question\n")
    OpsWorkspace(ops).merge_commit(confirmed, "m")
    assert _out(ops, "rev-parse", "HEAD^2") == confirmed
    assert (ops / "ops.yaml").read_text() == "apply: fixed\n"


@pytest.mark.parametrize("what", ["ref", "blob"])
def test_merge_commit_refuses_anything_but_a_commit_sha(
    origin_and_ops: tuple[Path, Path], what: str
) -> None:
    from fr.commands.ops_gate_cmd import OpsWorkspace
    from fr.triage.gitseam import GitError

    _, ops = origin_and_ops
    before = _out(ops, "rev-parse", "HEAD")
    arg = "origin/main" if what == "ref" else _out(ops, "rev-parse", "HEAD:evidence")
    with pytest.raises(GitError, match="nothing merged"):
        OpsWorkspace(ops).merge_commit(arg, "m")
    assert _out(ops, "rev-parse", "HEAD") == before


def test_is_ancestor_says_whether_the_ops_branch_holds_the_sha(
    origin_and_ops: tuple[Path, Path],
) -> None:
    """Review p1-r5: a merge of a commit the branch already holds would change nothing."""
    from fr.commands.ops_gate_cmd import OpsWorkspace

    origin, ops = origin_and_ops
    ws = OpsWorkspace(ops)
    assert ws.is_ancestor(_out(ops, "rev-parse", "origin/main"))
    assert not ws.is_ancestor(_commit(origin, "ops.yaml", "apply: new\n"))


def test_l_security_r4_head_files_lists_the_folder_at_the_ref(tmp_path: Path) -> None:
    import subprocess

    from fr.commands.ops_gate_cmd import head_files

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(tmp_path), *args], check=True,
                              capture_output=True, text=True).stdout.strip()  # fmt: skip

    git("init", "-q")
    (tmp_path / "f").mkdir()
    (tmp_path / "f" / "a.yaml").write_text("a")
    (tmp_path / "f" / "sub").mkdir()
    (tmp_path / "f" / "sub" / "b.yaml").write_text("b")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x")
    sha = git("rev-parse", "HEAD")
    (tmp_path / "f" / "a.yaml").unlink()  # the working tree no longer has it; the ref does

    assert head_files(tmp_path, sha, "f") == ["f/a.yaml", "f/sub"]
    assert head_files(tmp_path, sha, "absent") == []


def test_a_handoff_exits_0(gate_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R7: a hand-off to the tester walker is no failure; its command is the last line."""
    from fr.ops import gate as engine

    def handed_off(g: Any) -> Any:
        g.say("stage 7 (tester hand-off): done")
        g.say("next: fr tester gate --run run-1")
        return engine.GateResult(True, (4, 5, 6, 7), handoff="fr tester gate --run run-1")

    monkeypatch.setattr(engine, "run", handed_off)
    result = _gate("--run", "run-1", "--yes")
    assert result.exit_code == 0, result.output
    assert result.output.strip().splitlines()[-1] == "next: fr tester gate --run run-1"


def test_the_workspace_reads_the_remote_head_of_a_branch(tmp_path: Path) -> None:
    """R14: `remote_head` is `git ls-remote origin refs/heads/<branch>`, None when absent."""
    import subprocess

    from fr.commands.ops_gate_cmd import OpsWorkspace

    def run(cwd: Path, *argv: str) -> str:
        done = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *argv],
            cwd=cwd, capture_output=True, text=True, check=True,
        )  # fmt: skip
        return done.stdout.strip()

    origin = tmp_path / "origin.git"
    run(tmp_path, "init", "-q", "--bare", str(origin))
    clone = tmp_path / "clone"
    run(tmp_path, "clone", "-q", str(origin), str(clone))
    run(clone, "commit", "-q", "--allow-empty", "-m", "one")
    ws = OpsWorkspace(clone)
    assert ws.remote_head("chore/ops-p") is None
    ws.push("chore/ops-p")
    assert ws.remote_head("chore/ops-p") == run(clone, "rev-parse", "HEAD")


def test_the_workspace_tells_a_default_branch_commit_from_one_this_run_added(
    tmp_path: Path,
) -> None:
    """`in_default` is `git merge-base --is-ancestor <sha> origin/<default>` (review p7-r5)."""
    import subprocess

    from fr.commands.ops_gate_cmd import OpsWorkspace

    def run(cwd: Path, *argv: str) -> str:
        done = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *argv],
            cwd=cwd, capture_output=True, text=True, check=True,
        )  # fmt: skip
        return done.stdout.strip()

    origin = tmp_path / "origin.git"
    run(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    clone = tmp_path / "clone"
    run(tmp_path, "clone", "-q", str(origin), str(clone))
    run(clone, "commit", "-q", "--allow-empty", "-m", "on main")
    run(clone, "push", "-q", "origin", "HEAD:refs/heads/main")
    on_main = run(clone, "rev-parse", "HEAD")
    run(clone, "commit", "-q", "--allow-empty", "-m", "ops work")
    ops = run(clone, "rev-parse", "HEAD")
    ws = OpsWorkspace(clone)
    assert ws.in_default(on_main, "main") is True
    assert ws.in_default(ops, "main") is False


@pytest.mark.parametrize(("bring_in", "counts"), [("main", True), ("side", False)])
def test_stage_3s_succession_is_judged_against_main_before_the_landing(
    tmp_path: Path, bring_in: str, counts: bool
) -> None:
    """Lens l-security-r2, at stage 3 (`merged_head`): after the PR merged, a clean merge of the
    author's own side branch after the verified head is no succession, while a merge of main as
    it then stood is one."""
    from fr.commands.ops_gate_cmd import HostCheckout

    from tests.unit.test_gitseam_patch_id import _commit, _git, _land, _publish_main

    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "--quiet", "--initial-branch=main")
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(root, "config", k, v)
    (root / "code.py").write_text("x = 1\n")
    _commit(root, "seed")
    _git(root, "checkout", "--quiet", "-b", "feat")
    (root / "code.py").write_text("x = 2\n")
    verified = _commit(root, "feat")
    _git(root, "checkout", "--quiet", "-b", "side", "main")
    (root / "side.txt").write_text("unreviewed\n")
    _commit(root, "side")
    _git(root, "checkout", "--quiet", "main")
    (root / "other.txt").write_text("main moved\n")
    _commit(root, "main moves")
    _publish_main(root)
    _git(root, "checkout", "--quiet", "feat")
    _git(root, "merge", "--quiet", "--no-edit", bring_in)
    merged = _git(root, "rev-parse", "HEAD")
    _land(root)

    assert HostCheckout(root).clean_succession(verified, merged) is counts
