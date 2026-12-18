"""What a reader reads of a placement branch that nobody converted yet (spec
2026-12-12-fr-branch-layout R20, §E): the conversion, made here, and pushed nowhere."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache, effective, own_merged_fragments
from fr.acceptance.model import AcceptanceError
from fr.artifacts.clean_layout import CleanLayout
from fr.artifacts.layout import TodayLayout, first_name, is_one_file, layout_for
from fr.artifacts.paths import ARTIFACT_ROOT as FR
from fr.artifacts.paths import KIND_DIRS, space_for
from fr.artifacts.runner import migrate_text
from fr.artifacts.view import ViewUnreachable
from fr.debt.engine import DEFAULT_STALE_DAYS, compute
from fr.placement import convert, forms, merged, refhistory, stealth, unconverted
from fr.placement.merged import merged_features
from fr.settings import SettingsError

from tests.unit import old_branch as old
from tests.unit.epic_root_repos import placed
from tests.unit.old_branch import DAY, PLAN, RUN, SPEC, T0, git
from tests.unit.placement_product import Product, _amend, _home, _row, quiet

__all__ = ["_home", "quiet"]

LINE = "fr: the placement branch is in the old layout"
CONFIG = "schema: 1\nplacement: quiet\n"


@pytest.fixture(autouse=True)
def _afresh() -> Iterator[None]:
    unconverted.clear()
    yield
    unconverted.clear()


def publish(repo: Path) -> None:
    """Make *repo*'s branch `fr` the pushed one, and the switch say quiet."""
    old.commits(repo, "refs/heads/fr-config", [(T0, {".fr/settings.yaml": CONFIG})])
    for branch in ("fr", "fr-config"):
        git(repo, "update-ref", f"refs/remotes/origin/{branch}", f"refs/heads/{branch}")
        git(repo, "update-ref", "-d", f"refs/heads/{branch}")
    git(repo, "remote", "add", "origin", str(repo.parent / "nowhere.git"))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A product with a pushed branch in the old layout, checked out detached, as CI does."""
    repo = tmp_path / "work"
    old.old_branch(repo)
    publish(repo)
    git(repo, "checkout", "-q", "--detach", "main")
    return repo


def read(root: Path) -> CleanLayout:
    layout = layout_for(root, read_only=True)
    assert isinstance(layout, CleanLayout)
    return layout


def state_of(repo: Path) -> tuple[str, ...]:
    """Everything a reader may not change: the refs, the worktrees and each one's state."""
    trees = [w.split()[1] for w in git(repo, "worktree", "list", "--porcelain").splitlines()
             if w.startswith("worktree ")]  # fmt: skip
    each = (git(Path(t), "status", "--porcelain", "--untracked-files=all") for t in trees)
    return (git(repo, "for-each-ref"), git(repo, "worktree", "list", "--porcelain"), *each)


# --- the layout a reader gets ---------------------------------------------------------------


def test_a_reader_gets_the_clean_layout_over_the_built_commit(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = state_of(repo)
    layout = read(repo)
    tip = git(repo, "rev-parse", "refs/remotes/origin/fr")
    made = convert.build(repo, tip, product=repo, default_branch="main").sha
    assert layout.every("plan") and (layout.root / "features/2026-12/x/feature.yaml").is_file()
    listed = {p.relative_to(layout.root).as_posix() for p in layout.root.rglob("*") if p.is_file()}
    assert listed == set(git(repo, "ls-tree", "-r", "--name-only", made).splitlines())
    assert git(repo, "rev-parse", f"{made}^1") == tip
    assert state_of(repo) == before
    said = capsys.readouterr()
    assert said.out == "" and said.err.count(LINE) == 1 and said.err.count("\n") == 1


def test_under_repo_a_reader_gets_todays_layout(tmp_path: Path) -> None:
    old.product(tmp_path / "plain", {})
    assert isinstance(layout_for(tmp_path / "plain", read_only=True), TodayLayout)


def test_a_tip_is_built_once_and_its_line_printed_once(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    built: list[str] = []
    real = convert.build

    def counting(where: Path, tip: str, **kwargs: object) -> convert.Built:
        built.append(tip)
        return real(where, tip, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(unconverted, "build", counting)
    first = read(repo)
    second = read(repo)
    assert first.root == second.root and len(built) == 1
    assert capsys.readouterr().err.count(LINE) == 1
    unconverted.clear()  # what another process starts with
    read(repo)
    assert len(built) == 1
    old.commits(repo, "refs/remotes/origin/fr", [(T0 + 40 * DAY, {"README.md": "new\n"})],
                parent=git(repo, "rev-parse", "refs/remotes/origin/fr"))  # fmt: skip
    read(repo)
    assert len(built) == 2


def test_another_process_does_not_build(repo: Path) -> None:
    read(repo)
    code = (
        "import sys; from pathlib import Path; from fr.placement import unconverted\n"
        "def no(*a, **k): raise SystemExit('built again')\n"
        "unconverted.build = no\n"
        "from fr.artifacts.layout import layout_for\n"
        "print(len(layout_for(Path(sys.argv[1]), read_only=True).every('plan')))\n"
    )
    done = subprocess.run(
        [sys.executable, "-P", "-c", code, str(repo)], capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    assert int(done.stdout) >= 2 and done.stderr.count(LINE) == 1


def cached(home: Path) -> Path:
    (found,) = (home / ".cache/fr/converted").glob("*.json")
    return found


@pytest.mark.parametrize(
    "spoilt", ["not json", "{}", '{"sha": "HEAD", "needs": []}', "tip", "gone"]
)
def test_a_cache_that_does_not_name_the_conversion_is_not_believed(repo: Path, spoilt: str) -> None:
    want = {p.name for p in read(repo).root.rglob("*")}
    file = cached(Path(os.environ["HOME"]))
    good = file.read_text()
    tip = git(repo, "rev-parse", "refs/remotes/origin/fr")
    sha = {"tip": tip, "gone": "1" * 40}.get(spoilt)
    file.write_text(spoilt if sha is None else json.dumps({"sha": sha, "needs": []}))
    unconverted.clear()
    assert {p.name for p in read(repo).root.rglob("*")} == want
    assert json.loads(file.read_text()) == json.loads(good)


def test_a_conversion_whose_objects_are_gone_is_built_again(repo: Path) -> None:
    read(repo)
    git(repo, "prune", "--expire=now")
    git(repo, "repack", "-adq")  # unreachable packed objects go with it
    sha = json.loads(cached(Path(os.environ["HOME"])).read_text())["sha"]
    assert subprocess.run(["git", "-C", str(repo), "cat-file", "-e", sha]).returncode != 0
    unconverted.clear()
    assert read(repo).every("plan")


def test_a_conversion_that_lost_one_file_is_built_again(repo: Path) -> None:
    """Its commits and its folders are all here."""
    read(repo)
    sha = json.loads(cached(Path(os.environ["HOME"])).read_text())["sha"]
    name = "features/2026-12/x/after-merge/plan-journal-p.md"
    blob = git(repo, "rev-parse", f"{sha}:{name}")
    for pack in list((repo / ".git/objects/pack").glob("*.pack")):
        data = pack.read_bytes()
        for part in pack.parent.glob(f"{pack.stem}.*"):
            part.unlink()
        git(repo, "unpack-objects", "-q", stdin=data)
    (repo / ".git/objects" / blob[:2] / blob[2:]).unlink()
    unconverted.clear()
    assert (read(repo).root / name).read_text()


def test_a_merge_the_clone_lacked_makes_the_conversion_again_once_it_is_there(
    repo: Path,
) -> None:
    file = Path(os.environ["HOME"]) / ".cache/fr/converted"
    read(repo)
    kept = json.loads(cached(file.parents[2]).read_text())
    merge = git(repo, "rev-parse", "main")
    cached(file.parents[2]).write_text(json.dumps({**kept, "needs": [merge]}))
    unconverted.clear()
    read(repo)
    assert json.loads(cached(file.parents[2]).read_text()) == kept


def test_a_branch_that_cannot_be_converted_is_refused_by_the_files_name(repo: Path) -> None:
    tip = git(repo, "rev-parse", "refs/remotes/origin/fr")
    old.commits(repo, "refs/remotes/origin/fr",
                [(T0 + 40 * DAY, {"features/feat__x/surprise.bin": "?"})], parent=tip)  # fmt: skip
    for _ in range(2):  # and no second read finds an empty tree
        with pytest.raises(SettingsError, match=r"features/feat__x/surprise\.bin"):
            layout_for(repo, read_only=True)
    assert not list((Path(os.environ["HOME"]) / ".cache/fr").rglob("*.json"))


def test_a_clean_branch_and_an_empty_one_are_read_as_they_are(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tip = git(repo, "rev-parse", "refs/remotes/origin/fr")
    made = convert.build(repo, tip, product=repo, default_branch="main").sha
    git(repo, "update-ref", "refs/remotes/origin/fr", made)
    assert read(repo).every("plan")
    old.commits(repo, "refs/heads/none", [(T0, {"README.md": "nothing yet\n"})])
    git(repo, "update-ref", "refs/remotes/origin/fr", "refs/heads/none")
    unconverted.clear()
    layout = read(repo)
    assert not layout.features() and layout.every("plan") == {}
    assert capsys.readouterr().err == ""
    assert not list((Path(os.environ["HOME"]) / ".cache/fr").rglob("*.json"))


@pytest.mark.parametrize(
    ("names", "form"),
    [
        (["features/2026-12/s/feature.yaml"], forms.CLEAN),
        (["features/2026-12/s/feature.yaml", "ledger/feat__x/a"], forms.BOTH),
        (["features/2026-12/s/feature.yaml", "features/feat__x/OWNER"], forms.BOTH),
        (["features/2026-12/s/feature.yaml", "epics/closed.yaml"], forms.BOTH),
        (["features/2026-12/s/spec.md"], forms.EMPTY),
        (["features/2026-12/OWNER"], forms.EMPTY),
        (["features/feat__x/OWNER"], forms.OLD),
        (["ledger/feat__x/gate-passes.yaml"], forms.OLD),
        (["epics/closed.yaml"], forms.OLD),
        ([f"epics/{FR}/epics/big.md"], forms.OLD),
        (["epics/big/epic.md"], forms.EMPTY),
        (["README.md", "repo/formerly.yaml"], forms.EMPTY),
        ([], forms.EMPTY),
    ],
)
def test_the_form_of_a_branch_is_judged_by_its_names(names: list[str], form: str) -> None:
    assert forms.forms_of(names).form == form


# --- what the checkout wrote and did not push -----------------------------------------------


def test_a_plan_read_there_knows_its_checkout_and_its_spec(quiet: Product) -> None:
    """The copy is in no git checkout: without them `fr plan self-review` left checks out."""
    from fr.parser import parse

    from tests.unit import old_answers

    quiet.feature("a", rows=[_row("x")])
    name = "2026-12-05-x"
    files = old_answers.plan("features/feat__a", name, ticked=False)
    files[f"features/feat__a/{FR}/specs/{name}-design.md"] = "# X\n"
    for rel, text in files.items():
        path = quiet.wt / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    layout = read(quiet.root)
    plan = parse(layout.path("plan", name))
    assert plan.repo_root == quiet.root and not plan.checkout_unnamed
    assert plan.spec_found == layout.path("spec", name)


def test_a_reader_sees_what_this_checkout_wrote_and_has_not_pushed(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("pushed")])
    quiet.feature("b", rows=[_row("committed")])
    git(quiet.wt, "reset", "-q", "--soft", "HEAD~1")
    git(quiet.wt, "commit", "-qm", "again")  # not the pushed commit any more
    quiet.write_fragment("a", [_row("pushed"), _row("only-a-file")])
    before = state_of(quiet.root)
    found = {
        row["id"]
        for path in read(quiet.root).root.glob("features/*/*/acceptance.yaml")
        for row in yaml.safe_load(path.read_text())["rows"]
    }
    assert found == {"pushed", "committed", "only-a-file"}
    assert state_of(quiet.root) == before


def test_the_rows_of_this_branch_are_read_before_anything_is_committed(quiet: Product) -> None:
    """Its own feature as it stands, over what the others merged."""
    quiet.feature("a", rows=[_row("merged-row")])
    quiet.merge("a")
    git(quiet.root, "checkout", "-q", "-b", "feat/mine", "main")
    root = quiet.feature_root("mine")
    root.mkdir(parents=True)
    (root / "OWNER").write_text("feat/mine\n")
    quiet.write_fragment("mine", [_row("mine-row")], [_amend("merged-row", 0, "unwired")])
    fold = effective(quiet.root)
    assert {r.id: r.status for r in fold.matrix.rows} == {
        "merged-row": "unwired", "mine-row": "not-implemented"}  # fmt: skip


def test_the_same_files_not_committed_give_the_same_commit(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("r")])
    note = f"features/feat__a/{FR}/audits/note.md"
    (quiet.wt / note).parent.mkdir(parents=True)
    (quiet.wt / note).write_text("later\n")
    once = unconverted._as_it_stands(quiet.wt)
    os.environ["GIT_COMMITTER_DATE"] = "1999999999 +0000"
    os.environ["GIT_AUTHOR_NAME"] = "nobody"
    try:
        assert unconverted._as_it_stands(quiet.wt) == once
    finally:
        del os.environ["GIT_AUTHOR_NAME"]
    assert note in git(quiet.wt, "ls-tree", "-r", "--name-only", once).splitlines()


def test_under_stealth_the_branch_is_read_below_its_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = placed("stealth", tmp_path)
    space = space_for(fixture.root)
    wt = stealth.tracking_root(space)
    mine = space.root / "features/feat__s"
    plan = mine / FR / "plans" / PLAN
    plan.mkdir(parents=True)
    (mine / "OWNER").write_text("feat/s\n")
    (plan / "_meta.yaml").write_text("spec: null\n")
    (wt / "other-team").mkdir()
    (wt / "other-team/notes.md").write_text("not ours\n")
    layout = read(fixture.root)
    (held,) = layout.held("plan").items()
    assert held[1].joinpath("_meta.yaml").read_text() == "spec: null\n"
    assert layout.own == held[0].partition("--")[0]
    assert not (layout.root / "other-team").exists()
    assert capsys.readouterr().err.count(LINE) == 1


def rows_now(root: Path) -> dict[str, str]:
    """Row -> status, as read now; contested rows are named so."""
    unconverted.clear()
    clear_fold_cache()
    found = effective(root)
    return {r.id: r.status + (" ?" if r.id in found.contested else "") for r in found.matrix.rows}


def merged_row(quiet: Product, name: str = "a") -> dict[str, str]:
    quiet.feature(name, rows=[_row(f"row-{name}")])
    quiet.merge(name)
    return rows_now(quiet.root)


def test_one_more_feature_here_takes_no_name_from_a_merged_one(quiet: Product) -> None:
    """`fix/b`, with a run, would come before `feat/b`, which has none, if both were named now."""
    before = merged_row(quiet, "b")
    was = {f.id for f in layout_for(quiet.root, read_only=True).features()}
    assert "2026-12-b" in was
    git(quiet.root, "checkout", "-q", "-b", "fix/b", "main")
    top = quiet.wt / "features/fix__b"
    (top / FR / "runs").mkdir(parents=True)
    (top / "OWNER").write_text("fix/b\n")
    (top / FR / "runs/2026-12-01-fix-b.yaml").write_text(old.cursor("fix/b"))
    assert before and rows_now(quiet.root) == before
    now = {f.id: f.branch for f in layout_for(quiet.root, read_only=True).features()}
    assert {i for i, b in now.items() if b == "feat/b"} == was and now["2026-12-b-2"] == "fix/b"


def test_names_that_a_push_moved_are_moved_here_too(quiet: Product) -> None:
    """Another clone pushes a feature that comes before `feat/b` and takes its name. This
    checkout's files are the same, and their conversion of before is remembered."""
    before = merged_row(quiet, "b")
    ref = "refs/remotes/origin/fr"
    old.commits(quiet.root, ref, [(T0 + 50 * DAY, {
        "features/fix__b/OWNER": "fix/b\n",
        f"features/fix__b/{FR}/runs/2026-12-01-fix-b.yaml": old.cursor("fix/b")})],
        parent=git(quiet.root, "rev-parse", ref))  # fmt: skip
    assert rows_now(quiet.root) == before
    names = {f.branch: f.id for f in layout_for(quiet.root, read_only=True).features()
             if f.id.startswith("2026-12-b")}  # fmt: skip
    assert names == {"feat/b": "2026-12-b-2"}


STRAYS = (".DS_Store", ".spec.md.swp", f"features/feat__a/{FR}/plans/.tmpabc", "a/b/c.txt",
          "features/feat__z/note.txt", "odd\nname")  # fmt: skip


@pytest.mark.parametrize("name", STRAYS)
def test_a_file_somebody_left_in_the_worktree_stops_nobodys_read(
    quiet: Product, name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    before = merged_row(quiet)
    (quiet.wt / name).parent.mkdir(parents=True, exist_ok=True)
    (quiet.wt / name).write_bytes(b"\x00\x01")
    capsys.readouterr()
    state = state_of(quiet.root)
    assert rows_now(quiet.root) == before and state_of(quiet.root) == state
    said = [line for line in capsys.readouterr().err.splitlines() if "left out" in line]
    assert len(said) == 1 and said[0].endswith(f"fr: {name if name.isprintable() else repr(name)}")


def test_many_files_left_there_are_a_few_names_and_a_count(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    merged_row(quiet)
    (quiet.wt / "junk").mkdir()
    for n in range(40):
        (quiet.wt / f"junk/{n:02}").write_text("")
    capsys.readouterr()
    rows_now(quiet.root)
    (line,) = [x for x in capsys.readouterr().err.splitlines() if "left out" in x]
    assert "junk/04" in line and "junk/05" not in line and "35 more" in line


def test_a_link_and_a_repository_left_there_are_left_out(quiet: Product) -> None:
    before = merged_row(quiet)
    plans = quiet.wt / f"features/feat__a/{FR}/plans"
    plans.mkdir(parents=True)
    (plans / "x.md").symlink_to("/nowhere")
    subprocess.run(["git", "init", "-q", str(plans / "clone")], check=True)
    old.commits(plans / "clone", "refs/heads/main", [(T0, {"a": "a"})])
    assert rows_now(quiet.root) == before


def test_a_file_fr_is_writing_is_passed_over_in_silence(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    before = merged_row(quiet)
    runs = quiet.wt / f"features/feat__other/{FR}/runs"
    runs.mkdir(parents=True)
    (runs / ".2026-12-01-x.yaml.abc.fr-tmp").write_text("run: x")
    capsys.readouterr()
    assert rows_now(quiet.root) == before
    assert "fr-tmp" not in capsys.readouterr().err


def test_a_committed_file_no_rule_covers_is_still_refused(quiet: Product) -> None:
    merged_row(quiet)
    (quiet.feature_root("a") / "surprise.bin").write_text("?")
    quiet.fr_commit("a", push=False)
    with pytest.raises(AcceptanceError, match=r"features/feat__a/surprise\.bin"):
        rows_now(quiet.root)


def test_files_that_go_while_they_are_read_stop_nothing(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One nobody added, and one that is committed."""
    before = merged_row(quiet)
    top = quiet.feature_root("a")
    audit = top / f"{FR}/audits/new.md"
    audit.parent.mkdir(parents=True)
    audit.write_text("new\n")
    switch = quiet.wt / "settings.yaml"
    switch.write_text(switch.read_text() + "\n")
    real, gone = unconverted._git, []

    def meanwhile(where: Path, args: list[str], *a: Any, **k: Any) -> bytes:
        if args[0] == "update-index" and not gone:
            audit.unlink()
            switch.unlink()
            gone.append(args)
        return real(where, args, *a, **k)

    monkeypatch.setattr(unconverted, "_git", meanwhile)
    assert rows_now(quiet.root) == before and gone


@pytest.mark.parametrize("times", [1, 99])
def test_a_file_that_goes_while_git_reads_it_is_read_again_and_not_for_ever(
    quiet: Product, monkeypatch: pytest.MonkeyPatch, times: int
) -> None:
    before = merged_row(quiet)
    (quiet.wt / "README.md").write_text("new\n")
    real, failed = unconverted._git, []

    def failing(where: Path, args: list[str], *a: Any, **k: Any) -> bytes:
        if args[0] == "update-index" and len(failed) < times:
            failed.append(args)
            raise ViewUnreachable("error: unable to index file")
        return real(where, args, *a, **k)

    monkeypatch.setattr(unconverted, "_git", failing)
    if times == 1:
        assert rows_now(quiet.root) == before
    else:
        with pytest.raises(AcceptanceError, match="unable to index file"):
            rows_now(quiet.root)
    assert len(failed) < 10


def test_the_first_feature_of_an_empty_branch_is_read_before_anybody_adds_it(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    new = quiet.wt / "features/2026-12/zz/feature.yaml"
    new.parent.mkdir(parents=True)
    new.write_text("fr_schema: 1\nbranch: feat/zz\n")
    assert [f.id for f in layout_for(quiet.root, read_only=True).features()] == ["2026-12-zz"]
    assert "left out" not in capsys.readouterr().err


@pytest.mark.parametrize("own", [True, False], ids=["a branch", "main"])
def test_a_checkout_behind_what_was_pushed_reads_what_it_did(quiet: Product, own: bool) -> None:
    before = merged_row(quiet)
    assert len(merged_row(quiet, "b")) == 2
    if own:
        git(quiet.root, "checkout", "-q", "-b", "feat/mine", "main")
    git(quiet.wt, "reset", "-q", "--hard", "HEAD~1")
    assert rows_now(quiet.root) == before


# --- both layouts in one tree ---------------------------------------------------------------


def convert_pushed(quiet: Product) -> str:
    """The pushed branch is converted; the worktree is not told."""
    repo = quiet.root
    tip = git(repo, "rev-parse", "refs/remotes/origin/fr").strip()
    made = convert.build(repo, tip, product=repo, default_branch="main").sha
    git(repo, "push", "-q", "origin", f"{made}:refs/heads/fr")
    git(repo, "fetch", "-q", "origin")
    return made


def test_a_clean_feature_among_old_directories_is_refused_and_hides_nothing(repo: Path) -> None:
    changed(repo, {"features/2026-12/zz/feature.yaml": "fr_schema: 1\n"})
    with pytest.raises(AcceptanceError) as e:
        rows_now(repo)
    said = str(e.value)
    assert "Clean: features/2026-12/zz" in said and old.X in said and "more" in said


def test_work_an_older_fr_pushed_onto_a_converted_branch_is_refused(quiet: Product) -> None:
    merged_row(quiet)
    git(quiet.wt, "reset", "-q", "--hard", convert_pushed(quiet))
    late = quiet.wt / "features/feat__late"
    late.mkdir(parents=True)
    (late / "OWNER").write_text("feat/late\n")
    quiet.fr_commit("late")
    with pytest.raises(AcceptanceError, match="Old: features/feat__late[.] Clean: features/"):
        rows_now(quiet.root)


def test_old_work_not_pushed_is_named_and_the_converted_branch_is_read(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    before = merged_row(quiet)
    git(quiet.wt, "reset", "-q", "--hard", convert_pushed(quiet))
    late = quiet.wt / "features/feat__late"
    late.mkdir(parents=True)
    (late / "OWNER").write_text("feat/late\n")
    for committed in (False, True):
        if committed:
            quiet.fr_commit("late", push=False)
        capsys.readouterr()
        assert rows_now(quiet.root) == before
        (line,) = [x for x in capsys.readouterr().err.splitlines() if "not pushed" in x]
        assert line.endswith(" features/feat__late/OWNER")
        assert not [f for f in layout_for(quiet.root, read_only=True).features()
                    if f.branch == "feat/late"]  # fmt: skip


def test_a_worktree_not_yet_moved_onto_the_converted_branch_reads_it(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    before = merged_row(quiet)
    convert_pushed(quiet)
    capsys.readouterr()
    assert rows_now(quiet.root) == before
    assert "not pushed" not in capsys.readouterr().err
    (quiet.feature_root("a") / "HEADS").write_text("e" * 40 + "\n")
    assert rows_now(quiet.root) == before
    said = capsys.readouterr().err
    heads = [f.entry.file.heads for f in read(quiet.root).features() if f.entry.file]
    assert heads and all("e" * 40 not in each for each in heads)
    assert "features/feat__a/HEADS" in said and "OWNER" not in said


def test_a_clean_worktree_is_read_where_it_is_whatever_lies_beside(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    """Its readers pass over what is no artifact, and nobody is told on each command."""
    before = merged_row(quiet)
    git(quiet.wt, "reset", "-q", "--hard", convert_pushed(quiet))
    assert layout_for(quiet.root, read_only=True).root == quiet.wt
    (quiet.wt / ".DS_Store").write_bytes(b"\x00")
    capsys.readouterr()
    assert rows_now(quiet.root) == before and "left out" not in capsys.readouterr().err


def test_a_clean_feature_that_only_this_checkout_holds_is_left_out(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody added it, and the branch is in the old layout; a committed one is refused."""
    before = merged_row(quiet)
    stray = quiet.wt / "features/2026-12/zz/feature.yaml"
    stray.parent.mkdir(parents=True)
    stray.write_text("fr_schema: 1\n")
    capsys.readouterr()
    assert rows_now(quiet.root) == before
    assert "features/2026-12/zz/feature.yaml" in capsys.readouterr().err
    git(quiet.wt, "add", "-A")
    git(quiet.wt, "commit", "-qm", "x")
    with pytest.raises(AcceptanceError, match="Clean: features/2026-12/zz"):
        rows_now(quiet.root)


# --- an old directory that was no feature ---------------------------------------------------


def test_every_old_id_resolves_or_is_said_to_belong_to_no_feature(repo: Path) -> None:
    layout = read(repo)
    said = {}
    for fid in ("feat__x", f"moved__{SPEC}", "feat__open", "moved__legacy", "feat__nobody"):
        try:
            said[fid] = layout._resolve(fid, "spec")
        except SettingsError as e:
            said[fid] = str(e)
    assert [said[i] for i in ("feat__x", f"moved__{SPEC}", "feat__open")] == [
        "2026-12-x", "2026-12-x", "2026-12-open"]  # fmt: skip
    assert "belongs to no feature" in said["moved__legacy"] and "repo/" in said["moved__legacy"]
    assert "belongs to no feature" not in said["feat__nobody"]


# --- the same answers as before -------------------------------------------------------------


# What fr 9.2.8 read in this branch, where it lay: the old layout's own answers, taken once
# before nothing read it any more. (The legacy rows are no feature's.)
HELD = {
    "spec": [f"{old.MOVED}/{KIND_DIRS['spec']}/{SPEC}-design.md"],
    "plan": [f"{old.X}/{KIND_DIRS['plan']}/{PLAN}/01.yaml",
             f"{old.X}/{KIND_DIRS['plan']}/{PLAN}/_meta.yaml",
             f"features/feat__open/{KIND_DIRS['plan']}/2026-12-11-open/_meta.yaml"],
    "run": [f"{old.X}/{KIND_DIRS['run']}/{RUN}.yaml",
            f"features/feat__open/{KIND_DIRS['run']}/2026-12-11-feat-open.yaml"],
    "acceptance-fragment": [f"{old.MOVED}/{KIND_DIRS['acceptance-fragment']}/{SPEC}.yaml"],
    "usage": [f"{old.X}/{KIND_DIRS['usage']}/{RUN}.yaml"],
    "journal-specs": [f"{old.MOVED}/{KIND_DIRS['journal-specs']}/{SPEC}.md"],
}  # fmt: skip
HOLDERS = {"plan": 2, "run": 2}


@pytest.mark.parametrize("kind", HELD)
def test_every_feature_holds_what_it_held(repo: Path, kind: str) -> None:
    clean = read(repo)
    was = [git(repo, "show", f"refs/remotes/origin/fr:{name}") for name in HELD[kind]]
    if kind.startswith("journal"):  # a read across features migrates in memory (R27)
        was = [migrate_text("journal", text + "\n", suffix=".md").strip() for text in was]
    now = [text.strip() for each in clean.every(kind).values() for text in each.values()]
    assert sorted(now) == sorted(was) != []
    assert len(clean.holders(kind)) == HOLDERS.get(kind, 1)


def test_a_journal_that_went_on_after_the_merge_is_one_text(repo: Path) -> None:
    kind = "journal-plans"
    (files,) = read(repo).every(kind).values()
    (text,) = files.values()
    at = [text.index(f" id={i} ") for i in ("a", "b", "c", "d")]
    assert at == sorted(at) and text.count("# Journal:") == 1
    assert list(files) == [f"2026-12-x--{PLAN[11:]}.md"]


def test_an_artifact_is_found_by_the_name_it_had_and_says_so(repo: Path) -> None:
    layout = read(repo)
    for kind, name in (("plan", PLAN), ("run", RUN), ("spec", SPEC)):
        found = layout.find(kind, name)
        assert found is not None and found[1].exists()
        ident = layout.id_of(found[1])
        assert ident is not None and name in layout.known_as(kind, ident[1])
        assert first_name(layout, kind, ident[1]) == name
        assert found[1].is_file() == bool(is_one_file(kind))
    assert layout.find("plan", "2026-12-01-no-such") is None
    assert layout.find("epic", "no-such") is None


# --- the rows -------------------------------------------------------------------------------


AS_IT_WAS = {"r1": ("unwired", "a r1", "seen"), "r2": ("walk-owed", "a r2", "n")}
"""The rows fr 9.2.8 folded from this branch, where it lay (as `HELD`)."""


def said(found: Any) -> dict[str, tuple[str, str, str | None]]:
    return {r.id: (r.status, r.acceptance, r.notes) for r in found.matrix.rows}


def test_the_rows_are_what_they_were_with_what_was_recorded_later(repo: Path) -> None:
    clear_fold_cache()
    now = effective(repo)
    assert said(now) == AS_IT_WAS
    assert dict(now.revisions) == {"old-row": 1, "r1": 1, "r2": 0}
    assert not now.notices


def test_the_rows_stand_at_the_merge_of_the_directory_that_held_them(repo: Path) -> None:
    """The run merged on day 5, its rows' directory on day 9: they count from day 9."""
    layout = read(repo)
    view = merged_features(layout, repo)
    (own,) = [f for f in view.features if f.branch == "feat/x"]
    (rows,) = [f for f in layout.rows_merged(view).features if f.feature == own.feature]
    assert int(git(repo, "show", "-s", "--format=%ct", own.sha)) == T0 + 5 * DAY
    assert rows.rows_at is not None and rows.position > own.position
    assert int(git(repo, "show", "-s", "--format=%ct", rows.rows_at)) == T0 + 9 * DAY


def test_the_legacy_rows_and_what_was_added_to_them_are_two_parts(repo: Path) -> None:
    from fr.artifacts.clean_index import REPO_DIR
    from fr.artifacts.clean_layout import LEGACY_SINCE

    layout = read(repo)
    view = merged_features(layout, repo)
    (legacy,) = [f for f in layout.rows_merged(view).features if f.feature == REPO_DIR]
    sha, why = layout.frozen_commits([legacy], "acceptance-fragment")[REPO_DIR]
    assert sha is not None, why
    stood = yaml.safe_load(git(repo, "show", f"{sha}:{REPO_DIR}/legacy-acceptance.yaml"))
    assert [r["id"] for r in stood["rows"]] == ["old-row"] and not stood["amendments"]
    later = layout.recorded([legacy], "acceptance-fragment")[REPO_DIR]
    (text,) = later.texts.values()
    assert list(later.texts) == [f"{REPO_DIR}/{LEGACY_SINCE}"]
    assert [a["op"] for a in yaml.safe_load(text)["amendments"]] == ["retire"]
    assert yaml.safe_load(text)["rows"] == []
    assert [v.when for v in later.versions] == [T0 + 10 * DAY]


def changed(repo: Path, files: dict[str, str | None]) -> None:
    ref = "refs/remotes/origin/fr"
    old.commits(repo, ref, [(T0 + 40 * DAY, files)], parent=git(repo, "rev-parse", ref))
    unconverted.clear()
    clear_fold_cache()


RECORDS = pytest.mark.parametrize(
    "record", [None, f"- merged: {'a' * 40}\n"], ids=["none", "not here"]
)


def never(repo: Path, files: dict[str, str | None]) -> Path:
    """A product whose branch never held *files* as `old_branch` does."""
    other = repo.parent / "other"
    old.old_branch(other, files)
    publish(other)
    git(other, "checkout", "-q", "--detach", "main")
    return other


@RECORDS
def test_legacy_rows_with_no_merge_on_record_are_owed(repo: Path, record: str | None) -> None:
    repo = never(repo, {"features/moved__legacy/merged.yaml": record,
                        f"ledger/moved__legacy/{KIND_DIRS['acceptance-fragment']}/legacy.yaml":
                            None})  # fmt: skip
    folded = effective(repo)
    assert "old-row" in {r.id for r in folded.matrix.rows} and "old-row" in folded.contested
    assert any("repo/formerly.yaml" in n and "old-row" in n for n in folded.notices)


@RECORDS
def test_rows_apart_from_their_run_whose_merge_the_branch_does_not_say_are_owed(
    repo: Path, record: str | None
) -> None:
    """Their directory merged after the run's. With no record of it, or one that names a commit
    this clone does not have, the run's own merge is not taken for theirs."""
    folded = effective(never(repo, {f"{old.MOVED}/merged.yaml": record}))
    assert {"r1", "r2"} <= {r.id for r in folded.matrix.rows}
    assert {"r1", "r2"} <= folded.contested
    assert any("cannot be told" in n and "r1, r2" in n for n in folded.notices)


def test_the_versions_of_a_file_are_told_newest_first_and_when_it_is_gone(repo: Path) -> None:
    """Asked for features whose rows nobody can place."""
    from fr.artifacts.clean_index import REPO_DIR

    kind, name = "acceptance-fragment", "repo/legacy-acceptance.yaml"
    git(repo, "update-ref", "refs/remotes/origin/fr", git(repo, "rev-parse", convert.build(
        repo, git(repo, "rev-parse", "refs/remotes/origin/fr"), product=repo,
        default_branch="main").sha))  # fmt: skip
    (before,) = read(repo).versions([REPO_DIR], kind).values()
    changed(repo, {name: "later: 1\n"})
    changed(repo, {name: None})
    layout = read(repo)
    assert layout.versions([REPO_DIR], kind) == {
        REPO_DIR: {name: ["later: 1\n", *before[name]]}
    }  # fmt: skip
    assert len(before[name]) > 1  # the conversion's own commits are versions too
    assert "2026-12-nobody" not in layout.versions([REPO_DIR], "spec")


def test_a_checkout_whose_directory_became_two_features_is_not_told_it_has_none(
    repo: Path,
) -> None:
    from fr.settings import SettingsError

    top = "features/feat__nobody"
    changed(repo, {f"{top}/{FR}/specs/2026-12-03-{n}-design.md": f"# {n}\n" for n in "ab"})
    layout = read(repo)
    with pytest.raises(SettingsError, match="feat__nobody.*names no branch.*cannot be told"):
        unconverted._of_directory(layout, "feat__nobody")


def test_a_default_branch_nobody_can_read_is_no_list_of_unmerged_features(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.view import ViewUnreachable

    def cut(*a: object) -> None:
        raise ViewUnreachable("the pack is broken")

    read(repo)
    monkeypatch.setattr(refhistory.Ancestry, "read", cut)
    monkeypatch.setattr(merged, "_VIEWS", {})
    clear_fold_cache()
    with pytest.raises(AcceptanceError, match="cannot be told.*the pack is broken"):
        effective(repo)


def test_a_branch_that_cannot_be_read_is_an_acceptance_error_that_names_the_file(
    repo: Path,
) -> None:
    old.commits(repo, "refs/remotes/origin/fr",
                [(T0 + 40 * DAY, {"features/feat__x/surprise.bin": "?"})],
                parent=git(repo, "rev-parse", "refs/remotes/origin/fr"))  # fmt: skip
    clear_fold_cache()
    with pytest.raises(AcceptanceError, match=r"features/feat__x/surprise\.bin"):
        effective(repo)


def test_a_branch_with_two_specs_still_reads_the_rows_of_both(quiet: Product) -> None:
    """One old directory that the conversion takes apart: both parts are the branch's own,
    before the merge and after it."""
    quiet.feature("a", rows=[_row("one")])
    root = quiet.feature_root("a")
    first = root / KIND_DIRS["acceptance-fragment"] / "a.yaml"
    other = first.with_name("other.yaml")
    other.write_text(first.read_text().replace("feature: a\n", "feature: other\n")
                     .replace("id: one", "id: two"))  # fmt: skip
    (root / KIND_DIRS["spec"] / "other-design.md").write_text("# other\n")
    quiet.fr_commit("a")
    git(quiet.root, "checkout", "-q", "feat/a")
    layout = layout_for(quiet.root, read_only=True)
    assert layout.own == layout.own_parts[0] and layout.own.endswith("-a")
    clear_fold_cache()
    folded = effective(quiet.root)
    assert {r.id for r in folded.matrix.rows} == {"one", "two"}
    git(quiet.root, "checkout", "-q", quiet.home)
    quiet.merge("a")
    for branch in (quiet.home, "feat/a"):
        git(quiet.root, "checkout", "-q", branch)
        clear_fold_cache()
        assert {r.id for r in effective(quiet.root).matrix.rows} == {"one", "two"}, branch
    found = own_merged_fragments(quiet.root)
    assert found is not None and len(found[0]) == len(found[1]) == 2


def test_the_git_processes_of_a_fold_do_not_grow_with_the_features(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    def counted() -> tuple[int, int]:
        unconverted.clear()
        refhistory.clear()
        merged._VIEWS.clear()
        clear_fold_cache()
        real, calls = subprocess.run, []

        def run(argv: Any, *a: Any, **k: Any) -> Any:
            if isinstance(argv, list) and argv[:1] == ["git"]:
                calls.append(argv)
            return real(argv, *a, **k)

        with monkeypatch.context() as m:
            m.setattr(subprocess, "run", run)
            rows = effective(quiet.root).matrix.rows
        return len(calls), len(rows)

    def add(names: str) -> None:
        for name in names:
            quiet.feature(name, rows=[_row(f"row-{name}")])
            quiet.merge(name)

    add("ab")
    few = counted()
    add("cdefgh")
    many = counted()
    assert (few[1], many[1]) == (2, 8) and many[0] == few[0]


# --- what is gone, or recorded twice: the rows are the old layout's ----------------------------


def as_before(repo: Path, *suspected: str, **changed: tuple[str, str, str]) -> None:
    """The rows, each with all that was recorded for it, are those that fr 9.2.8 folded from
    the old layout, and only *suspected* are contested now."""
    clear_fold_cache()
    now = effective(repo)
    assert said(now) == AS_IT_WAS | changed and now.contested <= {*suspected}


ACC = KIND_DIRS["acceptance-fragment"]
GONE = {
    "the fragment": {f"{old.MOVED}/{ACC}/{SPEC}.yaml": None},
    "the legacy rows": {f"features/moved__legacy/{ACC}/legacy.yaml": None},
    "two ledgers for the legacy rows": {f"ledger/feat__x/{ACC}/legacy.yaml": old.rows(
        feature="legacy", changes=old.amendment("old-row", "reword", acceptance="other"))},
    "two ledgers for a feature's rows": {f"ledger/feat__x/{ACC}/{SPEC}.yaml": old.rows(
        feature=SPEC, changes=old.amendment("r2", "reword", acceptance="other"))},
}  # fmt: skip


FOLDED: dict[str, Any] = {
    "two ledgers for the legacy rows": {"suspected": ["old-row"]},
    "two ledgers for a feature's rows": {"r2": ("walk-owed", "other", "n")},
}


@pytest.mark.parametrize("case", GONE)
def test_the_rows_are_those_of_the_old_layout_when(repo: Path, case: str) -> None:
    changed(repo, GONE[case])
    was = dict(FOLDED.get(case, {}))
    as_before(repo, *was.pop("suspected", ()), **was)


def test_a_ledger_that_is_gone_leaves_a_suspicion(repo: Path) -> None:
    """With it went what it recorded of one row; nobody but a later amendment may take it back."""
    changed(repo, {f"ledger/moved__{SPEC}/{ACC}/{SPEC}.yaml": None})
    as_before(repo, "r1", r1=("walk-owed", "a r1", "n"))
    assert "r1" in effective(repo).contested


def test_a_feature_that_no_more_says_where_it_merged_keeps_its_rows(repo: Path) -> None:
    changed(repo, {f"{old.X}/HEADS": None, f"{old.X}/merged.yaml": None})
    as_before(repo, "r1", "r2")


# --- debt -----------------------------------------------------------------------------------


def test_the_debt_is_what_it_was(repo: Path) -> None:
    from datetime import UTC, datetime

    now = datetime(2027, 1, 20, tzinfo=UTC)
    clear_fold_cache()
    debt = compute(repo, forge=None, now=now, stale_days=DEFAULT_STALE_DAYS)
    assert [(r.id, r.status, r.notes) for r in debt.acceptance.rows] == [
        ("r1", "unwired", "seen"), ("r2", "walk-owed", "n")]  # fmt: skip
    assert debt.acceptance.available and not debt.acceptance.contested
    assert [(o.key, o.source, o.title) for o in debt.owed] == [("row:r2", "row", "a r2")]
    assert not debt.plans.archivable
    assert [p.name for p in debt.plans.stale] == ["2026-12-11-open"]  # as it was called
