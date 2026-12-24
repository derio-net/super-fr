"""What the clean layout does with a tree somebody else wrote, and with names that clash (spec
2026-12-12-fr-branch-layout R2, R4, R9, R10; phase 3 review p3-r1 to p3-r11).

Whoever can push to the placement branch writes `feature.yaml`, `repo/formerly.yaml` and every
path. One bad file is one named problem: it neither blinds the readers of the other features
nor reads as "there is no such feature", which would make fr start a second directory.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import clean_index, paths
from fr.artifacts.clean_layout import AmbiguousIdError, CleanLayout, clean_over
from fr.artifacts.clean_names import MAX_NAME, choose_name, name_of_branch
from fr.artifacts.feature_kind import (
    MAX_TEXT,
    FeatureFile,
    FeatureFileError,
    Formerly,
    parse_repo_formerly,
    problems_of,
    render_feature,
)
from fr.settings import SettingsError

from tests.unit.settings_repo import git

A = "a" * 40
F = "2026-12-x"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    out = tmp_path / "top"
    out.mkdir()
    return out


@pytest.fixture(autouse=True)
def _fresh() -> None:
    clean_index.clear()


def make(root: Path, month: str, name: str, text: str | None = None, **fields: object) -> Path:
    directory = root / "features" / month / name
    directory.mkdir(parents=True)
    data: dict[str, object] = {"fr_schema": 1, **fields}
    written = text if text is not None else render_feature(FeatureFile.model_validate(data))
    (directory / "feature.yaml").write_text(written)
    return directory


def merge(directory: Path) -> None:
    (directory / "after-merge").mkdir()
    (directory / "after-merge/merged.yaml").write_text(f"- {{merged: {A}}}\n")


def layout(root: Path, own: str | None = None, month: str = "2026-12") -> CleanLayout:
    return clean_over(root, paths.QUIET, own, month=lambda: month)


# --- a file no reader may choke on (p3-r1) ------------------------------------------------

HOSTILE = {
    "nested": "[" * 100_000,
    "a date that is none": "branch: 2026-13-45\n",
    "a tag with no value": "branch: !!bool x\n",
    "a timestamp tag": "branch: !!timestamp x\n",
    "too long": "# " + "x" * MAX_TEXT + "\nfr_schema: 1\n",
}


@pytest.mark.parametrize("text", HOSTILE.values(), ids=HOSTILE.keys())
def test_a_hostile_feature_yaml_is_one_problem_and_blinds_nobody(root: Path, text: str) -> None:
    parsed, problems = problems_of(text)
    assert parsed is None and problems
    make(root, "2026-12", "x", branch="feat/x")
    bad = make(root, "2026-12", "bad", text)
    lay = layout(root)
    assert lay.feature_of_branch("feat/x") == F
    assert list(lay.problems()) == ["2026-12-bad"]
    assert "features/2026-12/bad/feature.yaml" in lay.problems()["2026-12-bad"][0]
    kept = lay.bookkeeping("2026-12-bad")
    assert kept.branch_text is None and kept.base is None and kept.heads == []
    with pytest.raises(SettingsError, match="invalid file"):
        kept.claim("feat/bad", None)
    assert (bad / "feature.yaml").read_text() == text


def test_a_hostile_repo_formerly_is_refused_the_same_way(root: Path) -> None:
    for text in (HOSTILE["nested"], HOSTILE["a date that is none"]):
        with pytest.raises(FeatureFileError):
            parse_repo_formerly(text)
        formerly(root, text)
        assert "repo/formerly.yaml" in layout(root).problems()["repo"][0]


def test_an_oversized_file_is_not_read_from_a_commit_either(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    make(repo, "2026-12", "x", branch="feat/x")
    make(repo, "2026-12", "bad", HOSTILE["too long"])
    lay = pushed(repo)
    assert lay.feature_of_branch("feat/x") == F
    assert "2026-12-bad" in lay.problems()


# --- an invalid file is not "no such feature" (p3-r2) --------------------------------------


def test_a_branch_an_invalid_file_claims_is_refused_naming_it_not_given_a_second_directory(
    root: Path,
) -> None:
    make(root, "2026-12", "x", "fr_schema: 1\nbranch: feat/x\nbase: nothex\n")
    lay = layout(root)
    for ask in (lay.feature_of_branch, lay.feature_for_branch):
        with pytest.raises(SettingsError, match=r"features/2026-12/x/feature\.yaml"):
            ask("feat/x")
    assert lay.feature_of_branch("feat/y") is None  # nobody else's branch is in doubt
    assert lay.feature_of_branch("feat/x", fork="alice") is None


def test_a_file_that_cannot_be_read_at_all_puts_the_branch_of_its_name_in_doubt(
    root: Path,
) -> None:
    make(root, "2026-11", "x", "[")
    lay = layout(root)
    with pytest.raises(SettingsError, match=r"features/2026-11/x/feature\.yaml"):
        lay.feature_for_branch("feat/x")
    assert lay.feature_for_branch("feat/y") == "2026-12-y"


def test_a_valid_unmerged_feature_answers_whatever_an_invalid_one_claims(root: Path) -> None:
    make(root, "2026-11", "x", "fr_schema: 1\nbranch: feat/x\nbase: nothex\n")
    make(root, "2026-12", "x", branch="feat/x")
    assert layout(root).feature_of_branch("feat/x") == F


def test_an_invalid_merged_feature_stops_no_new_work_on_its_branch(root: Path) -> None:
    merge(make(root, "2026-11", "x", "fr_schema: 1\nbranch: feat/x\nbase: nothex\n"))
    lay = layout(root)
    assert lay.feature_for_branch("feat/x") == F
    with pytest.raises(SettingsError, match="2026-11/x"):
        lay.feature_of_branch("feat/x")


# --- what is held is never read through a link (p3-r3) ------------------------------------


@pytest.mark.parametrize(
    ("kind", "link"),
    [
        ("spec", "spec.md"),
        ("journal-plans", "plans/p/journal.md"),
        ("plan", "plans/p"),
        ("plan", "plans"),
        ("run", "runs/x/run.yaml"),
        ("run", "runs/x"),
        ("journal-debug", "debug/a.md"),
        ("journal-debug", "debug"),
        ("evidence", "evidence"),
        ("evidence", "evidence/a"),
        ("evidence", "evidence/in/a"),
    ],
)
def test_a_listing_meets_a_link_and_refuses_naming_it(
    root: Path, tmp_path: Path, kind: str, link: str
) -> None:
    here = make(root, "2026-12", "x", branch="feat/x")
    outside = tmp_path / "outside"
    outside.mkdir()
    for name in ("_meta.yaml", "run.yaml", "journal.md", "a.md"):
        (outside / name).write_text("secret\n")
    at = here / link
    at.parent.mkdir(parents=True, exist_ok=True)
    target = outside / "a.md" if at.suffix or kind == "evidence" and "/" in link else outside
    at.symlink_to(target, target_is_directory=target.is_dir())
    with pytest.raises(SettingsError, match="link"):
        layout(root).held(kind, feature=F)


@pytest.mark.parametrize("deep", [False, True], ids=["the folder", "the file"])
@pytest.mark.parametrize(
    ("folder", "file"),
    [
        ("plans/p", "journal.md"),
        ("runs/x", "run.yaml"),
        ("after-merge", "merged.yaml"),
        ("after-merge", "gate-passes.yaml"),
        ("after-merge", "acceptance.yaml"),
    ],
)
def test_no_write_target_is_given_through_a_link(
    root: Path, tmp_path: Path, folder: str, file: str, deep: bool
) -> None:
    """gh#2027: every writer asks the layout where a file goes."""
    here = make(root, "2026-12", "x", branch="feat/x")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / file).write_text("secret\n")
    at = here / folder / file if deep else here / folder
    at.parent.mkdir(parents=True, exist_ok=True)
    at.symlink_to(outside / file if deep else outside)
    lay = layout(root)
    ask = {
        "journal.md": lambda: lay.path("journal-plans", f"{F}--p"),
        "run.yaml": lambda: lay.path("run", F),
        "merged.yaml": lambda: lay.bookkeeping(F).add_head(A, merged=True),
        "gate-passes.yaml": lambda: lay.after_merge(F, "gate-passes"),
        "acceptance.yaml": lambda: lay.after_merge(F, "acceptance-fragment", F),
    }[file]
    with pytest.raises(SettingsError, match="link"):
        ask()
    assert (outside / file).read_text() == "secret\n"


def test_the_epics_are_not_listed_through_a_link(root: Path, tmp_path: Path) -> None:
    (tmp_path / "outside/e").mkdir(parents=True)
    (tmp_path / "outside/e/epic.md").write_text("x\n")
    (root / "epics").symlink_to(tmp_path / "outside", target_is_directory=True)
    with pytest.raises(SettingsError, match="link"):
        layout(root).held("epic")


# --- the old paths of what belongs to no feature (p3-r4) -----------------------------------

OLD = f"{paths.ARTIFACT_ROOT}/evidence/a.txt"


def formerly(root: Path, text: str) -> None:
    (root / "repo").mkdir(exist_ok=True)
    (root / "repo/formerly.yaml").write_text(text)


def test_an_old_repo_level_path_is_where_the_conversion_put_it(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    formerly(root, f"paths:\n  {OLD}: evidence/a.txt\n")
    assert layout(root, F).emitted(OLD) == root / "repo/evidence/a.txt"
    assert layout(root).emitted(OLD, feature=F) == root / "repo/evidence/a.txt"


def test_an_old_path_nobody_held_is_refused_not_placed_in_the_own_feature(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    with pytest.raises(SettingsError, match="evidence/a.txt"):
        layout(root, F).emitted(OLD)
    formerly(root, "surprise: 1\n")
    with pytest.raises(SettingsError, match=r"repo/formerly\.yaml"):
        layout(root, F).emitted(OLD)


def test_an_old_path_a_feature_and_the_repo_both_held_is_refused(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x", formerly=Formerly(paths={OLD: "evidence/a.txt"}))
    formerly(root, f"paths:\n  {OLD}: evidence/a.txt\n")
    with pytest.raises(AmbiguousIdError, match="repo"):
        layout(root).emitted(OLD)


def test_a_spec_journal_is_found_by_the_name_it_had_apart_from_its_spec(root: Path) -> None:
    """It had no date in its name, and its spec had (R9: every old id still resolves)."""
    top = f"{paths.ARTIFACT_ROOT}/implemented/journals/specs"
    kept = Formerly(
        spec="2026-12-02-x",
        paths={f"{paths.KIND_DIRS['journal-specs']}/x-talk.md": "spec-journal.md",
               f"{top}/x-older.md": "spec-journal.md"},
    )  # fmt: skip
    here = make(root, "2026-12", "x", branch="feat/x", formerly=kept)
    lay = layout(root)
    for name in ("x-talk", "x-older", "2026-12-02-x"):
        assert lay.path("journal-specs", name) == here / "spec-journal.md"
    assert lay.known_as("journal-specs", F) == {F, "2026-12-02-x", "x-talk", "x-older"}
    with pytest.raises(SettingsError, match="no feature holds"):
        lay.path("spec", "x-talk")
    make(root, "2026-12", "y", branch="feat/y", formerly=kept)
    with pytest.raises(AmbiguousIdError, match=r"2026-12-x, 2026-12-y"):
        layout(root).path("journal-specs", "x-talk")


def test_a_file_of_the_own_feature_is_still_named_from_its_directory(root: Path) -> None:
    here = make(root, "2026-12", "x", branch="feat/x")
    lay = layout(root, F)
    for rel in ("spec.md", "plans/p/01.yaml", "runs/x/records/a.yaml", "evidence/a", "debug/a.md"):
        assert lay.emitted(rel) == here / rel


# --- names that clash (p3-r5) --------------------------------------------------------------


def test_a_new_feature_does_not_take_the_id_of_a_run_a_conversion_named(root: Path) -> None:
    make(
        root, "2026-12", "a", branch="feat/a", formerly=Formerly(runs={"b": "2026-11-30-b"})
    )  # its run's id is 2026-12-b
    assert layout(root).feature_for_branch("feat/b") == "2026-12-b-2"


def test_two_names_that_differ_by_case_alone_are_one_name(root: Path) -> None:
    assert choose_name("feat/Foo", "2026-12", taken={"2026-12-foo"}, formerly=()) == "Foo-2"
    assert choose_name("feat/foo", "2026-12", taken=(), formerly={"2026-12-FOO"}) == "foo-2"


def test_a_name_stays_one_a_file_system_takes() -> None:
    name = name_of_branch("feat/" + "a" * 300)
    assert len(name) == MAX_NAME
    assert name_of_branch("feat/" + "a" * (MAX_NAME - 1) + "-b") == "a" * (MAX_NAME - 1)
    taken = {f"2026-12-{name}"}
    assert choose_name("feat/" + "a" * 300, "2026-12", taken=taken, formerly=()) == f"{name}-2"


def test_a_name_a_directory_or_a_link_holds_is_taken(root: Path, tmp_path: Path) -> None:
    (root / "features/2026-12/x").mkdir(parents=True)
    (root / "features/2026-12/y").symlink_to(tmp_path / "nowhere")
    lay = layout(root)
    assert lay.feature_for_branch("feat/x") == "2026-12-x-2"
    assert lay.feature_for_branch("feat/y") == "2026-12-y-2"


# --- the newest of two (p3-r6) -------------------------------------------------------------


def test_digits_of_the_branchs_own_name_are_no_clash_number(root: Path) -> None:
    for name in ("release-3", "release-3-2", "release-3-10"):
        merge(make(root, "2026-12", name, branch="feat/release-3"))
        assert layout(root).feature_of_branch("feat/release-3") == f"2026-12-{name}"


# --- run and debug names (p3-r7) -----------------------------------------------------------


@pytest.mark.parametrize("n", ["²", "٣", "0002", "02", "1", "0", "", "2x"])
def test_a_run_number_is_canonical(root: Path, n: str) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    with pytest.raises(SettingsError):
        layout(root).path("run", f"{F}--run-{n}")


@pytest.mark.parametrize(
    ("kind", "name"),
    [
        ("run", "2026-12-q/b"),
        ("run", "2026-12-..b"),
        ("usage", "2026-12-q/b"),
        ("journal-debug", f"{F}--a/b"),
        ("journal-debug", f"{F}--.a"),
        ("epic", "a/b"),
    ],
)
def test_a_name_that_is_not_one_segment_is_refused(root: Path, kind: str, name: str) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    with pytest.raises(SettingsError):
        layout(root, F).path(kind, name, feature=None if kind == "epic" else F)


# --- a checkout and its commit say the same (p3-r8, p3-r10) ---------------------------------


def repository(tmp_path: Path) -> Path:
    repo = tmp_path / "repo-wt"
    git(tmp_path, "init", "-q", "-b", "fr", str(repo))
    return repo


def pushed(repo: Path, *, commit: bool = True) -> CleanLayout:
    if commit:
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "x")
    return clean_over(repo, paths.QUIET, month=lambda: "2026-12", pushed=(repo, "refs/heads/fr"))


def said(lay: CleanLayout) -> dict[str, object]:
    index = lay.index
    return {
        "entries": {k: (e.file, e.merged, bool(e.problems)) for k, e in index.entries.items()},
        "linked": index.linked_out,
        "stray": sorted(index.stray),
        "repo": bool(index.repo_problems),
    }


def test_a_checkout_and_its_commit_are_judged_alike(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    make(repo, "2026-12", "x", branch="feat/x")
    make(repo, "2026-12", "bad", "fr_schema: 1\nbase: nothex\n")
    make(repo, "2026-12", "a--b")
    nothing = repo / "features/2026-12/only-links"
    nothing.mkdir()
    (nothing / "spec.md").symlink_to("../x/feature.yaml")
    for name in ("2026-10", "2026-13", "feat__old", "2026-12/away"):
        (repo / "features" / name).symlink_to("/elsewhere")
    (repo / "elsewhere").mkdir()
    (repo / "elsewhere/formerly.yaml").write_text("paths: {}\n")
    (repo / "repo").symlink_to("elsewhere", target_is_directory=True)
    lay = pushed(repo)
    sub = "features/2026-12/sub"
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{A},{sub}")
    git(repo, "commit", "-q", "-m", "a submodule")
    (repo / sub).mkdir()  # what a checkout of one leaves
    lay = pushed(repo, commit=False)
    assert said(lay) == said(layout(repo))
    assert set(lay.index.entries) == {F, "2026-12-bad"}
    assert set(lay.linked_out()) == {"2026-10", "2026-12-away"}
    assert lay.index.repo_problems


def test_a_linked_features_directory_is_named_from_a_commit_too(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    (repo / "features").symlink_to("/elsewhere")
    assert said(pushed(repo)) == said(layout(repo))


def _tree(repo: Path, rows: list[str]) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "mktree"],
        input="".join(f"{r}\n" for r in rows), capture_output=True, text=True, check=True,
    )  # fmt: skip
    return done.stdout.strip()


def test_a_path_no_copy_may_be_written_from_is_its_own_features_problem(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    make(repo, "2026-12", "x", branch="feat/x")
    make(repo, "2026-12", "bad", branch="feat/bad")
    pushed(repo)
    blob = git(repo, "rev-parse", "HEAD:features/2026-12/x/feature.yaml").strip()
    evil = _tree(repo, [f"100644 blob {blob}\tconfig"])
    mine = git(repo, "ls-tree", "HEAD:features/2026-12/bad").strip()
    bad = _tree(repo, [f"040000 tree {evil}\t.git", mine])
    good = git(repo, "rev-parse", "HEAD:features/2026-12/x").strip()
    month = _tree(repo, [f"040000 tree {bad}\tbad", f"040000 tree {good}\tx"])
    top = _tree(
        repo,
        [f"040000 tree {_tree(repo, [f'040000 tree {month}' + chr(9) + '2026-12'])}\tfeatures"],
    )  # noqa: E501
    sha = git(repo, "commit-tree", "-m", "evil", top).strip()
    git(repo, "update-ref", "refs/heads/fr", sha)
    lay = pushed(repo, commit=False)
    assert lay.feature_of_branch("feat/x") == F
    assert ".git" in lay.problems()["2026-12-bad"][0]
    with pytest.raises(SettingsError, match="2026-12/bad"):
        lay.feature_of_branch("feat/bad")
    entry = lay.index.entries["2026-12-bad"]
    assert list(lay.index.files_of(entry)) == ["feature.yaml"]


def test_only_the_last_commits_read_are_kept(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    make(repo, "2026-12", "x", branch="feat/x")
    for n in range(clean_index.KEPT + 3):
        (repo / "README.md").write_text(f"{n}\n")
        assert pushed(repo).feature_of_branch("feat/x") == F
    assert len(clean_index._CACHE) == clean_index.KEPT


# --- a fork's claim (p3-r9) ------------------------------------------------------------------


def test_a_forks_claim_is_found_again(root: Path) -> None:
    lay = layout(root)
    fid = lay.feature_for_branch("fix-x", fork="alice")
    lay.bookkeeping(fid).claim("fix-x", A, fork="alice")
    again = layout(root)
    assert again.feature_of_branch("fix-x", fork="alice") == fid
    assert again.feature_for_branch("fix-x", fork="alice") == fid
    assert again.feature_of_branch("fix-x") is None
    for other in (None, "bob"):
        with pytest.raises(SettingsError, match="alice"):
            again.bookkeeping(fid).claim("fix-x", A, fork=other)


# --- an old id is held or refused (p3-r11) ---------------------------------------------------


@pytest.mark.parametrize("kind", ["spec", "run", "journal-specs", "usage"])
def test_an_old_id_nobody_held_names_no_directory(root: Path, kind: str) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    with pytest.raises(SettingsError, match="2026-11-05-never"):
        layout(root).path(kind, "2026-11-05-never-design" if kind == "spec" else "2026-11-05-never")
    with pytest.raises(SettingsError, match="2026-11-05-never"):
        layout(root).record_dir("2026-11-05-never")


def test_a_new_feature_whose_name_starts_with_digits_works(root: Path) -> None:
    lay = layout(root, month="2026-11")
    fid = lay.feature_for_branch("feat/05-things")
    assert fid == "2026-11-05-things"
    lay.bookkeeping(fid).claim("feat/05-things", A)  # before its directory is there
    assert layout(root).path("spec", fid) == root / "features/2026-11/05-things/spec.md"
    assert layout(root, "2026-10-07-own").path("spec", "2026-10-07-own").parent.name == "07-own"


def test_the_design_suffix_of_a_spec_is_no_part_of_its_feature(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    make(root, "2026-12", "new-design", branch="feat/new-design")
    lay = layout(root)
    assert lay.path("spec", f"{F}-design") == root / "features/2026-12/x/spec.md"
    assert lay.path("spec", "2026-12-new-design").parent.name == "new-design"
