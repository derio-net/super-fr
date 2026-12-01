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
    assert not (drv.target / "landed-import").exists()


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
    assert not (drv.target / "landed-import").exists()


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
