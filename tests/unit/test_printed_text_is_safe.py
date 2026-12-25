"""What fr prints of a configuration branch, a remote URL or git's own words holds no terminal
escape (super-fr#2205) and no credential (super-fr#2206)."""

from __future__ import annotations

import os
import subprocess
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fr.artifacts.structure import validate_profiles
from fr.config import degraded, protection
from fr.config.space import quiet_config_space
from fr.isolation.types import profiles_config
from fr.placement import quiet, stealth
from fr.placement.stealth import StealthRef
from fr.settings import SettingsError

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_config_protection_executors import _quiet_with_config

TOKEN = "ghp_" + "A" * 36
URL = f"https://x-access-token:{TOKEN}@git.example.com/o/r.git"
ESCAPES = "\x1b[2J\u202e\nall valid"
KEY = '"\\e[2J\\u202e\\nall valid"'


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "home").mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    protection.forget()
    stealth.reset_caches()
    degraded._SAID.clear()


def test_a_dropped_profile_key_is_printed_escaped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = f"schema_version: 3\nprofiles: {{dev: {{purpose: d}}}}\ndefault: dev\n{KEY}: 1\n"
    profiles_config(_quiet_with_config(tmp_path, {".fr/profiles.yaml": text}))
    err = capsys.readouterr().err
    assert "\\x1b[2J\\u202e\\nall valid" in err
    assert not any(line.startswith("all valid") for line in err.splitlines())


@pytest.mark.parametrize(
    "body",
    [
        f"profiles: {{{KEY}: {{purpose: p, reach: 7}}}}\n",
        f"profiles: {{{KEY}: {{purpose: p, ops: true, gates: 7}}}}\n",
        f"profiles: {{dev: {{purpose: p}}}}\n{KEY}: 1\n",
    ],
    ids=["reach", "gates", "top-level"],
)
def test_profile_names_in_a_validation_message_are_escaped(tmp_path: Path, body: str) -> None:
    path = tmp_path / ".fr" / "profiles.yaml"
    path.parent.mkdir()
    path.write_text("schema_version: 3\n" + body)
    problems = validate_profiles(path)
    assert any("\\x1b[2J" in p for p in problems)
    assert not any(ch in p for p in problems for ch in "\x1b\u202e\n")


def test_validate_artifacts_prints_every_message_escaped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts import validate
    from fr.cli import app
    from typer.testing import CliRunner

    root = make_repo(tmp_path)
    issue = validate.ValidationIssue(kind="spec", path=root / "x.md", message=f"bad {ESCAPES}")
    report = validate.ValidationReport(checked=1, issues=(issue,))
    monkeypatch.setattr(validate, "validate_repo", lambda *_a, **_k: report)
    monkeypatch.chdir(root)
    done = CliRunner().invoke(app, ["validate", "artifacts"])
    assert done.exit_code == 1
    assert "\\x1b[2J\\u202e" in done.stderr
    assert "\x1b" not in done.stderr


# --- credentials ----------------------------------------------------------------------------


def _said(call: Callable[[], object]) -> str:
    with pytest.raises(SettingsError) as raised:
        call()
    return str(raised.value)


def _answering(code: int) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(argv: list[str], *_a: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, code, "", f"fatal: no access to {URL}")

    return run


REF = StealthRef(URL, "main")


@pytest.mark.parametrize(
    "call",
    [
        lambda root: stealth.check_reachable(REF, root),
        lambda root: stealth._fetch(root, REF),
        lambda root: stealth.ensure_worktree(root, REF),
        lambda root: stealth._remote_has(REF, root),
    ],
    ids=["reachable", "fetch", "clone", "remote-has"],
)
def test_a_stealth_refusal_holds_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: Callable[[Path], object]
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.setattr(stealth, "network", _answering(128))
    said = _said(lambda: call(root))
    assert TOKEN not in said
    assert "git.example.com/o/r.git" in said


def test_a_missing_tracking_branch_is_named_without_the_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stealth, "network", _answering(2))
    said = _said(lambda: stealth.check_reachable(REF, tmp_path))
    assert TOKEN not in said and "has no branch 'main'" in said


def test_the_configuration_fetch_refusal_holds_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(quiet, "_default_network", lambda _r: _answering(128))
    said = _said(lambda: protection._fetch(tmp_path, "fr-config", "refs/x", "read it", None))
    assert TOKEN not in said and "cannot fetch fr-config" in said


def test_the_origin_refusal_holds_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    git(root, "remote", "set-url", "origin", URL)
    monkeypatch.setattr(protection, "_target", lambda _s: ("other/repo", "fr-config"))
    said = _said(lambda: protection._check_origin(quiet_config_space(root), root, "read it"))
    assert TOKEN not in said and "git.example.com/o/r.git" in said


def test_the_shown_ref_is_for_reading_only() -> None:
    assert REF.shown == "https://git.example.com/o/r.git@main"
    assert REF.text == f"{URL}@main"  # what git and the marker use
    scp = StealthRef("git@example.com:me/track.git", "main")
    assert scp.shown == scp.text


def _visibility(ref_repo: str, target: str) -> Callable[[Path], object]:
    return lambda root: stealth.check_privacy(StealthRef(ref_repo, "main"), target)


@pytest.mark.parametrize(
    ("answers", "ref_repo", "target"),
    [
        ((None, None), URL, "."),
        ((None, "private"), "/tmp/track.git", URL),
        (("private", "public"), "https://x.example/t.git", URL),
    ],
    ids=["tracking-unreadable", "target-unreadable", "more-visible"],
)
def test_the_privacy_refusal_holds_no_credential(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    answers: tuple[str | None, str | None],
    ref_repo: str,
    target: str,
) -> None:
    monkeypatch.setattr(stealth, "visibility", lambda repo, _c: answers[repo != URL])
    said = _said(lambda: _visibility(ref_repo, target)(tmp_path))
    assert TOKEN not in said and "git.example.com/o/r.git" in said


def test_a_workspace_on_another_tracking_repo_is_named_without_the_credential(
    tmp_path: Path,
) -> None:
    from fr.run.workspace import RunWorkspaceError, _same_stealth

    with pytest.raises(RunWorkspaceError) as raised:
        _same_stealth("stealth", f"{URL}@old", REF, tmp_path)
    assert TOKEN not in str(raised.value) and "o/r.git@old" in str(raised.value)


def test_a_ref_that_is_none_is_refused_without_the_credential() -> None:
    assert TOKEN not in _said(lambda: stealth.parse_ref(URL + "@x:y"))


def test_the_command_that_finishes_a_move_holds_no_credential_and_still_finishes_it() -> None:
    from fr.placement import resume

    state = {"to": "stealth", "from": "repo", "tracking": f"{URL}@main", "done": []}
    shown = resume.command(state)
    assert TOKEN not in shown and REF.shown in shown
    assert resume.same_move(state, "stealth", REF.shown, None)
    assert resume.same_move(state, "stealth", REF.text, None)
    assert not resume.same_move(state, "stealth", "https://git.example.com/o/r.git@other", None)


def test_a_command_takes_a_ref_as_it_is_or_none_of_it() -> None:
    """A masked URL names another clone, so a command never holds one."""
    assert "://" not in stealth.command_ref(REF.text) and TOKEN not in stealth.command_ref(REF.text)
    for plain in (
        "git@example.com:me/t.git@main",
        "ssh://git@example.com/me/t@main",
        "/tmp/t@main",
    ):
        assert stealth.command_ref(plain) == plain


def test_two_refs_that_differ_in_credentials_are_not_told_apart_by_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.isolation import types

    root = make_repo(tmp_path)
    kept = types.carried_state(
        root, "feat/x", root, "dev", "worktree", placement="stealth", tracking=REF.text
    )
    types.save_state(kept)
    with pytest.raises(types.IsolationError) as raised:
        types.carried_state(
            root, "feat/x", root, "dev", "worktree", placement="stealth", tracking=REF.shown
        )
    assert "other credentials" in str(raised.value)
    assert TOKEN not in str(raised.value) and "isolation down" not in str(raised.value)


def test_a_failed_copy_to_the_tracking_repo_holds_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from fr.placement import drift
    from fr.triage import gitseam

    def push(*_a: object, **_k: object) -> bool:
        raise gitseam.GitError(f"fatal: no access to {URL}")

    root = make_repo(tmp_path)
    monkeypatch.setattr(stealth, "check_privacy", lambda *_a, **_k: None)
    monkeypatch.setattr(gitseam, "push_ref_cas", push)
    place = SimpleNamespace(repo=root, name="the tracking branch", ref="refs/heads/main")
    said = _said(lambda: drift._push_stealth(root, REF, place, "0" * 40))  # type: ignore[arg-type]
    assert TOKEN not in said and "git.example.com/o/r.git" in said


class _Unauthorized(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="x"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_a: object) -> None:
        pass


@pytest.fixture
def refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A repo whose origin answers 401 to an expired token: git repeats the URL's userinfo in
    `could not read Password for ...`."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Unauthorized)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in ("GIT_ASKPASS", "SSH_ASKPASS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    root = make_repo(tmp_path)
    git(root, "config", "credential.helper", "")
    git(root, "config", "core.askPass", "")
    git(root, "remote", "set-url", "origin", f"http://{TOKEN}@127.0.0.1:{server.server_port}/r.git")
    yield root
    server.shutdown()
    server.server_close()


def _raised(call: Callable[[], object]) -> str:
    try:
        call()
    except Exception as exc:  # noqa: BLE001 - each seam has its own error
        return str(exc)
    raise AssertionError("the remote refused nothing")


def _seams(root: Path) -> dict[str, Callable[[], str]]:
    from fr import archive
    from fr.acceptance.amend import fetch_default
    from fr.config import change
    from fr.git import git_answer
    from fr.git_policy.push import run_git
    from fr.isolation.runner import subprocess_runner
    from fr.placement import move_git
    from fr.triage import gitseam

    def fetched() -> str:
        with pytest.raises(subprocess.CalledProcessError) as raised:
            archive._fetch(root, "origin")
        return archive._describe_fetch_failure(raised.value)

    ls = ["ls-remote", "origin"]
    return {
        "git_answer": lambda: git_answer(root, *ls).stderr,
        "run_git": lambda: run_git(root, ls).stderr,
        "gitseam": lambda: _raised(lambda: gitseam._run(["git", *ls], root)),
        "gitseam-coded": lambda: gitseam._run(["git", *ls], root, coded=True)[1],
        "move": lambda: _raised(lambda: move_git._git(root, *ls)),
        "change": lambda: _raised(lambda: change._run(root, *ls)),
        "isolation": lambda: subprocess_runner(["git", *ls], cwd=root).stderr,
        "network": lambda: quiet._default_network(root)(["git", *ls]).stderr,
        "archive": fetched,
        "acceptance": lambda: fetch_default(root, "origin/main") or "",
    }


@pytest.mark.parametrize(
    "seam",
    ["git_answer", "run_git", "gitseam", "gitseam-coded", "move", "change", "isolation", "network",
     "archive", "acceptance"],
)  # fmt: skip
def test_what_git_says_of_a_refused_token_never_holds_it(refused: Path, seam: str) -> None:
    said = _seams(refused)[seam]()
    assert TOKEN not in said
    assert "***@127.0.0.1" in said  # git did repeat the userinfo, so the case is the real one


def test_the_pin_lookup_holds_no_token_that_insteadof_adds(
    refused: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance import pin

    base = git(refused, "remote", "get-url", "origin").strip().removesuffix("r.git")
    config = Path(os.environ["HOME"]) / ".gitconfig"
    config.write_text(f'[url "{base}"]\n\tinsteadOf = https://github.com/\n')
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)
    real = pin.default_ls_remote.real  # type: ignore[attr-defined]  # conftest stubs it
    said = _raised(lambda: real("v1.0.0"))
    assert TOKEN not in said and "***@127.0.0.1" in said


@pytest.mark.parametrize("seam", ["git_answer", "gitseam", "git_ok"])
def test_a_git_call_that_times_out_is_named_without_the_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seam: str
) -> None:
    from fr.git import git_answer
    from fr.triage import gitseam

    def expire(*_a: object, **_k: object) -> None:
        raise subprocess.TimeoutExpired("git", 1)

    calls: dict[str, Callable[[], object]] = {
        "git_answer": lambda: git_answer(tmp_path, "fetch", URL),
        "gitseam": lambda: gitseam._run(["git", "fetch", URL], tmp_path, timeout=1),
        "git_ok": lambda: gitseam.git_ok(["fetch", URL], tmp_path),
    }
    monkeypatch.setattr(subprocess, "run", expire)
    said = _raised(calls[seam])
    assert TOKEN not in said and "git.example.com/o/r.git" in said


def test_push_check_lists_the_remotes_without_a_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.isolation.local import LocalWorktreeDevcontainerTarget
    from fr.isolation.types import carried_state

    root = make_repo(tmp_path)
    git(root, "remote", "set-url", "origin", URL)
    target = LocalWorktreeDevcontainerTarget(root)
    monkeypatch.setattr(target, "_ssh_agent_probe", lambda _s: {})
    listed = target.push_check(carried_state(root, "feat/x", root, "dev", "devcontainer"))
    assert TOKEN not in str(listed) and "git.example.com/o/r.git" in str(listed["remotes"])


@pytest.mark.parametrize("gone", [True, False], ids=["gone", "unreadable"])
def test_the_state_refs_remote_is_named_without_its_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gone: bool
) -> None:
    from types import SimpleNamespace

    from fr.triage import gitseam, scope_config, state_ref

    def fetch(*_a: object) -> None:
        if not gone:
            raise gitseam.GitError("no route")

    monkeypatch.setattr(scope_config, "load_durable", lambda _d: SimpleNamespace(state_repo="o/r"))
    monkeypatch.setattr(state_ref, "_repo", lambda *_a: tmp_path)
    monkeypatch.setattr(gitseam, "fetch_ref", fetch)
    state_ref._write_base(tmp_path, "0" * 40, remote=URL, ref="refs/heads/fr-triage/x")
    said = _raised(lambda: state_ref.ref_lease(tmp_path))
    assert TOKEN not in said and "git.example.com/o/r.git" in said


def test_triage_state_fetch_names_the_remote_without_its_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.cli import app
    from fr.commands import triage_state_cmd
    from typer.testing import CliRunner

    monkeypatch.setattr(triage_state_cmd, "fetch_state", lambda *_a, **_k: None)
    done = CliRunner().invoke(
        app,
        ["triage", "state", "fetch", "--repo", "o/r", "--state-repo", "o/s", "--remote", URL,
         "--dir", str(tmp_path / "state")],
    )  # fmt: skip
    assert done.exit_code == 0, done.output
    assert TOKEN not in done.output and "nothing restored" in done.output
