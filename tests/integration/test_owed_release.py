"""When the queue asks this repo's own release program whether a release is owed for `main`
as it stands (#2175): the real program and executor over a private remote.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fr.triage.model import QueueRecord
from fr.triage.queue_exec import QueueConfig, QueueExecutor, QueuePorts, ReleaseRun
from fr.triage.queue_release import ReleaseInputs
from fr.triage.release_facts import read_tags
from fr.triage.wave_queue import QueueAction, QueuePlan

from tests.integration.queue_git import REPO, SCOPE, World, git, world
from tests.unit.test_release_forge import _seed

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import version_surfaces as vs  # noqa: E402

pytestmark = pytest.mark.own_artifacts

RC = "4.24.0-rc.1"
WAITING = {"number": 7, "labels": ["gate:tester"], "headRefName": "feat/x",
           "mergedAt": "2026-12-18T00:00:00Z"}  # fmt: skip


def _tag(w: World, name: str, sha: str) -> None:
    git(w.seed, "fetch", "--quiet", "origin")
    git(w.seed, "tag", name, sha)
    git(w.seed, "push", "--quiet", "origin", name)


def _candidate(tmp_path: Path) -> tuple[World, Path]:
    """`main` at its candidate's release commit: v4.23.0, then v4.24.0-rc.1 at the tip."""
    w = world(tmp_path)
    files = tmp_path / "surfaces"
    _seed(files)
    scripts = ("release_program", "changes", "forge_env", "installable", "version_surfaces",
               "versions")  # fmt: skip
    base = w.move_main({
        **{p.relative_to(files).as_posix(): p.read_text() for p in files.rglob("*")
           if p.is_file()},
        **{f"scripts/{s}.py": (ROOT / "scripts" / f"{s}.py").read_text() for s in scripts},
    })  # fmt: skip
    _tag(w, "v4.23.0", base)
    paths = vs.write_version(files, RC)
    tip = w.move_main({p: (files / p).read_text() for p in paths}, message=f"release: v{RC}")
    _tag(w, f"v{RC}", tip)
    w.fetch()
    return w, files


def _ask(
    w: World, *merged: dict[str, Any], unknown: str | None = None, last: str = "v4.23.0"
) -> tuple[QueueExecutor, list[Any], str]:
    """One pass's release-only action on `main`; (the executor, its events, its line)."""
    events: list[Any] = []

    def inputs(_: Any) -> ReleaseInputs:
        return ReleaseInputs(tags=read_tags(w.checkout), last_final=last, since=None,
                             merged=list(merged), earlier={}, fr_sha=None,
                             unknown=unknown)  # fmt: skip

    ex = QueueExecutor(QueuePorts(
        checkout=w.checkout, client=None, repo=REPO, scope=SCOPE, default="main",
        method="merge", version=None, config=QueueConfig(release="train", land="push"),
        scratch=w.scratch, record=lambda e, **_: events.append(e),
        entry_of=lambda key: None, pr_of=lambda key: None,
        now=lambda: datetime(2026, 12, 22, tzinfo=UTC),
        release=ReleaseRun((sys.executable, "scripts/release_program.py"), inputs),
    ))  # fmt: skip
    base = w.main()
    act = QueueAction("queue-release-train", REPO, "release what is owed", base=base)
    (line,) = ex.execute(QueuePlan(REPO, (act,)), QueueRecord(repo=REPO, scope=SCOPE, base=base))
    return ex, events, line


def test_a_candidate_on_main_with_no_gate_waiting_gets_its_final(tmp_path: Path) -> None:
    """#2175, as on v11.1.0: the last gate passed while `main` stood at the candidate's own
    tagged release commit, and every pass said `is tagged: nothing to release`."""
    w, _ = _candidate(tmp_path)
    ex, events, line = _ask(w)
    assert [(e.kind, e.release.kind, e.release.version) for e in events] == [
        ("release_train", "final", "4.24.0")], line  # fmt: skip
    assert ex.release_left == "built"


def test_a_candidate_on_main_with_a_gate_waiting_stays_as_it_is(tmp_path: Path) -> None:
    w, _ = _candidate(tmp_path)
    ex, events, line = _ask(w, WAITING)
    assert events == [] and "no release is owed" in line
    assert not ex.release_left


def test_a_landed_final_is_not_made_again_before_nor_after_its_tag(tmp_path: Path) -> None:
    w, files = _candidate(tmp_path)
    paths = vs.write_version(files, "4.24.0")
    tip = w.move_main({p: (files / p).read_text() for p in paths}, message="release: v4.24.0")
    w.fetch()
    ex, events, line = _ask(w)
    assert events == [] and "waits for its tag" in line and not ex.release_left
    _tag(w, "v4.24.0", tip)
    ex, events, line = _ask(w)
    assert events == [] and "nothing to release" in line and not ex.release_left


def test_a_commit_holding_a_candidate_and_its_final_has_nothing_to_release(tmp_path: Path) -> None:
    w, _ = _candidate(tmp_path)
    _tag(w, "v4.24.0", w.main())
    _, events, line = _ask(w)
    assert events == [] and "nothing to release" in line


def test_a_gate_state_that_could_not_be_read_is_no_answer(tmp_path: Path) -> None:
    """Review d-r5: at the candidate's own commit an unknown gate state makes the program say
    `none`, which one failed label read would turn into a final never made."""
    w, _ = _candidate(tmp_path)
    ex, events, line = _ask(w, unknown="PR #7 could not be read (HTTP 502)")
    assert events == [] and "HTTP 502" in line and "no release is owed" not in line
    assert ex.release_left == "unbuilt"


def test_an_unread_gate_state_holds_nothing_when_no_candidate_waits_for_its_final(
    tmp_path: Path,
) -> None:
    """Review d-r8: past the final with nothing pending, no gate can change the answer."""
    w, files = _candidate(tmp_path)
    paths = vs.write_version(files, "4.24.0")
    tip = w.move_main({p: (files / p).read_text() for p in paths}, message="release: v4.24.0")
    _tag(w, "v4.24.0", tip)
    w.move_main({"docs/x.md": "x\n"}, message="docs: x (#2175)")
    w.fetch()
    ex, events, line = _ask(w, unknown="PR #2175 could not be read", last="v4.24.0")
    assert events == [] and "no release is owed" in line and not ex.release_left
