"""One state across workspaces: every triage command syncs with the state ref through
ONE wrapper in the triage CLI (spec 2026-10-07-cloud-triage R5, §B "One state across
workspaces", review p3-r1). Each "workspace" here stands for one host's state directory,
named with `--dir` inside its own clone: on one host every workspace now shares the cache
(spec 2026-11-19 R17), so two hosts need two directories.

Once a scope has a `state_repo`, a command that reads state fetches the ref first
(adopting it when the local copy is not ahead) and a command that changes state pushes
after; a push conflict refuses with the fetch-and-retry line. Every remote is a bare
repo under `tmp_path` (`triage_cmd.state_remote` is pointed at it); no ref is pushed
anywhere else.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import triage_cmd, triage_state_cmd
from fr.triage import state_sync
from fr.triage.model import Scope
from fr.triage.scope_config import scope_id
from fr.triage.state_ref import RETRY_LINE, push_state, read_base, ref_name
from typer.testing import CliRunner

from tests.unit.triage_writer import confirm_writer

REPO = "o/r"
SCOPE = Scope(kind="repo", target=REPO)
DURABLE = b"state_repo: o/r\n"


class _Private:
    def repo_visibility(self, repo: str) -> str:
        return "private"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def origin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bare = tmp_path / "state.git"
    _git(tmp_path, "init", "--quiet", "--bare", str(bare))
    monkeypatch.setattr(triage_cmd, "state_remote", lambda state_repo: str(bare))
    monkeypatch.setattr(triage_cmd, "make_visibility_client", lambda: _Private())
    return bare


def _workspace(
    tmp_path: Path, name: str, files: dict[str, bytes], *, scope: Scope = SCOPE, writer: bool = True
) -> tuple[Path, Path]:
    """A host's clone holding the scope's state directory; *writer*: it is the host's
    confirmed one (gh#2417), as the operator does once for a custom directory."""
    ws = tmp_path / name
    _git(tmp_path, "init", "--quiet", str(ws))
    state = ws / ".fr" / "triage-state" / scope.name
    state.mkdir(parents=True)
    for rel, content in files.items():
        (state / rel).parent.mkdir(parents=True, exist_ok=True)
        (state / rel).write_bytes(content)
    if writer:
        confirm_writer(state, scope)
    return ws, state


def _invoke(*args: str) -> Any:
    return CliRunner().invoke(app, ["triage", *args])


def _ref(origin: Path) -> str:
    out = _git(origin, "for-each-ref", "--format=%(objectname)", ref_name(scope_id(SCOPE)))
    return out.strip()


def _export_dir(tmp_path: Path, judgements: bytes) -> Path:
    src = tmp_path / "export"
    (src / SCOPE.name).mkdir(parents=True)
    (src / SCOPE.name / "judgements.yaml").write_bytes(judgements)
    return src


def test_a_command_that_changes_state_pushes_it_after(tmp_path: Path, origin: Path) -> None:
    ws, state = _workspace(tmp_path, "a", {"scope-durable.yaml": DURABLE})
    src = _export_dir(tmp_path, b"schema: 6\nissues: {}\n")

    result = _invoke("state", "import", "--from", str(src), "--repo", REPO, "--dir", str(state))

    assert result.exit_code == 0, result.output
    sha = _ref(origin)
    assert sha, "the change was not pushed"
    assert _git(origin, "show", f"{sha}:judgements.yaml") == "schema: 6\nissues: {}\n"
    assert read_base(state, remote=str(origin), ref=ref_name(scope_id(SCOPE))) == sha


def test_a_command_that_reads_state_fetches_the_ref_first(tmp_path: Path, origin: Path) -> None:
    _, state_a = _workspace(
        tmp_path, "a", {"scope-durable.yaml": DURABLE, "judgements.yaml": b"schema: 6\n"}
    )
    push_state(
        state_a, str(origin), scope_id(SCOPE), expected_old=None, scope=SCOPE,
        state_repo=REPO, client=_Private(),
    )  # fmt: skip
    ws_b, state_b = _workspace(tmp_path, "b", {"scope-durable.yaml": DURABLE})

    result = _invoke("batch", "list", "--repo", REPO, "--dir", str(state_b))

    assert result.exit_code == 0, result.output
    assert (state_b / "judgements.yaml").read_bytes() == b"schema: 6\n"


def test_a_command_that_only_reads_pushes_nothing(tmp_path: Path, origin: Path) -> None:
    ws, state = _workspace(
        tmp_path, "a", {"scope-durable.yaml": DURABLE, "judgements.yaml": b"schema: 6\n"}
    )
    before = push_state(
        state, str(origin), scope_id(SCOPE), expected_old=None, scope=SCOPE,
        state_repo=REPO, client=_Private(),
    )  # fmt: skip
    (state / "judgements.yaml").write_bytes(b"schema: 6\nissues: {}\n")  # local, unpushed

    result = _invoke("batch", "list", "--repo", REPO, "--dir", str(state))

    assert result.exit_code == 0, result.output
    assert _ref(origin) == before
    assert (state / "judgements.yaml").read_bytes() == b"schema: 6\nissues: {}\n"  # kept


def test_a_dead_connection_after_a_command_is_a_warning_not_a_failure(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#1959: the command's own work is done and the state stays local, as for a refusal."""
    from fr.triage import gitseam

    ws, state = _workspace(tmp_path, "a", {"scope-durable.yaml": DURABLE})
    src = _export_dir(tmp_path, b"schema: 6\nissues: {}\n")
    real = gitseam.git

    def dead(args: list[str], cwd: Path) -> str:
        if args[0] == "push":
            raise gitseam.GitError("fatal: unable to access 'x': Could not resolve host: h")
        return real(args, cwd)

    monkeypatch.setattr(gitseam, "git", dead)
    result = _invoke("state", "import", "--from", str(src), "--repo", REPO, "--dir", str(state))

    said = " ".join(result.output.split())
    assert result.exit_code == 0, result.output
    assert "may not be pushed" in said and "not a refusal" in said
    assert _ref(origin) == "" and (state / "judgements.yaml").exists()


def test_a_push_conflict_refuses_with_the_fetch_and_retry_line(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, state = _workspace(tmp_path, "a", {"scope-durable.yaml": DURABLE})
    _, other = _workspace(tmp_path, "b", {"scope-durable.yaml": DURABLE, "lease.yaml": b"x\n"})
    real = triage_state_cmd.import_state

    def racing(*args: Any, **kwargs: Any) -> state_sync.SyncReport:
        # Another workspace pushes between this command's fetch and its push.
        push_state(
            other, str(origin), scope_id(SCOPE), expected_old=None, scope=SCOPE,
            state_repo=REPO, client=_Private(),
        )  # fmt: skip
        return real(*args, **kwargs)

    monkeypatch.setattr(triage_state_cmd, "import_state", racing)
    src = _export_dir(tmp_path, b"schema: 6\n")

    result = _invoke("state", "import", "--from", str(src), "--repo", REPO, "--dir", str(state))

    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    assert " ".join(RETRY_LINE.split()) in flat
    assert _git(origin, "show", f"{_ref(origin)}:lease.yaml") == "x\n"  # theirs kept


def test_outside_a_clone_with_a_state_repo_nothing_is_synced_and_it_says_so(
    tmp_path: Path, origin: Path
) -> None:
    state = tmp_path / "plain"
    state.mkdir()
    (state / "scope-durable.yaml").write_bytes(DURABLE)

    result = _invoke("batch", "list", "--repo", REPO, "--dir", str(state))

    assert result.exit_code == 0, result.output
    assert "not synced" in result.output
    assert _ref(origin) == ""


def test_no_verb_reaches_the_ref_but_the_wrapper_and_the_state_verbs() -> None:
    """ONE wrapper, not per verb: only `triage_cmd` (the wrapper) and `triage_state_cmd`
    (the explicit `state push|fetch`) name the ref operations."""
    import fr.commands as commands

    root = Path(commands.__file__).parent
    hits = sorted(
        p.name
        for p in root.glob("triage*_cmd.py")
        if "push_state" in p.read_text() or "fetch_state" in p.read_text()
    )
    assert hits == ["triage_cmd.py", "triage_state_cmd.py"]


# ------------------------- a push the remote refuses (debug 2026-10-08-cloud-state-ref-proxy)


def _refuse_pushes(bare: Path) -> None:
    """A pre-receive hook refusing every push, standing in for the cloud git proxy's
    HTTP 403: the ref does not move, and it is no compare-and-swap conflict."""
    hook = bare / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'refused by policy' >&2\nexit 1\n")
    hook.chmod(0o755)


@pytest.mark.parametrize("initial", [None, "a" * 40])
def test_collect_never_pins_a_later_tip(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch, initial: str | None
) -> None:
    from fr.triage import debug_cutover

    from tests.unit.triage_fixtures import FakeForge

    forge = FakeForge(issues={REPO: []}, prs={REPO: []}, visibility={REPO: "private"})
    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    ws, state = _workspace(tmp_path, "a", {"scope-durable.yaml": DURABLE})
    monkeypatch.chdir(ws)
    for pin in (initial, "b" * 40):
        monkeypatch.setattr(debug_cutover, "placement", lambda *args, tip=pin: lambda repo: tip)
        result = _invoke("collect", "--repo", REPO, "--dir", str(state))
        assert result.exit_code == 0, result.output
        assert _ref(origin)
        assert not (state / "lease.yaml").exists()
        assert (state / debug_cutover.FILE).exists()
        assert debug_cutover.confirmed(state, scope_id(SCOPE), REPO) == initial


def test_collect_whose_push_is_refused_warns_and_exits_zero(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.triage_fixtures import FakeForge

    forge = FakeForge(issues={REPO: []}, prs={REPO: []}, visibility={REPO: "private"})
    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    ws, state = _workspace(tmp_path, "a", {})
    _refuse_pushes(origin)

    result = _invoke("collect", "--repo", REPO, "--dir", str(state))

    assert result.exit_code == 0, result.output
    assert (state / "facts.json").is_file()
    flat = " ".join(result.output.split())
    assert "warning:" in flat
    assert ref_name(scope_id(SCOPE)) in flat
    assert "stays local until a push succeeds" in flat
    assert _ref(origin) == ""


def test_a_wrapped_command_whose_push_is_refused_warns_and_exits_zero(
    tmp_path: Path, origin: Path
) -> None:
    ws, state = _workspace(tmp_path, "a", {"scope-durable.yaml": DURABLE})
    src = _export_dir(tmp_path, b"schema: 6\nissues: {}\n")
    _refuse_pushes(origin)

    result = _invoke("state", "import", "--from", str(src), "--repo", REPO, "--dir", str(state))

    assert result.exit_code == 0, result.output
    assert "stays local until a push succeeds" in " ".join(result.output.split())
    assert (state / "judgements.yaml").read_bytes() == b"schema: 6\nissues: {}\n"
    assert read_base(state, remote=str(origin), ref=ref_name(scope_id(SCOPE))) is None


def test_a_first_collect_in_an_unconfirmed_directory_pushes_nothing(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#2417: the collect chooses the state repo during the command; the push is asked
    again then, and a copy still pushes nothing."""
    from tests.unit.triage_fixtures import FakeForge

    forge = FakeForge(issues={REPO: []}, prs={REPO: []}, visibility={REPO: "private"})
    monkeypatch.setattr(triage_cmd, "make_forge", lambda: forge)
    ws, state = _workspace(tmp_path, "a", {}, writer=False)

    result = _invoke("collect", "--repo", REPO, "--dir", str(state))

    from fr.triage import debug_cutover

    assert result.exit_code == 0, result.output
    assert (state / "scope-durable.yaml").is_file()  # the state repo was chosen
    assert (state / debug_cutover.PENDING).is_file()  # a cutover waits to be published
    assert not (state / "lease.yaml").exists()  # and no lease was taken to publish it
    assert _ref(origin) == ""
    assert result.stderr.count("nothing was fetched or pushed") == 1  # R4: on stderr
    assert result.output.count("fr triage state writer") == 1


def test_state_push_whose_push_is_refused_still_fails(tmp_path: Path, origin: Path) -> None:
    """Pushing is `state push`'s whole job: a refusal is its failure, exit 2."""
    ws, state = _workspace(
        tmp_path, "a", {"scope-durable.yaml": DURABLE, "judgements.yaml": b"schema: 6\n"}
    )
    _refuse_pushes(origin)

    result = _invoke("state", "push", "--repo", REPO, "--dir", str(state))

    assert result.exit_code == 2, result.output
    assert "refused by policy" in result.output
    assert _ref(origin) == ""


# ------------------------------ a copy of the state directory (derio-net/super-fr#2417)

WIDGETS = Scope(kind="repo", target="example-org/widgets")
OLDEST = "20200101T000000000000Z.json"


def _live(tmp_path: Path, origin: Path) -> tuple[Path, Path]:
    """The scope's confirmed state directory in its own clone, holding facts, judgements and
    30 snapshots, pushed to the state ref."""
    import json

    import yaml

    from tests.unit.triage_board_fixtures import busy

    facts, judged = busy()
    snapshots = {f"snapshots/202001{d:02d}T000000000000Z.json": b"{}\n" for d in range(1, 31)}
    ws, state = _workspace(
        tmp_path,
        "live",
        {
            "scope-durable.yaml": b"state_repo: example-org/widgets\n",
            "facts.json": json.dumps(facts.to_json()).encode(),
            "judgements.yaml": yaml.safe_dump(
                judged.model_dump(mode="json", by_alias=True, exclude_none=True)
            ).encode(),
            **snapshots,
        },
        scope=WIDGETS,
    )
    push_state(
        state, str(origin), scope_id(WIDGETS), expected_old=None, scope=WIDGETS,
        state_repo=WIDGETS.target, client=_Private(),
    )  # fmt: skip
    return ws, state


def _copy(tmp_path: Path, ws: Path, state: Path) -> Path:
    """The whole clone copied, `.git`, `.state-ref` and `.state-writer` included."""
    import shutil

    shutil.copytree(ws, tmp_path / "copy", symlinks=True)
    return tmp_path / "copy" / state.relative_to(ws)


def _bytes(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(root).parts
    }


def _refs(origin: Path) -> str:
    return _git(origin, "for-each-ref", "--format=%(refname) %(objectname)")


def _ref_of(origin: Path, scope: Scope) -> str:
    return _git(origin, "rev-parse", ref_name(scope_id(scope))).strip()


def _live_lease() -> bytes:
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    return (
        f"holder: {scope_id(WIDGETS)} host:other\nstarted: {now.isoformat()}\n"
        f"expires: {(now + timedelta(hours=1)).isoformat()}\n"
    ).encode()


@pytest.mark.parametrize("case", ["matching-tip", "live-lease", "moved-tip"])
def test_a_copy_renders_and_edits_its_own_files_and_moves_nothing(
    tmp_path: Path, origin: Path, case: str
) -> None:
    ws, live = _live(tmp_path, origin)
    copy = _copy(tmp_path, ws, live)
    if case == "live-lease":
        (copy / "lease.yaml").write_bytes(_live_lease())
    if case == "moved-tip":  # the live directory pushed again after the copy was taken
        (live / "origins.yaml").write_bytes(b"schema: 1\n")
        push_state(
            live, str(origin), scope_id(WIDGETS), expected_old=_ref_of(origin, WIDGETS),
            scope=WIDGETS, state_repo=WIDGETS.target, client=_Private(),
        )  # fmt: skip
    refs, original, base = _refs(origin), _bytes(live), (copy / ".state-ref").read_bytes()
    src = tmp_path / "export"
    (src / WIDGETS.name).mkdir(parents=True)
    (src / WIDGETS.name / "origins.yaml").write_bytes(b"schema: 1\nedited: true\n")

    shown = _invoke("overview", "--repo", WIDGETS.target, "--dir", str(copy))
    edited = _invoke(
        "state", "import", "--from", str(src), "--repo", WIDGETS.target, "--dir", str(copy)
    )

    for result in (shown, edited):
        assert result.exit_code == 0, result.output
        assert result.output.count("nothing was fetched or pushed") == 1
        assert "fr triage state writer --repo example-org/widgets --dir" in result.output
    assert _refs(origin) == refs
    assert _bytes(live) == original and (live / "snapshots" / OLDEST).exists()
    assert (copy / ".state-ref").read_bytes() == base
    assert not (copy / "snapshots" / OLDEST).exists()  # its own snapshot, evicted locally
    assert (copy / "origins.yaml").read_bytes() == b"schema: 1\nedited: true\n"


def test_a_confirmed_custom_directory_still_syncs_and_evicts_on_the_branch(
    tmp_path: Path, origin: Path
) -> None:
    ws, live = _live(tmp_path, origin)
    before = _ref_of(origin, WIDGETS)

    result = _invoke("overview", "--repo", WIDGETS.target, "--dir", str(live))

    assert result.exit_code == 0, result.output
    assert "nothing was fetched or pushed" not in result.output
    after = _ref_of(origin, WIDGETS)
    assert after != before
    names = _git(origin, "ls-tree", "--name-only", f"{after}:snapshots").split()
    assert len(names) == 30 and OLDEST not in names


def test_the_default_directory_syncs_with_no_confirmation(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.model import state_dir
    from fr.triage.state_writer import WRITER_FILE

    ws, live = _live(tmp_path, origin)
    nowhere = tmp_path / "nowhere"
    nowhere.mkdir()
    monkeypatch.chdir(nowhere)
    default = state_dir(WIDGETS)
    fetched = _invoke("state", "fetch", "--repo", WIDGETS.target, "--state-repo", WIDGETS.target)
    assert fetched.exit_code == 0, fetched.output
    assert not (default / WRITER_FILE).exists()  # an explicit fetch confirms nothing (R9)
    (default / "facts.json").write_bytes((live / "facts.json").read_bytes())
    before = _ref_of(origin, WIDGETS)

    result = _invoke("overview", "--repo", WIDGETS.target)

    assert result.exit_code == 0, result.output
    assert (default / WRITER_FILE).exists()
    after = _ref_of(origin, WIDGETS)
    assert after != before
    names = _git(origin, "ls-tree", "--name-only", f"{after}:snapshots").split()
    assert len(names) == 30 and OLDEST not in names


def test_an_explicit_fetch_restores_into_a_copy_and_leaves_it_unconfirmed(
    tmp_path: Path, origin: Path
) -> None:
    from fr.triage.state_writer import refusal

    ws, live = _live(tmp_path, origin)
    copy = _copy(tmp_path, ws, live)
    (copy / "judgements.yaml").unlink()
    (copy / ".state-ref").unlink()

    result = _invoke("state", "fetch", "--repo", WIDGETS.target, "--dir", str(copy))

    assert result.exit_code == 0, result.output
    assert (copy / "judgements.yaml").read_bytes() == (live / "judgements.yaml").read_bytes()
    assert refusal(copy, scope_id(WIDGETS)) is not None


# ------------------------------------------- R5: every push checks the writer itself


def test_direct_pushes_and_fetches_from_a_copy_raise_and_move_nothing(
    tmp_path: Path, origin: Path
) -> None:
    from fr.triage.state_writer import StateWriterUnconfirmed

    ws, live = _live(tmp_path, origin)
    copy = _copy(tmp_path, ws, live)
    (copy / "judgements.yaml").write_bytes(b"schema: 6\n")
    refs, remote, sid = _refs(origin), str(origin), scope_id(WIDGETS)
    base = read_base(copy, remote=remote, ref=ref_name(sid))

    with pytest.raises(StateWriterUnconfirmed) as pushed:
        push_state(
            copy, remote, sid, expected_old=base, scope=WIDGETS,
            state_repo=WIDGETS.target, client=_Private(),
        )  # fmt: skip
    with pytest.raises(StateWriterUnconfirmed):
        triage_cmd.push_now(WIDGETS, copy)
    with pytest.raises(StateWriterUnconfirmed):
        triage_cmd.fetch_now(WIDGETS, copy)

    assert "fr triage state writer --repo example-org/widgets --dir" in pushed.value.command
    assert _refs(origin) == refs
    assert (copy / "judgements.yaml").read_bytes() == b"schema: 6\n"  # no fetch over it


def test_the_lease_release_from_a_copy_is_nothing_with_the_reason(
    tmp_path: Path, origin: Path
) -> None:
    from fr.triage.lease import holder_of
    from fr.triage.state_ref import release_lease_ref

    ws, live = _live(tmp_path, origin)
    holder = "host:feedfacefeedface"
    sid = scope_id(WIDGETS)
    (live / "lease.yaml").write_bytes(
        _live_lease().replace(f"{sid} host:other".encode(), holder_of(sid, holder).encode())
    )
    push_state(
        live, str(origin), sid, expected_old=_ref_of(origin, WIDGETS), scope=WIDGETS,
        state_repo=WIDGETS.target, client=_Private(),
    )  # fmt: skip
    copy = _copy(tmp_path, ws, live)
    refs = _refs(origin)
    base = read_base(copy, remote=str(origin), ref=ref_name(sid))

    outcome, why = release_lease_ref(copy, str(origin), sid, holder, expected_old=base)
    now_outcome, now_why = triage_cmd.release_now(WIDGETS, copy, holder)

    assert outcome == "nothing" and "not a confirmed state directory" in why
    assert now_outcome == "nothing" and "fr triage state writer" in now_why
    assert _refs(origin) == refs
    assert triage_cmd.release_now(WIDGETS, live, holder)[0] == "pushed"  # the writer may


def test_the_driver_stops_on_an_unconfirmed_directory_with_the_command() -> None:
    from fr.triage.drive_errors import DriverRefusal, classify
    from fr.triage.state_writer import StateWriterUnconfirmed

    exc = StateWriterUnconfirmed("x is not a confirmed state directory", "fr triage state writer")
    failure = classify(exc)

    assert isinstance(failure, DriverRefusal)
    assert failure.cause == "state-writer-unconfirmed"
    assert "`fr triage state writer`" in failure.resume
