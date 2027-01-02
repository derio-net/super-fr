"""The scope's charts as they landed (spec 2027-01-batch-roadmap-priority R18), over real git
fixtures of the quiet and the `repo` placement: nothing is fetched or written, and a repo that
cannot be read says why, never "no chart"."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import paths
from fr.triage import charts
from fr.triage.model import Facts

from tests.unit.epic_helpers import EPIC, git_repo, write_epic
from tests.unit.epic_root_repos import (
    EPIC_REL,
    commit_placement,
    placed,
    placement_worktree,
    push_from,
    second_clone,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

REPO = "acme/widgets"
OTHER = "acme/gadgets"
EPICS = f"{paths.ARTIFACT_ROOT}/epics"
PUBLISHED = EPIC.replace("fr_schema: 1", f"fr_schema: 1\nissue: {REPO}#10")


@pytest.fixture(autouse=True)
def _fresh() -> None:
    charts.forget()


def _facts(*repos: str) -> Facts:
    return Facts(
        scope=repos[0], kind="repo" if len(repos) == 1 else "group",
        collected_at="2027-01-01T00:00:00Z", repos=list(repos), issues=[],
    )  # fmt: skip


def _state(*clones: Path) -> list[str]:
    """Every ref, worktree and working-tree change of *clones*: what a read must leave as is."""
    out = []
    for clone in clones:
        out += [
            git(clone, "for-each-ref", "--format=%(refname) %(objectname)"),
            git(clone, "worktree", "list", "--porcelain"),
        ]
        if git(clone, "rev-parse", "--is-bare-repository").strip() == "false":
            out.append(git(clone, "status", "--porcelain", "--untracked-files=all"))
    return out


def _tip_date(clone: Path, ref: str) -> str:
    return git(clone, "show", "-s", "--format=%cI", ref).strip()


def _landed_repo(tmp_path: Path, origin: str | None = None) -> tuple[Path, Path]:
    """A `repo`-placement clone whose charts landed on a local bare `main`: one live chart, one
    archived, one that cannot be parsed and one that is not UTF-8; then an unlanded edit."""
    root = git_repo(tmp_path / "work")
    write_epic(root, "live", PUBLISHED)
    write_epic(root, "old", EPIC, archived=True)
    write_epic(root, "broken", "no front matter\n")
    write_epic(root, "bytes").write_bytes(EPIC.encode() + b"\xff\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charts")
    bare = tmp_path / "landed.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(root, "remote", "add", "origin", str(bare))
    git(root, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "main")
    if origin is not None:
        git(root, "remote", "set-url", "origin", origin)
    write_epic(root, "draft", EPIC)  # not landed: never read
    return root, bare


def test_the_repo_placement_tells_each_kind_of_chart_apart(tmp_path: Path) -> None:
    root, _ = _landed_repo(tmp_path)
    before = _state(root)
    [(repo, got)] = charts.read_charts(_facts(REPO), {REPO: root}).items()
    assert repo == REPO and got.unread is None and got.charts is not None
    assert sorted(got.charts.charts) == ["live", "old"]
    assert got.charts.charts["live"].epic.issue == f"{REPO}#10"
    assert got.charts.closed == {"old"}
    assert sorted(got.charts.unread) == ["broken", "bytes"]
    assert "UTF-8" in got.charts.unread["bytes"]
    assert got.committed_at == _tip_date(root, "origin/main")
    assert _state(root) == before


def test_the_quiet_placement_reads_the_branch_at_its_fetched_tip(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    root = fixture.root
    epic_root = paths.epic_write_root(root)
    commit_placement(fixture, {epic_root / EPIC_REL: PUBLISHED, epic_root / "done/epic.md": EPIC})
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {"done/closed.yaml": "- epic: done\n  closed: '2026-12-01'\n"})
    wt = placement_worktree(fixture)
    bad = epic_root / "bad/epic.md"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(EPIC.encode() + b"\xff\n")
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", "bad")
    git(wt, "pull", "-q", "--no-rebase", "--no-edit", "origin", fixture.branch)
    git(wt, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    git(wt, "fetch", "-q", "origin")
    push_from(other, fixture, {"late/epic.md": EPIC})  # pushed, never fetched here
    before = _state(root, wt, fixture.remote)
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.unread is None and got.charts is not None
    assert sorted(got.charts.charts) == ["demo", "done"]
    assert got.charts.closed == {"done"}
    assert sorted(got.charts.unread) == ["bad"]
    assert got.committed_at == _tip_date(wt, f"origin/{fixture.branch}")
    assert _state(root, wt, fixture.remote) == before


def test_a_repo_with_no_clone_says_so(tmp_path: Path) -> None:
    root, _ = _landed_repo(tmp_path)
    got = charts.read_charts(_facts(REPO, OTHER), {REPO: root})
    assert got[REPO].charts is not None
    assert got[OTHER].charts is None and "no clone" in (got[OTHER].unread or "")


def test_a_missing_ref_says_why(tmp_path: Path) -> None:
    root = git_repo(tmp_path / "work")
    write_epic(root, "live", PUBLISHED)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charts")  # committed, never landed: no remote branch
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is None and "fetched" in (got.unread or "")


def test_a_quiet_branch_that_is_gone_says_why(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    commit_placement(fixture, {paths.epic_write_root(fixture.root) / EPIC_REL: EPIC})
    git(fixture.root, "update-ref", "-d", f"refs/remotes/origin/{fixture.branch}")
    got = charts.read_charts(_facts(REPO), {REPO: fixture.root})[REPO]
    assert got.charts is None and "names no commit" in (got.unread or "")


def test_a_git_failure_says_why(tmp_path: Path) -> None:
    root, _ = _landed_repo(tmp_path)
    tip = git(root, "rev-parse", "origin/main").strip()
    obj = root / ".git" / "objects" / tip[:2] / tip[2:]
    obj.chmod(0o644)
    obj.write_bytes(b"not an object")
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is None and "failed" in (got.unread or "")


def test_a_second_read_at_the_same_tip_reads_no_chart_and_a_moved_tip_reads_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, bare = _landed_repo(tmp_path)
    reads: list[Path] = []
    real = charts.landed
    monkeypatch.setattr(charts, "landed", lambda r, v, **kw: reads.append(r) or real(r, v, **kw))
    first = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    again = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert len(reads) == 1 and again == first
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(bare), str(other))
    write_epic(other, "next", EPIC)
    git(other, "add", "-A")
    git(other, "-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "next")
    git(other, "push", "-q", "origin", "HEAD:main")
    git(root, "fetch", "-q", "origin")
    moved = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert len(reads) == 2 and moved.charts is not None and "next" in moved.charts.charts


def test_the_specs_at_the_charts_tip_are_read_once_and_only_when_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """spec 2027-01-batch-roadmap-lifecycle R1: a sub-feature with no issue is judged by the
    specs that landed with its chart."""
    root, _ = _landed_repo(tmp_path)
    reads: list[object] = []
    real = charts.landed_specs
    monkeypatch.setattr(charts, "landed_specs", lambda v: reads.append(v) or real(v))
    read = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert read.charts is not None and reads == []
    assert read.charts.spec_links == () and read.charts.unread_specs == ()
    assert read.charts.spec_links == ()
    assert len(reads) == 1


def test_specs_that_cannot_be_read_give_one_unread_archived_spec_with_the_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.view import ViewUnreachable

    root, _ = _landed_repo(tmp_path)

    def fail(_view: object) -> None:
        raise ViewUnreachable("git cannot read the ref")

    monkeypatch.setattr(charts, "landed_specs", fail)
    read = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert read.charts is not None and read.charts.spec_links == ()
    [unread] = read.charts.unread_specs
    assert unread.archived and "git cannot read the ref" in unread.why


@pytest.mark.parametrize(
    ("origin", "read"),
    [
        (f"https://github.com/{REPO}.git", True),
        (f"git@github.com:{OTHER}.git", False),
    ],
)
def test_a_hand_run_command_reads_the_clone_it_runs_in_only_for_a_scope_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, origin: str, read: bool
) -> None:
    root, _ = _landed_repo(tmp_path, origin)
    monkeypatch.chdir(root)
    got = charts.read_charts(_facts(REPO), None)[REPO]
    assert (got.charts is not None) is read
    if not read:
        assert "no clone" in (got.unread or "")


def test_a_hand_run_command_outside_a_clone_reads_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    got = charts.read_charts(_facts(REPO), None)[REPO]
    assert got.charts is None and "no clone" in (got.unread or "")


def test_reading_fetches_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, _ = _landed_repo(tmp_path)
    calls: list[list[str]] = []
    real = subprocess.run

    def run(args, *a, **kw):  # type: ignore[no-untyped-def]
        if isinstance(args, list | tuple):
            calls.append([str(x) for x in args])
        return real(args, *a, **kw)

    monkeypatch.setattr(subprocess, "run", run)
    charts.read_charts(_facts(REPO), {REPO: root})
    assert not [c for c in calls if "fetch" in c or "push" in c], calls


def _quiet_with_chart(tmp_path: Path):  # type: ignore[no-untyped-def]
    fixture = placed(paths.QUIET, tmp_path)
    epic_root = paths.epic_write_root(fixture.root)
    commit_placement(fixture, {epic_root / EPIC_REL: PUBLISHED})
    return fixture, epic_root / "demo" / "closed.yaml"


def test_an_uncommitted_closed_record_is_not_landed(tmp_path: Path) -> None:
    fixture, record = _quiet_with_chart(tmp_path)
    record.write_text("- epic: demo\n  closed: '2026-12-01'\n")
    got = charts.read_charts(_facts(REPO), {REPO: fixture.root})[REPO]
    assert got.charts is not None and got.charts.closed == frozenset()
    record.unlink()
    charts.forget()
    assert charts.read_charts(_facts(REPO), {REPO: fixture.root})[REPO].charts.closed == set()  # type: ignore[union-attr]


def test_an_undecodable_worktree_file_reads_no_less(tmp_path: Path) -> None:
    fixture, record = _quiet_with_chart(tmp_path)
    record.write_bytes(b"- epic: demo\n  closed: '\xff'\n")
    got = charts.read_charts(_facts(REPO, OTHER), {REPO: fixture.root})
    assert got[REPO].charts is not None and "demo" in got[REPO].charts.charts


def test_a_clone_that_is_not_there_says_so(tmp_path: Path) -> None:
    got = charts.read_charts(_facts(REPO), {REPO: tmp_path / "gone"})[REPO]
    assert (
        got.charts is None and "gone" in (got.unread or "") and "fetched" not in (got.unread or "")
    )


def test_a_directory_that_is_no_clone_gives_gits_reason(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    got = charts.read_charts(_facts(REPO), {REPO: plain})[REPO]
    assert got.charts is None and "no remote, or none fetched" not in (got.unread or "")
    assert got.unread


def _render(facts: Facts, read: dict[str, charts.RepoCharts]) -> str:
    """Roadmap over *read*, as the bytes `write_overview` writes."""
    from fr.triage.lifecycle import workstreams
    from fr.triage.model import Judgements
    from fr.triage.roadmap import initiatives
    from fr.triage.roadmap_links import dependencies
    from fr.triage.roadmap_render import render_roadmap

    judged = Judgements.model_validate({"schema": 23})
    return (
        render_roadmap(
            facts,
            judged,
            found := initiatives(facts, judged, read),
            read,
            lifecycles=(lc := workstreams(found, facts, read)),
            links=dependencies(found, facts, read, lc),
        )
        .encode()
        .decode()
    )


@pytest.mark.parametrize("name", [b"x\xff", b"Not A Slug", b"2026-12-01-dated"])
def test_a_chart_whose_name_is_no_epic_slug_is_unread_under_a_printable_name(
    tmp_path: Path, name: bytes
) -> None:
    root, _ = _landed_repo(tmp_path)
    blob = git(root, "rev-parse", f"origin/main:{EPICS}/live.md").strip()
    entry = b"100644 blob " + blob.encode() + b"\t" + name + b".md\0"
    _land_tree(root, entry)
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is not None and sorted(got.charts.charts) == ["live", "old"]
    shown = ascii(name.decode("utf-8", "surrogateescape"))[1:-1]
    assert "epic slug" in got.charts.unread[shown]
    page = _render(_facts(REPO), {REPO: got})
    assert shown in page and "chart" in page


def _land_tree(root: Path, entry: bytes) -> None:
    """Put the tree *entry* into the epics directory at `origin/main`, as a push would: no file
    system need hold its name."""

    def put(tree: str, steps: list[str]) -> str:
        listed = subprocess.run(
            ["git", "ls-tree", "-z", tree], cwd=root, capture_output=True, check=True
        ).stdout
        rows = [r + b"\0" for r in listed.split(b"\0") if r]
        if steps:
            head = steps[0].encode()
            old = next(r for r in rows if r.endswith(b"\t" + head + b"\0"))
            new = put(old.split()[2].decode(), steps[1:])
            rows[rows.index(old)] = f"040000 tree {new}\t{steps[0]}\0".encode()
        else:
            rows.append(entry)
        done = subprocess.run(
            ["git", "mktree", "-z"], cwd=root, input=b"".join(rows), capture_output=True, check=True
        )
        return done.stdout.decode().strip()

    tree = put("origin/main^{tree}", EPICS.split("/"))
    sha = git(root, "commit-tree", tree, "-p", "origin/main", "-m", "odd").strip()
    git(root, "update-ref", "refs/remotes/origin/main", sha)


def _quiet_odd(tmp_path: Path, name: bytes, files: dict[str, bytes]) -> Path:
    """A quiet clone whose fetched `fr` branch also holds the epic directory *name*."""
    fixture, _ = _quiet_with_chart(tmp_path)
    root, ref = fixture.root, f"refs/remotes/origin/{fixture.branch}"

    def run(*args: str, feed: bytes = b"") -> bytes:
        done = subprocess.run(["git", *args], cwd=root, input=feed, capture_output=True, check=True)
        return done.stdout

    rows = b""
    for file, text in files.items():
        oid = run("hash-object", "-w", "--stdin", feed=text).strip()
        rows += b"100644 blob " + oid + b"\t" + file.encode() + b"\0"
    odd = run("mktree", "-z", feed=rows).strip()
    held = run("ls-tree", "-z", f"{ref}:epics") + b"040000 tree " + odd + b"\t" + name + b"\0"
    epics = run("mktree", "-z", feed=held).strip()
    top = b"".join(
        b"040000 tree " + epics + b"\tepics\0" if r.endswith(b"\tepics") else r + b"\0"
        for r in run("ls-tree", "-z", ref).split(b"\0") if r
    )  # fmt: skip
    tree = run("mktree", "-z", feed=top).decode().strip()
    sha = run("commit-tree", tree, "-p", ref, "-m", "odd").decode().strip()
    git(root, "update-ref", ref, sha)
    return root


def test_a_quiet_epic_directory_with_a_newline_in_its_name_is_unread(tmp_path: Path) -> None:
    root = _quiet_odd(tmp_path, b"a\nb", {"epic.md": EPIC.encode(), "closed.yaml": b"[]\n"})
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.unread is None and got.charts is not None
    assert sorted(got.charts.charts) == ["demo"]
    assert "epic slug" in got.charts.unread["a\\nb"]
    assert "a\\nb" in _render(_facts(REPO), {REPO: got})


def test_a_reason_that_is_not_utf8_is_still_printable(tmp_path: Path) -> None:
    root = _quiet_odd(tmp_path, b"x\xff", {"epic.md": EPIC.encode(), "closed.yaml": b"{"})
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is None and "closed.yaml" in (got.unread or "")
    _render(_facts(REPO), {REPO: got})


def test_a_quiet_chart_whose_object_is_missing_says_why(tmp_path: Path) -> None:
    fixture, _ = _quiet_with_chart(tmp_path)
    root = fixture.root
    blob = git(root, "rev-parse", f"refs/remotes/origin/{fixture.branch}:epics/demo/epic.md")
    objects = Path(git(root, "rev-parse", "--git-common-dir").strip())
    objects = objects if objects.is_absolute() else root / objects
    (objects / "objects" / blob[:2] / blob.strip()[2:]).unlink()
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is None and "epics/demo/epic.md" in (got.unread or "")


def _gone(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()


def _not_utf8(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = git_repo(tmp_path / "work")
    with (root / ".git" / "config").open("ab") as config:
        config.write(b'[remote "origin"]\n\turl = https://github.com/acme/\xff.git\n')
    monkeypatch.chdir(root)


@pytest.mark.parametrize("break_it", [_gone, _not_utf8])
def test_every_way_the_clone_lookup_fails_is_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, break_it: Any
) -> None:
    with monkeypatch.context() as m:
        break_it(m, tmp_path)
        got = charts.read_charts(_facts(REPO), None)[REPO]
        m.chdir(tmp_path)
    assert got.charts is None
    assert (got.unread or "").startswith("no clone of it here (the clone this command runs in")


def test_a_repo_chart_with_a_newline_in_its_name_is_unread(tmp_path: Path) -> None:
    root, _ = _landed_repo(tmp_path)
    blob = git(root, "rev-parse", f"origin/main:{EPICS}/live.md").strip()
    _land_tree(root, b"100644 blob " + blob.encode() + b"\ta\nb.md\0")
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is not None and sorted(got.charts.charts) == ["live", "old"]
    assert "epic slug" in got.charts.unread["a\\nb"]
    _render(_facts(REPO), {REPO: got})


@pytest.mark.parametrize("archived", [False, True])
def test_a_repo_chart_whose_object_is_missing_is_unread_never_absent(
    tmp_path: Path, archived: bool
) -> None:
    root = git_repo(tmp_path / "work")
    write_epic(root, "live", PUBLISHED)
    write_epic(root, "gone", EPIC + "\nlost\n", archived=archived)
    if not archived:
        write_epic(root, "gone", EPIC, archived=True)  # an older copy never stands in for it
    git(root, "add", "-A")
    git(root, "commit", "-qm", "charts")
    git(root, "remote", "add", "origin", f"https://github.com/{REPO}.git")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    rows = git(root, "ls-tree", "-r", "HEAD").splitlines()
    oid, path = next(
        (row.split()[2], row.split("\t")[1]) for row in rows
        if row.endswith("/gone.md") and ("implemented" in row) is archived
    )  # fmt: skip
    (root / ".git" / "objects" / oid[:2] / oid[2:]).unlink()
    got = charts.read_charts(_facts(REPO), {REPO: root})[REPO]
    assert got.charts is not None and sorted(got.charts.charts) == ["live"]
    assert path in got.charts.unread["gone"]
