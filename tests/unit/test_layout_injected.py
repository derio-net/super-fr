"""Every cross-feature reader takes its paths from the layout it is given (spec
2026-12-12-fr-branch-layout, section C; plan phase 1).

The layout here keeps one feature in memory, at a root no path constant names and under an id
that is no branch's slug and is two directories deep. What a reader finds, it can only have
found by asking: one that still builds a path of its own finds nothing.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import _outside_fold, clear_fold_cache
from fr.acceptance.ledger_fold import Admission, read_ledgers
from fr.archive import merge_evidence
from fr.artifacts.layout import Home, PlainAsMerged, Recorded, RowUnknownError, Version
from fr.artifacts.paths import KIND_DIRS
from fr.closeout import plan_sweep
from fr.debt.engine import compute
from fr.journal.model import JournalEntry, appended_journal_text, owed_body
from fr.ops.holds import gated_rows
from fr.placement.merged import MergedPr, merged_features
from fr.run.model import parse_run_state
from fr.verification.exit import run_exit

from tests.unit.placement_product import REPO, ROW, FakeForge, _amend, _gated, _home, tick
from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_merged_archive import PLAN, _complete_plan

__all__ = ["_home"]

FID = "2026-12/widget"
BRANCH = "feat/spin"
SLUG = "a"
NOW = datetime(2030, 1, 1, tzinfo=UTC)
KEY = "spec:2026-12-01-widget#step4"
WALK = {"strategy": "live", "harness": "operator", "model": "human", "outcome": "pass",
        "at": "2026-12-12T10:00:00Z", "evidence": "it spun"}  # fmt: skip
SPEC = f"# A\n\n## Verification\n\nstrategy: none\n- {ROW}: live — only the live widget spins\n"
CURSOR = (
    f"run: r\nworkflow: fr-goal@1\nbranch: {BRANCH}\nstarted: '2026-12-01T09:00:00Z'\n"
    f"cursor: deliver\nsteps:\n  brainstorm:\n    state: done\n"
    f"    emitted: {{spec: {KIND_DIRS['spec']}/{SLUG}-design.md}}\n  deliver: {{state: done}}\n"
)
SUFFIX = {"spec": ".md", "run": ".yaml", "acceptance-fragment": ".yaml", "journal-specs": ".md"}


@dataclass
class MemoryFeature:
    root: Path
    base: str | None
    heads: tuple[str, ...]
    id: str = FID
    branch: str | None = BRANCH
    stamp: object = 0
    spec: str | None = None
    records: str | None = None
    problems: tuple[str, ...] = ()


@dataclass
class MemoryLayout:
    """One feature: each kind's files in a drawer of its own, what came after the merge in
    `later/` beside them."""

    root: Path
    feature: MemoryFeature
    texts: dict[tuple[str, str], str]
    """(kind, artifact name) -> text, the same at every commit."""
    later: dict[tuple[str, str], str] = field(default_factory=dict)
    placement: str = "quiet"
    own: str | None = None
    archives: bool = False

    def path(self, kind: str, name: str = "", *, feature: str | None = None) -> Path:
        assert feature in (None, FID)
        folder = self.root / "shelf" / FID / f"drawer-{kind}"
        return folder / name if name else folder

    def rel(self, kind: str, name: str = "") -> str:
        return f"{kind}:{name}"

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        kind = next(k for k, d in KIND_DIRS.items() if rel.startswith(f"{d}/"))
        return self.path(kind, Path(rel).stem, feature=feature)

    def id_of(self, path: Path | str) -> tuple[str, str] | None:
        parts = self.name_of(path).split("/")
        if "drawer-" not in str(path):  # what `rel` gives, or nothing
            kind, named, name = str(path).partition(":")
            return (kind, name) if named and kind in KIND_DIRS else None
        at = next(i for i, p in enumerate(parts) if p.startswith("drawer-"))
        return parts[at].removeprefix("drawer-"), "/".join(parts[at + 1 :])

    def home_of(self, path: Path | str) -> Home | None:
        name = self.name_of(path)
        return Home(FID, "/later/" in name) if name.startswith(f"shelf/{FID}/") else None

    def name_of(self, path: Path | str) -> str:
        return path if isinstance(path, str) else path.relative_to(self.root).as_posix()

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        folder = self.path(kind, feature=feature)
        return {p.name: p for p in sorted(folder.iterdir())} if folder.is_dir() else {}

    def after_merge(self, feature: str, kind: str, name: str = "") -> Path:
        assert feature == FID
        return self.root / "shelf" / FID / "later" / f"drawer-{kind}" / name

    def features(self) -> list[MemoryFeature]:
        return [self.feature]

    def feature_of_branch(self, branch: str) -> str | None:
        return FID if branch == BRANCH else None

    def owner_of_row(self, feature: str, spec: str | None = None) -> str:
        return feature

    def frozen_commits(
        self, features: Iterable[Any], kind: str
    ) -> dict[str, tuple[str | None, str | None]]:
        return {f.feature: ("c0", None) for f in features}

    def frozen_commit(self, feature: Any, kind: str) -> tuple[str | None, str | None]:
        return "c0", None

    def files(self, wants: Iterable[tuple[str, str, str]]) -> dict[Any, Any]:
        return {
            (fid, commit, kind): {
                self.name_of(self.path(kind, name)): text
                for (of, name), text in self.texts.items()
                if of == kind
            }
            for fid, commit, kind in wants
        }

    def recorded(self, features: Iterable[Any], kind: str) -> dict[str, Recorded]:
        texts = {
            self.name_of(self.after_merge(FID, of, name)): text
            for (of, name), text in self.later.items()
            if of == kind
        }
        asked = [f.feature for f in features]
        return {FID: Recorded(texts, (Version(1, texts),))} if texts and FID in asked else {}

    @property
    def own_parts(self) -> tuple[str, ...]:
        return (self.own,) if self.own is not None else ()

    def as_merged(self, view: Any) -> PlainAsMerged:
        return PlainAsMerged(self)  # type: ignore[arg-type]

    def rows_merged(self, view: Any) -> Any:
        return view

    def known_as(self, kind: str, name: str) -> frozenset[str]:
        return frozenset({name})

    def find(self, kind: str, name: str) -> tuple[Path, Path] | None:
        path = self.path(kind, name)
        return (self.feature.root, path) if path.exists() else None

    def holders(self, kind: str) -> list[tuple[str, str]]:
        return [(name, FID) for of, name in self.texts if of == kind]

    def every(self, kind: str, *, problems: Any = None) -> dict[str, dict[str, str]]:
        got = {f"{n}{SUFFIX.get(k, '')}": t for (k, n), t in self.texts.items() if k == kind}
        return {FID: got} if got else {}


@dataclass
class World:
    root: Path
    layout: MemoryLayout
    forge: FakeForge
    sha: str

    def view(self) -> Any:
        return merged_features(self.layout, self.root, forge=self.forge)


def _fragment(**data: Any) -> str:
    return yaml.safe_dump({"schema_version": 1, "feature": SLUG, "repo": REPO, "rows": [],
                           "amendments": [], **data}, sort_keys=False)  # fmt: skip


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    """A product whose branch `feat/spin` merged, and its artifacts in memory. The checkout
    itself holds no artifact and no placement switch."""
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    base = git(root, "rev-parse", "HEAD").strip()
    git(root, "checkout", "-q", "-b", BRANCH)
    tick()
    (root / "spin.txt").write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "feat: spin")
    head = git(root, "rev-parse", "HEAD").strip()
    git(root, "checkout", "-q", "main")
    tick()
    git(root, "merge", "-q", "--no-ff", "-m", "Merge feat/spin", BRANCH)
    git(root, "push", "-q", "origin", "main")
    sha = git(root, "rev-parse", "HEAD").strip()
    store = tmp_path / "store"
    owed = JournalEntry(
        kind="owed", scope="spec", id="s-step4", created="2026-12-01T10:00:00+00:00",
        title="walk the widget",
        body=owed_body(what="walk it", why="needs main", how="resolve it", key=KEY),
    )  # fmt: skip
    layout = MemoryLayout(
        store,
        MemoryFeature(store / "shelf" / FID, base, (head,)),
        {
            ("spec", f"{SLUG}-design"): SPEC,
            ("run", "r"): CURSOR,
            ("acceptance-fragment", SLUG): _fragment(
                rows=[{**_gated(), "origin": [f"spec:{SLUG}#R1"]}]
            ),
            ("journal-specs", "s"): appended_journal_text(None, "s", owed),
        },
        {
            ("acceptance-fragment", SLUG): _fragment(
                amendments=[{**_amend(ROW, 0, "walked"), "walk": WALK}]
            )
        },
    )
    forge = FakeForge({BRANCH: [MergedPr(7, head, sha, labels=("gate:tester-passed",))]})
    yield World(root, layout, forge, sha)
    clear_fold_cache()


def test_the_merged_view_asks_the_layout_for_the_features(world: World) -> None:
    (found,) = world.view().features
    assert (found.feature, found.branch, found.sha) == (FID, BRANCH, world.sha)


def test_the_fold_reads_the_rows_and_what_was_recorded_after_the_merge(world: World) -> None:
    folded = _outside_fold(world.root, layout=world.layout, forge=world.forge)
    (row,) = folded.matrix.rows
    assert (row.id, row.status) == (ROW, "walked"), folded.notices
    clear_fold_cache()
    unlabelled = FakeForge({BRANCH: [MergedPr(7, world.layout.feature.heads[0], world.sha)]})
    (row,) = _outside_fold(world.root, layout=world.layout, forge=unlabelled).matrix.rows
    assert row.status == "not-implemented", "the gate's label is asked of the layout's feature"


def test_the_fold_reads_the_checkouts_own_fragments_under_the_layouts_names(world: World) -> None:
    """The branch of a feature whose id is no slug: a row it adds is pending beside the merged
    one, and its edit of the merged one is kept out (review p1-r3)."""
    world.layout.own = FID
    merged_row = {**_gated(), "origin": [f"spec:{SLUG}#R1"]}
    mine = world.layout.path("acceptance-fragment", SLUG)
    mine.parent.mkdir(parents=True)
    mine.write_text(_fragment(rows=[merged_row, {**merged_row, "id": "spins-twice"}]))
    folded = _outside_fold(world.root, layout=world.layout, forge=world.forge)
    assert {r.id: r.status for r in folded.matrix.rows} == {
        ROW: "walked",
        "spins-twice": "not-implemented",
    }
    clear_fold_cache()
    mine.write_text(_fragment(rows=[{**merged_row, "acceptance": "edited in place"}]))
    folded = _outside_fold(world.root, layout=world.layout, forge=world.forge)
    assert [(r.id, r.acceptance) for r in folded.matrix.rows] == [(ROW, _gated()["acceptance"])]
    assert any("differs from the merged one" in n for n in folded.notices), folded.notices


def test_the_ledger_reader_names_fragments_as_the_layout_does(world: World) -> None:
    fragments, intro, notices, lost = read_ledgers(world.root, world.layout, world.view())
    name = f"shelf/{FID}/later/drawer-acceptance-fragment/{SLUG}"
    assert list(fragments) == [name] and list(intro) == [(name, 0)]
    assert not notices and not lost
    assert fragments[name].amendments[0].row == ROW


def test_admission_reads_whose_fragment_a_path_is_from_the_layout(world: World) -> None:
    admit = Admission(world.root, world.view(), world.layout, world.forge)
    mine = f"shelf/{FID}/drawer-acceptance-fragment/{SLUG}"
    later = f"shelf/{FID}/later/drawer-acceptance-fragment/{SLUG}"
    assert admit.defines(mine) == FID and admit.defines(later) is None
    assert admit.judges(later, True) and not admit.judges(mine, True)
    assert admit.holds_spec(FID, SLUG)
    assert not admit.holds_spec(FID, "another")


def test_a_plan_is_swept_where_the_layout_holds_it(world: World) -> None:
    _put_plan(world)
    evidence = merge_evidence(world.root, fetch=False)
    sweep = plan_sweep(world.root, evidence, layout=world.layout)
    assert sweep.archivable == [PLAN]
    assert sweep.plan_dirs == {PLAN: world.layout.path("plan", PLAN)}
    assert sweep.branches == {PLAN: BRANCH} and sweep.merged_commits == {PLAN: world.sha}


def test_the_debt_report_reads_every_section_through_the_layout(world: World) -> None:
    _put_plan(world)
    _put(world.layout, "acceptance-fragment", SLUG)
    report = compute(world.root, forge=None, now=NOW, layout=world.layout)
    assert [o.key for o in report.owed] == [KEY]
    assert [p.name for p in report.plans.archivable] == [PLAN]
    assert report.acceptance.available
    assert {s.state for n, s in report.sources.items() if n != "forge"} == {"read"}


def test_the_rows_a_gate_holds_come_from_the_layout(world: World) -> None:
    _put(world.layout, "spec", f"{SLUG}-design")
    world.layout.later.clear()
    exit_ = run_exit(world.root, parse_run_state(CURSOR), layout=world.layout)
    assert [r.id for r, _ in gated_rows(world.root, exit_, "tester")] == [ROW]


def test_a_row_the_layout_cannot_place_never_counts(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unknown(feature: str, spec: str | None = None) -> str:
        raise RowUnknownError("two features claim it")

    monkeypatch.setattr(world.layout, "owner_of_row", unknown)
    folded = _outside_fold(world.root, layout=world.layout, forge=world.forge)
    assert [r.status for r in folded.matrix.rows] == ["not-implemented"]
    assert any("two features claim it" in n for n in folded.notices), folded.notices


def _put(layout: MemoryLayout, kind: str, name: str) -> None:
    """The artifact on disk too, for what a reader reads from the checkout."""
    path = layout.path(kind, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(layout.texts[kind, name])


def _put_plan(world: World) -> None:
    made = _complete_plan(world.root.parent / "elsewhere")
    to = world.layout.path("plan", PLAN)
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(made, to)
