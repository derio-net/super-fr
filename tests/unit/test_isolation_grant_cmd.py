"""`fr isolation grant request` and `fr isolation grant sign` (spec R4, R5).

The worker prints what a grant would name; the operator signs it on their own machine, only
after typing the confirmation at a terminal. The terminal here is a real pty: the answer is
typed on its master side and the command reads it from the slave device, as it would read
/dev/tty. Every key is a throwaway key made in tmp_path.
"""

from __future__ import annotations

import json
import os
import pty
import subprocess
from pathlib import Path

import pytest
from fr.cli import app
from fr.commands import isolation_grant_cmd
from fr.isolation import grant
from fr.ops.apply import TtyPrompt
from typer.testing import CliRunner

from tests.unit.test_isolation_grant_signers import SLUG, Origin

SESSION = "cse_01abc"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def origin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Origin:
    o = Origin(tmp_path, monkeypatch)
    _git(o.root, "checkout", "-q", "-b", "feat/x")
    (o.root / "a.txt").write_text("a\n")
    _git(o.root, "add", "-A")
    _git(o.root, "commit", "-qm", "work")
    _git(o.root, "push", "-q", "origin", "feat/x")
    monkeypatch.chdir(o.root)
    return o


@pytest.fixture
def cloud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    monkeypatch.setenv("CLAUDE_CODE_REMOTE_SESSION_ID", SESSION)


@pytest.fixture
def key(tmp_path: Path) -> Path:
    path = tmp_path / "operator-key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(path)], check=True)
    return path


def _invoke(*args: str) -> tuple[int, str, str]:
    result = CliRunner().invoke(app, ["isolation", "grant", *args])
    return result.exit_code, result.stdout, result.stderr


# ---------- request ----------


def test_request_prints_one_word_and_a_readable_form(origin: Origin, cloud: None) -> None:
    code, out, _ = _invoke("request")
    assert code == 0, out
    word = next(w for w in out.split() if w.startswith(grant.REQUEST_PREFIX))
    req = grant.Request.from_word(word)
    head = _git(origin.root, "rev-parse", "HEAD")
    assert req == grant.Request("01abc", SLUG, str(origin.root.resolve()), head, "feat/x")
    for value in ("01abc", SLUG, str(origin.root.resolve()), head, "feat/x"):
        assert value in out.replace(word, "")


def test_request_refuses_outside_a_cloud_session(origin: Origin) -> None:
    code, out, err = _invoke("request")
    assert code == 2 and "Cloud session" in err and grant.REQUEST_PREFIX not in out


def test_request_refuses_a_detached_head(origin: Origin, cloud: None) -> None:
    _git(origin.root, "checkout", "-q", "--detach")
    code, _, err = _invoke("request")
    assert code == 2 and "detached" in err


def test_request_refuses_a_linked_worktree(
    origin: Origin, cloud: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    linked = tmp_path / "linked"
    _git(origin.root, "worktree", "add", "-q", "-b", "feat/y", str(linked))
    monkeypatch.chdir(linked)
    code, _, err = _invoke("request")
    assert code == 2 and "linked worktree" in err


# ---------- sign ----------


class PtyPrompt(TtyPrompt):
    """The operator's terminal, as a pty this test types into."""

    def has_terminal(self) -> bool:
        return True


class Terminal:
    def __init__(self) -> None:
        self.master, slave = pty.openpty()
        self.path = os.ttyname(slave)
        self._slave = slave

    def type(self, line: str) -> None:
        os.write(self.master, (line + "\n").encode())

    def screen(self) -> str:
        os.set_blocking(self.master, False)
        out = b""
        try:
            while chunk := os.read(self.master, 4096):
                out += chunk
        except BlockingIOError, OSError:
            pass
        return out.decode(errors="replace")

    def close(self) -> None:
        os.close(self.master)
        os.close(self._slave)


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> Terminal:
    t = Terminal()
    monkeypatch.setattr(isolation_grant_cmd, "_prompt", PtyPrompt(t.path))
    yield t  # type: ignore[misc]
    t.close()


def _request(origin: Origin, **kw: str) -> grant.Request:
    base = {
        "session": SESSION,
        "repo": SLUG,
        "checkout": "/home/user/widgets",
        "revision": _git(origin.root, "rev-parse", "HEAD"),
        "branch": "feat/x",
    }
    base.update(kw)
    return grant.Request(**base)


def _sign(
    req: grant.Request, key: Path, *extra: str, session: str = SESSION
) -> tuple[int, str, str]:
    return _invoke(
        "sign",
        "--request",
        req.word(),
        "--key",
        str(key),
        "--session",
        session,
        "--branch",
        "feat/x",
        *extra,
    )


def test_sign_shows_every_field_then_signs_after_the_confirmation(
    origin: Origin, key: Path, terminal: Terminal
) -> None:
    req = _request(origin)
    terminal.type("sign")
    code, out, err = _sign(req, key, "--hours", "48")
    assert code == 0, err
    screen = terminal.screen()
    for value in (SESSION, SLUG, "/home/user/widgets", req.revision, "feat/x", "operator", "48"):
        assert value in screen
    word = out.strip().splitlines()[-1]
    signed = grant.decode(word)
    g = grant.Grant.parse(signed.text)
    assert g.request == req and g.expires - g.issued == 48 * 3600 and signed.signer == "operator"
    pub = key.with_suffix(".pub").read_text().split()
    line = f'operator namespaces="fr-worker-grant" {pub[0]} {pub[1]}'
    assert grant.verify(signed, {"operator": line}) is None


def test_sign_refuses_any_other_answer(origin: Origin, key: Path, terminal: Terminal) -> None:
    terminal.type("yes")
    code, out, err = _sign(_request(origin), key)
    assert code == 2 and grant.WORD_PREFIX not in out and "not signed" in err


def test_sign_refuses_without_a_terminal(origin: Origin, key: Path) -> None:
    code, out, err = _sign(_request(origin), key)
    assert code == 2 and grant.WORD_PREFIX not in out and "terminal" in err


@pytest.mark.parametrize(
    ("change", "args", "named"),
    [
        ({"session": "cse_other"}, (), "session"),
        ({"branch": "feat/other"}, (), "branch"),
        ({"repo": "derio-net/other"}, (), "derio-net/other"),
        ({"revision": "c" * 40}, (), "no branch on origin"),
        ({}, ("--hours", "0"), "hours"),
        ({}, ("--hours", "73"), "72"),
    ],
)
def test_sign_refuses_and_signs_nothing(
    origin: Origin,
    key: Path,
    terminal: Terminal,
    change: dict[str, str],
    args: tuple[str, ...],
    named: str,
) -> None:
    terminal.type("sign")
    code, out, err = _sign(_request(origin, **change), key, *args)
    assert code == 2, out
    assert named in err and grant.WORD_PREFIX not in out
    assert "sign" not in terminal.screen().replace("sign\r\n", "")  # never asked


def test_sign_refuses_a_commit_only_this_clone_holds(
    origin: Origin, key: Path, terminal: Terminal
) -> None:
    (origin.root / "b.txt").write_text("b\n")
    _git(origin.root, "add", "-A")
    _git(origin.root, "commit", "-qm", "local only")
    terminal.type("sign")
    code, _, err = _sign(_request(origin), key)
    assert code == 2 and "no branch on origin" in err


def test_sign_refuses_a_request_word_that_does_not_parse(origin: Origin, key: Path) -> None:
    raw = json.dumps({"session": "a\x1b[2Jb"}).encode()
    import base64

    word = grant.REQUEST_PREFIX + base64.urlsafe_b64encode(raw).decode()
    code, out, err = _invoke(
        "sign", "--request", word, "--key", str(key), "--session", "a", "--branch", "b"
    )
    assert code == 2 and "\x1b" not in out + err


def test_sign_strips_control_characters_from_what_it_shows(
    origin: Origin, key: Path, terminal: Terminal, monkeypatch: pytest.MonkeyPatch
) -> None:
    req = _request(origin)
    monkeypatch.setattr(isolation_grant_cmd, "_shown", lambda g, signer: "x\x1b]0;evil\x07y")
    terminal.type("no")
    _sign(req, key)
    screen = terminal.screen()
    assert "\x1b]0;" not in screen and "evil" in screen


# ---------- phase 1 review ----------


def test_p1_r10_a_commit_no_origin_branch_holds_any_more_is_refused(
    origin: Origin, key: Path, terminal: Terminal
) -> None:
    _git(origin.root, "checkout", "-q", "-b", "feat/gone")
    (origin.root / "g.txt").write_text("g\n")
    _git(origin.root, "add", "-A")
    _git(origin.root, "commit", "-qm", "gone")
    gone = _git(origin.root, "rev-parse", "HEAD")
    _git(origin.root, "push", "-q", "origin", "feat/gone")
    _git(origin.root, "fetch", "-q", "origin")
    _git(origin.root, "checkout", "-q", "feat/x")
    _git(origin.bare, "branch", "-D", "feat/gone")
    assert _git(origin.root, "rev-parse", "refs/remotes/origin/feat/gone") == gone
    terminal.type("sign")
    code, out, err = _sign(_request(origin, revision=gone), key)
    assert code == 2 and "no branch on origin" in err, err
    assert grant.WORD_PREFIX not in out
    leftover = _git(origin.root, "for-each-ref", "--format=%(refname)", "refs/fr-grant-sign/")
    assert leftover == ""


def test_p1_r10_a_non_branch_ref_under_origin_does_not_count(
    origin: Origin, key: Path, terminal: Terminal
) -> None:
    _git(origin.root, "checkout", "-q", "--detach")
    (origin.root / "f.txt").write_text("f\n")
    _git(origin.root, "add", "-A")
    _git(origin.root, "commit", "-qm", "fork")
    fork = _git(origin.root, "rev-parse", "HEAD")
    _git(origin.root, "update-ref", "refs/remotes/origin/pr/7", fork)
    _git(origin.root, "checkout", "-q", "feat/x")
    terminal.type("sign")
    code, _, err = _sign(_request(origin, revision=fork), key)
    assert code == 2 and "no branch on origin" in err, err


def test_p1_r11_request_outside_quiet_names_why(origin: Origin, cloud: None) -> None:
    origin.push_config({"worker-signers": "# nobody\n"})
    _git(
        origin.root, "fetch", "-q", "origin", "+refs/heads/fr-config:refs/remotes/origin/fr-config"
    )
    code, out, err = _invoke("request")
    assert code == 2 and "quiet" in err and grant.REQUEST_PREFIX not in out


def test_p1_r14_request_for_a_missing_repo_is_a_clean_refusal(
    origin: Origin, cloud: None, tmp_path: Path
) -> None:
    result = CliRunner().invoke(
        app, ["isolation", "grant", "request", "--repo", str(tmp_path / "nope")]
    )
    assert result.exit_code == 2 and not isinstance(result.exception, OSError)


def test_p1_r15_the_prompt_shows_each_value_escaped(
    origin: Origin, key: Path, terminal: Terminal
) -> None:
    req = _request(origin, checkout="/home/user/wïdgets")
    terminal.type("no")
    _sign(req, key)
    screen = terminal.screen()
    assert '"/home/user/w\\u00efdgets"' in screen, screen
    assert f'"{req.revision}"' in screen


def test_p1_r18_request_in_a_clone_without_fr_config_is_printed(
    origin: Origin, cloud: None
) -> None:
    _git(origin.root, "update-ref", "-d", "refs/remotes/origin/fr-config")
    code, out, err = _invoke("request")
    assert code == 0 and grant.REQUEST_PREFIX in out, err


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--session", "<the session you started>"),
        ("--branch", "<the branch you launched>"),
        ("--key", "<your private key>"),
        ("--signer", "<your name in .fr/worker-signers>"),
    ],
)
def test_l_security_r1_sign_refuses_a_placeholder_pasted_unchanged(
    origin: Origin, key: Path, terminal: Terminal, option: str, value: str
) -> None:
    args = {"--session": SESSION, "--branch": "feat/x", "--key": str(key), "--signer": "operator"}
    args[option] = value
    terminal.type("sign")
    code, out, err = _invoke(
        "sign", "--request", _request(origin).word(), *[x for kv in args.items() for x in kv]
    )
    assert code == 2 and "placeholder" in err and option in err, err
    assert grant.WORD_PREFIX not in out


def test_l_security_r1_a_worker_asking_for_another_branch_is_refused(
    origin: Origin, key: Path, terminal: Terminal
) -> None:
    """Launched on feat/x, the worker switched to main and asks for main: the operator names
    the branch they launched, and `sign` refuses."""
    req = _request(origin, branch="main")
    terminal.type("sign")
    code, out, err = _sign(req, key)
    assert code == 2 and "'main', not 'feat/x'" in err
    assert grant.WORD_PREFIX not in out
