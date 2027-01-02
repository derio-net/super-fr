"""Releasing the drive lease pushes only the lease's removal (spec
2026-11-30-batch-driver-resilience R7-R9, gh#1835)."""

from __future__ import annotations

import dataclasses
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd, triage_cmd
from fr.triage import gitseam
from fr.triage.errors import TriageError
from fr.triage.lease import take_or_renew
from fr.triage.model import Scope
from fr.triage.scope_config import scope_id as _scope_id
from fr.triage.state_ref import push_state, read_base, ref_name, release_lease_ref
from fr.triage.wave_driver_reach import LeaseTerms

from tests.unit.triage_driver_helpers import make_driver
from tests.unit.triage_writer import confirm_writer


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "--quiet", "--initial-branch=main")
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", k, v)
    (repo / "lease.yaml").write_text("holder: a\n")
    (repo / "judgements.yaml").write_text("schema: 1\n")
    (repo / "sub").mkdir()
    (repo / "sub" / "x").write_text("x\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "--quiet", "-m", "base")
    return repo, _git(repo, "rev-parse", "HEAD")


def test_commit_tree_without_removes_exactly_one_path(tmp_path: Path) -> None:
    repo, base = _repo(tmp_path)
    sha = gitseam.commit_tree_without(repo, parent=base, path="lease.yaml", message="release")

    assert _git(repo, "rev-parse", f"{sha}^") == base
    before = {p: (m, b) for m, b, p in gitseam.tree_files(repo, base)}
    after = {p: (m, b) for m, b, p in gitseam.tree_files(repo, sha)}
    del before["lease.yaml"]
    assert after == before


def test_commit_tree_without_refuses_a_missing_path(tmp_path: Path) -> None:
    repo, base = _repo(tmp_path)
    heads = _git(repo, "count-objects", "-v")
    with pytest.raises(TriageError):
        gitseam.commit_tree_without(repo, parent=base, path="nope.yaml", message="release")
    assert _git(repo, "count-objects", "-v") == heads


# ---------------------------------------------------------------- state_ref.release_lease_ref


SID = "s-0123abcd"
HOST = "host:abc"
OTHER = "host:zzz"


class _Private:
    def repo_visibility(self, repo: str) -> str:
        return "private"


PRIVATE: dict[str, Any] = {
    "scope": Scope(kind="repo", target="o/r"),
    "state_repo": "o/r",
    "client": _Private(),
}


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    bare = tmp_path / "origin.git"
    _git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(bare))
    return bare


def _held(
    tmp_path: Path,
    origin: Path,
    *,
    holder: str | None = HOST,
    judgements: bytes = b"a\n",
    sid: str = SID,
):
    """A state dir in a clone, pushed once with *holder*'s lease; (clone, state, base)."""
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", str(origin), str(clone))
    state = clone / ".fr" / "triage-state" / "scope"
    confirm_writer(state, sid)
    (clone / ".git" / "info" / "exclude").write_text(".fr/triage-state/\n")
    (state / "judgements.yaml").write_bytes(judgements)
    if holder is not None:
        (state / "lease.yaml").write_text(
            f"holder: {sid} {holder}\nstarted: 2026-11-30T10:00:00Z\n"
            "expires: 2026-11-30T12:00:00Z\n"
        )
    base = push_state(state, str(origin), sid, expected_old=None, **PRIVATE)
    return clone, state, base


def _release(clone: Path, state: Path, origin: Path, base: str | None, who: str = HOST) -> str:
    return release_lease_ref(state, str(origin), SID, who, expected_old=base, repo=clone)[0]


def test_release_pushes_the_base_tree_without_the_lease(tmp_path: Path, origin: Path) -> None:
    clone, state, base = _held(tmp_path, origin)
    (state / "lease.yaml").unlink()

    assert _release(clone, state, origin, base) == "pushed"

    new = _git(origin, "rev-parse", ref_name(SID))
    assert new != base and _git(origin, "rev-parse", f"{new}^") == base
    assert _git(origin, "ls-tree", "-r", "--name-only", new).split() == ["judgements.yaml"]
    assert read_base(state) == new


def test_release_never_parses_judgements(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone, state, base = _held(tmp_path, origin, judgements=b"schema: 999\n")
    from fr.triage import privacy

    def boom(*a: Any, **k: Any) -> None:
        raise AssertionError("the privacy scan must not run")

    monkeypatch.setattr(privacy, "guard_state", boom)

    assert _release(clone, state, origin, base) == "pushed"


def test_release_pushes_nothing_without_a_base(tmp_path: Path, origin: Path) -> None:
    clone, state, base = _held(tmp_path, origin)
    assert _release(clone, state, origin, None) == "nothing"
    assert _git(origin, "rev-parse", ref_name(SID)) == base


def test_release_pushes_nothing_when_the_base_lease_is_another_holders(
    tmp_path: Path, origin: Path
) -> None:
    clone, state, base = _held(tmp_path, origin, holder=OTHER)
    assert _release(clone, state, origin, base) == "foreign"
    assert _git(origin, "rev-parse", ref_name(SID)) == base


def test_release_pushes_nothing_when_the_base_has_no_lease(tmp_path: Path, origin: Path) -> None:
    clone, state, base = _held(tmp_path, origin, holder=None)
    assert _release(clone, state, origin, base) == "absent"
    assert _git(origin, "rev-parse", ref_name(SID)) == base


def test_a_moved_ref_is_lost_and_never_recreated(tmp_path: Path, origin: Path) -> None:
    clone, state, base = _held(tmp_path, origin)
    (state / "judgements.yaml").write_bytes(b"b\n")
    moved = push_state(state, str(origin), SID, expected_old=base, **PRIVATE)

    assert _release(clone, state, origin, base) == "lost"
    assert _git(origin, "rev-parse", ref_name(SID)) == moved


def test_a_deleted_ref_is_never_recreated(tmp_path: Path, origin: Path) -> None:
    clone, state, base = _held(tmp_path, origin)
    _git(origin, "update-ref", "-d", ref_name(SID))

    assert _release(clone, state, origin, base) == "lost"
    assert _git(origin, "for-each-ref", ref_name(SID)) == ""


# ------------------------------------------------ the stop: WaveDriver.release_lease, release_now


SCOPE = Scope(kind="repo", target="o/r")
NOW = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)


class _Console:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def __call__(self, text: Any = "", **_kw: Any) -> None:
        self.lines.append(str(text))

    @property
    def said(self) -> str:
        return " ".join(" ".join(self.lines).split())


def _driver(state: Path, *, release: Any, push: Any = None, console: _Console | None = None):
    from fr.triage.scope_config import scope_id as sid_of

    console = console or _Console()

    def no_push(*_a: Any, **_k: Any) -> None:
        raise AssertionError("push_now must not carry the release")

    ports = dataclasses.replace(
        triage_batch_cmd.command_ports(),
        push_now=push or no_push,
        release_now=release,
        err_console=console,
    )
    terms = LeaseTerms(identity=HOST, duration=timedelta(minutes=75))
    driver = make_driver(
        SCOPE, state, named=None, checkouts={}, max_inflight=1, yes=True, lease=terms, ports=ports
    )
    take_or_renew(state, HOST, NOW, scope_id=sid_of(SCOPE))
    driver.leased = True
    return driver, console


def test_release_lease_uses_the_ref_release_and_not_push_now(tmp_path: Path) -> None:
    calls: list[tuple[Any, ...]] = []

    def release(scope: Scope, target: Path, identity: str) -> tuple[str, str]:
        calls.append((scope, target, identity))
        return "pushed", ""

    driver, console = _driver(tmp_path, release=release)
    driver.release_lease()

    assert calls == [(SCOPE, tmp_path, HOST)]
    assert "expire" not in console.said
    assert not (tmp_path / "lease.yaml").exists()


@pytest.mark.parametrize("outcome", ["nothing", "lost"])
def test_a_release_not_pushed_warns_the_remote_lease_expires(tmp_path: Path, outcome: str) -> None:
    driver, console = _driver(tmp_path, release=lambda *_a: (outcome, "the base is gone"))
    driver.release_lease()

    assert "remote lease was left to expire" in console.said
    assert "the base is gone" in console.said


def test_unreadable_scope_durable_removes_only_the_local_lease(tmp_path: Path) -> None:
    from fr.triage.scope_config import scope_id as sid_of

    (tmp_path / "scope-durable.yaml").write_text("surprise: 1\n")
    take_or_renew(tmp_path, HOST, NOW, scope_id=sid_of(SCOPE))
    driver, console = _driver(tmp_path, release=triage_cmd.release_now)
    driver.release_lease()

    assert not (tmp_path / "lease.yaml").exists()
    assert "remote lease was left to expire" in console.said
    assert "scope-durable.yaml" in console.said


def test_release_now_resolves_the_remote_as_push_now_does(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid = _scope_id(SCOPE)
    clone, state, base = _held(tmp_path, origin, sid=sid)
    (state / "scope-durable.yaml").write_text("state_repo: o/r\n")
    # the durable file is carried by the ref too, but the base predates it
    monkeypatch.setattr(triage_cmd, "state_remote", lambda _r: str(origin))
    (state / "lease.yaml").unlink()

    assert triage_cmd.release_now(SCOPE, state, HOST) == ("pushed", "")
    assert _git(origin, "ls-tree", "-r", "--name-only", ref_name(sid)).split() == [
        "judgements.yaml"
    ]


def _unpushed_said(tmp_path: Path, origin: Path, *, change: bool) -> str:
    clone, state, base = _held(tmp_path, origin, sid=_scope_id(SCOPE))
    if change:
        (state / "judgements.yaml").write_bytes(b"changed locally\n")
    (state / "scope-durable.yaml").write_text("state_repo: o/r\n")
    if not change:
        push_state(state, str(origin), _scope_id(SCOPE), expected_old=base, **PRIVATE)
    driver, console = _driver(state, release=lambda *_a: ("pushed", ""))
    driver.release_lease()
    return console.said


def test_unpushed_local_state_is_named_with_fr_triage_state_push(
    tmp_path: Path, origin: Path
) -> None:
    said = _unpushed_said(tmp_path, origin, change=True)
    assert "not pushed" in said and "fr triage state push" in said


def test_pushed_local_state_says_nothing(tmp_path: Path, origin: Path) -> None:
    assert "fr triage state push" not in _unpushed_said(tmp_path, origin, change=False)


# ------------------------------------------------------------ review fixes (phase 2)


def test_a_scope_with_no_state_repo_stops_silently(tmp_path: Path) -> None:
    """p2-r1: a local-only scope has no remote lease, so its clean stop warns of none."""
    driver, console = _driver(tmp_path, release=triage_cmd.release_now)
    driver.release_lease()
    assert not (tmp_path / "lease.yaml").exists()
    assert "expire" not in console.said
    assert "warning" not in console.said


def test_each_release_outcome_says_why(tmp_path: Path, origin: Path) -> None:
    """p2-r2: the reason names the cause, never the bare outcome."""
    clone, state, base = _held(tmp_path, origin, holder=OTHER)
    outcome, why = release_lease_ref(state, str(origin), SID, HOST, expected_old=base, repo=clone)
    assert outcome == "foreign" and "another holder" in why
    _, why = release_lease_ref(state, str(origin), SID, HOST, expected_old=None, repo=clone)
    assert "never fetched or pushed" in why


def test_a_moved_ref_says_another_writer_pushed(tmp_path: Path, origin: Path) -> None:
    """p2-r2: a lost compare-and-swap names the moved ref."""
    clone, state, base = _held(tmp_path, origin)
    (state / "judgements.yaml").write_bytes(b"b\n")
    push_state(state, str(origin), SID, expected_old=base, **PRIVATE)
    outcome, why = release_lease_ref(state, str(origin), SID, HOST, expected_old=base, repo=clone)
    assert outcome == "lost" and "another writer" in why


def test_an_os_error_in_the_release_is_a_warning_not_a_raise(tmp_path: Path) -> None:
    """p2-r3: the stop stays soft, also inside the KeyboardInterrupt handler."""

    def boom(*_a: Any) -> tuple[str, str]:
        raise OSError("disk gone")

    driver, console = _driver(tmp_path, release=boom)
    driver.release_lease()
    assert "remote lease was left to expire" in console.said
    assert "disk gone" in console.said


def test_unpushed_state_is_named_even_when_the_local_lease_is_not_ours(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r4: R9 belongs to the stop, whether or not the local release removed a lease."""
    driver, _console = _driver(tmp_path, release=lambda *_a: ("pushed", ""))
    (tmp_path / "lease.yaml").unlink()
    asked: list[int] = []
    monkeypatch.setattr(driver, "warn_unpushed_state", lambda: asked.append(1))
    driver.release_lease()
    assert asked == [1]


def test_a_base_missing_from_the_clone_is_not_unpushed_state(tmp_path: Path, origin: Path) -> None:
    """p2-r5: a recorded base the clone no longer holds cannot tell what was pushed."""
    from fr.triage.state_ref import _write_base, unpushed_changes

    clone, state, base = _held(tmp_path, origin)
    assert not unpushed_changes(state, repo=clone)
    _write_base(state, "0" * 40, remote=str(origin), ref=ref_name(SID))
    assert not unpushed_changes(state, repo=clone)


# ------------------------------------------------------- lens review fixes (errors lens)


@pytest.mark.parametrize(
    ("outcome", "reason", "said"),
    [
        ("pushed", "", ""),
        ("local", "the scope has no state repo", ""),
        ("absent", "the ref holds no lease", ""),
        ("foreign", "the ref's lease is another holder's (x)", "is not this driver's"),
        ("pushed", "the local base record was not updated: disk", "was released; the local base"),
        ("lost", "moved", "left to expire (moved)"),
        ("nothing", "unreadable", "left to expire (unreadable)"),
        ("unconfirmed", "no answer", "may be there until it expires (no answer)"),
    ],
)
def test_the_release_line_is_worded_per_outcome(
    tmp_path: Path, outcome: str, reason: str, said: str
) -> None:
    """l-errors-r4: nothing is said for no lease; another holder's lease is not 'left to
    expire'; a push that landed is never reported as not done."""
    driver, console = _driver(tmp_path, release=lambda *_a: (outcome, reason))
    driver.release_lease()
    lease_lines = [line for line in console.lines if "remote lease" in line]
    if said:
        assert said in " ".join(lease_lines)
    else:
        assert lease_lines == []


def test_a_landed_release_whose_base_write_fails_is_still_pushed(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import state_ref

    clone, state, base = _held(tmp_path, origin)

    def boom(*_a: Any, **_k: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(state_ref, "_write_base", boom)
    outcome, why = release_lease_ref(state, str(origin), SID, HOST, expected_old=base, repo=clone)
    assert outcome == "pushed" and "disk full" in why
    assert _git(origin, "rev-parse", ref_name(SID)) != base


def test_an_r9_check_that_cannot_be_made_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r3: a failed check is never read as clean."""
    from fr.triage import state_ref

    (tmp_path / "scope-durable.yaml").write_text("state_repo: o/r\n")

    def boom(*_a: Any, **_k: Any) -> bool:
        raise OSError("unreadable tree")

    monkeypatch.setattr(state_ref, "unpushed_changes", boom)
    driver, console = _driver(tmp_path, release=lambda *_a: ("pushed", ""))
    driver.warn_unpushed_state()
    assert "could not tell whether local state was pushed" in console.said
    assert "unreadable tree" in console.said and "fr triage state push" in console.said


def test_a_driver_holding_no_lease_still_names_unpushed_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2: R9 on every stop, also when the driver holds no lease."""
    driver, _console = _driver(tmp_path, release=lambda *_a: ("pushed", ""))
    driver.leased = False
    asked: list[int] = []
    monkeypatch.setattr(driver, "warn_unpushed_state", lambda: asked.append(1))
    driver.release_lease()
    assert asked == [1]
