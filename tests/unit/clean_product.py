"""A product whose placement branch is in the clean layout (spec 2026-12-12-fr-branch-layout):
`placement_product.Product`, which builds the old one, with every file where R3 and R5 have
it. A test module imports the fixture it needs under the name it uses, for example
`from tests.unit.clean_product import clean_quiet as quiet`.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.clean_layout import CleanLayout, clean_over
from fr.artifacts.paths import space_for
from fr.placement.convert import build
from fr.placement.merged import merged_features, record_head

from tests.unit.placement_product import REPO, FakeForge, Product, stealthy, tick
from tests.unit.settings_repo import feature_id_of, git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch


class CleanProduct(Product):
    """`feature("a")` is the feature `<this month>-a` of the branch `feat/a`."""

    def layout(self) -> CleanLayout:
        return clean_over(self.space.root, self.space.placement, product=self.root)

    def view(self, forge: FakeForge | None = None):  # type: ignore[no-untyped-def]
        return merged_features(self.layout(), self.root, forge=forge)

    def feature_id(self, name: str) -> str:
        return self.layout().feature_of_branch(f"feat/{name}") or feature_id_of(name)

    def feature_root(self, name: str) -> Path:
        month, below = (fid := self.feature_id(name))[:7], fid[8:]
        return self.space.root / "features" / month / below

    def at(self, name: str, kind: str, artifact: str = "") -> Path:
        """Where *artifact* (a plan's or a debug journal's own name) of *kind* is, in the
        feature *name*."""
        fid = self.feature_id(name)
        own = f"{fid}--{artifact}" if artifact else fid
        return self.layout().path(kind, own, feature=fid)

    def after(self, name: str, kind: str, artifact: str = "") -> Path:
        """Where the same is, recorded after the merge."""
        fid = self.feature_id(name)
        own = f"{fid}--{artifact}" if artifact else fid
        return self.layout().after_merge(fid, kind, own)

    def write(self, name: str, files: dict[str, str], *, push: bool = True) -> None:
        """Write *files* (paths below the feature's directory) and commit them."""
        for rel, text in files.items():
            path = self.feature_root(name) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.fr_commit(name, push=push)

    def complete_plan(self, name: str) -> Path:
        """A plan of *name*, called *name*, whose phases are all complete."""
        from tests.unit.test_placement_merged_archive import _complete_plan

        return _complete_plan(self.feature_root(name), f"{self.feature_id(name)}--{name}", "plans")

    def fragment_name(self, name: str) -> str:
        return self.feature_id(name)

    def after_merge_fragment(self, name: str) -> Path:
        return self.after(name, "acceptance-fragment")

    def write_fragment(
        self,
        name: str,
        rows: Sequence[dict[str, Any]] = (),
        amendments: Sequence[dict[str, Any]] = (),
    ) -> Path:
        """The rows of *name*, each citing its own spec, and the amendments."""
        root, fid = self.feature_root(name), self.feature_id(name)
        root.mkdir(parents=True, exist_ok=True)
        owned = [{**row, "origin": [f"spec:{fid}#R1"]} for row in rows]
        data = {"schema_version": 1, "feature": fid, "repo": REPO, "rows": owned,
                "amendments": list(amendments)}  # fmt: skip
        (root / "acceptance.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
        if rows and not (root / "spec.md").exists():
            (root / "spec.md").write_text(f"# {name}\n")
        return root / "acceptance.yaml"

    def push_more(self, name: str, text: str, *, record: bool = True) -> str:
        """One more commit on `feat/<name>`, pushed; with *record* its head is recorded for the
        feature, as `fr push` records it. The head."""
        tick()
        git(self.ops, "checkout", "-q", f"feat/{name}")
        (self.ops / f"{name}.txt").write_text(f"{text}\n")
        git(self.ops, "add", "-A")
        git(self.ops, "commit", "-qm", f"feat({name}): {text}")
        head = git(self.ops, "rev-parse", "HEAD").strip()
        git(self.ops, "push", "-q", "origin", f"feat/{name}")
        git(self.ops, "checkout", "-q", self.home)
        if record:
            self.record(name, head)
        return head

    def three_heads(self, name: str) -> tuple[str, str, str]:
        """Feature *name* with three pushed and recorded heads, oldest first."""
        self.feature(name)
        first = git(self.ops, "rev-parse", f"feat/{name}").strip()
        return first, self.push_more(name, "second"), self.push_more(name, "third")

    def record(self, name: str, head: str) -> None:
        """Record *head* for the feature, committed and pushed."""
        record_head(self.feature_root(name), head)
        self.fr_commit(name)

    def _book(self, name: str, base: str, head: str | None) -> None:
        layout = self.layout()
        fid = layout.new_feature(f"feat/{name}")
        book = layout.bookkeeping(fid)
        book.claim(f"feat/{name}", base)
        if head is not None:
            book.add_head(head)


def to_clean(product: Product) -> None:
    """Convert the placement branch of *product*, built in the old layout, as `fr placement
    convert` does, so that a command under test may write it; *product* then names the places
    of the clean one. An old id (`a`, a branch's own name) still finds what it found."""
    if isinstance(product, CleanProduct):
        return
    base = product.space.root.resolve().relative_to(product.wt.resolve()).as_posix()
    made = build(
        product.wt, git(product.wt, "rev-parse", "HEAD").strip(), base="" if base == "." else base,
        product=product.root, default_branch="main",
    )  # fmt: skip
    git(product.wt, "reset", "-q", "--hard", made.sha)
    git(product.wt, "push", "-q", product.fr_push[0], f"HEAD:{product.fr_push[1]}")
    product.__class__ = CleanProduct


@pytest.fixture
def clean_quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CleanProduct:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    return CleanProduct(repo, space_for(repo))


@pytest.fixture
def clean_stealthy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CleanProduct:
    made = stealthy.__wrapped__(tmp_path, monkeypatch)
    return CleanProduct(made.root, made.space, ops=made.ops)
