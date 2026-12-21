"""What fr writes for a feature, under quiet and under stealth, is where the clean layout has
it, and nothing else is at the top of the branch (spec 2026-12-12-fr-branch-layout R1, R3, R5,
section A).

One feature goes through the real commands against LOCAL bare remotes: `fr run start`,
`fr journal add`, `fr plan create`, `fr acceptance add`, `fr change add`, a resolve with its
record, `fr push`, a merge and the close-out. What the remote branch holds is compared, whole,
with a literal list.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from fr.artifacts.feature_kind import parse_feature
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import stealth
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo
from tests.unit.shipped_env import defaults_root
from tests.unit.stealth_repo import approved_asks, stealth_home, stealth_pair
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["approved_asks", "stealth_home"]

pytestmark = pytest.mark.usefixtures("approved_asks")

SHAPE = """
workflow: tiny
schema: 1
unit: run
steps:
  - id: design
    kind: agent
    emits: [spec, "journal:spec"]
  - id: plan
    kind: agent
    emits: [plan, "journal:plan"]
  - id: deliver
    kind: agent
"""
SPEC = """---
fr_schema: 3
---
# Widget

## Requirements

| ID | Requirement |
|---|---|
| R1 | It holds. |

## Test Plan

- unit: it holds.
"""
BRANCH = "feat/widget"


@dataclass
class Walk:
    """A workspace on `BRANCH`, and the branch that its artifacts are on."""

    product: Path
    worktree: Path
    remote: Path
    ref: str
    prefix: str
    shipped: Path

    def fr(self, *argv: str, code: int = 0) -> str:
        env = {
            **os.environ,
            "FR_REPO_ROOT": str(self.worktree),
            "FR_ISOLATION_TARGET": "worktree",
            "FR_SHIPPED_DEFAULTS_DIR": str(defaults_root(self.shipped, "workflows")),
        }
        result = CliRunner().invoke(app, list(argv), env=env)
        assert result.exit_code == code, (argv, result.output, result.exception)
        return result.output

    def paths(self) -> dict[str, str]:
        out = self.fr("settings", "paths", "--json")
        import json

        return dict(json.loads(out))

    def tree(self) -> list[str]:
        """Every file of the remote branch, below the placement's root."""
        names = git(self.remote, "ls-tree", "-r", "--name-only", self.ref).splitlines()
        return sorted(n.removeprefix(self.prefix) for n in names if n.startswith(self.prefix))

    def tops(self) -> set[str]:
        return {n.partition("/")[0] for n in self.tree()}

    def show(self, rel: str) -> str:
        return git(self.remote, "show", f"{self.ref}:{self.prefix}{rel}")

    def resolve(self, step: str, text: str) -> None:
        run = feature_id_of("widget")
        record = Path(self.paths()["FR_FEATURE_DIR"]) / "runs/widget/records" / f"{step}.yaml"
        record.parent.mkdir(parents=True, exist_ok=True)
        from fr.record.model import RECORD_SCHEMA_VERSION

        head = f"schema_version: {RECORD_SCHEMA_VERSION}\nrun: {run}\nstep: {step}\noutcome: done\n"
        record.write_text(head + text)
        self.fr("run", "resolve", run, "--step", step, "--record", str(record))


@pytest.fixture(params=["quiet", "stealth"])
def walk(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Walk]:
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    (shipped / "tiny.yaml").write_text(SHAPE)
    if request.param == "quiet":
        product = make_repo(tmp_path)
        push_quiet_switch(product, QUIET)
        state = HostWorktreeTarget(product).up(profile=None, branch=BRANCH)
        at = (tmp_path / "origin.git", "fr", "")
    else:
        product, track = stealth_pair(tmp_path)
        tracking = stealth.parse_ref(f"{track}@main")
        state = HostWorktreeTarget(product).up(profile=None, branch=BRANCH, stealth=tracking)
        at = (track, "main", "local--origin/")
    monkeypatch.chdir(state.worktree)
    yield Walk(product, state.worktree, *at, shipped=shipped)


def test_remote_ticket_needs_both_placement_and_product(walk: Walk) -> None:
    import json

    run = feature_id_of("widget")
    walk.fr("run", "start", "tiny", "--branch", BRANCH)

    def unit():
        return json.loads(walk.fr("run", "status", run, "--json"))["unit"]

    local = unit()
    assert not local["remote_ready"] and not local["product_reachable"]
    assert local["feature"] == run and local["space"] in ("quiet", "stealth")
    (walk.worktree / "seed").write_text("first product revision")
    git(walk.worktree, "add", "seed")
    git(walk.worktree, "commit", "-qm", "feat(widget): seed")
    walk.fr("push")
    published = unit()
    assert published["remote_ready"], (published["publication"], published["product_reachable"])
    assert published["placement_commit"] == git(walk.remote, "rev-parse", walk.ref).strip()
    (walk.worktree / "one").write_text("unpushed code")
    git(walk.worktree, "add", "one")
    git(walk.worktree, "commit", "-m", "more code")
    changed = unit()
    assert not changed["product_reachable"] and not changed["remote_ready"]


def test_published_plan_and_journal_are_independently_pinned(walk: Walk) -> None:
    import json

    run = feature_id_of("widget")
    (walk.shipped / "tiny.yaml").write_text(
        SHAPE.replace("id: plan\n", "id: plan\n    needs: [spec]\n").replace(
            "id: deliver\n", "id: finish\n    needs: [plan, journal:plan]\n"
        )
    )
    walk.fr("run", "start", "tiny", "--branch", BRANCH)
    walk.fr("run", "advance", run)
    spec = Path(walk.paths()["FR_SPEC_FILE"])
    spec.write_text(SPEC)
    walk.resolve(
        "design",
        f"journal:\n  - {{kind: decision, id: d1, title: scope}}\nemitted: {{spec: {spec}}}\n",
    )

    def unit():
        return json.loads(walk.fr("run", "status", run, "--json"))["unit"]

    issued = unit()
    args = [
        "plan",
        "create",
        "--slug",
        "widget",
        "--target-repo",
        "derio-net/widget",
        "--spec",
        str(spec),
        "--ticket",
        issued["ticket"],
        "--revision",
    ]
    walk.fr(*args, "stale", code=2)
    assert "Implementation Plans" not in spec.read_text()
    walk.fr(*args, issued["revision"])
    assert "Implementation Plans" in spec.read_text()
    assert unit()["revision"] != issued["revision"]
    plan = Path(walk.paths()["FR_PLANS_DIR"]) / "widget"
    walk.resolve(
        "plan",
        "journal:\n  - {kind: decision, id: d2, title: one phase, global: true}\n"
        f"emitted: {{plan: {plan}}}\n",
    )
    (walk.worktree / "seed").write_text("product")
    git(walk.worktree, "add", "seed")
    git(walk.worktree, "commit", "-qm", "feat(widget): seed")
    walk.fr("push")
    published = unit()
    assert set(published["inputs"]) == {"plan", "journal:plan"}
    assert published["publication"] == "published", published
    journal = plan / "journal.md"
    journal.write_text(journal.read_text() + "\nchanged\n")
    assert "changed inputs" in unit()["blockers"]
    journal.unlink()
    assert any(b.startswith("unreadable or unowned journal:plan: ") for b in unit()["blockers"])


def test_a_whole_feature_is_where_the_clean_layout_has_it(walk: Walk) -> None:
    run, here = feature_id_of("widget"), feature_path("widget")
    quiet = walk.ref == "fr"

    # the first write: the directory is on the remote at once
    walk.fr("run", "start", "tiny", "--branch", BRANCH)
    assert f"{here}/feature.yaml" in walk.tree()
    assert parse_feature(walk.show(f"{here}/feature.yaml")).branch == BRANCH
    waits = f"{here}/runs/widget/run.yaml" not in walk.tree()
    assert waits is quiet  # under quiet what follows goes with `fr push`

    walk.fr("run", "advance", run)  # each resolve starts the next step itself
    spec = Path(walk.paths()["FR_SPEC_FILE"])
    spec.write_text(SPEC)
    walk.resolve("design", "journal:\n  - {kind: decision, id: d1, title: scope}\n"
                 f"emitted: {{spec: {spec}}}\n")  # fmt: skip
    walk.fr(
        "acceptance", "add", "--id", "w-r1", "--capability", "c", "--acceptance", "it holds",
        "--origin", f"spec:{run}#R1", "--status", "not-implemented", "--notes", "n",
        "--repo", "derio-net/widget",
    )  # fmt: skip
    walk.fr("plan", "create", "--slug", "widget", "--target-repo", "derio-net/widget",
            "--spec", str(spec))  # fmt: skip
    plan = Path(walk.paths()["FR_PLANS_DIR"]) / "widget"
    walk.resolve("plan", "journal:\n  - {kind: decision, id: d2, title: one phase, global: true}\n"
                 f"emitted: {{plan: {plan}}}\n")  # fmt: skip
    walk.fr("journal", "add", "--scope", "debug", "--slug", "jams", "--kind", "discovery",
            "--title", "t", "--body", "b")  # fmt: skip
    walk.fr("change", "add", "--bump", "minor", "--summary", "a widget")
    (walk.worktree / "widget.txt").write_text("w\n")
    git(walk.worktree, "add", "widget.txt")
    git(walk.worktree, "commit", "-qm", "feat(widget): it holds")
    walk.fr("push")

    merged_files = [
        f"{here}/{name}"
        for name in (
            "acceptance.yaml", "change.yaml", "debug/jams.md", "feature.yaml",
            "plans/widget/_meta.yaml", "plans/widget/_prose.md", "plans/widget/journal.md",
            "runs/widget/run.yaml", "spec-journal.md", "spec.md",
            *([] if quiet else ["runs/widget/heads.json"]),
        )
    ]  # fmt: skip
    merged_files.sort()
    assert _features(walk) == merged_files
    assert not walk.tops() & {"docs", "ledger", "merged"}
    assert walk.tops() <= {"README.md", "features", "epics", "repo", "settings.yaml", ".fr"}
    head = git(walk.worktree, "rev-parse", "HEAD").strip()
    heads = parse_feature(walk.show(f"{here}/feature.yaml")).heads
    assert heads == ([head] if quiet else [])  # stealth: with the run's next write
    product = git(walk.worktree, "ls-tree", "-r", "--name-only", "HEAD").split()
    assert product == ["README.md", "widget.txt"]

    # after the merge, what is new is all in after-merge/, and nothing that merged changes
    frozen = {name: walk.show(name) for name in merged_files}
    git(walk.product, "fetch", "-q", "origin")
    git(walk.product, "merge", "-q", "--no-ff", "-m", "Merge", BRANCH)
    git(walk.product, "push", "-q", "origin", "main")
    git(walk.worktree, "fetch", "-q", "origin")
    walk.fr("closeout", "outcome", "--run", run, "--step", "1", "--ran", "--evidence", "it ran")
    walk.fr("closeout", "feature", "--feature", run)

    assert sorted(set(_features(walk)) - set(merged_files)) == [
        f"{here}/after-merge/merged.yaml",
        f"{here}/after-merge/spec-journal.md",
    ]
    assert {name: walk.show(name) for name in merged_files} == frozen
    assert "already closed out" in walk.fr("closeout", "feature", "--feature", BRANCH)


def _features(walk: Walk) -> list[str]:
    """The files of the features, less the step records, which a resolve keeps."""
    return [n for n in walk.tree() if n.startswith("features/") and "/records/" not in n]
