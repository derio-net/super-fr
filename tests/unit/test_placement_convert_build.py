"""The old quiet layout built as commits in the clean one (spec 2026-12-12-fr-branch-layout
R14-R16, section E). git is the oracle: what a path held at a time is asked of git on both
sides, never of the code under test."""

from __future__ import annotations

import os
import random
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest
import yaml
from fr.artifacts import view as view_module
from fr.artifacts.paths import ARTIFACT_ROOT as FR
from fr.journal.model import parse_journal
from fr.placement import refhistory
from fr.placement.convert import (
    ENGINE,
    IDENTITY,
    Built,
    _with_amendments,
    build,
    split_journal,
)
from fr.placement.join import JoinError
from fr.placement.pins import pins_of
from fr.placement.view import PlacementView
from fr.settings import SettingsError

from tests.unit.old_branch import (
    ACC,
    DAY,
    MERGES,
    MOVED,
    PLAN,
    RUN,
    SPEC,
    T0,
    X,
    amendment,
    commits,
    cursor,
    entry,
    git,
    journal,
    old_branch,
    product,
    rows,
)

NEW_X = "features/2026-12/x"
NEW_OPEN = "features/2026-12/open"


@pytest.fixture(autouse=True)
def _fresh() -> None:
    refhistory.clear()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return tmp_path / "repo"


@pytest.fixture
def built(repo: Path) -> tuple[Path, str, Built]:
    tip, _ = old_branch(repo)
    return repo, tip, build(repo, tip, default_branch="main")


def blobs(repo: Path, commit: str, below: str = ".") -> dict[str, str]:
    rows = git(repo, "ls-tree", "-r", commit, "--", below).splitlines()
    return {row.split("\t", 1)[1]: row.split()[2] for row in rows}


def text(repo: Path, commit: str, path: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "show", f"{commit}:{path}"], capture_output=True, check=True
    ).stdout.decode()


def at(repo: Path, tip: str, path: str, when: int) -> str:
    """git's own answer: the last commit of *path* at or before *when*."""
    return git(repo, "log", "-1", "--format=%H", f"--before={when}", tip, "--", path)


# --- the shape of the result ------------------------------------------------------------------


def test_one_merge_commit_the_old_tip_first_and_a_chain_from_nothing_second(
    built: tuple[Path, str, Built],
) -> None:
    repo, tip, made = built
    assert git(repo, "rev-list", "--parents", "-1", made.sha).split() == [made.sha, tip, made.chain]
    chain = git(repo, "rev-list", "--parents", made.chain).splitlines()
    assert all(len(row.split()) == 2 for row in chain[:-1]) and len(chain[-1].split()) == 1
    assert set(git(repo, "ls-tree", "--name-only", made.sha).split()) == {
        "README.md", "epics", "features", "repo"
    }  # fmt: skip
    assert git(repo, "fsck", "--strict", "--no-dangling") == ""


def test_nothing_but_objects_is_made(repo: Path) -> None:
    tip, _ = old_branch(repo)
    git(repo, "checkout", "-q", "main")

    def state() -> tuple[str, str, str, set[str]]:
        loose = {p.relative_to(repo).as_posix() for p in repo.rglob("*")
                 if "objects" not in p.parts and p.is_file()}  # fmt: skip
        return git(repo, "show-ref"), git(repo, "status", "--porcelain"), git(
            repo, "rev-parse", "HEAD"), loose  # fmt: skip

    before = state()
    build(repo, tip, default_branch="main")
    assert state() == before


def test_the_tree_holds_what_a_reader_expects(built: tuple[Path, str, Built]) -> None:
    repo, _, made = built
    assert sorted(blobs(repo, made.sha)) == sorted([
        "README.md", "epics/big/epic.md", "epics/big/journal.md", "repo/evidence/seen.md",
        "repo/formerly.yaml", "repo/legacy-acceptance.yaml",
        *(f"{NEW_X}/{p}" for p in (
            "feature.yaml", "spec.md", "spec-journal.md", "acceptance.yaml", "plans/p/_meta.yaml",
            "plans/p/01.yaml", "plans/p/journal.md", "runs/x/run.yaml", "runs/x/usage.yaml",
            "after-merge/merged.yaml", "after-merge/gate-passes.yaml", "after-merge/usage/x.yaml",
            "after-merge/plan-journal-p.md", "after-merge/acceptance.yaml",
        )),
        *(f"{NEW_OPEN}/{p}" for p in (
            "feature.yaml", "runs/open/run.yaml", "plans/open/_meta.yaml")),
    ])  # fmt: skip


# --- determinism ------------------------------------------------------------------------------


def test_the_same_tip_gives_the_same_commits_anywhere(
    built: tuple[Path, str, Built], tmp_path: Path
) -> None:
    """Again here, and in another process, another clone, time zone, language and identity."""
    repo, tip, made = built
    assert build(repo, tip, default_branch="main").sha == made.sha
    other = tmp_path / "elsewhere"
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    git(other, "fetch", "-q", str(repo), "refs/heads/*:refs/copied/*")
    git(other, "config", "user.name", "Somebody Else")
    git(other, "config", "i18n.commitEncoding", "ISO-8859-1")
    script = (
        "import sys; from pathlib import Path; from fr.placement.convert import build;"
        "print(build(Path(sys.argv[1]), sys.argv[2], default_branch='main').sha)"
    )
    env = {**os.environ, "TZ": "Asia/Tokyo", "LC_ALL": "C", "PYTHONHASHSEED": "7",
           "GIT_AUTHOR_DATE": "2001-01-01T00:00:00", "GIT_COMMITTER_NAME": "x"}  # fmt: skip
    done = subprocess.run([sys.executable, "-c", script, str(other), tip], env=env,
                          capture_output=True, text=True, check=True)  # fmt: skip
    assert done.stdout.strip() == made.sha


def test_every_commit_is_frs_own_and_dated_by_an_old_one(built: tuple[Path, str, Built]) -> None:
    repo, tip, made = built
    rows = git(repo, "log", "--format=%an <%ae>|%cn <%ce>|%ad|%cd|%ct", "--date=raw", made.chain)
    old = set(git(repo, "log", "--format=%ct", tip).split())
    for row in rows.splitlines():
        author, committer, authored, committed, when = row.split("|")
        assert author == committer == IDENTITY
        assert authored == committed == f"{when} +0000" and when in old


def test_two_builds_at_once_give_one_whole_answer(repo: Path) -> None:
    tip, _ = old_branch(repo)
    script = (
        "import sys; from pathlib import Path; from fr.placement.convert import build;"
        "print(build(Path(sys.argv[1]), sys.argv[2], default_branch='main').sha)"
    )
    argv = [sys.executable, "-c", script, str(repo), tip]
    running = [subprocess.Popen(argv, stdout=subprocess.PIPE, text=True) for _ in range(3)]
    said = {p.communicate(timeout=60)[0].strip() for p in running}
    assert len(said) == 1 and all(p.returncode == 0 for p in running)
    assert git(repo, "fsck", "--strict", "--no-dangling") == ""
    assert git(repo, "rev-parse", f"{said.pop()}^1") == tip


# --- R15: nothing is lost ---------------------------------------------------------------------


def test_every_old_file_arrives_with_its_bytes(built: tuple[Path, str, Built]) -> None:
    repo, tip, made = built
    new = set(blobs(repo, made.sha).values())
    missing = {path for path, blob in blobs(repo, tip).items() if blob not in new}
    grew = {f"{X}/{FR}/journals/plans/{PLAN}.md", f"ledger/feat__x/{FR}/journals/plans/{PLAN}.md",
            f"features/moved__legacy/{ACC}/features/legacy.yaml",
            f"ledger/moved__legacy/{ACC}/features/legacy.yaml"}  # fmt: skip
    books = {
        p for p in missing if p.rpartition("/")[2] in ("OWNER", "BASE", "HEADS", "merged.yaml")
    }
    assert missing - books == grew


def test_a_journal_that_grew_is_split_and_holds_the_old_entries_in_order(
    built: tuple[Path, str, Built],
) -> None:
    repo, tip, made = built
    old = [f"{X}/{FR}/journals/plans/{PLAN}.md", f"ledger/feat__x/{FR}/journals/plans/{PLAN}.md"]
    new = [f"{NEW_X}/plans/p/journal.md", f"{NEW_X}/after-merge/plan-journal-p.md"]
    was = [e for p in old for e in parse_journal(text(repo, tip, p))]
    now = [e for p in new for e in parse_journal(text(repo, made.sha, p))]
    assert was == now and [e.id for e in now] == ["a", "b", "c", "d"]
    assert [e.id for e in parse_journal(text(repo, made.sha, new[0]))] == ["a", "b"]


def test_an_amendment_made_to_the_legacy_rows_later_is_added_to_them(
    built: tuple[Path, str, Built],
) -> None:
    repo, _, made = built
    data = yaml.safe_load(text(repo, made.sha, "repo/legacy-acceptance.yaml"))
    assert [r["id"] for r in data["rows"]] == ["old-row"]
    assert [(a["row"], a["op"]) for a in data["amendments"]] == [("old-row", "retire")]
    # and it is placed by the date of the fr commit that added it
    first = at(repo, made.sha, "repo/legacy-acceptance.yaml", T0 + 9 * DAY)
    assert yaml.safe_load(text(repo, first, "repo/legacy-acceptance.yaml"))["amendments"] == []


@pytest.mark.parametrize(
    ("later", "expected"),
    [
        (journal("j", "a", "b", "c"), ["c"]),
        (journal("j", "a", "c", "b"), None),  # an entry put between two others
        (journal("j", "a"), None),  # one went
        (journal("j", "a", "b").replace("Why a", "Why not a") + entry("c"), None),
        (journal("j", "a", "b"), None),
    ],
)
def test_a_journal_is_split_only_where_it_grew(later: str, expected: list[str] | None) -> None:
    found = split_journal(journal("j", "a", "b").encode(), later.encode())
    ids = None if found is None else [e.id for e in parse_journal(found.decode())]
    assert ids == expected


def test_a_journal_that_was_rewritten_after_the_merge_is_kept_whole_beside_it(repo: Path) -> None:
    was = f"{X}/{FR}/journals/plans/{PLAN}.md"
    rewritten = journal(PLAN, "a", "b", "c").replace("Why a", "Why not a")
    tip = later(repo, {was: rewritten})
    made = build(repo, tip, default_branch="main").sha
    assert text(repo, made, f"{NEW_X}/after-merge/late/plans/p/journal.md") == rewritten
    found = parse_journal(text(repo, made, f"{NEW_X}/after-merge/plan-journal-p.md"))
    assert [e.id for e in found] == ["c", "d"]


AMENDED = "schema_version: 2\nrows: []\namendments:\n"


@pytest.mark.parametrize(
    "added",
    [
        "amendments:\n- {row: a}\n- row: b\nrepo: o/p\n",
        "repo: o/p\namendments: [{row: a}, {row: b}]\n",
        "repo: o/p\namendments:\n# why\n    - row: a\n    - row: b\n",
    ],
)
@pytest.mark.parametrize(
    "rows", ["rows: [{id: x}]\namendments: []\n", "rows: []\n", AMENDED + "- row: z\n",
             "amendments:\n- row: z\nrows: []\n", "{rows: [], amendments: [{row: z}]}\n"]
)  # fmt: skip
def test_amendments_are_added_whatever_the_two_files_look_like(rows: str, added: str) -> None:
    base = yaml.safe_load(rows)
    made = yaml.safe_load(_with_amendments(rows.encode(), added.encode(), "x"))
    assert made == {**base, "amendments": [*(base.get("amendments") or []),
                                           {"row": "a"}, {"row": "b"}]}  # fmt: skip
    assert _with_amendments(rows.encode(), b"rows: []\namendments: []\n", "x") == rows.encode()


@pytest.mark.parametrize("bad", ["[", "a: &a [*a]", "amendments: 1", "x", "a: 2026-13-45"])
def test_amendments_that_cannot_be_read_are_refused_by_name(repo: Path, bad: str) -> None:
    tip, _ = old_branch(repo)
    name = f"ledger/moved__legacy/{ACC}/features/legacy.yaml"
    tip = commits(repo, "refs/heads/fr", [(T0 + 20 * DAY, {name: bad})], parent=tip)
    with pytest.raises(SettingsError, match="ledger/moved__legacy.*legacy.yaml"):
        build(repo, tip, default_branch="main")


def test_legacy_rows_that_cannot_be_read_are_the_ones_named(repo: Path) -> None:
    own, added = (
        f"{top}/moved__legacy/{ACC}/features/legacy.yaml" for top in ("features", "ledger")
    )
    tip = later(repo, {added: "x: ["}, {added: rows(feature="legacy")})
    build(repo, tip, default_branch="main")  # written again since
    tip = commits(repo, "refs/heads/fr", [(T0 + 30 * DAY, {own: "x: ["})], parent=tip)
    with pytest.raises(JoinError, match=f"'{own}'"):
        build(repo, tip, default_branch="main")


def test_bytes_that_are_no_text_arrive_as_they_were(repo: Path) -> None:
    odd = "caf\udce9 \udcff\r\n"
    tip, _ = old_branch(repo)
    path = f"features/feat__open/{FR}/plans/2026-12-11-open/note.md"
    tip = commits(repo, "refs/heads/fr", [(T0 + 20 * DAY, {path: odd})], parent=tip)
    made = build(repo, tip, default_branch="main")
    new = blobs(repo, made.sha)[f"{NEW_OPEN}/plans/open/note.md"]
    assert new == blobs(repo, tip)[path]


# --- R16: what was where, and when ------------------------------------------------------------


def test_each_feature_freezes_at_the_content_it_froze_at(built: tuple[Path, str, Built]) -> None:
    repo, tip, made = built
    for old_dir, when, pairs in (
        (X, MERGES["feat/x"], {
            f"{FR}/runs/{RUN}.yaml": "runs/x/run.yaml",
            f"{FR}/usage/{RUN}.yaml": "runs/x/usage.yaml",
            f"{FR}/plans/{PLAN}/01.yaml": "plans/p/01.yaml",
            f"{FR}/journals/plans/{PLAN}.md": "plans/p/journal.md"}),
        (MOVED, MERGES[f"moved/{SPEC}"], {
            f"{FR}/specs/{SPEC}-design.md": "spec.md",
            f"{ACC}/features/{SPEC}.yaml": "acceptance.yaml"}),
    ):  # fmt: skip
        was = at(repo, tip, old_dir, when)
        now = at(repo, made.sha, NEW_X, when)
        for old, new in pairs.items():
            assert text(repo, was, f"{old_dir}/{old}") == text(repo, now, f"{NEW_X}/{new}"), old
    # at the run's own merge nothing that came later is there
    now = at(repo, made.sha, NEW_X, MERGES["feat/x"])
    assert not [p for p in blobs(repo, now, NEW_X) if "after-merge" in p]


def test_the_rows_freeze_where_their_old_directory_did(built: tuple[Path, str, Built]) -> None:
    """The spec's directory froze on day 3, before either merge: its rows have that date."""
    repo, _, made = built
    when = git(repo, "log", "--format=%ct", made.sha, "--", f"{NEW_X}/acceptance.yaml")
    assert when.split() == [str(T0 + 3 * DAY)]
    kept = yaml.safe_load(text(repo, made.sha, f"{NEW_X}/feature.yaml"))["formerly"]
    assert kept["acceptance_merged"] == git(repo, "log", "-1", "--format=%H",
                                            f"--grep=moved/{SPEC}", "--merges", "main")  # fmt: skip


def test_an_open_feature_keeps_every_version_with_its_date(built: tuple[Path, str, Built]) -> None:
    repo, tip, made = built
    old, new = f"features/feat__open/{FR}/plans/2026-12-11-open/_meta.yaml", "plans/open/_meta.yaml"
    for when in range(T0 + 11 * DAY, T0 + 14 * DAY, DAY):
        was, now = at(repo, tip, old, when), at(repo, made.sha, f"{NEW_OPEN}/{new}", when)
        assert text(repo, was, old) == text(repo, now, f"{NEW_OPEN}/{new}")


def test_along_first_parents_the_branch_was_never_half_converted(
    built: tuple[Path, str, Built],
) -> None:
    repo, tip, made = built
    tip_at = int(git(repo, "log", "-1", "--format=%ct", tip))
    for when in (T0, T0 + 4 * DAY, tip_at):
        found = git(repo, "rev-list", "--first-parent", "-1", f"--before={when}", made.sha)
        assert found == git(repo, "rev-list", "--first-parent", "-1", f"--before={when}", tip)
    assert git(repo, "rev-list", "--first-parent", "-1", f"--before={tip_at + 1}", made.sha) == (
        made.sha
    )


def test_every_version_of_a_fragment_is_still_found(built: tuple[Path, str, Built]) -> None:
    repo, tip, made = built
    names = git(repo, "log", "--format=commit %H", "--name-only", tip, "--", "features")
    before, commit = set(), ""
    for line in names.splitlines():
        if line.startswith("commit "):
            commit = line.removeprefix("commit ")
        elif "/acceptance/features/" in line:
            before.add(text(repo, commit, line))
    git(repo, "update-ref", "refs/remotes/origin/fr", made.sha)
    view = PlacementView("quiet", repo, "refs/remotes/origin/fr", "", repo)
    assert len(before) == 2 and before <= {v.text for v in view.fragment_versions()}


# --- a tracking branch ------------------------------------------------------------------------


def test_one_target_of_a_tracking_branch_is_converted_and_the_rest_is_as_it_was(
    repo: Path, tmp_path: Path
) -> None:
    tip, _ = old_branch(repo)
    tracking = tmp_path / "tracking"
    subprocess.run(["git", "init", "-q", "-b", "main", str(tracking)], check=True)
    one = f"features/feat__a/{FR}/runs/2026-12-01-feat-a.yaml"
    top = commits(
        tracking, "refs/heads/track",
        [(T0, {f"mine/{one}": "branch: feat/a\n", f"other/{one}": "branch: feat/a\n",
               "mine/features/feat__a/OWNER": "feat/a\n",
               "other/features/feat__a/OWNER": "feat/a\n",
               "mine/settings.yaml": "placement: stealth\n"})],
    )  # fmt: skip
    made = build(tracking, top, base="mine", product=repo)
    found = blobs(tracking, made.sha)
    assert sorted(p for p in found if p.startswith("mine/")) == [
        "mine/features/2026-12/a/feature.yaml", "mine/features/2026-12/a/runs/a/run.yaml",
        "mine/repo/formerly.yaml", "mine/repo/settings.yaml",
    ]  # fmt: skip
    assert {p: b for p, b in found.items() if p.startswith("other/")} == blobs(
        tracking, top, "other"
    )


# --- input from whoever can push --------------------------------------------------------------


def _with(repo: Path, mode: str, path: str, what: str) -> str:
    """The old branch, with an entry of *mode* at *path* on top."""
    tip, _ = old_branch(repo)
    body = f"data {len(what)}\n{what}\n" if mode != "160000" else ""
    ref = "inline" if body else what
    script = (
        f"commit refs/heads/fr\ncommitter x <x@example.com> {T0 + 30 * DAY} +0000\ndata 1\nm\n"
        f'from {tip}\nM {mode} {ref} "{path}"\n{body}'
    )
    git(repo, "fast-import", "--quiet", stdin=script.encode())
    return git(repo, "rev-parse", "refs/heads/fr")


@pytest.mark.parametrize(
    "path",
    [f"features/feat__open/{FR}/specs/2026-12-11-l-design.md", "features/feat__linked",
     "features/feat__open/OWNER", "ledger", "README.md"],
)  # fmt: skip
@pytest.mark.parametrize(
    ("mode", "what"), [("120000", "../../../etc/passwd"), ("160000", "a" * 40)]
)
def test_a_link_or_another_repositorys_commit_is_refused_by_name(
    repo: Path, path: str, mode: str, what: str
) -> None:
    tip = _with(repo, mode, path, what)
    with pytest.raises(SettingsError, match=f"{path.rpartition('/')[2]}.*(link|no file)"):
        build(repo, tip, default_branch="main")


def test_a_program_stays_one(repo: Path) -> None:
    tip = _with(repo, "100755", f"features/feat__open/{FR}/plans/2026-12-11-open/run.sh", "x")
    made = build(repo, tip, default_branch="main")
    assert git(repo, "ls-tree", made.sha, "--", f"{NEW_OPEN}/plans/open/run.sh").startswith(
        "100755"
    )


@pytest.mark.parametrize("name", [f"features/feat__open/{FR}/plans/2026-12-11-open/a\\nb.md",
                                  f"features/feat__open/{FR}/plans/2026-12-11-open/a\\\\b.md",
                                  f"features/feat__open/{FR}/plans/x/a\\033b.md"])  # fmt: skip
def test_a_name_that_is_no_plain_text_is_refused(repo: Path, name: str) -> None:
    tip = _with(repo, "100644", name, "x")
    with pytest.raises(SettingsError, match="not plain text|cannot be trusted"):
        build(repo, tip, default_branch="main")


def test_a_refused_build_makes_no_object(repo: Path) -> None:
    tip, _ = old_branch(repo)
    tip = commits(
        repo, "refs/heads/fr", [(T0 + 20 * DAY, {"odd/file": "x", "odder": "y"})], parent=tip
    )
    before = git(repo, "count-objects", "-v")
    with pytest.raises(SettingsError, match=r"odd/file.*odder"):
        build(repo, tip, default_branch="main")
    assert git(repo, "count-objects", "-v") == before


def test_merge_records_that_are_none_leave_the_feature_open(repo: Path) -> None:
    tip, _ = old_branch(repo, {f"{X}/merged.yaml": "- merged: --all\n"})
    made = build(repo, tip, default_branch="main")
    found = blobs(repo, made.sha, NEW_X)
    assert f"{NEW_X}/after-merge/usage/x.yaml" not in found  # every version is in place
    assert text(repo, made.sha, f"{NEW_X}/runs/x/usage.yaml") == "usd: 2\n"
    was, now = (at(repo, c, p, MERGES["feat/x"]) for c, p in ((tip, X), (made.sha, NEW_X)))
    assert text(repo, was, f"{X}/{FR}/usage/{RUN}.yaml") == text(
        repo, now, f"{NEW_X}/runs/x/usage.yaml"
    )


def test_a_merge_this_clone_does_not_hold_is_told(repo: Path) -> None:
    gone = "d" * 40
    tip, _ = old_branch(repo, {f"{X}/merged.yaml": f"- merged: {gone}\n"})
    assert build(repo, tip, default_branch="main").needs == (gone,)


# --- cost -------------------------------------------------------------------------------------


def test_the_processes_do_not_grow_with_what_the_branch_holds(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tip, _ = old_branch(repo)
    ran: list[list[str]] = []
    real = view_module.subprocess.run

    def run(argv: list[str], **kwargs: object) -> object:
        ran.append(argv)
        return real(argv, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(view_module.subprocess, "run", run)
    build(repo, tip, default_branch="main")
    few = len(ran)
    more = {
        f"features/fix__n{n}/{FR}/plans/2026-12-11-n{n}/{f}": f"n: {n}\n"
        for n in range(60) for f in ("_meta.yaml", "01.yaml", "02.yaml")
    }  # fmt: skip
    more |= {f"features/fix__n{n}/OWNER": f"fix/n{n}\n" for n in range(60)}
    tip = commits(repo, "refs/heads/fr", [(T0 + 20 * DAY, more)], parent=tip)
    ran.clear()
    made = build(repo, tip, default_branch="main")
    assert len(made.joined.features) > 60
    assert len([a for a in ran if "index-pack" in a]) == 1
    assert len(ran) <= few + 1


# --- what a file names is what it named when its feature merged ---------------------------------


def test_a_cursor_rewritten_after_the_merge_joins_no_other_spec(repo: Path) -> None:
    """The frozen version takes the file's place, so it is the one that says what was built."""
    tip, _ = old_branch(repo)
    other = "2026-12-04-other"
    tip = commits(repo, "refs/heads/fr", [
        (T0 + 30 * DAY, {f"features/moved__{other}/OWNER": f"moved/{other}\n",
                         f"features/moved__{other}/{FR}/specs/{other}-design.md": "# other\n",
                         f"{X}/{FR}/runs/{RUN}.yaml":
                             cursor("feat/x", spec=f"{FR}/specs/{other}-design.md")}),
    ], parent=tip)  # fmt: skip
    made = build(repo, tip, default_branch="main")
    assert text(repo, made.sha, f"{NEW_X}/spec.md") == "# the spec\n"
    assert text(repo, made.sha, "features/2026-12/other/spec.md") == "# other\n"


# --- the clock of whoever commits ---------------------------------------------------------------

OPEN = "features/feat__o"
O_PLAN = f"{OPEN}/{FR}/plans/2026-12-11-o"


def opened(**files: str) -> dict[str, str | None]:
    return {f"{OPEN}/OWNER": "feat/o\n",
            f"{OPEN}/{FR}/runs/2026-12-11-feat-o.yaml": cursor("feat/o"),
            f"{O_PLAN}/_meta.yaml": "spec: null\n",
            **{f"{O_PLAN}/{name}.yaml": text for name, text in files.items()}}  # fmt: skip


def test_a_second_version_dated_before_the_first_is_the_one_that_stays(repo: Path) -> None:
    product(repo, {})
    tip = commits(repo, "refs/heads/fr", [
        (T0 + 20, opened(one="draft\n")),
        (T0 + 10, {f"{O_PLAN}/one.yaml": "done\n", f"{O_PLAN}/two.yaml": "two\n"})])  # fmt: skip
    made = build(repo, tip, default_branch="main")
    assert text(repo, made.sha, "features/2026-12/o/plans/o/one.yaml") == "done\n"
    when = git(repo, "log", "--format=%ct", made.sha, "--", "features/2026-12/o/plans/o/one.yaml")
    assert when.split() == [str(T0 + 10), str(T0 + 20)]  # each with the date it had


LEDGER = f"ledger/feat__x/{ACC}/features"


def grown(ids: Sequence[str], feature: str) -> str:
    return rows(feature=feature, changes="".join(amendment(i, "retire", notes="n") for i in ids))


@pytest.mark.parametrize("seed", range(6))
def test_whatever_the_dates_say_the_tip_holds_what_the_tip_held(repo: Path, seed: int) -> None:
    facts = product(repo, MERGES)
    base, head, merge = facts["feat/x"]
    pick = random.Random(seed)
    steps: list[dict[str, str | None]] = [
        {**opened(one="0\n"), f"{OPEN}/HEADS": f"{base}\n",
         f"features/moved__legacy/{ACC}/features/legacy.yaml": rows("z", feature="legacy")},
        {f"{O_PLAN}/one.yaml": "1\n", f"{OPEN}/HEADS": f"{base}\n{head}\n",
         f"{LEDGER}/legacy.yaml": grown("a", "legacy")},
        {f"{O_PLAN}/one.yaml": "2\n", f"{O_PLAN}/two.yaml": "0\n",
         f"{OPEN}/merged.yaml": f"- merged: {merge}\n",
         f"ledger/feat__o/{FR}/journals/plans/2026-12-11-o.md": journal("o", "e1")},
        {f"{O_PLAN}/two.yaml": "1\n", f"{LEDGER}/legacy.yaml": grown("ab", "legacy"),
         f"{OPEN}/merged.yaml": f"- merged: {merge}\n- merged: {merge}\n  pr: 7\n",
         f"ledger/feat__o/{FR}/journals/plans/2026-12-11-o.md": journal("o", "e1", "e2")},
    ]  # fmt: skip
    dates = [T0 + pick.randrange(8) * DAY for _ in steps]
    tip = commits(repo, "refs/heads/fr", list(zip(dates, steps, strict=True)))
    made = build(repo, tip, default_branch="main").sha
    new = "features/2026-12/o"
    places = sorted(blobs(repo, made, new), key=lambda p: "/late/" in p)
    kept = {p.rsplit("/", 1)[1]: text(repo, made, p) for p in places if "/plans/" in p}
    for name in ("one.yaml", "two.yaml"):  # below `late/` when it is later than the merge
        assert kept[name] == text(repo, tip, f"{O_PLAN}/{name}"), dates
    assert text(repo, made, f"{new}/after-merge/merged.yaml") == text(
        repo, tip, f"{OPEN}/merged.yaml")  # fmt: skip
    assert yaml.safe_load(text(repo, made, f"{new}/feature.yaml"))["heads"] == [base, head]
    assert [e.id for e in parse_journal(text(repo, made, f"{new}/after-merge/plan-journal-o.md"))
            ] == ["e1", "e2"]  # fmt: skip
    legacy = yaml.safe_load(text(repo, made, "repo/legacy-acceptance.yaml"))
    assert [a["row"] for a in legacy["amendments"]] == ["a", "b"]


# --- what several ledgers recorded for one place -------------------------------------------------


def later(repo: Path, *files: dict[str, str | None]) -> str:
    """The old branch with one commit for each of *files*, a day apart."""
    tip, _ = old_branch(repo)
    return commits(repo, "refs/heads/fr",
                   [(T0 + (20 + n) * DAY, f) for n, f in enumerate(files)], parent=tip)  # fmt: skip


def words(*pairs: tuple[str, str]) -> str:
    return "".join(amendment(row, "reword", acceptance=said) for row, said in pairs)


def test_the_legacy_rows_have_what_every_ledger_recorded_in_the_order_it_came(repo: Path) -> None:
    other = f"{LEDGER}/legacy.yaml"
    tip = later(
        repo,
        {other: rows(feature="legacy", changes=words(("old-row", "one")))},
        {f"ledger/moved__legacy/{ACC}/features/legacy.yaml": rows(
            feature="legacy", changes=amendment("old-row", "retire", notes="gone")
            + words(("old-row", "two")))},
        {other: rows(feature="legacy", changes=words(("old-row", "one"), ("old-row", "three")))},
    )  # fmt: skip
    made = build(repo, tip, default_branch="main")
    each = [yaml.safe_load(text(repo, sha, "repo/legacy-acceptance.yaml")) for sha in git(
        repo, "log", "--reverse", "--format=%H", made.sha, "--", "repo/legacy-acceptance.yaml"
    ).split()]  # fmt: skip
    said = [[a.get("acceptance", a["op"]) for a in e["amendments"]] for e in each]
    assert said == [[], ["retire"], ["retire", "one"], ["retire", "one", "two"],
                    ["retire", "one", "two", "three"]]  # fmt: skip
    assert all([r["id"] for r in e["rows"]] == ["old-row"] for e in each)


def test_the_rows_of_a_feature_have_what_every_ledger_recorded(repo: Path) -> None:
    name = f"{ACC}/features/{SPEC}.yaml"
    mine, moved = f"ledger/feat__x/{name}", f"ledger/moved__{SPEC}/{name}"
    both = words(("r2", "one"), ("r1", "two"))
    tip = later(repo, {mine: rows(feature=SPEC, changes=words(("r2", "one")))},
                {moved: None}, {mine: "x: ["},
                {mine: rows(feature=SPEC, changes=both)})  # fmt: skip
    made = build(repo, tip, default_branch="main").sha
    place = f"{NEW_X}/after-merge/acceptance.yaml"
    assert [(a["row"], a["op"]) for a in yaml.safe_load(text(repo, made, place))["amendments"]] == [
        ("r2", "reword"), ("r1", "reword")]  # fmt: skip
    before = at(repo, made, place, T0 + 20 * DAY)
    assert [a["op"] for a in yaml.safe_load(text(repo, before, place))["amendments"]] == [
        "set-status", "reword"]  # fmt: skip
    tip = later(repo, {mine: rows(feature="another", changes=words(("r2", "one")))})
    with pytest.raises(JoinError, match="ledger/.*ledger/.*differ in more than"):
        build(repo, tip, default_branch="main")


def test_the_parts_of_a_journal_are_in_the_order_they_were_begun(repo: Path) -> None:
    def part(*ids: str) -> str:
        return journal(SPEC, *ids, scope="spec")

    name = f"{FR}/journals/specs/{SPEC}.md"
    late, early = f"ledger/feat__x/{name}", f"ledger/moved__{SPEC}/{name}"
    tip = later(repo, {early: part("m1")}, {late: part("x1")}, {early: part("m1", "m2")})
    made = build(repo, tip, default_branch="main")
    found = parse_journal(text(repo, made.sha, f"{NEW_X}/after-merge/spec-journal.md"))
    assert [e.id for e in found] == ["m1", "m2", "x1"]


# --- what went -----------------------------------------------------------------------------------


def test_what_a_merged_feature_froze_and_the_tip_lacks_is_brought_back(repo: Path) -> None:
    gone = {
        f"{MOVED}/{ACC}/features/{SPEC}.yaml": f"{NEW_X}/acceptance.yaml",
        f"{MOVED}/{FR}/specs/{SPEC}-design.md": f"{NEW_X}/spec.md",
        f"{MOVED}/{FR}/journals/specs/{SPEC}.md": f"{NEW_X}/spec-journal.md",
        f"{X}/{FR}/runs/{RUN}.yaml": f"{NEW_X}/runs/x/run.yaml",
        f"{X}/{FR}/plans/{PLAN}/01.yaml": f"{NEW_X}/plans/p/01.yaml",
    }
    tip = later(repo, dict.fromkeys(gone))
    made = build(repo, tip, default_branch="main").sha
    for path, new in gone.items():
        assert text(repo, made, new) == text(repo, f"{tip}~1", path)
    assert build(repo, tip, default_branch="main").joined.late() == []


def test_a_file_a_merged_feature_moved_elsewhere_is_not_there_twice(repo: Path) -> None:
    one = f"{FR}/plans/{PLAN}/01.yaml"
    tip = later(repo, {f"{X}/{one}": None, f"{MOVED}/{one}": "moved\n"})
    made = build(repo, tip, default_branch="main").sha
    held = [p for p in blobs(repo, made) if p.endswith("/01.yaml")]
    assert len(held) == 2 and {text(repo, made, p) for p in held} == {"done\n", "moved\n"}


def test_the_legacy_rows_stay_when_their_file_goes(repo: Path) -> None:
    tip = later(repo, {f"features/moved__legacy/{ACC}/features/legacy.yaml": None})
    made = build(repo, tip, default_branch="main").sha
    data = yaml.safe_load(text(repo, made, "repo/legacy-acceptance.yaml"))
    assert [r["id"] for r in data["rows"]] == ["old-row"] and len(data["amendments"]) == 1


def test_rows_taken_away_before_any_merge_went_then(repo: Path) -> None:
    """The branch dropped them itself; but who reads its history finds when."""
    path, when = f"{OPEN}/{ACC}/features/2026-12-11-o.yaml", T0 + DAY
    product(repo, {})
    tip = commits(repo, "refs/heads/fr", [
        (T0, {**opened(), path: rows("r", feature="2026-12-11-o")}),
        (when, {path: None})])  # fmt: skip
    made = build(repo, tip, default_branch="main").sha
    new = "features/2026-12/o/acceptance.yaml"
    assert new not in blobs(repo, made)
    assert new in blobs(repo, at(repo, made, "features", when - 1))


def test_rows_moved_to_another_directory_are_not_the_history_of_the_one_they_left(
    repo: Path,
) -> None:
    name, other = "2026-12-11-z", "features/moved__z"
    frag = f"{ACC}/features/{name}.yaml"
    held = rows("r", feature=name)
    product(repo, {})
    tip = commits(repo, "refs/heads/fr", [
        (T0, {**opened(), f"{OPEN}/{frag}": held}),
        (T0 + DAY, {f"{OPEN}/{frag}": None, f"{other}/{frag}": held,
                    f"{other}/{FR}/specs/{name}-design.md": "# z\n"})])  # fmt: skip
    made = build(repo, tip, default_branch="main").sha
    ever = git(repo, "log", "--full-history", "--format=", "--name-only", f"{made}^2").split()
    assert {p for p in ever if p.endswith("acceptance.yaml")} == {
        "features/2026-12/z/acceptance.yaml"}  # fmt: skip


def test_rows_a_branch_dropped_before_it_merged_did_not_merge(repo: Path) -> None:
    merge = product(repo, MERGES)["feat/x"][2]
    path = f"{OPEN}/{ACC}/features/2026-12-11-o.yaml"
    tip = commits(repo, "refs/heads/fr", [
        (T0, {**opened(), path: rows("r", feature="2026-12-11-o")}), (T0 + DAY, {path: None}),
        (T0 + 6 * DAY, {f"{OPEN}/merged.yaml": f"- merged: {merge}\n"})])  # fmt: skip
    made = build(repo, tip, default_branch="main").sha
    ever = git(repo, "log", "--full-history", "--format=", "--name-only", f"{made}^2").split()
    assert "features/2026-12/o/runs/o/run.yaml" in ever
    assert "features/2026-12/o/acceptance.yaml" not in ever


def test_a_record_written_over_moves_no_freeze(repo: Path) -> None:
    """The directory froze on day 5 with the first usage file. A later merge named in its place
    would freeze the second."""
    tip, facts = old_branch(repo)
    other = f"- merged: {facts[f'moved/{SPEC}'][2]}\n"
    tip = commits(repo, "refs/heads/fr",
                  [(T0 + 20 * DAY, {f"{X}/merged.yaml": other})], parent=tip)  # fmt: skip
    made = build(repo, tip, default_branch="main").sha
    assert text(repo, made, f"{NEW_X}/runs/x/usage.yaml") == "usd: 1\n"
    assert other in text(repo, made, f"{NEW_X}/after-merge/merged.yaml")  # kept, as it stands


def test_what_a_directory_said_of_its_merge_is_known_after_it_went(repo: Path) -> None:
    tip = later(repo, {f"{X}/HEADS": None, f"{X}/merged.yaml": None})
    was = build(repo, git(repo, "rev-parse", f"{tip}~1"), default_branch="main")
    made = build(repo, tip, default_branch="main")
    place = f"{NEW_X}/after-merge/merged.yaml"
    assert text(repo, made.sha, place) == text(repo, was.sha, place)
    assert blobs(repo, made.sha, f"{NEW_X}/runs") == blobs(repo, was.sha, f"{NEW_X}/runs")
    said = [yaml.safe_load(text(repo, sha, f"{NEW_X}/feature.yaml")).get("heads") for sha in git(
        repo, "log", "--format=%H", made.sha, "--", f"{NEW_X}/feature.yaml").split()]  # fmt: skip
    assert not said[0] and len(said[1]) == 1


def test_each_thing_a_directory_ever_said_of_its_branch_is_a_version(repo: Path) -> None:
    base, head, _ = product(repo, MERGES)["feat/x"]
    tip = commits(repo, "refs/heads/fr", [
        (T0, {f"{OPEN}/OWNER": "feat/o\n", f"{OPEN}/BASE": f"{base}\n"}),
        (T0 + DAY, {f"{OPEN}/HEADS": f"{head}\n"}),
        (T0 + 2 * DAY, {f"{OPEN}/OWNER": "feat/other\n"}),
        (T0 + 3 * DAY, {f"{O_PLAN}/_meta.yaml": "spec: null\n"})])  # fmt: skip
    built = build(repo, tip, default_branch="main")
    made, path = built.sha, f"{built.joined.features[0].rel}/feature.yaml"
    each = [yaml.safe_load(text(repo, sha, path)) for sha in git(
        repo, "log", "--reverse", "--format=%H", made, "--", path).split()]  # fmt: skip
    assert [(e["branch"], e.get("heads", [])) for e in each] == [
        ("feat/o", []), ("feat/o", [head]), ("feat/other", [head])]  # fmt: skip


@pytest.mark.parametrize("name", [f"{O_PLAN}/one.yaml", f"{OPEN}/merged.yaml"])
def test_a_file_taken_out_and_put_back_as_it_was_is_one_version(repo: Path, name: str) -> None:
    merge = product(repo, MERGES)["feat/x"][2]
    said = {name: f"- merged: {merge}\n"}
    steps = [{**opened(), **said}, dict.fromkeys(said), said]
    tip = commits(repo, "refs/heads/fr", [(T0 + n * DAY, files) for n, files in enumerate(steps)])
    made = build(repo, tip, default_branch="main")
    changed = git(repo, "log", "--format=", "--name-only", made.chain).split()
    assert sorted(changed) == sorted(p for p in blobs(repo, made.sha) if p.startswith("features/"))
    trees = git(repo, "log", "--format=%T", made.chain).split()
    assert len(trees) == len(set(trees)), "a commit that changes nothing"


# --- what git says of a name ---------------------------------------------------------------------


@pytest.mark.parametrize("name", ["a blob", "blob 12 missing", "a blob 3", "x missing"])
def test_a_name_that_reads_like_an_answer_of_git_is_a_name(repo: Path, name: str) -> None:
    product(repo, {})
    path = f"{O_PLAN}/{name}"
    tip = commits(repo, "refs/heads/fr", [
        (T0, {**opened(), path: "draft\n"}), (T0 + 10, {path: None}), (T0 + 20, {path: "done\n"}),
    ])  # fmt: skip
    made = build(repo, tip, default_branch="main")
    assert text(repo, made.sha, f"features/2026-12/o/plans/o/{name}") == "done\n"


# --- names that were given before ----------------------------------------------------------------


def test_a_build_takes_the_names_of_an_earlier_one(repo: Path) -> None:
    tip = later(repo, {"features/fix__open/OWNER": "fix/open\n",
                       f"features/fix__open/{FR}/runs/2026-12-01-fix-open.yaml":
                           cursor("fix/open")})  # fmt: skip
    was = build(repo, git(repo, "rev-parse", f"{tip}~1"), default_branch="main")
    pins = pins_of({f.id: f.file for f in was.joined.features})
    alone, after = (build(repo, tip, default_branch="main", pins=p) for p in ((), pins))
    names = {f.file.branch: f.id for f in after.joined.features}
    assert (names["feat/open"], names["fix/open"]) == ("2026-12-open", "2026-12-open-2")
    assert {f.file.branch: f.id for f in alone.joined.features}["feat/open"] == "2026-12-open-2"


# --- one engine, one answer ----------------------------------------------------------------------


def test_the_engines_number_names_what_it_makes(built: tuple[Path, str, Built]) -> None:
    """A cached conversion is found by its tip and `ENGINE`, so a change to what is built needs
    another number, or readers keep the old answer."""
    _, _, made = built
    assert (ENGINE, made.sha) == (7, "f68989e3866e63d2778e303f17f10384b26b98a9"), (
        "the conversion of the same branch is another commit now: raise ENGINE in "
        "fr/placement/convert.py, then put both values here"
    )


def test_the_heads_stealth_recorded_beside_a_run_are_the_features(tmp_path: Path) -> None:
    """Stealth keeps no `HEADS`: what it pushed is named beside the run's cursor. One that is
    no commit names no head, and the file is kept either way."""
    repo = tmp_path / "work"
    facts = product(repo, {"feat/s": T0 + DAY})["feat/s"]
    runs = f"mine/features/feat__s/{FR}/runs"
    files: dict[str, str | None] = {
        "mine/features/feat__s/OWNER": "feat/s\n", "mine/features/feat__s/BASE": f"{facts[0]}\n",
        f"{runs}/2026-12-01-feat-s.yaml": "schema_version: 11\n",
        f"{runs}/2026-12-01-feat-s.stealth.json": f'{{"product_head": "{facts[1]}"}}\n',
        f"{runs}/2026-12-02-feat-s.stealth.json": "no json\n",
    }  # fmt: skip
    tip = commits(repo, "refs/heads/track", [(T0, files)])
    built = build(repo, tip, base="mine", product=repo, default_branch="main")
    (feature,) = built.joined.features
    said = yaml.safe_load(git(repo, "show", f"{built.sha}:mine/{feature.rel}/feature.yaml"))
    assert said["base"] == facts[0] and said["heads"] == [facts[1]]
