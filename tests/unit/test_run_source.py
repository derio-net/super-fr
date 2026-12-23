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


def test_a_read_the_forge_did_not_answer_is_not_kept(
    tmp_path: Path, monkeypatch, reads: list[int]
) -> None:
    _, _, run, source = _source(tmp_path, monkeypatch, forge=Forge(fail=True))
    assert run("push").exit_code == 0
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


def test_a_read_asks_the_protection_again_and_fetches_nothing_itself(
    tmp_path: Path, monkeypatch, reads: list[int]
) -> None:
    from fr.config import protection

    work, _, _, _ = _source(tmp_path, monkeypatch)
    key = ("forge", None, REPO, "fr-config")
    protection._CACHE[key] = protection.Enforced(REPO, "fr-config")
    RunSource(work, Forge()).discover()
    assert key not in protection._CACHE
    assert protection.by_command(work, "refs/remotes/origin/fr-config")
