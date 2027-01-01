"""A product whose placement branch is in the OLD layout, with what the tests of merged status
and of the fold share. Readers read such a branch through its conversion
(`fr.placement.unconverted`); `tests.unit.clean_product` has the same in the clean layout, which
is the only one a command writes.
"""

from __future__ import annotations

import itertools
import json
import os
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache, effective
from fr.artifacts.paths import KIND_DIRS, ArtifactSpace, space_for
from fr.placement import stealth
from fr.placement.merged import MergedPr, merged_features

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

REPO = "derio-net/widgets"
ROW = "alpha-spins"
# Fixed, never read from the clock: a conversion names a feature by the month of its commits,
# and the other dates a test holds (`old_branch.T0`, a literal id) do not move with today.
EPOCH = int(datetime(2026, 12, 5, tzinfo=UTC).timestamp())
_CLOCK = itertools.count(1)
WALK = ["--walk", "walk.log", "--harness", "claude-code", "--model", "m", "--strategy", "live"]


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # A clock every commit here ticks (`Product.tick`): merge order and the fr commit a
    # merged feature is frozen at are judged by committer time, never by luck.
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{EPOCH} +0000")
    monkeypatch.setenv("GIT_AUTHOR_DATE", f"{EPOCH} +0000")
    stealth.reset_caches()
    clear_fold_cache()
    yield home
    stealth.reset_caches()
    clear_fold_cache()


def _month_from_env() -> str:
    from os import environ  # here, as `calendar` runs this code among another module's names

    return environ["FAKE_MONTH"]


@pytest.fixture(params=["same month", "next month", "next year"])
def calendar(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The fixture's commits and today, in one month and on both sides of a month's and of a
    year's end. Use it through `usefixtures`, which runs it before the product is built."""
    from fr.artifacts import clean_layout

    born, today = {
        "same month": ("2026-12-05", "2026-12"),
        "next month": ("2027-01-28", "2027-02"),
        "next year": ("2026-12-28", "2027-01"),
    }[request.param]
    epoch = int(datetime.fromisoformat(born).replace(tzinfo=UTC).timestamp())
    monkeypatch.setattr(f"{__name__}.EPOCH", epoch)
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{epoch} +0000")
    monkeypatch.setenv("GIT_AUTHOR_DATE", f"{epoch} +0000")
    # The function's code, not its name: `own.py` and a default argument hold the function
    # itself. Only the month a new feature is named by moves, no other clock.
    monkeypatch.setenv("FAKE_MONTH", today)
    monkeypatch.setattr(clean_layout.month_of_today, "__code__", _month_from_env.__code__)


def converted_id_of(name: str) -> str:
    """The id a conversion gives the feature *name* of an old-layout `Product` that holds no
    dated name and no journal: of the month of its commits, never of today's.
    `settings_repo.feature_id_of` is a feature fr starts now."""
    return f"{datetime.fromtimestamp(EPOCH, UTC):%Y-%m}-{name}"


def _row(row_id: str, status: str = "not-implemented") -> dict[str, Any]:
    return {
        "id": row_id,
        "capability": "widgets",
        "acceptance": f"{row_id} holds.",
        "origin": ["spec:2026-01-01-alpha#R1"],
        "status": status,
    }


def _amend(row: str, base: int, status: str) -> dict[str, Any]:
    return {"row": row, "op": "set-status", "base": base, "status": status, "notes": status,
            "why": status}  # fmt: skip


def tick() -> None:
    """Move the committer clock one second on: every later commit is strictly newer."""
    when = f"{EPOCH + next(_CLOCK)} +0000"
    os.environ["GIT_COMMITTER_DATE"] = when
    os.environ["GIT_AUTHOR_DATE"] = when


class FakeForge:
    """`MergedPrs` with no network: branch -> its merged PRs."""

    def __init__(self, prs: dict[str, list[MergedPr]] | None = None, *, fail: bool = False):
        self.prs = prs or {}
        self.fail = fail
        self.asked: list[str] = []

    def merged_prs(self, branch: str) -> list[MergedPr]:
        self.asked.append(branch)
        if self.fail:
            raise RuntimeError("HTTP 401")
        return list(self.prs.get(branch, []))

    def vouched_passes(self, pr: MergedPr) -> tuple[str, ...]:
        """Every pass label counts: fr passed each gate."""
        from fr.labels import post_merge_passes

        return post_merge_passes(pr.labels)


class Product:
    """A product clone with feature roots below *space*'s root, committed and pushed in
    the placement worktree as fr itself would (OWNER and BASE at the claim, HEADS at each
    pushed head)."""

    def __init__(self, root: Path, space: ArtifactSpace, ops: Path | None = None) -> None:
        self.root = root  # the checkout whose view is read
        self.ops = ops or root  # the checkout git operations run in
        self.space = space
        self.home = git(self.ops, "symbolic-ref", "--short", "HEAD").strip()
        if space.placement == "stealth":
            self.wt, self.fr_push = stealth.tracking_root(space), ("origin", "main")
        else:
            self.wt, self.fr_push = space.root, ("origin", "fr")

    def feature_root(self, name: str) -> Path:
        return self.space.root / "features" / f"feat__{name}"

    def fr_commit(self, name: str, message: str = "chore(fr): state", *, push: bool = True):
        """Commit feature *name*'s root in the placement worktree (and push it)."""
        tick()
        git(self.wt, "add", "-A", "--", str(self.feature_root(name).relative_to(self.wt)))
        git(self.wt, "commit", "-q", "--allow-empty", "-m", message)
        if push:
            git(self.wt, "push", "-q", self.fr_push[0], f"HEAD:{self.fr_push[1]}")

    def fragment_name(self, name: str) -> str:
        """The `feature:` of *name*'s fragments."""
        return name

    def after_merge_fragment(self, name: str) -> Path:
        """Where *name*'s rows are amended after its merge."""
        ledger = self.space.root / "ledger" / f"feat__{name}"
        return ledger / KIND_DIRS["acceptance-fragment"] / f"{name}.yaml"

    def wt_commit(self, path: Path, message: str, *, push: bool = True) -> None:
        """Commit what is below *path* on the placement branch (and push it)."""
        tick()
        git(self.wt, "add", "-A", "--", str(path.relative_to(self.wt)))
        git(self.wt, "commit", "-q", "-m", message)
        if push:
            git(self.wt, "push", "-q", self.fr_push[0], f"HEAD:{self.fr_push[1]}")

    def write_fragment(
        self,
        name: str,
        rows: Sequence[dict[str, Any]] = (),
        amendments: Sequence[dict[str, Any]] = (),
    ) -> Path:
        frag = self.feature_root(name) / KIND_DIRS["acceptance-fragment"] / f"{name}.yaml"
        frag.parent.mkdir(parents=True, exist_ok=True)
        data = {"schema_version": 1, "feature": name, "repo": REPO, "rows": list(rows),
                "amendments": list(amendments)}  # fmt: skip
        frag.write_text(yaml.safe_dump(data, sort_keys=False))
        for slug in (name, "2026-01-01-alpha") if rows else ():  # the specs its rows cite
            spec = self.feature_root(name) / KIND_DIRS["spec"] / f"{slug}-design.md"
            spec.parent.mkdir(parents=True, exist_ok=True)
            if not spec.exists():
                spec.write_text(f"# {slug}\n")
        return frag

    def feature(
        self,
        name: str,
        *,
        rows: Sequence[dict[str, Any]] = (),
        amendments: Sequence[dict[str, Any]] = (),
        push: bool = True,
        code: bool = True,
        start: str = "main",
    ) -> None:
        """Branch `feat/<name>` from *start* with one code commit (none without *code*),
        claim its feature root, and push both as `fr push` would."""
        git(self.ops, "checkout", "-q", "-b", f"feat/{name}", start)
        base = git(self.ops, "merge-base", "HEAD", "origin/main").strip()
        if code:
            tick()
            (self.ops / f"{name}.txt").write_text(f"{name}\n")
            git(self.ops, "add", "-A")
            git(self.ops, "commit", "-qm", f"feat({name}): code")
        head = git(self.ops, "rev-parse", "HEAD").strip()
        if push:
            git(self.ops, "push", "-q", "origin", f"feat/{name}")
        git(self.ops, "checkout", "-q", self.home)
        self._book(name, base, head if push else None)
        if rows or amendments:
            self.write_fragment(name, rows, amendments)
        self.fr_commit(name, f"chore(fr): claim {name}")

    def _book(self, name: str, base: str, head: str | None) -> None:
        """What fr records of *name* itself: its branch, the commit it was claimed on, and the
        pushed *head*."""
        froot = self.feature_root(name)
        froot.mkdir(parents=True, exist_ok=True)
        (froot / "OWNER").write_text(f"feat/{name}\n")
        (froot / "BASE").write_text(f"{base}\n")
        if head is not None and self.space.placement == "stealth":  # stealth records it per run
            runs = froot / KIND_DIRS["run"]
            runs.mkdir(parents=True, exist_ok=True)
            (runs / "claim.stealth.json").write_text(json.dumps({"product_head": head}))
        elif head is not None:  # quiet: `fr push` appends it to HEADS
            (froot / "HEADS").write_text(f"{head}\n")

    def merge(self, name: str, *, ff: bool = False, squash: bool = False) -> str:
        """Merge `feat/<name>` into main (a merge commit unless *ff* or *squash*), push;
        main's tip."""
        tick()
        git(self.ops, "checkout", "-q", "main")
        if squash:
            git(self.ops, "merge", "-q", "--squash", f"feat/{name}")
            git(self.ops, "commit", "-qm", f"feat({name}): squashed (#7)")
        else:
            git(self.ops, "merge", "-q", "--ff-only" if ff else "--no-ff", "-m",
                f"Merge feat/{name}", f"feat/{name}")  # fmt: skip
        git(self.ops, "push", "-q", "origin", "main")
        git(self.ops, "checkout", "-q", self.home)
        return git(self.ops, "rev-parse", "main").strip()

    def main_commit(self, text: str) -> str:
        tick()
        git(self.ops, "checkout", "-q", "main")
        (self.ops / "main.txt").write_text(text)
        git(self.ops, "add", "-A")
        git(self.ops, "commit", "-qm", "main moves")
        git(self.ops, "push", "-q", "origin", "main")
        git(self.ops, "checkout", "-q", self.home)
        return git(self.ops, "rev-parse", "main").strip()

    def delete_branch(self, name: str) -> None:
        git(self.ops, "branch", "-q", "-D", f"feat/{name}")
        git(self.ops, "push", "-q", "origin", "--delete", f"feat/{name}")

    def view(self, forge: FakeForge | None = None):  # type: ignore[no-untyped-def]
        return merged_features(self.space, self.root, forge=forge)


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Product:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    space = space_for(repo)
    assert space.placement == "quiet"
    return Product(repo, space)


@pytest.fixture
def stealthy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Product:
    from fr.isolation.hostworktree import HostWorktreeTarget

    from tests.unit.stealth_repo import make_tracking

    target = make_repo(tmp_path)
    track = make_tracking(tmp_path)
    state = HostWorktreeTarget(target).up(
        profile=None, branch="feat/view", stealth=stealth.parse_ref(f"{track}@main")
    )
    monkeypatch.chdir(state.worktree)
    space = space_for(state.worktree)
    assert space.placement == "stealth"
    return Product(state.worktree, space, ops=target)


def _fr_run(root: Path, *argv: str):  # type: ignore[no-untyped-def]
    from fr.cli import app
    from typer.testing import CliRunner

    clear_fold_cache()
    return CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})


def _ledger_write(
    product: Product, name: str, amendments: list[dict[str, Any]], *, push: bool = True
) -> None:
    """Append *amendments* to what feature *name* recorded after its merge and commit it on
    the placement branch, as `fr acceptance set-status --feature` does."""
    frag = product.after_merge_fragment(name)
    frag.parent.mkdir(parents=True, exist_ok=True)
    old = yaml.safe_load(frag.read_text()) if frag.is_file() else None
    data = old or {
        "schema_version": 1, "feature": product.fragment_name(name), "repo": REPO, "amendments": []
    }  # fmt: skip
    data["amendments"] = [*data["amendments"], *amendments]
    frag.write_text(yaml.safe_dump(data, sort_keys=False))
    product.wt_commit(frag.parent, f"chore(fr): ledger {name}", push=push)


def _fold(root: Path, forge: FakeForge | None = None):  # type: ignore[no-untyped-def]
    clear_fold_cache()
    return effective(root, forge=forge)


def _gated(row_id: str = ROW) -> dict[str, Any]:
    return {**_row(row_id), "verify": "live"}  # `live` is the tester gate's strategy


def _set(row: str, base: int, status: str, **extra: Any) -> dict[str, Any]:
    return {**_amend(row, base, status), **extra}


def _st(folded: Any, row: str = ROW) -> str:
    return {r.id: r.status for r in folded.matrix.rows}[row]


def _status(root: Path, row: str = ROW) -> str:
    clear_fold_cache()
    rows = {r.id: r for r in effective(root).matrix.rows}
    return rows[row].status


def _walked(product: Product, name: str = "a") -> Any:
    return _fr_run(
        product.root, "acceptance", "set-status", "--id", ROW, "--status", "walked", *WALK,
        "--notes", "n", "--feature", product.fragment_name(name),
    )  # fmt: skip


def _merged_pr(quiet: Product, sha: str, labels: tuple[str, ...] | None) -> FakeForge:
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    return FakeForge({"feat/a": [MergedPr(7, head, sha, labels=labels)]})
