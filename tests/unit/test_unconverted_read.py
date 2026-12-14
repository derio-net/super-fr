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
from fr.artifacts.layout import (
    TodayLayout,
    first_name,
    is_one_file,
    layout_as_written,
    layout_for,
)
from fr.artifacts.paths import ARTIFACT_ROOT as FR
from fr.artifacts.paths import KIND_DIRS
from fr.debt.engine import DEFAULT_STALE_DAYS, compute, read_journals
from fr.placement import convert, merged, refhistory, stealth, unconverted
from fr.placement.merged import merged_features
from fr.settings import SettingsError

from tests.unit import old_branch as old
from tests.unit.epic_root_repos import placed
from tests.unit.old_branch import DAY, PLAN, RUN, SPEC, T0, git
from tests.unit.test_placement_merged import Product, _amend, _home, _row, quiet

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
        (["features/2026-12/s/feature.yaml"], unconverted.CLEAN),
        (["features/2026-12/s/feature.yaml", "ledger/feat__x/a"], unconverted.CLEAN),
        (["features/2026-12/s/spec.md"], unconverted.EMPTY),
        (["features/2026-12/OWNER"], unconverted.EMPTY),
        (["features/feat__x/OWNER"], unconverted.OLD),
        (["ledger/feat__x/gate-passes.yaml"], unconverted.OLD),
        (["epics/closed.yaml"], unconverted.OLD),
        ([f"epics/{FR}/epics/big.md"], unconverted.OLD),
        (["epics/big/epic.md"], unconverted.EMPTY),
        (["README.md", "repo/formerly.yaml"], unconverted.EMPTY),
        ([], unconverted.EMPTY),
    ],
)
def test_the_form_of_a_branch_is_judged_by_its_names(names: list[str], form: str) -> None:
    assert unconverted.form_of(names) == form


# --- what the checkout wrote and did not push -----------------------------------------------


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
    (quiet.wt / "note.md").write_text("later\n")
    once = unconverted._as_it_stands(quiet.wt)
    os.environ["GIT_COMMITTER_DATE"] = "1999999999 +0000"
    os.environ["GIT_AUTHOR_NAME"] = "nobody"
    try:
        assert unconverted._as_it_stands(quiet.wt) == once
    finally:
        del os.environ["GIT_AUTHOR_NAME"]
    assert "note.md" in git(quiet.wt, "ls-tree", "--name-only", once).splitlines()


def test_under_stealth_the_branch_is_read_below_its_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = placed("stealth", tmp_path)
    space = layout_for(fixture.root).space
    wt = stealth.tracking_root(space)
    assert space.feature is not None
    mine = space.root / "features" / space.feature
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


# --- the same answers as before -------------------------------------------------------------


def text_of(files: dict[str, dict[str, str]]) -> list[str]:
    return sorted(text for each in files.values() for text in each.values())


@pytest.mark.parametrize(
    "kind", ["spec", "plan", "run", "acceptance-fragment", "usage", "journal-specs"]
)
def test_every_feature_holds_what_it_held(repo: Path, kind: str) -> None:
    clean, today = read(repo), layout_as_written(repo)
    if kind == "acceptance-fragment":  # the legacy rows are no feature's
        old_files = {f: t for f, t in today.every(kind).items() if f != "moved__legacy"}
    else:
        old_files = today.every(kind)
    assert text_of(clean.every(kind)) == text_of(old_files) != []
    held = {h for h in today.holders(kind) if h[1] != "moved__legacy"}
    assert len(clean.holders(kind)) == len(held)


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


def statuses(root: Path, layout: object) -> dict[str, str]:
    return {r.id: r.status for r in effective(root, layout=layout).matrix.rows}  # type: ignore[arg-type]


def test_the_rows_are_what_they_were_with_what_was_recorded_later(repo: Path) -> None:
    clear_fold_cache()
    now = effective(repo)
    clear_fold_cache()
    before = effective(repo, layout=layout_as_written(repo))
    assert {r.id for r in now.matrix.rows} >= {"r1", "r2"}
    assert now.matrix.rows == before.matrix.rows
    assert dict(now.revisions) == dict(before.revisions)
    assert len(now.notices) == len(before.notices)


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


@pytest.mark.parametrize("record", [None, f"- merged: {'a' * 40}\n"], ids=["none", "not here"])
def test_legacy_rows_with_no_merge_on_record_are_owed(repo: Path, record: str | None) -> None:
    changed(repo, {"features/moved__legacy/merged.yaml": record,
                   f"ledger/moved__legacy/{KIND_DIRS['acceptance-fragment']}/legacy.yaml":
                       None})  # fmt: skip
    folded = effective(repo)
    assert "old-row" in {r.id for r in folded.matrix.rows} and "old-row" in folded.contested
    assert any("repo/formerly.yaml" in n and "old-row" in n for n in folded.notices)


@pytest.mark.parametrize("record", [None, f"- merged: {'a' * 40}\n"], ids=["none", "not here"])
def test_rows_apart_from_their_run_whose_merge_the_branch_does_not_say_are_owed(
    repo: Path, record: str | None
) -> None:
    """Their directory merged after the run's. With no record of it, or one that names a commit
    this clone does not have, the run's own merge is not taken for theirs."""
    changed(repo, {f"{old.MOVED}/merged.yaml": record})
    folded = effective(repo)
    assert {"r1", "r2"} <= {r.id for r in folded.matrix.rows}
    assert {"r1", "r2"} <= folded.contested
    assert any("cannot be told" in n and "r1, r2" in n for n in folded.notices)


def test_the_versions_of_a_file_are_told_newest_first_and_when_it_is_gone(repo: Path) -> None:
    """Asked for features whose rows nobody can place; today's layout has none of those."""
    from fr.artifacts.clean_index import REPO_DIR

    kind, name = "acceptance-fragment", "repo/legacy-acceptance.yaml"
    assert layout_as_written(repo).versions(["feat__x"], kind) == {}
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


# --- debt -----------------------------------------------------------------------------------


def test_the_debt_is_what_it_was(repo: Path) -> None:
    from datetime import UTC, datetime

    now = datetime(2027, 1, 20, tzinfo=UTC)
    today = layout_as_written(repo)
    clear_fold_cache()
    after = compute(repo, forge=None, now=now, stale_days=DEFAULT_STALE_DAYS)
    clear_fold_cache()
    before = compute(
        repo, forge=None, now=now, stale_days=DEFAULT_STALE_DAYS,
        layout=today, journals=read_journals(repo, layout=today),
    )  # fmt: skip
    assert after.acceptance == before.acceptance and after.owed == before.owed
    assert {p.name for p in after.plans.archivable} == {p.name for p in before.plans.archivable}
    assert {p.name for p in after.plans.stale} == {p.name for p in before.plans.stale}
