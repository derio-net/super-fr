"""One feature is one branch, and a feature that nobody started waits for its first one (spec
2026-12-12-fr-branch-layout R6, R7).

Every repo is a local sandbox with a bare origin; the forge is a fake or is not there.
"""

from __future__ import annotations

import os
from contextlib import chdir
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from fr.artifacts.feature_kind import FeatureFile, parse_feature
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.journal.model import journal_header
from fr.placement import merged
from fr.placement.merged import MergedPr
from typer.testing import CliRunner

from tests.fixture_loader import read_templated, unit_fixture
from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import FakeForge
from tests.unit.settings_repo import git, make_repo
from tests.unit.stealth_repo import approved_asks, stealth_home, stealth_pair
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["approved_asks", "clean_quiet", "stealth_home"]

pytestmark = pytest.mark.usefixtures("approved_asks")

ID, HERE = "2026-11-idea", "features/2026-11/idea"
"""A spec written a month ago: the first branch to build it keeps its month and name."""
PHASE = read_templated(unit_fixture("v2_plan_minimal") / "01.yaml")
META = (
    "schema_version: 2\nplan: 2026-11-idea--idea\nspec: 2026-11-idea\n"
    "target_repo: derio-net/widget\nfr_version: '>=3.0.0'\ncreated: '2026-11-02'\n"
)


@dataclass
class Shop:
    """A product whose placement branch holds the spec (and plan) that nobody started."""

    product: Path
    remote: Path
    ref: str
    prefix: str
    stealth: object = None

    def on(self, branch: str) -> Path:
        up = HostWorktreeTarget(self.product)
        kw = {"stealth": self.stealth} if self.stealth is not None else {}
        return Path(up.up(profile=None, branch=branch, **kw).worktree)  # type: ignore[arg-type]

    def fr(self, at: Path, *argv: str, code: int = 0) -> str:
        env = {**os.environ, "FR_REPO_ROOT": str(at), "FR_ISOLATION_TARGET": "worktree"}
        with chdir(at):
            result = CliRunner().invoke(app, list(argv), env=env)
        assert result.exit_code == code, (argv, result.output, result.exception)
        return " ".join(result.output.split())

    def tip(self) -> str:
        return git(self.remote, "rev-parse", self.ref).strip()

    def tree(self) -> list[str]:
        names = git(self.remote, "ls-tree", "-r", "--name-only", self.ref).splitlines()
        return [n.removeprefix(self.prefix) for n in names if n.startswith(self.prefix)]

    def show(self, rel: str) -> str:
        return git(self.remote, "show", f"{self.ref}:{self.prefix}{rel}")

    def claim(self) -> FeatureFile:
        return parse_feature(self.show(f"{HERE}/feature.yaml"))

    def write(self, tmp_path: Path, files: dict[str, str]) -> None:
        """Push *files* to the placement branch, as another host would."""
        at = tmp_path / "another-host"
        git(tmp_path, "clone", "-q", "-b", self.ref, str(self.remote), str(at))
        for rel, text in files.items():
            path = at / f"{self.prefix}{rel}"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        git(at, "add", "-A")
        git(at, "commit", "-qm", "docs: an idea")
        git(at, "push", "-q", "origin", self.ref)


SPEC_STAMP = ARTIFACT_KINDS["spec"].current_version  # the live stamp: a spec at it is current
SPEC = {f"{HERE}/feature.yaml": "fr_schema: 1\n",
        f"{HERE}/spec.md": f"---\nfr_schema: {SPEC_STAMP}\n---\n# An idea\n"}  # fmt: skip
PLAN = {f"{HERE}/plans/idea/_meta.yaml": META, f"{HERE}/plans/idea/01.yaml": PHASE,
        f"{HERE}/plans/idea/_prose.md": "# Idea\n"}  # fmt: skip


def _quiet(tmp_path: Path) -> Shop:
    product = make_repo(tmp_path)
    push_quiet_switch(product, QUIET)
    return Shop(product, tmp_path / "origin.git", "fr", "")


STEALTH_PUSHED = pytest.param("stealth", marks=pytest.mark.legacy_workflows)
"""The stealth shop of a test whose feature `fr push`es before any delivery: only an `@1`
run's history does (a schema-2 run pushes the product under stealth during delivery alone,
`test_solo_publication`)."""


@pytest.fixture(params=["quiet", "stealth"])
def shop(request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Shop:
    return make_shop(request.param, tmp_path, monkeypatch)


def make_shop(kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Shop:
    if kind == "quiet":
        made = _quiet(tmp_path)
    else:
        from fr.placement import stealth

        product, track = stealth_pair(tmp_path)
        tracking = stealth.parse_ref(f"{track}@main")
        made = Shop(product, track, "main", "local--origin/", tracking)
    monkeypatch.chdir(made.product)
    return made


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Shop:
    made = _quiet(tmp_path)
    monkeypatch.chdir(made.product)
    return made


def test_the_first_branch_to_adopt_a_spec_owns_its_feature_which_keeps_its_place(
    shop: Shop, tmp_path: Path
) -> None:
    shop.write(tmp_path, SPEC)
    at = shop.on("feat/build")

    shop.fr(at, "run", "adopt", ID)

    claim = shop.claim()
    assert (claim.branch, claim.fork) == ("feat/build", None)
    assert claim.base == git(shop.product, "rev-parse", "origin/main").strip()
    assert {n.split("/")[2] for n in shop.tree() if n.startswith("features/")} == {"idea"}
    cursor = Path(shop.fr(at, "spec", "show", ID, "--path")).parent / "runs/idea/run.yaml"
    run = yaml.safe_load(cursor.read_text())
    assert (run["run"], run["branch"]) == (ID, "feat/build")
    assert "spec: spec.md" in cursor.read_text()


def test_adopting_a_plan_by_its_id_starts_at_its_first_phase(shop: Shop, tmp_path: Path) -> None:
    shop.write(tmp_path, SPEC | PLAN)
    at = shop.on("feat/build")

    out = shop.fr(at, "run", "adopt", f"{ID}--idea")

    assert "cursor: implement" in out
    assert shop.claim().branch == "feat/build"
    cursor = Path(shop.fr(at, "spec", "show", ID, "--path")).parent / "runs/idea/run.yaml"
    assert "plan: plans/idea" in cursor.read_text()
    # it has its run now: a second adoption is refused, and a replacement keeps the run's id
    again = shop.fr(at, "run", "adopt", f"{ID}--idea", code=2)
    assert "already has a run" in again and ID in again
    shop.fr(at, "run", "adopt", f"{ID}--idea", "--supersede", "--yes")
    assert yaml.safe_load(cursor.read_text())["run"] == ID
    assert "plan: plans/idea" in cursor.read_text()


def test_a_second_branch_may_not_build_the_spec(shop: Shop, tmp_path: Path) -> None:
    shop.write(tmp_path, SPEC)
    shop.fr(shop.on("feat/build"), "run", "adopt", ID)
    other, tip = shop.on("feat/other"), shop.tip()

    for argv in (
        ("run", "adopt", ID),
        ("run", "start", "fr-goal", "--branch", "feat/other", "--run-id", ID),
        ("plan", "create", "--slug", "p", "--target-repo", "derio-net/widget", "--spec", ID),
    ):
        said = shop.fr(other, *argv, code=2)
        assert "feat/build" in said and "epic" in said, (argv, said)
    assert shop.tip() == tip


def test_a_plan_of_a_spec_nobody_started_names_the_way_to_start_it(
    shop: Shop, tmp_path: Path
) -> None:
    shop.write(tmp_path, SPEC)
    at, tip = shop.on("feat/build"), shop.tip()
    said = shop.fr(at, "plan", "create", "--slug", "p", "--target-repo", "derio-net/widget",
                   "--spec", ID, code=2)  # fmt: skip
    assert f"fr run adopt {ID}" in said
    assert shop.tip() == tip


@pytest.mark.parametrize(
    "argv",
    [
        ("--workflow", "no-such-shape"),
        ("--pr", "https://github.com/someone/elsewhere/pull/7"),
        ("--branch", "feat/third"),
    ],
)
def test_a_refused_adoption_leaves_the_feature_as_it_was(
    quiet: Shop, tmp_path: Path, argv: tuple[str, str]
) -> None:
    quiet.write(tmp_path, SPEC | PLAN)
    at, tip = quiet.on("feat/build"), quiet.tip()
    quiet.fr(at, "run", "adopt", f"{ID}--idea", *argv, code=2)
    assert quiet.tip() == tip and quiet.claim().branch is None


def test_a_branch_with_a_feature_of_its_own_takes_no_second(quiet: Shop, tmp_path: Path) -> None:
    quiet.write(tmp_path, SPEC)
    at = quiet.on("feat/build")
    quiet.fr(at, "change", "add", "--bump", "patch", "--summary", "s")
    said = quiet.fr(at, "run", "adopt", ID, code=2)
    assert "has the feature" in said and quiet.claim().branch is None


# --- a feature that was given up -----------------------------------------------------------


def _given_up(shop: Shop, tmp_path: Path) -> Path:
    """The feature of `feat/build`, which pushed one head; a workspace on `feat/other`."""
    shop.write(tmp_path, SPEC)
    at = shop.on("feat/build")
    shop.fr(at, "run", "adopt", ID)
    (at / "a.txt").write_text("a\n")
    git(at, "add", "a.txt")
    git(at, "commit", "-qm", "feat: a")
    shop.fr(at, "push")
    assert len(shop.claim().heads) == (0 if shop.stealth else 1)  # stealth: at a run's write
    return shop.on("feat/other")


@pytest.mark.parametrize("shop", ["quiet", STEALTH_PUSHED], indirect=True)
def test_a_feature_given_up_is_taken_over_and_starts_again(shop: Shop, tmp_path: Path) -> None:
    other = _given_up(shop, tmp_path)
    (shop.product / "later.txt").write_text("l\n")
    git(shop.product, "add", "later.txt")
    git(shop.product, "commit", "-qm", "feat: later")
    git(shop.product, "push", "-q", "origin", "HEAD:main")
    git(other, "fetch", "-q", "origin")
    git(other, "merge", "-q", "--ff-only", "origin/main")

    shop.fr(other, "run", "adopt", ID, "--take-over")

    claim = shop.claim()
    assert claim.branch == "feat/other"
    assert claim.heads == []  # what the first branch pushed says nothing of this one
    assert claim.base == git(shop.product, "rev-parse", "main").strip()
    first = shop.fr(shop.on("feat/build"), "run", "adopt", ID, code=2)
    assert "feat/other" in first


def test_a_feature_that_merged_is_not_taken_over(quiet: Shop, tmp_path: Path) -> None:
    other = _given_up(quiet, tmp_path)
    git(quiet.product, "merge", "-q", "--no-ff", "-m", "Merge", "feat/build")
    git(quiet.product, "push", "-q", "origin", "HEAD:main")
    git(other, "fetch", "-q", "origin")
    tip = quiet.tip()
    assert "has merged" in quiet.fr(other, "run", "adopt", ID, "--take-over", code=2)
    assert quiet.tip() == tip


@pytest.mark.parametrize("forge", ["squashed", "unread"])
def test_a_squash_merge_is_asked_of_the_forge_and_no_answer_is_no(
    quiet: Shop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forge: str
) -> None:
    other = _given_up(quiet, tmp_path)
    head = quiet.claim().heads[0]
    git(quiet.product, "merge", "-q", "--squash", "feat/build")
    git(quiet.product, "commit", "-qm", "feat: a (#7)")
    git(quiet.product, "push", "-q", "origin", "HEAD:main")
    git(other, "fetch", "-q", "origin")
    main = git(quiet.product, "rev-parse", "HEAD").strip()
    prs = {"feat/build": [MergedPr(number=7, head=head, merge_commit=main)]}
    asked = FakeForge(prs) if forge == "squashed" else FakeForge(fail=True)
    monkeypatch.setattr(merged, "forge_for", lambda _root: (asked, ""))
    tip = quiet.tip()
    said = quiet.fr(other, "run", "adopt", ID, "--take-over", code=2)
    assert ("has merged" if forge == "squashed" else "cannot tell whether") in said
    assert quiet.tip() == tip and quiet.claim().branch == "feat/build"


# --- what merged does not change -----------------------------------------------------------


def _validate(product: CleanProduct) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["validate", "artifacts"])
    return result.exit_code, " ".join(result.output.split())


def test_a_merged_feature_whose_files_changed_after_its_merge_is_named(
    clean_quiet: CleanProduct,
) -> None:
    quiet = clean_quiet
    for name in ("a", "b"):
        quiet.feature(name)
        quiet.write(name, {"spec.md": f"---\nfr_schema: {SPEC_STAMP}\n---\n# {name}\n"})
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/view")
    quiet.write("a", {"after-merge/spec-journal.md": journal_header("a")})
    quiet.write("b", {"spec.md": f"---\nfr_schema: {SPEC_STAMP}\n---\n# b, as it is built\n"})
    code, said = _validate(quiet)
    assert code == 0, said

    spec = {"spec.md": f"---\nfr_schema: {SPEC_STAMP}\n---\n# a, told differently\n"}
    quiet.write("a", spec | {"evidence/new.txt": "x\n"})

    code, said = _validate(quiet)
    assert code == 1
    assert "features/" in said and "/a" in said and "after-merge/" in said
    assert "evidence/new.txt, spec.md" in said
    assert "/b" not in said


def test_a_file_gone_after_the_merge_is_named_too(clean_quiet: CleanProduct) -> None:
    quiet = clean_quiet
    quiet.feature("a")
    quiet.write(
        "a",
        {"spec.md": f"---\nfr_schema: {SPEC_STAMP}\n---\n# a\n", "debug/x.md": journal_header("x")},
    )
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "feat/view")
    (quiet.feature_root("a") / "debug/x.md").unlink()
    quiet.fr_commit("a")
    code, said = _validate(quiet)
    assert code == 1 and "debug/x.md" in said


# --- a refused adoption leaves the feature as it was, and a preview writes nothing ------------

RUN = f"{HERE}/runs/idea/run.yaml"


def _given_up_plan(shop: Shop, tmp_path: Path) -> Path:
    """The plan of `feat/build`, whose run was started and given up; on `feat/other`."""
    shop.write(tmp_path, SPEC | PLAN)
    shop.fr(shop.on("feat/build"), "run", "adopt", f"{ID}--idea")
    return shop.on("feat/other")


def _fr_files(shop: Shop, at: Path) -> dict[str, str]:
    """The placement's checkout, as this clone has it."""
    root = Path(shop.fr(at, "spec", "show", ID, "--path")).parents[3]
    return {p.relative_to(root).as_posix(): p.read_text(errors="replace")
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.parts}  # fmt: skip


@pytest.mark.parametrize(
    "case",
    ["a run id of its own", "a run id that is none", "a live step record", "a cursor fr cannot "
     "read", "a disabled workflow", "a PR elsewhere", "a detached HEAD"],
)  # fmt: skip
def test_a_refused_take_over_leaves_the_feature_whose_it_was(
    shop: Shop, tmp_path: Path, case: str
) -> None:
    at = _given_up_plan(shop, tmp_path)
    plan = f"{ID}--idea"
    argv = ["run", "adopt", plan, "--take-over", "--supersede", "--yes"]
    feature = Path(shop.fr(at, "spec", "show", ID, "--path")).parent
    if case == "a run id of its own":
        argv += ["--run-id", "taken"]
    elif case == "a run id that is none":
        argv += ["--run-id", "../x"]
    elif case == "a live step record":
        (feature / "runs/idea/records").mkdir()
        (feature / "runs/idea/records/implement.yaml").write_text("run: x\n")
    elif case == "a cursor fr cannot read":
        cursor = feature / "runs/idea/run.yaml"
        cursor.write_text(cursor.read_text() + "surprise: 1\n")
    elif case == "a disabled workflow":
        argv += ["--workflow", "fr-goal-light"]
        (at / ".fr").mkdir(exist_ok=True)
    elif case == "a PR elsewhere":
        argv += ["--pr", "https://github.com/someone/elsewhere/pull/7"]
    else:
        git(at, "checkout", "-q", "--detach")
    if case == "a disabled workflow":
        with pytest.MonkeyPatch.context() as patch:
            from fr.workflow import available
            from fr.workflow.model import WorkflowError

            def refuse(name: str, _root: Path) -> None:
                raise WorkflowError(f"{name} is disabled")

            patch.setattr(available, "refuse_disabled", refuse)
            before, tip = _fr_files(shop, at), shop.tip()
            shop.fr(at, *argv, code=2)
    else:
        before, tip = _fr_files(shop, at), shop.tip()
        shop.fr(at, *argv, code=2)
    assert shop.tip() == tip and shop.claim().branch == "feat/build"
    assert _fr_files(shop, at) == before


def test_an_adoption_refused_on_a_run_id_claims_nothing(shop: Shop, tmp_path: Path) -> None:
    """A feature nobody owns: the claim would be pushed before the id is judged."""
    shop.write(tmp_path, SPEC | PLAN)
    at, tip = shop.on("feat/build"), shop.tip()
    for run in ("taken", f"{ID}--run-2"):
        said = shop.fr(at, "run", "adopt", f"{ID}--idea", "--run-id", run, code=2)
        assert f"the next one of this branch is {ID}" in said
    git(at, "checkout", "-q", "--detach")
    shop.fr(at, "run", "adopt", f"{ID}--idea", code=2)
    assert shop.tip() == tip and shop.claim().branch is None


def test_a_take_over_goes_on_as_the_features_next_run(shop: Shop, tmp_path: Path) -> None:
    """The run of the branch that was given up stays as it is, and a second adoption finds the
    new one."""
    at = _given_up_plan(shop, tmp_path)
    first = _fr_files(shop, at)[RUN]

    shop.fr(at, "run", "adopt", f"{ID}--idea", "--take-over")

    assert shop.claim().branch == "feat/other"
    now = _fr_files(shop, at)
    assert now[RUN] == first
    second = yaml.safe_load(now[f"{HERE}/runs/idea--run-2/run.yaml"])
    assert (second["run"], second["branch"]) == (f"{ID}--run-2", "feat/other")
    again = shop.fr(at, "run", "adopt", f"{ID}--idea", code=2)
    assert f"already has a run: {ID}--run-2" in again


def test_a_take_over_that_supersedes_the_run_is_previewed_first(shop: Shop, tmp_path: Path) -> None:
    at = _given_up_plan(shop, tmp_path)
    argv = ("run", "adopt", f"{ID}--idea", "--take-over", "--supersede")
    before, tip = _fr_files(shop, at), shop.tip()

    said = shop.fr(at, *argv)

    assert "preview" in said and "feat/build" in said
    assert shop.tip() == tip and _fr_files(shop, at) == before
    shop.fr(at, *argv, "--yes")
    run = yaml.safe_load(_fr_files(shop, at)[RUN])
    assert (run["run"], run["branch"]) == (ID, "feat/other")
    assert shop.claim().branch == "feat/other"


# --- what another host pushed -----------------------------------------------------------------


def _ahead(shop: Shop) -> None:
    """This clone's `fr` has a commit that was not pushed."""
    url = git(shop.product, "remote", "get-url", "origin").strip()
    at = shop.on("feat/mine")
    git(shop.product, "remote", "set-url", "origin", f"{url}.gone")
    shop.fr(at, "run", "start", "fr-goal", "--branch", "feat/mine", "--no-fetch")
    git(shop.product, "remote", "set-url", "origin", url)


def test_a_claim_that_lost_names_the_owner(quiet: Shop, tmp_path: Path) -> None:
    quiet.write(tmp_path, SPEC)
    at = quiet.on("feat/build")
    _ahead(quiet)
    (tmp_path / "b").mkdir()
    taken = {f"{HERE}/feature.yaml": "fr_schema: 1\nbranch: feat/first\n"}
    quiet.write(tmp_path / "b", taken)
    tip = quiet.tip()
    for argv in (("run", "adopt", ID), ("run", "adopt", ID)):  # raced, then known
        said = quiet.fr(at, *argv, code=2)
        assert "belongs to branch 'feat/first'" in said and "Traceback" not in said
    assert quiet.tip() == tip


def test_a_claim_that_cannot_be_pushed_is_refused(quiet: Shop, tmp_path: Path) -> None:
    quiet.write(tmp_path, SPEC)
    at = quiet.on("feat/build")
    url = git(quiet.product, "remote", "get-url", "origin").strip()
    git(quiet.product, "remote", "set-url", "origin", f"{url}.gone")
    said = quiet.fr(at, "run", "adopt", ID, code=2)
    assert f"{ID} was not given to 'feat/build'" in said
    git(quiet.product, "remote", "set-url", "origin", url)
    quiet.fr(at, "run", "adopt", ID)
    assert quiet.claim().branch == "feat/build"


def test_a_spec_that_another_host_pushed_is_named_while_this_clone_is_ahead(
    quiet: Shop, tmp_path: Path
) -> None:
    at = quiet.on("feat/build")
    _ahead(quiet)
    quiet.write(tmp_path, SPEC)
    git(at, "fetch", "-q", "origin", "+refs/heads/fr:refs/remotes/origin/fr")
    for argv in (
        ("run", "adopt", ID),
        ("plan", "create", "--slug", "p", "--target-repo", "derio-net/widget", "--spec", ID),
    ):
        said = quiet.fr(at, *argv, code=2)
        assert "`fr push`" in said and "not pushed" in said, (argv, said)
    quiet.fr(at, "push")
    quiet.fr(at, "run", "adopt", ID)
    assert quiet.claim().branch == "feat/build"
