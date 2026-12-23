"""`RunSource`: the offered tickets of every live run, as run-unit `WorkItem`s, read again
only when something it reads moved (spec 2026-12-batch-ready-tickets R7)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.run import ready
from fr.run.ready.refresh import refresh
from fr.run.ticket_source import TicketSource
from fr_dispatch.protocols import Source
from fr_dispatch.run_source import RunSource
from fr_dispatch.work_item import run_item_id

from tests.unit.settings_repo import feature_id_of, git
from tests.unit.test_run_ready import CLI_ONLY, GATE, Forge, _env
from tests.unit.test_solo_publication import stealth_home, workspace
from tests.unit.test_solo_tickets import SHAPE

__all__ = ["stealth_home"]

REPO = "acme/widgets"


@pytest.fixture
def stations(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every shape as if copied to `staffing: stations`, which the grammar refuses until the
    Local Router exists."""
    real = TicketSource.manifest

    def manifest(self, state):  # type: ignore[no-untyped-def]
        return real(self, state).model_copy(update={"staffing": "stations"})

    monkeypatch.setattr(TicketSource, "manifest", manifest)


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """How many listings were read."""
    count: list[int] = []
    real = ready.listing

    def counted(*a, **k):  # type: ignore[no-untyped-def]
        count.append(1)
        return real(*a, **k)

    monkeypatch.setattr(ready, "listing", counted)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda _root: REPO)
    return count


def _source(tmp_path: Path, monkeypatch, shape: str = SHAPE, forge: Forge | None = None):
    wt, run = workspace(tmp_path, "quiet", shape=shape)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    return work, wt, run, RunSource(work, forge or Forge(), refresh=lambda: refresh(work))


def test_it_is_a_source() -> None:
    source: Source = RunSource(Path("."))
    assert source.name == "runs"


def test_an_offered_ticket_is_one_run_item(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    work, _, run, source = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    (item,) = source.discover()
    rid = feature_id_of("book")
    assert item.id == run_item_id(REPO, rid) and item.unit == "run" and item.repo == REPO
    assert item.workflow == "solo" and item.payload["unit"]["step"] == "edit"
    assert item.payload["here"] == {"ready": True, "reason": None}
    assert item.payload["elsewhere"] == {"ready": True, "reason": None}


def test_a_solo_run_is_never_offered(tmp_path: Path, monkeypatch, reads: list[int]) -> None:
    _, _, run, source = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    assert source.discover() == []


def test_a_ready_run_of_a_schema_1_workflow_is_never_offered(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    shape = "workflow: solo\nschema: 1\nunit: run\nsteps:\n  - {id: edit, kind: agent}\n"
    work, _, run, source = _source(tmp_path, monkeypatch, shape)
    assert run("push").exit_code == 0
    (row,) = ready.listing(work, Forge()).rows
    assert row.here.ready and row.withheld == ("schema-1 workflow",)
    assert source.discover() == []


def test_a_paused_run_is_never_offered(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    from tests.unit.test_solo_stops import CLI

    work, _, run, source = _source(tmp_path, monkeypatch, CLI)
    assert run("run", "advance", "$run", "--stop-after", "edit/one").exit_code == 0
    assert run("push").exit_code == 0
    (row,) = ready.listing(work, Forge()).rows
    assert row.withheld == ("paused",)
    assert source.discover() == []


@pytest.mark.parametrize("shape", [GATE, CLI_ONLY])
def test_a_waiting_or_delivered_run_is_never_offered(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int], shape: str
) -> None:
    _, _, run, source = _source(tmp_path, monkeypatch, shape)
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    assert source.discover() == []


def test_a_second_read_waits_for_something_to_move(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    from fr.isolation.types import state_path
    from fr.placement.quiet import worktree_path

    work, wt, run, source = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    first = source.discover()
    assert source.discover() == first and len(reads) == 1
    git(tmp_path / "origin.git", "branch", "-q", "other", "main")
    source.discover()
    assert len(reads) == 2
    git(wt, "commit", "-q", "--allow-empty", "-m", "a workspace commit")
    source.discover()
    assert len(reads) == 3
    note = next(worktree_path(work).rglob("feature.yaml")).parent / "notes.md"
    note.write_text("uncommitted\n")
    source.discover()
    assert len(reads) == 4
    record = state_path(work, "feat/book")
    record.write_text(record.read_text().replace("\n", "\n ", 1))
    source.discover()
    assert len(reads) == 5
    git(tmp_path / "origin.git", "branch", "-q", "-D", "other")
    source.discover()
    assert len(reads) == 6
    source.discover()
    assert len(reads) == 6


def test_a_caller_that_empties_an_answer_changes_no_later_one(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    _, _, run, source = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    first = source.discover()
    (item,) = first
    first.clear()
    assert source.discover() == [item] and len(reads) == 1


def _repo_source(tmp_path: Path, monkeypatch) -> tuple[Path, RunSource]:
    """(the workspace, a source over it) of one pushed run under `repo`."""
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    assert run("push").exit_code == 0
    work = tmp_path / "work"
    return wt, RunSource(work, Forge(), refresh=lambda: refresh(work))


def test_an_uncommitted_cursor_under_repo_is_read_again(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    from fr.artifacts.layout import repo_rel

    from tests.unit.test_run_ready_edges import _paused

    wt, source = _repo_source(tmp_path, monkeypatch)
    assert len(source.discover()) == 1
    cursor = wt / repo_rel("run", "book")
    cursor.write_text(_paused(cursor.read_text()))
    assert source.discover() == []


def test_a_second_edit_of_an_uncommitted_file_is_read_again(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    wt, source = _repo_source(tmp_path, monkeypatch)
    own = wt / ".fr" / "workflows" / "solo.yaml"
    own.parent.mkdir(parents=True)
    for skill in ("first", "second"):
        own.write_text(SHAPE.replace("[read, correct]", f"[{skill}]"))
        (item,) = source.discover()
        assert item.payload["unit"]["skills"] == [skill]


def test_a_read_the_forge_did_not_answer_is_not_kept(
    tmp_path: Path, monkeypatch, reads: list[int]
) -> None:
    _, _, run, source = _source(tmp_path, monkeypatch, forge=Forge(fail=True))
    assert run("push").exit_code == 0
    source.discover()
    source.discover()
    assert len(reads) == 2


def test_a_read_over_an_unfinished_publication_is_not_kept(
    tmp_path: Path, monkeypatch, reads: list[int]
) -> None:
    from tests.unit.test_solo_publication import reject
    from tests.unit.test_solo_stops import CLI

    _, _, run, source = _source(tmp_path, monkeypatch, CLI)
    reject(tmp_path / "origin.git")
    assert run("run", "advance", "$run").exit_code == 2
    source.discover()
    source.discover()
    assert len(reads) == 2


def test_a_failed_read_and_a_repo_with_no_owner_raise(tmp_path: Path, monkeypatch) -> None:
    from fr.settings import SettingsError

    work, _, run, source = _source(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="owner/name"):
        source.discover()
    monkeypatch.setattr("fr._hosts.origin_slug", lambda _root: REPO)
    git(work, "update-ref", "-d", "refs/remotes/origin/fr")
    with pytest.raises(SettingsError):
        RunSource(work, Forge()).discover()


def _stealth(tmp_path: Path, monkeypatch) -> tuple[Path, Path, RunSource]:
    """(the main checkout, the workspace, a source over them) of one stealth run."""
    wt, _ = workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    return work, wt, RunSource(work, Forge(), refresh=lambda: refresh(work))


def _clone(wt: Path) -> Path:
    from fr.placement import stealth

    found = stealth.marker_tracking(wt)
    assert found is not None
    return stealth.worktree_path(wt, found[0])


def test_a_stealth_run_is_not_offered_while_its_tracking_repo_does_not_answer(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    _, _, source = _stealth(tmp_path, monkeypatch)
    (item,) = source.discover()
    assert item.payload["here"]["ready"] and not item.payload["elsewhere"]["ready"]
    track = tmp_path / "track.git"
    track.rename(tmp_path / "away.git")
    assert source.discover() == [] and source.discover() == []
    assert len(reads) == 3
    (tmp_path / "away.git").rename(track)
    assert source.discover() == [item]


def test_a_push_to_the_tracking_branch_alone_is_read_again(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    from tests.unit.test_run_ready_edges import _elsewhere, _note

    _, _, source = _stealth(tmp_path, monkeypatch)
    assert len(source.discover()) == 1
    _elsewhere(tmp_path, "track.git", "main", _note)
    assert source.discover() == []


def test_the_stealth_configuration_and_a_missing_clone_are_part_of_the_digest(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    import shutil

    from fr.config.space import stealth_checkout

    work, wt, source = _stealth(tmp_path, monkeypatch)
    track, clone = tmp_path / "track.git", _clone(wt)
    config = stealth_checkout(wt, clone)
    if not config.exists():
        git(track, "branch", "-f", "main-config", "main")
        git(tmp_path, "clone", "-q", "-b", "main-config", str(track), str(config))
    assert source.discover() == source.discover() and len(reads) == 1
    (config / "uncommitted.yaml").write_text("a: 1\n")
    source.discover()
    assert len(reads) == 2
    git(config, "add", "-A")
    git(config, "commit", "-qm", "a shape")
    source.discover()
    assert len(reads) == 3
    beside = next(clone.rglob("feature.yaml")).parent / "notes.md"
    beside.write_text("uncommitted\n")
    source.discover()
    assert len(reads) == 4
    shutil.rmtree(clone)
    assert RunSource(work, Forge()).discover() == []


def _own_workflow(work: Path, text: str | None) -> None:
    """The quiet repo's own `solo` workflow on the origin's `fr-config`, or none any more."""
    from fr.config.space import quiet_checkout

    config = quiet_checkout(work)
    if not (config / ".git").exists():
        git(work, "worktree", "add", "-q", "-B", "fr-config", str(config), "origin/fr-config")
    own = config / ".fr" / "workflows" / "solo.yaml"
    own.parent.mkdir(parents=True, exist_ok=True)
    if text is None:
        own.unlink()
    else:
        own.write_text(text)
    git(config, "add", "-A")
    git(config, "commit", "-qm", "own workflow")
    git(config, "push", "-q", "origin", "HEAD:fr-config")


def test_an_executor_after_a_read_fetches_and_checks_the_configuration_again(
    tmp_path: Path, monkeypatch, reads: list[int]
) -> None:
    from fr.config import protection
    from fr.config.degraded import usable_bytes
    from fr.config.space import quiet_checkout

    work, _, _, _ = _source(tmp_path, monkeypatch)
    _own_workflow(work, SHAPE)
    git(work, "fetch", "-q", "origin")
    asked: list[int] = []

    def protected(*_a: object, **_k: object) -> protection.Enforced:
        asked.append(1)
        return protection.Enforced(REPO, "fr-config")

    monkeypatch.setattr(protection, "protection_of", protected)
    monkeypatch.setattr(protection, "_origin_slug", lambda _root: REPO)
    before = git(work, "rev-parse", "origin/fr-config")
    path = quiet_checkout(work) / ".fr" / "workflows" / "solo.yaml"
    _own_workflow(work, None)  # deleted on the origin by its reviewers
    path.write_text(SHAPE)
    git(work, "update-ref", "refs/remotes/origin/fr-config", before.strip())
    RunSource(work, Forge()).discover()
    assert asked and git(work, "rev-parse", "origin/fr-config") == before  # it fetched nothing
    assert usable_bytes(work, path, "run solo") is None  # gone at the tip it fetched now
    assert git(work, "rev-parse", "origin/fr-config") != before
    protection.forget()  # another command
    RunSource(work, Forge()).discover()
    monkeypatch.setattr(protection, "_target", lambda _space: ("acme/other", "fr-config"))
    with pytest.raises(protection.UncheckedTipError, match="not the repository"):
        usable_bytes(work, path, "run solo")


def test_a_read_of_the_rules_that_failed_is_not_kept(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    from fr.config import protection

    work, _, run, _ = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    _own_workflow(work, SHAPE)
    git(work, "fetch", "-q", "origin")
    answers: list[Exception] = [protection.ProtectionReadError("HTTP 502")]

    def flaky(*_a: object, **_k: object) -> protection.Enforced:
        if answers:
            raise answers[0]
        return protection.Enforced(REPO, "fr-config")

    monkeypatch.setattr(protection, "protection_of", flaky)
    monkeypatch.setattr(protection, "_origin_slug", lambda _root: REPO)
    source = RunSource(work, Forge())
    assert source.discover() == []
    answers.clear()
    assert len(source.discover()) == 1


@pytest.mark.parametrize("command", ["remote", "rev-parse"])
def test_a_git_that_did_not_finish_is_not_kept(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int], command: str
) -> None:
    from fr.git import GitUnavailableError
    from fr.run import ticket_inputs

    work, _, run, source = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0

    real = ticket_inputs.git_answer

    def hang(root: Path, *args: str) -> object:
        if args[0] == command:
            raise GitUnavailableError(f"`git {command}` did not finish within 30s")
        return real(root, *args)

    with monkeypatch.context() as patch:
        patch.setattr(ticket_inputs, "git_answer", hang)
        assert source.discover() == []
    (item,) = source.discover()
    assert item.payload["elsewhere"]["ready"]


def test_polling_leaves_no_copy_and_nothing_remembered_of_one(
    tmp_path: Path, monkeypatch, reads: list[int]
) -> None:
    import sys

    from fr.artifacts.layout import layout_for
    from fr.placement import unconverted
    from fr.placement.quiet import worktree_path

    work, wt, run, _ = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    author = tmp_path / "author"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "origin.git"), str(author))
    git(work, "worktree", "remove", "--force", str(worktree_path(work)))
    kept = layout_for(wt, read_only=True).root  # another reader's of this process
    assert "fr-artifacts-" in str(kept)
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(tmp))
    source = RunSource(work, Forge(), refresh=lambda: refresh(work))
    for n in range(3):
        (next(author.rglob("feature.yaml")).parent / "notes.md").write_text(f"{n}\n")
        git(author, "add", "-A")
        git(author, "commit", "-qm", "moved")
        git(author, "push", "-q", "origin", "fr")
        source.discover()
    assert len(reads) == 3 and not list(tmp.iterdir())
    held = [
        f"{name}.{key}"
        for name, module in list(sys.modules.items()) if name.startswith("fr.")
        for key, value in vars(module).items()
        if isinstance(value, dict | set | list) and not key.startswith("__")
        and str(tmp) in repr(value)
    ]  # fmt: skip
    assert not held
    assert kept in unconverted._LAYOUTS.values() and any(kept.rglob("run.yaml"))


def test_a_record_whose_tracking_branch_cannot_be_parsed_stops_no_read(
    tmp_path: Path, monkeypatch, stations: None, reads: list[int]
) -> None:
    import json

    from fr.isolation.types import state_path

    work, _, run, source = _source(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    good = json.loads(state_path(work, "feat/book").read_text())
    other = {**good, "branch": "feat/other", "placement": "stealth", "tracking": "garbage"}
    state_path(work, "feat/other").write_text(json.dumps(other))
    first = source.discover()
    assert len(first) == 1 and source.discover() == first and len(reads) == 1
    named = ready.listing(work, Forge(), refresh(work)).unreadable
    assert [u.run for u in named] == ["workspace feat/other"]
    assert "'garbage'" in named[0].reason and not named[0].transient


def test_a_file_that_cannot_be_read_stops_no_digest(
    tmp_path: Path, monkeypatch, reads: list[int]
) -> None:
    from fr.isolation.types import state_path

    work, _, _, source = _source(tmp_path, monkeypatch)
    state_path(work, "feat/other").mkdir()  # a record that is no file
    assert source.discover() == source.discover() and len(reads) == 1
