"""The state ref: a scope's durable copy, the branch `refs/heads/fr-triage/<scope-id>`
(spec 2026-10-07-cloud-triage R5, §B, Test Plan 5), read from the legacy
`refs/fr/triage/<scope-id>` when the branch does not exist yet.

Every remote is a bare repo under `tmp_path`; no ref is ever pushed anywhere else.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.triage import state_sync
from fr.triage.model import Scope
from fr.triage.state_ref import (
    OBSERVED_FILES,
    REF_FILES,
    StateRefConflict,
    StateRefPushRefused,
    fetch_state,
    legacy_ref_name,
    push_state,
    read_base,
    ref_name,
)

from tests.unit.triage_writer import confirm_writer

SCOPE_ID = "s-0123abcd"


class _Private:
    """A forge that answers every repo private: the privacy guard lets every push through."""

    def repo_visibility(self, repo: str) -> str:
        return "private"


PRIVATE: dict[str, Any] = {
    "scope": Scope(kind="repo", target="o/r"),
    "state_repo": "o/r",
    "client": _Private(),
}


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def _clone(tmp_path: Path, name: str, origin: Path) -> Path:
    path = tmp_path / name
    _git(tmp_path, "clone", "--quiet", str(origin), str(path))
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(path, "config", k, v)
    return path


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    bare = tmp_path / "origin.git"
    _git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(bare))
    seed = _clone(tmp_path, "seed", bare)
    (seed / "README").write_text("r\n")
    _git(seed, "add", ".")
    _git(seed, "commit", "--quiet", "-m", "seed")
    _git(seed, "push", "--quiet", "origin", "HEAD:main")
    return bare


def _state(clone: Path) -> Path:
    state = clone / ".fr" / "triage-state" / "scope"
    state.mkdir(parents=True)
    _git(clone, "rev-parse", "--git-dir")  # it is a clone
    (clone / ".git" / "info" / "exclude").write_text(".fr/triage-state/\n")
    return confirm_writer(state, SCOPE_ID)


EVERY = {
    "judgements.yaml": b"schema: 6\nissues: {}\n",
    "origins.yaml": b"schema: 2\n",
    "subsystems.yaml": b"subsystems: []\n",
    "board/manifest.yaml": b"fragments: []\n",
    "board/fragments/a.html": b"<p>a</p>\n",
    "origins/manifest.yaml": b"o\n",
    "architecture/manifest.yaml": b"a\n",
    "history/manifest.yaml": b"h\n",
    "snapshots/2026-10-08.json": b"{}\n",
    "definitions/000001.json": b'{"schema": 1}\n',
    "authored-src/notes.md": b"# notes\n",
    "merge-stops.json": b'{"stops": []}\n',
    "lease.yaml": b"holder: s-0123abcd host:abc\n",
    "scope-durable.yaml": b"state_repo: derio-net/super-fr\nforge_api: rest\n",
    "requests.yaml": b"requests: []\n",
    "sessions.yaml": b"sessions: []\n",
    "rehomes.yaml": b"rehomes: []\n",
    "dwell.json": b'{"schema": 1, "batches": {}}\n',
}
NEVER = {
    "facts.json": b"{}\n",
    "batches.html": b"<html></html>\n",
    "origins.html": b"<html></html>\n",
    "scope.yaml": b"claim_expiry_hours: 24\n",
    "origins-facts.json": b"{}\n",
}


def _fill(state: Path, files: dict[str, bytes]) -> None:
    for rel, content in files.items():
        path = state / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _tree(origin: Path, ref: str) -> list[str]:
    return sorted(_git(origin, "ls-tree", "-r", "--name-only", ref).split())


def test_ref_files_is_the_one_list_and_names_the_durable_export_set() -> None:
    assert REF_FILES == (
        "judgements.yaml",
        "origins.yaml",
        "subsystems.yaml",
        "board/",
        "backlog/",
        "overview/",
        "issues/",
        "origins/",
        "architecture/",
        "history/",
        "snapshots/",
        "definitions/",
        "authored-src/",
        "merge-stops.json",
        "lease.yaml",
        "scope-durable.yaml",
        "debug-cutover.yaml",
        "requests.yaml",
        "sessions.yaml",
        "rehomes.yaml",
        "drive-pages.json",
        "dwell.json",
    )
    assert OBSERVED_FILES == ("dwell.json", "definitions/")
    assert set(OBSERVED_FILES) <= set(REF_FILES)
    files = {e for e in REF_FILES if not e.endswith("/")}
    dirs = tuple(e.rstrip("/") for e in REF_FILES if e.endswith("/"))
    assert set(state_sync.DURABLE_FILES) <= files
    assert state_sync.DURABLE_DIRS == dirs


def test_the_state_ref_is_a_branch_under_refs_heads() -> None:
    """The cloud git proxy writes only refs/heads/* (debug 2026-10-08-cloud-state-ref-proxy)."""
    assert ref_name(SCOPE_ID) == "refs/heads/fr-triage/s-0123abcd"
    assert legacy_ref_name(SCOPE_ID) == "refs/fr/triage/s-0123abcd"


def test_push_writes_exactly_the_ref_files_that_exist(tmp_path: Path, origin: Path) -> None:
    clone = _clone(tmp_path, "a", origin)
    state = _state(clone)
    _fill(state, {**EVERY, **NEVER})

    sha = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    assert _git(origin, "rev-parse", ref_name(SCOPE_ID)).strip() == sha
    assert _tree(origin, ref_name(SCOPE_ID)) == sorted(EVERY)
    assert read_base(state) == sha
    assert _git(clone, "status", "--porcelain", "--untracked-files=all") == ""


def test_a_partial_state_pushes_only_what_exists(tmp_path: Path, origin: Path) -> None:
    clone = _clone(tmp_path, "a", origin)
    state = _state(clone)
    _fill(state, {"judgements.yaml": EVERY["judgements.yaml"], "facts.json": b"{}\n"})

    push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    assert _tree(origin, ref_name(SCOPE_ID)) == ["judgements.yaml"]


def test_fetch_into_a_fresh_clone_restores_every_entry_byte_for_byte(
    tmp_path: Path, origin: Path
) -> None:
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, EVERY)
    sha = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"

    assert fetch_state(state_b, str(origin), SCOPE_ID) == sha
    for rel, content in EVERY.items():
        assert (state_b / rel).read_bytes() == content, rel
    assert read_base(state_b) == sha


def test_fetch_with_no_ref_returns_none_and_writes_nothing(tmp_path: Path, origin: Path) -> None:
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"

    assert fetch_state(state_b, str(origin), SCOPE_ID) is None
    assert not state_b.exists()


def test_a_second_push_from_the_same_base_moves_the_ref(tmp_path: Path, origin: Path) -> None:
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"one\n"})
    first = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    (state / "judgements.yaml").write_bytes(b"two\n")

    second = push_state(state, str(origin), SCOPE_ID, expected_old=first, **PRIVATE)

    assert second != first
    assert _git(origin, "show", f"{ref_name(SCOPE_ID)}:judgements.yaml") == "two\n"
    assert _git(origin, "rev-parse", f"{second}^").strip() == first  # history kept


def test_a_stale_expected_old_fails_and_changes_nothing(tmp_path: Path, origin: Path) -> None:
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"a\n"})
    base = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)
    confirm_writer(state_b, SCOPE_ID)  # host b's own state directory
    (state_b / "judgements.yaml").write_bytes(b"b\n")
    winner = push_state(state_b, str(origin), SCOPE_ID, expected_old=base, **PRIVATE)

    (state_a / "judgements.yaml").write_bytes(b"a2\n")
    with pytest.raises(StateRefConflict, match=ref_name(SCOPE_ID)):
        push_state(state_a, str(origin), SCOPE_ID, expected_old=base, **PRIVATE)

    assert _git(origin, "rev-parse", ref_name(SCOPE_ID)).strip() == winner
    assert read_base(state_a) == base


def test_creating_a_ref_that_already_exists_is_a_conflict(tmp_path: Path, origin: Path) -> None:
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"a\n"})
    push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    b = _clone(tmp_path, "b", origin)
    state_b = _state(b)
    _fill(state_b, {"judgements.yaml": b"b\n"})
    with pytest.raises(StateRefConflict):
        push_state(state_b, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)


def test_the_state_branch_is_an_orphan_sharing_no_history_with_the_code(
    tmp_path: Path, origin: Path
) -> None:
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    sha = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    assert _git(origin, "branch", "--list", "fr-triage/*").split() == [f"fr-triage/{SCOPE_ID}"]
    assert _git(origin, "rev-list", "--count", sha).strip() == "1"  # no parent
    merge_base = subprocess.run(
        ["git", "merge-base", sha, "main"], cwd=origin, capture_output=True, text=True
    )
    assert merge_base.returncode != 0  # nothing in common with the code
    assert _git(a, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"  # HEAD never moved


def test_a_symlink_in_the_state_is_never_pushed(tmp_path: Path, origin: Path) -> None:
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    secret = tmp_path / "secret"
    secret.write_text("do not leak\n")
    (state / "board").mkdir()
    (state / "board" / "manifest.yaml").symlink_to(secret)
    (state / "judgements.yaml").symlink_to(secret)
    (state / "origins.yaml").write_text("o\n")

    push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    assert _tree(origin, ref_name(SCOPE_ID)) == ["origins.yaml"]


def test_fetch_never_writes_a_path_outside_the_ref_files(tmp_path: Path, origin: Path) -> None:
    """A ref someone else wrote may carry anything; only REF_FILES entries come back."""
    seed = _clone(tmp_path, "w", origin)
    _git(seed, "checkout", "--quiet", "--orphan", "x")
    _git(seed, "rm", "-rf", "--quiet", ".")
    (seed / "judgements.yaml").write_text("ok\n")
    (seed / "facts.json").write_text("{}\n")
    (seed / "evil.sh").write_text("rm -rf /\n")
    _git(seed, "add", ".")
    _git(seed, "commit", "--quiet", "-m", "foreign")
    _git(seed, "push", "--quiet", "origin", f"HEAD:{ref_name(SCOPE_ID)}")

    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)

    assert sorted(p.name for p in state_b.iterdir() if not p.name.startswith(".")) == [
        "judgements.yaml"
    ]


# ------------------------------------------- the base: remote, ref and sha (p3-r4)


def _bare(tmp_path: Path, name: str) -> Path:
    bare = tmp_path / name
    _git(tmp_path, "init", "--quiet", "--bare", str(bare))
    return bare


def test_the_base_records_the_remote_and_ref_it_came_from(tmp_path: Path, origin: Path) -> None:
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    ref = ref_name(SCOPE_ID)

    sha = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    assert read_base(state, remote=str(origin), ref=ref) == sha
    assert read_base(state, remote=str(tmp_path / "elsewhere.git"), ref=ref) is None
    assert read_base(state, remote=str(origin), ref=ref_name("s-ffffffff")) is None


def test_a_base_for_another_remote_is_discarded_not_called_another_writer(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The CLI push takes its expected_old from the base for THIS remote and ref."""
    from fr.cli import app
    from fr.commands import triage_cmd, triage_state_cmd
    from typer.testing import CliRunner

    other = _bare(tmp_path, "other.git")
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n", "scope-durable.yaml": b"state_repo: o/r\n"})
    push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    monkeypatch.setattr(triage_cmd, "make_visibility_client", lambda: _Private())
    monkeypatch.setattr(triage_state_cmd, "scope_id", lambda scope: SCOPE_ID)

    result = CliRunner().invoke(
        app,
        ["triage", "state", "push", "--repo", "o/r", "--dir", str(state), "--remote", str(other)],
    )

    assert result.exit_code == 0, result.output
    assert _git(other, "rev-parse", ref_name(SCOPE_ID)).strip() != ""


def test_a_base_the_remote_no_longer_has_is_discarded(tmp_path: Path, origin: Path) -> None:
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    ref = ref_name(SCOPE_ID)
    first = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    _git(origin, "update-ref", "-d", ref)  # the remote's ref is gone (recreated repo, prune)
    (state / "judgements.yaml").write_bytes(b"a2\n")

    second = push_state(state, str(origin), SCOPE_ID, expected_old=first, **PRIVATE)

    assert _git(origin, "rev-parse", ref).strip() == second


def test_a_fetch_over_unpushed_local_changes_refuses_and_writes_nothing(
    tmp_path: Path, origin: Path
) -> None:
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"v1\n"})
    v1 = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)
    (state_a / "judgements.yaml").write_bytes(b"v2\n")
    push_state(state_a, str(origin), SCOPE_ID, expected_old=v1, **PRIVATE)
    (state_b / "judgements.yaml").write_bytes(b"mine, unpushed\n")

    with pytest.raises(StateRefConflict, match="not pushed"):
        fetch_state(state_b, str(origin), SCOPE_ID)

    assert (state_b / "judgements.yaml").read_bytes() == b"mine, unpushed\n"
    assert read_base(state_b, remote=str(origin), ref=ref_name(SCOPE_ID)) == v1


def _moved(tmp_path: Path, origin: Path) -> tuple[Path, Path, str]:
    """A ref that moved past host b's base: a pushes v1, b fetches it, a pushes v2 (a new
    `dwell.json` and a new `judgements.yaml`). Returns a's and b's state and v2."""
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"v1\n", "dwell.json": b"theirs v1\n"})
    v1 = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)
    _fill(state_a, {"judgements.yaml": b"v2\n", "dwell.json": b"theirs v2\n"})
    v2 = push_state(state_a, str(origin), SCOPE_ID, expected_old=v1, **PRIVATE)
    return state_a, state_b, v2


def test_a_moved_ref_overwrites_a_locally_changed_dwell_ledger_without_a_conflict(
    tmp_path: Path, origin: Path
) -> None:
    """dwell.json is observation, not authored state (spec 2026-11-27-board-session-state
    R5): a local copy the ref has moved past never refuses the fetch; the ref's wins."""
    _, state_b, v2 = _moved(tmp_path, origin)
    (state_b / "dwell.json").write_bytes(b"mine, observed here\n")

    assert fetch_state(state_b, str(origin), SCOPE_ID) == v2

    assert (state_b / "dwell.json").read_bytes() == b"theirs v2\n"
    assert (state_b / "judgements.yaml").read_bytes() == b"v2\n"
    assert read_base(state_b, remote=str(origin), ref=ref_name(SCOPE_ID)) == v2


def test_a_locally_changed_judgements_still_refuses_beside_a_changed_dwell_ledger(
    tmp_path: Path, origin: Path
) -> None:
    _, state_b, _ = _moved(tmp_path, origin)
    (state_b / "dwell.json").write_bytes(b"mine, observed here\n")
    (state_b / "judgements.yaml").write_bytes(b"mine, unpushed\n")

    with pytest.raises(StateRefConflict, match="judgements.yaml") as caught:
        fetch_state(state_b, str(origin), SCOPE_ID)

    assert "dwell.json" not in str(caught.value)
    assert (state_b / "dwell.json").read_bytes() == b"mine, observed here\n"  # nothing written
    assert (state_b / "judgements.yaml").read_bytes() == b"mine, unpushed\n"


def test_a_ref_without_the_ledger_adopts_its_absence(tmp_path: Path, origin: Path) -> None:
    """The other direction: a ref that moved and carries no dwell.json removes a local one
    (the ref's copy, here none, wins) and still raises no conflict."""
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"v1\n"})
    v1 = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)
    _fill(state_a, {"judgements.yaml": b"v2\n"})
    v2 = push_state(state_a, str(origin), SCOPE_ID, expected_old=v1, **PRIVATE)
    (state_b / "dwell.json").write_bytes(b"mine\n")

    assert fetch_state(state_b, str(origin), SCOPE_ID) == v2
    assert not (state_b / "dwell.json").exists()


def test_a_fetch_over_a_different_local_definition_entry_keeps_the_branchs_copy(
    tmp_path: Path, origin: Path
) -> None:
    """2026-12-batch-origins-freshness R17: two hosts recorded a change; the fetch is not
    refused, the branch's entry wins and a local entry it lacks goes (the next render sees
    the change again and records it)."""
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"v1\n", "definitions/1.json": b"first\n"})
    v1 = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)
    _fill(state_a, {"definitions/2.json": b"theirs\n"})
    v2 = push_state(state_a, str(origin), SCOPE_ID, expected_old=v1, **PRIVATE)
    _fill(state_b, {"definitions/2.json": b"mine\n", "definitions/3.json": b"mine too\n"})

    told: list[str] = []
    assert fetch_state(state_b, str(origin), SCOPE_ID, warn=told.append) == v2
    [line] = told
    assert "definitions/2.json, definitions/3.json" in line and "definitions/1.json" not in line

    assert (state_b / "definitions" / "2.json").read_bytes() == b"theirs\n"
    assert not (state_b / "definitions" / "3.json").exists()
    assert (state_b / "definitions" / "1.json").read_bytes() == b"first\n"


def test_discard_local_lets_a_fetch_overwrite_unpushed_changes(
    tmp_path: Path, origin: Path
) -> None:
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"v1\n"})
    push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    state_b = _state(b)
    _fill(state_b, {"judgements.yaml": b"mine\n"})

    fetch_state(state_b, str(origin), SCOPE_ID, discard_local=True)

    assert (state_b / "judgements.yaml").read_bytes() == b"v1\n"


def test_a_fetch_removes_the_files_the_ref_no_longer_carries(tmp_path: Path, origin: Path) -> None:
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"j\n", "board/manifest.yaml": b"m\n", "lease.yaml": b"l\n"})
    v1 = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)
    (state_b / "facts.json").write_bytes(b"{}\n")  # not a ref file: never touched
    (state_a / "lease.yaml").unlink()
    (state_a / "board" / "manifest.yaml").unlink()
    push_state(state_a, str(origin), SCOPE_ID, expected_old=v1, **PRIVATE)

    fetch_state(state_b, str(origin), SCOPE_ID)

    assert not (state_b / "lease.yaml").exists()
    assert not (state_b / "board" / "manifest.yaml").exists()
    assert (state_b / "judgements.yaml").read_bytes() == b"j\n"
    assert (state_b / "facts.json").read_bytes() == b"{}\n"


def test_fetch_ref_fetches_first_and_never_asks_ls_remote(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p3-r5: one round trip, and no window between reading the sha and fetching it."""
    from fr.triage import gitseam

    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    sha = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    seen: list[list[str]] = []
    real = gitseam._run

    def spy(argv: list[str], cwd: Path, **kw: Any) -> Any:
        seen.append(argv)
        return real(argv, cwd, **kw)

    monkeypatch.setattr(gitseam, "_run", spy)

    assert gitseam.fetch_ref(b, str(origin), ref_name(SCOPE_ID)) == sha
    assert not any("ls-remote" in argv for argv in seen), seen
    assert seen[0][:2] == ["git", "fetch"]


def test_fetch_ref_of_a_ref_the_remote_dropped_is_none_and_drops_the_local_copy(
    tmp_path: Path, origin: Path
) -> None:
    from fr.triage import gitseam

    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    ref = ref_name(SCOPE_ID)
    assert gitseam.fetch_ref(b, str(origin), ref) is not None
    _git(origin, "update-ref", "-d", ref)

    assert gitseam.fetch_ref(b, str(origin), ref) is None
    assert _git(b, "for-each-ref", ref) == ""
    assert _git(b, "for-each-ref", gitseam.fetched_ref(ref)) == ""


def test_a_fetch_never_creates_a_branch_in_the_workspace(tmp_path: Path, origin: Path) -> None:
    """The state ref is a branch on the remote; fetched, it lands under `refs/fr/fetched/`,
    so the workspace's `git branch` never lists it."""
    from fr.triage import gitseam

    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"a\n"})
    sha = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)

    assert fetch_state(b / ".fr" / "triage-state" / "scope", str(origin), SCOPE_ID) == sha

    assert "fr-triage" not in _git(b, "branch", "--list")
    assert gitseam.fetched_ref(ref_name(SCOPE_ID)) == f"refs/fr/fetched/heads/fr-triage/{SCOPE_ID}"
    assert _git(b, "rev-parse", gitseam.fetched_ref(ref_name(SCOPE_ID))).strip() == sha


# ------------------------------------------------------------- modes (p3-r12)


def test_an_executable_keeps_its_mode_across_the_ref_and_restores_honour_the_umask(
    tmp_path: Path, origin: Path
) -> None:
    import os
    import stat

    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"j\n", "authored-src/build.sh": b"#!/bin/sh\n"})
    (state_a / "authored-src" / "build.sh").chmod(0o755)
    push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    modes = {
        line.split("\t")[1]: line.split()[0]
        for line in _git(origin, "ls-tree", "-r", ref_name(SCOPE_ID)).splitlines()
    }
    assert modes == {"authored-src/build.sh": "100755", "judgements.yaml": "100644"}

    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    old = os.umask(0o027)
    try:
        fetch_state(state_b, str(origin), SCOPE_ID)
    finally:
        os.umask(old)

    assert stat.S_IMODE((state_b / "judgements.yaml").stat().st_mode) == 0o640
    assert stat.S_IMODE((state_b / "authored-src" / "build.sh").stat().st_mode) == 0o750


# ------------------------------- the legacy ref, read for migration (debug 2026-10-08)


def _push_legacy(tmp_path: Path, origin: Path, files: dict[str, bytes]) -> str:
    """A state written by an fr that kept it at `refs/fr/triage/<scope-id>`."""
    w = _clone(tmp_path, "legacy-writer", origin)
    state = _state(w)
    _fill(state, files)
    sha = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    _git(origin, "update-ref", legacy_ref_name(SCOPE_ID), sha)
    _git(origin, "update-ref", "-d", ref_name(SCOPE_ID))
    return sha


def test_fetch_restores_from_the_legacy_ref_when_the_branch_is_absent(
    tmp_path: Path, origin: Path
) -> None:
    legacy = _push_legacy(tmp_path, origin, {"judgements.yaml": b"old\n"})
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"

    assert fetch_state(state_b, str(origin), SCOPE_ID) == legacy

    assert (state_b / "judgements.yaml").read_bytes() == b"old\n"
    assert read_base(state_b, remote=str(origin), ref=legacy_ref_name(SCOPE_ID)) == legacy
    assert read_base(state_b, remote=str(origin), ref=ref_name(SCOPE_ID)) is None


def test_a_legacy_base_is_not_the_expected_old_of_the_first_branch_push(
    tmp_path: Path, origin: Path
) -> None:
    legacy = _push_legacy(tmp_path, origin, {"judgements.yaml": b"old\n"})
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"
    fetch_state(state_b, str(origin), SCOPE_ID)
    confirm_writer(state_b, SCOPE_ID)  # host b's own state directory
    (state_b / "judgements.yaml").write_bytes(b"new\n")

    sha = push_state(
        state_b,
        str(origin),
        SCOPE_ID,
        expected_old=read_base(state_b, remote=str(origin), ref=ref_name(SCOPE_ID)),
        **PRIVATE,
    )

    assert _git(origin, "rev-parse", ref_name(SCOPE_ID)).strip() == sha
    assert _git(origin, "show", f"{ref_name(SCOPE_ID)}:judgements.yaml") == "new\n"
    assert _git(origin, "rev-parse", legacy_ref_name(SCOPE_ID)).strip() == legacy  # never deleted
    assert read_base(state_b, remote=str(origin), ref=ref_name(SCOPE_ID)) == sha
    # the next fetch reads the branch, not the legacy ref, and keeps the local state
    assert fetch_state(state_b, str(origin), SCOPE_ID) == sha
    assert (state_b / "judgements.yaml").read_bytes() == b"new\n"


def test_the_branch_wins_over_the_legacy_ref_when_both_exist(tmp_path: Path, origin: Path) -> None:
    _push_legacy(tmp_path, origin, {"judgements.yaml": b"old\n"})
    a = _clone(tmp_path, "a", origin)
    state_a = _state(a)
    _fill(state_a, {"judgements.yaml": b"branch\n"})
    sha = push_state(state_a, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    b = _clone(tmp_path, "b", origin)
    state_b = b / ".fr" / "triage-state" / "scope"

    assert fetch_state(state_b, str(origin), SCOPE_ID) == sha
    assert (state_b / "judgements.yaml").read_bytes() == b"branch\n"


# ------------------------------- a refusal is not a conflict (debug 2026-10-08)


def _refuse_pushes(bare: Path) -> None:
    """A pre-receive hook that refuses every push, as the cloud git proxy does a ref it
    will not write (HTTP 403): the remote's ref does not move, and no lease was stale."""
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'refused by policy' >&2\nexit 1\n")
    hook.chmod(0o755)


def test_a_push_the_remote_refuses_is_a_refusal_not_a_conflict(
    tmp_path: Path, origin: Path
) -> None:
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    _refuse_pushes(origin)

    with pytest.raises(StateRefPushRefused, match=ref_name(SCOPE_ID)) as caught:
        push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)

    assert not isinstance(caught.value, StateRefConflict)
    assert "refused by policy" in str(caught.value)
    assert _git(origin, "for-each-ref", ref_name(SCOPE_ID)) == ""
    assert read_base(state) is None


def test_a_refused_push_over_an_existing_ref_is_still_a_refusal(
    tmp_path: Path, origin: Path
) -> None:
    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    base = push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    (state / "judgements.yaml").write_bytes(b"a2\n")
    _refuse_pushes(origin)

    with pytest.raises(StateRefPushRefused):
        push_state(state, str(origin), SCOPE_ID, expected_old=base, **PRIVATE)

    assert _git(origin, "rev-parse", ref_name(SCOPE_ID)).strip() == base
    assert read_base(state) == base


def test_push_ref_cas_tells_a_stale_lease_from_a_refusal(tmp_path: Path, origin: Path) -> None:
    from fr.triage import gitseam

    a = _clone(tmp_path, "a", origin)
    head = _git(a, "rev-parse", "HEAD").strip()
    ref = ref_name(SCOPE_ID)
    assert gitseam.push_ref_cas(a, str(origin), head, ref, expected_old=None) is True
    other = _git(a, "commit-tree", "HEAD^{tree}", "-m", "other").strip()
    # a stale lease: the remote has the ref, the push expected it absent
    assert gitseam.push_ref_cas(a, str(origin), other, ref, expected_old=None) is False
    assert _git(origin, "rev-parse", ref).strip() == head

    _refuse_pushes(origin)
    with pytest.raises(gitseam.PushRefusedError, match="refused by policy"):
        gitseam.push_ref_cas(a, str(origin), head, f"{ref}-2", expected_old=None)


# ------------------------------------- a failed connection is not a refusal (gh#1959)


@pytest.mark.parametrize(
    "words",
    [
        "fatal: unable to access 'https://h/r/': Could not resolve host: h",
        "ssh: connect to host h port 22: Connection refused\n"
        "fatal: Could not read from remote repository.",
        "`git push` timed out after 300s in /w",
        "fatal: unable to access 'https://h/r/': OpenSSL SSL_connect: SSL_ERROR_SYSCALL",
        "fatal: unable to access 'https://h/r/': The requested URL returned error: 503",
        "fatal: unable to access 'https://h/r/': Could not resolve proxy: p",
        "fatal: unable to access 'https://h/r/': Empty reply from server",
        "fatal: unable to access 'https://h/r/': CONNECT tunnel failed, response 502",
        "fatal: unable to access 'https://h/r/': gnutls_handshake() failed: Error in the pull",
        "fatal: unable to access 'https://h/r/': GnuTLS recv error (-110)",
        "error: RPC failed; curl 92 HTTP/2 stream 5 was not closed cleanly",
        "Connection to h closed by remote host.\nfatal: Could not read from remote repository.",
        "Timeout, server h not responding.\nfatal: Could not read from remote repository.",
        "ssh: connect to host h port 22: Host is down\n"
        "fatal: Could not read from remote repository.",
        "ERROR: Internal server error\nfatal: Could not read from remote repository.",
        "fatal: unable to access 'https://h/r/': Proxy CONNECT aborted",
        "fatal: unable to access 'https://h/r/': Error in the HTTP2 framing layer",
        "fatal: unable to access 'https://h/r/': Received HTTP code 502 from proxy after CONNECT",
    ],
)
def test_push_ref_cas_tells_a_failed_connection_from_a_refusal(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch, words: str
) -> None:
    from fr.triage import gitseam

    a = _clone(tmp_path, "a", origin)
    head = _git(a, "rev-parse", "HEAD").strip()

    def dead(args: list[str], cwd: Path) -> str:
        raise gitseam.GitError(words)

    monkeypatch.setattr(gitseam, "git", dead)
    with pytest.raises(gitseam.TransientPushError):
        gitseam.push_ref_cas(a, str(origin), head, ref_name(SCOPE_ID), expected_old=None)


@pytest.mark.parametrize(
    "words",
    [
        "error: RPC failed; HTTP 403 curl 22 The requested URL returned error: 403\n"
        "send-pack: unexpected disconnect while reading sideband packet\n"
        "fatal: the remote end hung up unexpectedly",
        "git@h: Permission denied (publickey).\nfatal: Could not read from remote repository.",
        "ERROR: Repository not found.\nfatal: Could not read from remote repository.",
        "ERROR: The key you are authenticating with has been marked as read only.\n"
        "fatal: Could not read from remote repository.",
        "ERROR: This repository was archived so it is read-only.\n"
        "fatal: Could not read from remote repository.",
        "ERROR: You are not allowed to push code to this project.\n"
        "fatal: Could not read from remote repository.",
        "fatal: unable to access 'https://h/r/': CONNECT tunnel failed, response 403",
        "fatal: unable to access 'https://h/r/': Received HTTP code 407 from proxy after CONNECT",
        "Host key verification failed.\nfatal: Could not read from remote repository.",
        "Received disconnect from h port 22:2: Too many authentication failures\n"
        "fatal: Could not read from remote repository.",
        "remote: Invalid username or token.\nfatal: Authentication failed for 'https://h/r/'",
        "! [remote rejected] x -> y (pre-receive hook declined)",
        "fatal: unable to access 'https://h/openssl/': The requested URL returned error: 403",
        "`git push https://h/openssl x` failed in /w: error: failed to push some refs",
    ],
)
def test_push_ref_cas_still_reads_a_denied_push_as_a_refusal(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch, words: str
) -> None:
    """git ends a denied push with a hang-up or "could not read" too: the denial decides."""
    from fr.triage import gitseam

    a = _clone(tmp_path, "a", origin)
    head = _git(a, "rev-parse", "HEAD").strip()

    def denied(args: list[str], cwd: Path) -> str:
        raise gitseam.GitError(words)

    monkeypatch.setattr(gitseam, "git", denied)
    with pytest.raises(gitseam.PushRefusedError):
        gitseam.push_ref_cas(a, str(origin), head, ref_name(SCOPE_ID), expected_old=None)


def test_a_state_push_over_a_dead_connection_is_neither_a_refusal_nor_a_conflict(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import gitseam
    from fr.triage.state_ref import StateRefPushFailed

    a = _clone(tmp_path, "a", origin)
    state = _state(a)
    _fill(state, {"judgements.yaml": b"a\n"})
    real = gitseam.git

    def dead(args: list[str], cwd: Path) -> str:
        if args[0] in ("push", "ls-remote"):
            raise gitseam.GitError("fatal: Could not resolve host: h")
        return real(args, cwd)

    monkeypatch.setattr(gitseam, "git", dead)
    with pytest.raises(StateRefPushFailed, match="whether the push landed is not known") as caught:
        push_state(state, str(origin), SCOPE_ID, expected_old=None, **PRIVATE)
    assert not isinstance(caught.value, StateRefPushRefused)
    assert read_base(state) is None


# ----------------------------------------------------- odd file names (gh#2035)


def test_commit_tree_from_paths_keeps_every_name_exactly(tmp_path: Path, origin: Path) -> None:
    from fr.triage import gitseam

    a = _clone(tmp_path, "a", origin)
    root = tmp_path / "files"
    root.mkdir()
    names = ["a\nb", "a\tb", '"q"', "end\r", " lead", "plain", "é"]
    for n in names:
        (root / n).write_bytes(n.encode())
    sha = gitseam.commit_tree_from_paths(a, root, names, parent=None, message="m")
    held = {rel: gitseam.blob_bytes(a, blob) for _m, blob, rel in gitseam.tree_files(a, sha)}
    assert held == {n: n.encode() for n in names}


@pytest.mark.parametrize("how", ["clash", "race", "refused", "failed"])
def test_no_refusal_holds_the_remotes_credential(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    from fr.triage import gitseam
    from fr.triage.errors import TriageError

    url = "https://x:SECRETTOKEN@git.example.com/o/s.git"
    states = []
    for name in ("a", "b"):
        clone = _clone(tmp_path, name, origin)
        _git(clone, "config", f"url.{origin}.insteadOf", url)
        states.append(_state(clone))
    a, b = states
    _fill(a, EVERY)
    first = push_state(a, url, SCOPE_ID, expected_old=None, **PRIVATE)
    fetch_state(b, url, SCOPE_ID)
    _fill(a, {"judgements.yaml": b"schema: 6\nissues: {}\n# a\n"})
    push_state(a, url, SCOPE_ID, expected_old=first, **PRIVATE)
    _fill(b, {"judgements.yaml": b"schema: 6\nissues: {}\n# b\n"})
    errors = {"refused": gitseam.PushRefusedError, "failed": gitseam.TransientPushError}

    def push(*_a: object, **_k: object) -> bool:
        raise errors[how]("no")

    if how in errors:
        monkeypatch.setattr(gitseam, "push_ref_cas", push)
    with pytest.raises(TriageError) as raised:
        if how == "clash":
            fetch_state(b, url, SCOPE_ID)
        else:
            push_state(b, url, SCOPE_ID, expected_old=first, **PRIVATE)
    assert "SECRETTOKEN" not in str(raised.value)
    assert "https://git.example.com/o/s.git" in str(raised.value)
