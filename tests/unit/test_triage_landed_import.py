"""The wave driver imports the durable scope paths a landing changed (spec
2026-12-01-post-merge-steps R8-R12)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fr.triage.errors import TriageError
from fr.triage.queue_exec import Landing
from fr.triage.scope_config import scope_id
from fr.triage.wave_driver_landed import LandedImportMixin, landed_state_paths

ROOT = "docs/triage/derio-net--super-fr"


def test_landed_state_paths_keeps_the_durable_scope_paths_sorted() -> None:
    changed = {
        f"{ROOT}/history/a.md",
        f"{ROOT}/judgements.yaml",
        f"{ROOT}/exported-by",
        f"{ROOT}/exported-files",
        f"{ROOT}/README.md",
        f"{ROOT}/history/__pycache__/x.pyc",
        "docs/triage/other/judgements.yaml",
        "packages/x.py",
    }
    got = landed_state_paths(changed, "docs/triage", "derio-net--super-fr")
    assert got == ("history/a.md", "judgements.yaml")


def test_landed_state_paths_is_empty_when_nothing_is_under_the_root() -> None:
    assert landed_state_paths({"packages/x.py"}, "docs/triage", "s") == ()


class FakeCheckout:
    """Models gitseam.Checkout's diff_paths, show and snapshot_paths."""

    def __init__(self, trees: dict[str, dict[str, str]]) -> None:
        self.trees = trees
        self.diffs: list[tuple[str, str]] = []

    def diff_paths(self, one: str, two: str) -> tuple[str, ...]:
        self.diffs.append((one, two))
        a, b = self.trees[one], self.trees[two]
        return tuple(sorted(p for p in {*a, *b} if a.get(p) != b.get(p)))

    def show(self, ref: str, file: str) -> str | None:
        return self.trees[ref].get(file)

    def snapshot_paths(self, ref: str, paths: tuple[str, ...], dest: Path) -> None:
        for path, text in self.trees[ref].items():
            if any(path == p or path.startswith(f"{p}/") for p in paths):
                (dest / path).parent.mkdir(parents=True, exist_ok=True)
                (dest / path).write_text(text)


class Driver(LandedImportMixin):
    def __init__(self, tmp: Path, checkout: FakeCheckout, export: bool = True) -> None:
        self.scope = SimpleNamespace(name="derio-net--super-fr")
        self.target = tmp / "state"
        self.target.mkdir()
        self.said: list[str] = []
        self.ports = SimpleNamespace(say=self.said.append)
        self._fake = checkout
        self.facts = SimpleNamespace(
            config_for=lambda repo: SimpleNamespace(
                export=SimpleNamespace(path="docs/triage") if export else None
            )
        )

    def checkout(self, repo: str) -> Any:
        return self._fake


def landing(kind: str, commit: str, parent: str, pr: int = 1) -> Landing:
    ref = SimpleNamespace(kind=kind, batch="b", pr=pr)
    return Landing(f"k{pr}", ref, pr, "h", "head", commit, parent)  # type: ignore[arg-type]


def owner() -> str:
    return scope_id(SimpleNamespace(name="derio-net--super-fr"))  # type: ignore[arg-type]


def trees(**extra: dict[str, str]) -> dict[str, dict[str, str]]:
    base = {
        "p": {f"{ROOT}/history/b.md": "b", f"{ROOT}/exported-by": owner() + "\n"},
        "c": {f"{ROOT}/history/a.md": "a", f"{ROOT}/exported-by": owner() + "\n"},
    }
    base.update(extra)
    return base


def test_a_batch_landing_imports_added_and_removed_paths(tmp_path: Path) -> None:
    co = FakeCheckout(trees())
    drv = Driver(tmp_path, co)
    (drv.target / "history").mkdir()
    (drv.target / "history" / "a.md").write_text("old")
    (drv.target / "history" / "b.md").write_text("b")
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert (drv.target / "history" / "a.md").read_text() == "a"
    assert not (drv.target / "history" / "b.md").exists()
    assert len(drv.said) == 1
    line = drv.said[0]
    assert "o/r" in line and "c" in line and "history/a.md" in line and "history/b.md" in line
    assert not any(p.name == ".git" for p in drv.target.rglob("*"))


def test_an_export_only_landing_imports_nothing_and_reads_no_diff(tmp_path: Path) -> None:
    co = FakeCheckout(trees())
    drv = Driver(tmp_path, co)
    drv._import_landed(drv.facts, "o/r", [landing("export", "c", "p")])  # type: ignore[arg-type]
    assert co.diffs == [] and not (drv.target / "history").exists()


def test_a_mixed_landing_imports_only_the_batch_entry(tmp_path: Path) -> None:
    t = trees(
        e={f"{ROOT}/history/e.md": "e", f"{ROOT}/exported-by": owner()},
        x={f"{ROOT}/history/e.md": "e", f"{ROOT}/history/z.md": "z"},
    )
    co = FakeCheckout(t)
    drv = Driver(tmp_path, co)
    drv._import_landed(  # type: ignore[arg-type]
        drv.facts, "o/r", [landing("export", "x", "e", 2), landing("batch", "c", "p", 3)]
    )
    assert co.diffs == [("p", "c")]
    assert (drv.target / "history" / "a.md").exists()
    assert not (drv.target / "history" / "z.md").exists()


def test_another_scopes_owner_imports_nothing(tmp_path: Path) -> None:
    t = trees()
    t["c"][f"{ROOT}/exported-by"] = "s-deadbeef\n"
    drv = Driver(tmp_path, FakeCheckout(t))
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert not (drv.target / "history").exists()
    assert len(drv.said) == 1 and "s-deadbeef" in drv.said[0]


def test_no_owner_file_imports(tmp_path: Path) -> None:
    t = trees()
    del t["c"][f"{ROOT}/exported-by"]
    del t["p"][f"{ROOT}/exported-by"]
    drv = Driver(tmp_path, FakeCheckout(t))
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert (drv.target / "history" / "a.md").read_text() == "a"


def test_an_unknown_parent_warns_and_imports_nothing(tmp_path: Path) -> None:
    co = FakeCheckout(trees())
    drv = Driver(tmp_path, co)
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "")])  # type: ignore[arg-type]
    assert co.diffs == [] and not (drv.target / "history").exists()
    assert len(drv.said) == 1 and drv.said[0].startswith("warn")


def test_a_path_absent_from_commit_and_state_is_dropped(tmp_path: Path) -> None:
    t = trees()
    t["p"][f"{ROOT}/history/ghost.md"] = "g"  # removed by the landing, never in the state
    drv = Driver(tmp_path, FakeCheckout(t))
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert (drv.target / "history" / "a.md").exists()
    assert all("ghost" not in line for line in drv.said)


def test_an_import_failure_is_a_warning_and_leaves_the_state(
    tmp_path: Path, monkeypatch: Any
) -> None:
    import fr.triage.wave_driver_landed as mod

    def boom(*a: Any, **k: Any) -> None:
        raise TriageError("nope")

    monkeypatch.setattr(mod, "import_state", boom)
    drv = Driver(tmp_path, FakeCheckout(trees()))
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert not (drv.target / "history").exists()
    assert len(drv.said) == 1 and drv.said[0].startswith("warn") and "nope" in drv.said[0]
    assert not any(p.name == ".git" for p in drv.target.rglob("*"))


def test_a_repo_without_export_config_does_nothing(tmp_path: Path) -> None:
    co = FakeCheckout(trees())
    drv = Driver(tmp_path, co, export=False)
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert co.diffs == [] and drv.said == []


def test_queue_landed_calls_the_import_once_with_the_landings(tmp_path: Path) -> None:
    from fr.triage.wave_driver_queue import QueueMixin

    (tmp_path / "judgements.yaml").write_text("schema: 16\nbatches: []\n")
    calls: list[tuple[Any, ...]] = []
    stub = SimpleNamespace(
        target=tmp_path,
        _queue_admitted={},
        ports=SimpleNamespace(),
        _import_landed=lambda *a: calls.append(a),
    )
    lands = [landing("batch", "c", "p")]
    QueueMixin._queue_landed(stub, "facts", "o/r", lands)  # type: ignore[arg-type]
    assert calls == [("facts", "o/r", lands)]


def test_a_failure_after_the_import_wrote_restores_the_state(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """p2-r1: all or nothing. An import that copied and removed files, then failed,
    leaves every path it touched as the state held it before."""
    import fr.triage.wave_driver_landed as mod

    real = mod.import_state

    def half(*a: Any, **k: Any) -> Any:
        real(*a, **k)  # every write happens, then the failure
        raise TriageError("disk full")

    monkeypatch.setattr(mod, "import_state", half)
    drv = Driver(tmp_path, FakeCheckout(trees()))
    (drv.target / "history").mkdir()
    (drv.target / "history" / "a.md").write_text("old")
    (drv.target / "history" / "b.md").write_text("b")
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert (drv.target / "history" / "a.md").read_text() == "old"
    assert (drv.target / "history" / "b.md").read_text() == "b"
    assert len(drv.said) == 1 and "the state is unchanged" in drv.said[0]


def test_a_failure_removes_a_file_the_state_did_not_hold(tmp_path: Path, monkeypatch: Any) -> None:
    import fr.triage.wave_driver_landed as mod

    real = mod.import_state

    def half(*a: Any, **k: Any) -> Any:
        real(*a, **k)
        raise TriageError("disk full")

    monkeypatch.setattr(mod, "import_state", half)
    drv = Driver(tmp_path, FakeCheckout(trees()))
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert not (drv.target / "history" / "a.md").exists()


def test_the_scratch_directory_is_outside_the_state_and_removed(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """p2-r2: the snapshot is a git repo; the state directory is committed and pushed."""
    import tempfile

    import fr.triage.wave_driver_landed as mod

    made: list[Path] = []
    real = tempfile.mkdtemp

    def record(*a: Any, **k: Any) -> str:
        path = real(*a, **k)
        made.append(Path(path))
        return path

    monkeypatch.setattr(mod.tempfile, "mkdtemp", record)
    drv = Driver(tmp_path, FakeCheckout(trees()))
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert len(made) == 1
    assert not made[0].is_relative_to(drv.target)
    assert not made[0].exists()
    assert not any(p.name == ".git" for p in drv.target.rglob("*"))


def _git(cwd: Path, *args: str) -> str:
    import subprocess

    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip


def test_a_real_git_checkout_round_trip(tmp_path: Path) -> None:
    """p2-r3: the real Checkout's diff_paths, show and snapshot_paths, not the fake."""
    from fr.triage.gitseam import Checkout

    repo = tmp_path / "repo"
    (repo / ROOT / "history").mkdir(parents=True)
    _git(tmp_path, "init", "--quiet", str(repo))
    _git(repo, "remote", "add", "origin", "https://example.invalid/o/r.git")
    (repo / ROOT / "exported-by").write_text(owner() + "\n")
    (repo / ROOT / "history" / "b.md").write_text("b")
    (repo / "README.md").write_text("r")
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "-m", "parent")
    parent = _git(repo, "rev-parse", "HEAD")
    (repo / ROOT / "history" / "b.md").unlink()
    (repo / ROOT / "history" / "a.md").write_text("a")
    (repo / ROOT / "README.md").write_text("not state")
    (repo / "README.md").write_text("changed too")
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "-m", "landing")
    commit = _git(repo, "rev-parse", "HEAD")

    class Real(Driver):
        def checkout(self, repo_name: str) -> Any:
            return Checkout(repo)

    drv = Real(tmp_path, FakeCheckout({}))
    (drv.target / "history").mkdir()
    (drv.target / "history" / "a.md").write_text("old")
    (drv.target / "history" / "b.md").write_text("b")
    (drv.target / "history" / "untouched.md").write_text("mine")
    drv._import_landed(drv.facts, "o/r", [landing("batch", commit, parent)])  # type: ignore[arg-type]
    assert (drv.target / "history" / "a.md").read_text() == "a"
    assert not (drv.target / "history" / "b.md").exists()
    assert not (drv.target / "README.md").exists()
    assert (drv.target / "keep.md").exists() is False  # nothing outside the landed paths
    assert (drv.target / "history" / "untouched.md").read_text() == "mine"
    assert len(drv.said) == 1 and drv.said[0].startswith("export"), drv.said


# -- lens review (l-tests-r1..r3, l-errors-r1, r2) -------------------------------------------


def test_two_batch_entries_import_the_union_read_at_the_last_commit(tmp_path: Path) -> None:
    t = trees(
        c2={
            f"{ROOT}/history/a.md": "a2",
            f"{ROOT}/history/c.md": "c",
            f"{ROOT}/exported-by": owner() + "\n",
        }
    )
    co = FakeCheckout(t)
    drv = Driver(tmp_path, co)
    lands = [landing("batch", "c", "p", pr=1), landing("batch", "c2", "c", pr=2)]
    drv._import_landed(drv.facts, "o/r", lands)  # type: ignore[arg-type]
    assert co.diffs == [("p", "c"), ("c", "c2")]
    assert (drv.target / "history" / "a.md").read_text() == "a2"  # the last commit's text
    assert (drv.target / "history" / "c.md").read_text() == "c"


def test_an_export_entry_last_is_not_diffed_and_main_is_read(tmp_path: Path) -> None:
    """The landed commit is the last entry's, whatever its kind: the state matches `main`."""
    t = trees(
        e={
            f"{ROOT}/history/a.md": "a-from-export",
            f"{ROOT}/exported-by": owner() + "\n",
        }
    )
    co = FakeCheckout(t)
    drv = Driver(tmp_path, co)
    lands = [landing("batch", "c", "p", pr=1), landing("export", "e", "c", pr=2)]
    drv._import_landed(drv.facts, "o/r", lands)  # type: ignore[arg-type]
    assert co.diffs == [("p", "c")]
    assert (drv.target / "history" / "a.md").read_text() == "a-from-export"


def test_state_files_outside_the_landed_paths_are_untouched(tmp_path: Path) -> None:
    drv = Driver(tmp_path, FakeCheckout(trees()))
    (drv.target / "history").mkdir()
    (drv.target / "history" / "other.md").write_text("mine")
    (drv.target / "judgements.yaml").write_text("schema: 16\n")
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert (drv.target / "history" / "other.md").read_text() == "mine"
    assert (drv.target / "judgements.yaml").read_text() == "schema: 16\n"
    assert (drv.target / "history" / "a.md").read_text() == "a"


def test_a_failed_restore_says_the_state_may_be_partial(tmp_path: Path, monkeypatch: Any) -> None:
    import fr.triage.wave_driver_landed as mod

    real = mod.import_state

    def stuck(*a: Any, **k: Any) -> None:
        raise PermissionError(13, "Permission denied")

    def half(*a: Any, **k: Any) -> Any:
        real(*a, **k)
        monkeypatch.setattr(mod.shutil, "copy2", stuck)  # from here the restore cannot copy back
        raise TriageError("disk full")

    monkeypatch.setattr(mod, "import_state", half)
    drv = Driver(tmp_path, FakeCheckout(trees()))
    (drv.target / "history").mkdir()
    (drv.target / "history" / "b.md").write_text("b")
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert len(drv.said) == 1
    line = drv.said[0]
    assert "disk full" in line and "may be partial" in line and "history/b.md" in line
    assert "unchanged" not in line


def test_a_skipped_path_is_named_not_a_plain_success(tmp_path: Path, monkeypatch: Any) -> None:
    import fr.triage.wave_driver_landed as mod
    from fr.triage.state_sync import Skipped, SyncReport

    def report(*a: Any, **k: Any) -> SyncReport:
        return SyncReport(
            copied=("history/a.md",),
            skipped=(Skipped("history/b.md", "symlink, not followed"),),
            removed=(),
        )

    monkeypatch.setattr(mod, "import_state", report)
    drv = Driver(tmp_path, FakeCheckout(trees()))
    (drv.target / "history").mkdir()
    (drv.target / "history" / "b.md").write_text("b")
    drv._import_landed(drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert drv.said[0].startswith("warn")
    assert "history/b.md (symlink, not followed)" in drv.said[0]


def test_queue_landed_returns_normally_when_the_import_fails(tmp_path: Path) -> None:
    """At the call site: a failed import is a warning, so the executor goes on to post_merge."""
    from fr.triage.wave_driver_queue import QueueMixin

    class Broken(FakeCheckout):
        def diff_paths(self, one: str, two: str) -> tuple[str, ...]:
            raise TriageError("git diff failed")

    drv = Driver(tmp_path, Broken(trees()))
    (drv.target / "judgements.yaml").write_text("schema: 16\nbatches: []\n")
    stub = SimpleNamespace(
        target=drv.target, _queue_admitted={}, ports=drv.ports, _import_landed=drv._import_landed
    )
    QueueMixin._queue_landed(stub, drv.facts, "o/r", [landing("batch", "c", "p")])  # type: ignore[arg-type]
    assert len(drv.said) == 1 and "git diff failed" in drv.said[0]
