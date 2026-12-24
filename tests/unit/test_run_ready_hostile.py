"""The listing over an origin anyone can push to (spec 2026-12-batch-ready-tickets R5, R8):
branch names, run file names and cursors that attack the reader, each only its own problem."""

from __future__ import annotations

import os
import subprocess
from datetime import date
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import paths
from fr.artifacts.layout import repo_rel, repo_rels
from fr.run.model import RunState, RunStateError, parse_run_state
from fr.run.ready.model import Listing, Reader
from fr.run.ready.refresh import Refreshed, refresh
from fr.settings import SettingsError

from tests.unit.settings_repo import feature_id_of, git, make_repo
from tests.unit.test_run_ready import Forge, _env, _list, _quiet, _row
from tests.unit.test_run_ready_cmd import _ready
from tests.unit.test_run_ready_edges import _commit_cursor, _elsewhere
from tests.unit.test_solo_publication import stealth_home, workspace
from tests.unit.test_solo_tickets import SHAPE

__all__ = ["stealth_home"]


def _evil(repo: Path) -> str:
    """A commit no reviewer saw, in *repo*."""
    tree = git(repo, "rev-parse", "main^{tree}").strip()
    return git(repo, "commit-tree", tree, "-p", "main", "-m", "evil").strip()


def _pack(repo: Path, refs: dict[bytes, str]) -> None:
    """*refs* in *repo*'s packed refs, which hold names this host's filesystem cannot."""
    git(repo, "pack-refs", "--all")
    packed = repo / "packed-refs"
    if not packed.exists():
        packed = repo / ".git" / "packed-refs"
    rows = [r for r in packed.read_bytes().split(b"\n") if r and r[:1] not in (b"#", b"^")]
    rows += [sha.encode() + b" " + name for name, sha in refs.items()]
    rows.sort(key=lambda r: r.split(b" ", 1)[1])
    packed.write_bytes(b"# pack-refs with: sorted \n" + b"\n".join(rows) + b"\n")


def _named(found: Listing) -> dict[str, str]:
    return {u.run: u.reason for u in found.unreadable}


def _repo_run(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """(the main checkout, the workspace) of the pushed run `book` under `repo`."""
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    assert run("push").exit_code == 0
    return tmp_path / "work", wt


# --- branch names ----------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["HEAD", "head", "HEAD/x"])
def test_a_branch_named_head_is_named_and_moves_no_other_ref(tmp_path: Path, name: str) -> None:
    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    before = git(work, "rev-parse", "origin/main")
    _pack(origin, {f"refs/heads/{name}".encode(): _evil(origin)})
    got = refresh(work)
    assert git(work, "rev-parse", "origin/main") == before
    assert got.branches == {"main"}
    named = _named(_list(work, got=got))
    assert list(named) == [f"branch {name}"] and "never fetched" in named[f"branch {name}"]
    assert "update-ref" not in named[f"branch {name}"]


def test_no_fetched_branch_moves_a_ref_through_a_symbolic_one(tmp_path: Path) -> None:
    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    git(work, "branch", "-q", "mine")
    git(work, "symbolic-ref", "refs/remotes/origin/alias", "refs/heads/mine")
    before = git(work, "rev-parse", "mine")
    git(origin, "update-ref", "refs/heads/alias", _evil(origin))
    got = refresh(work)
    assert git(work, "rev-parse", "mine") == before
    assert "symbolic" in _named(_list(work, got=got))["branch alias"]


def test_a_separator_of_another_alphabet_in_a_branch_name_forges_no_ref(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    origin = tmp_path / "origin.git"
    tip, evil = git(origin, "rev-parse", "feat/book").strip(), _evil(origin)
    git(origin, "update-ref", "refs/heads/feat/book\u2028z", evil)
    git(origin, "update-ref", "refs/heads/x\u2028y", evil)
    git(work, "fetch", "-q", "origin")  # as plain git does
    git(origin, "update-ref", "refs/heads/feat\u00a0z", evil)
    got = refresh(work)
    assert got.branches is not None and "feat/book\u2028z" in got.branches and not got.blocked
    for packed in (False, True):
        if packed:
            git(work, "pack-refs", "--all")
        row = _row(_list(work, got=got), rid)
        assert row.here.ready and row.elsewhere.ready and row.unit["product_head"] == tip


def test_a_packed_branch_name_with_a_line_separator_switches_no_placement(tmp_path: Path) -> None:
    from fr.placement import quiet

    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    git(origin, "update-ref", "refs/heads/fr-config\u2028x", _evil(origin))
    git(work, "fetch", "-q", "origin")
    git(work, "pack-refs", "--all")
    assert quiet._ref_sha(work / ".git", "refs/remotes/origin/fr-config") is None
    assert "fr-config\u2028x" in quiet._branch_names(work / ".git")


def test_the_live_heads_of_a_branch_are_its_own_alone(tmp_path: Path) -> None:
    from fr.placement import merged

    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    git(origin, "update-ref", "refs/heads/main\u2028", _evil(origin))
    git(work, "fetch", "-q", "origin")
    refs = merged._branch_refs(merged._Git(work))
    assert refs["refs/remotes/origin/main"] == git(work, "rev-parse", "main").strip()
    assert "refs/remotes/origin/main\u2028" in refs


def test_a_branch_name_that_is_no_text_is_named_and_stops_nothing(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    origin = tmp_path / "origin.git"
    _pack(origin, {b"refs/heads/b\xff": _evil(origin)})
    code, out, err = _ready(work)
    assert code == 1 and f"{rid}\n  next " in out, (out, err)
    assert "branch b\\udcff: " in out and "UTF-8" in out
    git(origin, "pack-refs", "--all")
    _pack(work, {b"refs/remotes/origin/b\xff": git(work, "rev-parse", "main").strip()})
    code, out, err = _ready(work, "--no-fetch")
    assert code == 0 and f"{rid}\n  next " in out, (out, err)


def test_a_branch_that_differs_from_one_of_frs_in_case_alone_is_never_fetched(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "config", "core.ignorecase", "true")
    origin = tmp_path / "origin.git"
    evil = _evil(origin)
    names = ["FR-CONFIG", "FR/x", "Main"]
    _pack(origin, {f"refs/heads/{n}".encode(): evil for n in names})
    held = {b: git(origin, "rev-parse", b) for b in ("fr", "fr-config", "main")}
    got = refresh(work)
    assert {b: git(work, "rev-parse", f"origin/{b}") for b in held} == held
    found = _list(work, got=got)
    assert _row(found, rid).elsewhere.ready
    assert sorted(_named(found)) == [f"branch {n}" for n in names]
    assert (work, "refs/remotes/origin/fr-config") in got.tips


def _listed_as(monkeypatch: pytest.MonkeyPatch, branch: str, spelling: str) -> None:
    """On any disk git lists the ref of *branch* so, and reads it by its own name."""
    from fr.run.ready import model
    from fr.run.ready import refresh as module

    real = module.git_answer

    def answer(root: Path, *args: str, **kw: Any) -> Any:
        done = real(root, *args, **kw)
        own, listed = (f" refs/remotes/origin/{name} " for name in (branch, spelling))
        if args[0] == "for-each-ref" and own in done.stdout:
            rows = [r for r in done.stdout.split("\n") if listed not in r]
            done.stdout = "\n".join(rows).replace(own, listed)
        return done

    for each in (module, model):
        monkeypatch.setattr(each, "git_answer", answer)


@pytest.mark.parametrize("branch", ["feat/book", "fr"])
def test_a_branch_stored_in_another_spelling_is_read_as_its_own(
    tmp_path: Path, monkeypatch, branch: str
) -> None:
    """Where the disk ignores case git keeps `feat/book` beside `Feat/other` as `Feat/book`, and
    `fr` in the file of an `FR` that came first; elsewhere they are plain other branches."""
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    origin = tmp_path / "origin.git"
    first = "Feat/other" if branch == "feat/book" else "FR"
    git(work, "update-ref", "-d", f"refs/remotes/origin/{branch}")
    git(work, "update-ref", f"refs/remotes/origin/{first}", _evil(work))
    _listed_as(monkeypatch, branch, "Feat/book" if branch == "feat/book" else "FR")
    got = refresh(work)
    assert not got.blocked
    assert git(work, "rev-parse", f"refs/remotes/origin/{branch}") == git(
        origin, "rev-parse", branch
    )
    row = _row(_list(work, got=got), rid)
    assert row.here.ready and row.elsewhere.ready


@pytest.mark.parametrize("branch", ["FR", "FR-CONFIG", "Feat/Book"])
def test_a_branch_with_a_twin_in_another_case_overwrites_no_ref(
    tmp_path: Path, monkeypatch, branch: str
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    origin, own = tmp_path / "origin.git", branch.lower()
    evil = _evil(origin)
    _pack(origin, {f"refs/heads/{branch}".encode(): evil})
    git(work, "config", "core.ignorecase", "true")
    good = git(origin, "rev-parse", f"refs/heads/{own}").strip()
    git(work, "fetch", "-q", "origin", evil)
    git(work, "update-ref", "-d", f"refs/remotes/origin/{own}")
    # as a clone leaves both, and a later fetch the good one
    with (work / ".git/packed-refs").open("a") as packed:
        packed.write(f"{evil} refs/remotes/origin/{branch}\n")
    git(work, "update-ref", f"refs/remotes/origin/{own}", good)
    from fr.run.ready import refresh as module

    real, moved = module.git_answer, []

    def answer(root: Path, *args: str, **kw: Any) -> Any:
        done = real(root, *args, **kw)
        if args[0] == "cat-file":  # on any disk the twin's name opens the good one's file
            done.stdout = done.stdout.replace(evil, good)
        moved.extend(args[1:2] if args[0] == "update-ref" else ())
        return done

    monkeypatch.setattr(module, "git_answer", answer)
    for _ in range(3):
        got = refresh(work)
        assert not moved
        assert git(work, "rev-parse", f"refs/remotes/origin/{own}").strip() == good
        found = _list(work, got=got)
        if branch == "Feat/Book":
            assert set(got.blocked) == {branch, own} and rid in _named(found)
        else:
            assert set(got.blocked) == {branch} and _row(found, rid).elsewhere.ready


def _moved_by_another(monkeypatch: pytest.MonkeyPatch, work: Path, branch: str) -> str:
    """After each fetch the ref of *branch* holds a commit the origin did not report."""
    from fr.run.ready import refresh as module

    evil, real = _evil(work), module.git_answer

    def fetch(root: Path, *args: str, **kw: Any) -> Any:
        done = real(root, *args, **kw)
        if args[0] == "fetch":
            git(work, "update-ref", f"refs/remotes/origin/{branch}", evil)
        return done

    monkeypatch.setattr(module, "git_answer", fetch)
    return evil


@pytest.mark.parametrize("branch", ["fr-config", "fr", "main"])
def test_a_ref_fr_reads_from_that_is_not_what_the_origin_reported_refuses(
    tmp_path: Path, monkeypatch, branch: str
) -> None:
    work, _, run, _ = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(tmp_path / "origin.git", "branch", "-q", "other", "main")
    _moved_by_another(monkeypatch, work, branch)
    got = refresh(work)
    assert list(got.blocked) == [branch]
    assert (work, "refs/remotes/origin/fr-config") not in got.tips or branch != "fr-config"
    with pytest.raises(SettingsError, match=f"origin/{branch} does not hold"):
        _list(work, got=got)


def _shadow(monkeypatch: pytest.MonkeyPatch, work: Path, branch: str, *, again: bool) -> None:
    """On a disk that ignores case, what plain `git fetch` of a pushed branch named *branch* in
    capitals does to a packed ref: git lists the packed commit, and a read by name opens the
    file. On any other disk the listing is made to say so. *again*: so it is after each write."""
    from fr.run.ready import refresh as module

    git(work, "pack-refs", "--all")
    ref = f"refs/remotes/origin/{branch}"
    good, evil = git(work, "rev-parse", ref).strip(), _evil(work)
    loose = work / ".git/refs/remotes/origin" / branch.upper()

    def shadow() -> None:
        loose.parent.mkdir(parents=True, exist_ok=True)
        loose.write_text(f"{evil}\n")
        if git(work, "rev-parse", ref).strip() == good:
            git(work, "update-ref", ref, evil)

    shadow()
    real = module.git_answer

    def answer(root: Path, *args: str, **kw: Any) -> Any:
        done = real(root, *args, **kw)
        if args[0] == "for-each-ref":
            done.stdout = done.stdout.replace(f"{evil} {ref} ", f"{good} {ref} ")
        if args[0] in ("fetch", "update-ref") and again:
            shadow()
        return done

    monkeypatch.setattr(module, "git_answer", answer)


def test_a_run_branch_hidden_by_another_spelling_is_read_as_the_origin_has_it(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    _shadow(monkeypatch, work, "feat/book", again=False)
    got = refresh(work)
    assert not got.blocked
    assert _row(_list(work, got=got), rid).elsewhere.ready


@pytest.mark.parametrize("again", [False, True], ids=["once", "always"])
@pytest.mark.parametrize("branch", ["fr-config", "fr", "main"])
def test_a_ref_read_by_name_is_held_only_as_its_name_reads(
    tmp_path: Path, monkeypatch, branch: str, again: bool
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    git(work, "config", "core.ignorecase", "true")
    _shadow(monkeypatch, work, branch, again=again)
    got = refresh(work)
    if again:
        assert list(got.blocked) == [branch]
        with pytest.raises(SettingsError, match=f"origin/{branch} does not hold"):
            _list(work, got=got)
        return
    assert not got.blocked
    held = git(tmp_path / "origin.git", "rev-parse", branch)
    assert git(work, "rev-parse", f"refs/remotes/origin/{branch}") == held
    assert _row(_list(work, got=got), rid).elsewhere.ready


def test_a_product_ref_that_is_not_what_the_origin_reported_is_named(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(tmp_path / "origin.git", "branch", "-q", "other", "main")
    evil = _moved_by_another(monkeypatch, work, "feat/book")
    got = refresh(work)
    found = _list(work, got=got)
    assert not found.rows and sorted(_named(found)) == sorted(["branch feat/book", rid])
    reader = Reader(work, work, "quiet", got, Forge())
    assert reader.tip("feat/book") is None and evil not in reader.refs.values()
    # with no report from the origin there is nothing to hold the ref against
    assert _row(_list(work, got=Refreshed()), rid).unit["product_head"] == evil


def test_a_tracking_tip_is_settled_only_when_it_is_what_its_origin_reported(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.config.space import stealth_checkout
    from fr.placement import stealth
    from fr.run.ready import refresh as module

    wt, _ = workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work, track = tmp_path / "work", tmp_path / "track.git"
    marked = stealth.marker_tracking(wt)
    assert marked is not None
    config = stealth_checkout(wt, stealth.worktree_path(wt, marked[0]))
    git(track, "branch", "-f", "main-config", "main")
    if not config.exists():
        git(tmp_path, "clone", "-q", "-b", "main-config", str(track), str(config))
    tip = (config, "refs/remotes/origin/main-config")
    assert tip in refresh(work).tips
    tree = git(track, "rev-parse", "main^{tree}").strip()
    git(track, "branch", "-f", "main-config",
        git(track, "commit-tree", tree, "-p", "main", "-m", "reviewed").strip())  # fmt: skip
    old, real = git(config, "rev-parse", "main-config").strip(), module.git_answer

    def fetch(root: Path, *args: str, **kw: Any) -> Any:
        done = real(root, *args, **kw)
        if args[0] == "fetch" and root == config:
            git(config, "update-ref", tip[1], old)
        return done

    monkeypatch.setattr(module, "git_answer", fetch)
    got = refresh(work)
    assert tip not in got.tips and "does not hold" in got.unfetched["feat/book"]
    assert _list(work, got=got).transient


def test_a_branch_git_cannot_store_here_stops_no_other(tmp_path: Path) -> None:
    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    for name in ("aaa", "zed"):
        git(origin, "branch", "-q", name, "main")
    (work / ".git/refs/remotes/origin/aaa.lock").touch()
    got = refresh(work)
    assert list(got.blocked) == ["aaa"]
    assert git(work, "rev-parse", "origin/zed") == git(origin, "rev-parse", "zed")


def test_a_branch_git_stops_the_whole_fetch_at_stops_no_other(tmp_path: Path) -> None:
    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    git(work, "config", "core.logAllRefUpdates", "true")
    names = ["aaa", "bbb", "topic/x", "zed"]
    for name in names:
        git(origin, "branch", "-q", name, "main")
    logs = work / ".git/logs/refs/remotes/origin"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "topic").write_text("")
    got = refresh(work)
    assert list(got.blocked) == ["topic/x"] and "git could not store it" in got.blocked["topic/x"]
    for name in ("aaa", "bbb", "zed"):
        assert git(work, "rev-parse", f"origin/{name}") == git(origin, "rev-parse", name)


def test_a_branch_named_like_the_folder_of_others_keeps_none_of_them_out(
    tmp_path: Path, monkeypatch
) -> None:
    """Where the disk ignores case git keeps no `feat/book` beside a `Feat`."""
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "config", "core.ignorecase", "true")
    origin = tmp_path / "origin.git"
    git(work, "fetch", "-q", "origin")
    _pack(origin, {b"refs/heads/Feat": _evil(origin)})
    # as a clone leaves them both
    _pack(work, {b"refs/remotes/origin/Feat": git(work, "rev-parse", "main").strip()})
    got = refresh(work)
    assert list(got.blocked) == ["Feat"]
    assert _row(_list(work, got=got), rid).elsewhere.ready
    # a plain fetch had stored it before `feat/book` was there
    git(work, "update-ref", "-d", "refs/remotes/origin/feat/book")
    git(work, "update-ref", "refs/remotes/origin/Feat", "main")
    why = refresh(work).blocked["feat/book"]
    assert "`git update-ref -d refs/remotes/origin/Feat`" in why


def test_a_merge_the_forge_gives_no_commit_of_is_named_and_offers_nothing(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.placement.merged import ClientMergedPrs

    class Client:
        def list_prs_by_head(self, _repo: str, branch: str) -> list[dict[str, Any]]:
            row = {"number": 7, "state": "MERGED", "isCrossRepository": False}
            return [row | {"headRefName": branch}]

        def pr_view(self, _repo: str, _number: int) -> dict[str, Any]:
            return {"state": "MERGED", "merge_commit": None}

    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    forge: Any = ClientMergedPrs(Client(), "derio-net/widgets")  # type: ignore[arg-type]
    found = _list(work, forge, refresh(work))
    assert not found.rows and "no merge commit" in _named(found)[rid]


# --- pushed bytes ----------------------------------------------------------------------------


def _nested(first: str, level: str, depth: int) -> str:
    """Each level names the one before it nine times."""
    rows = [f"l0: &l0 {first}"]
    rows += [f"l{n}: &l{n} {level.format(', '.join([f'*l{n - 1}'] * 9))}" for n in range(1, depth)]
    return "\n".join(rows) + "\n"


ALIASES = _nested("[x]", "[{}]", 7)
MERGES = _nested("{x: 1}", "{{<<: [{}]}}", 7)
IDS = ["bool", "deep", "date", "bell", "cycle", "aliases", "merges"]
HOSTILE = [
    "run: !!bool nope\n", "[" * 5000, "at: 2026-13-45\n", "\x07", "- &a [*a]\n", ALIASES, MERGES,
]  # fmt: skip


@pytest.mark.parametrize("text", HOSTILE, ids=IDS)
def test_no_text_makes_the_cursor_parser_raise_anything_else(text: str) -> None:
    from fr.run.followup import parse_followup
    from fr.workflow.model import WorkflowError, parse_manifest

    with pytest.raises(RunStateError):
        parse_run_state(text)
    with pytest.raises(WorkflowError):
        parse_manifest(text)
    with pytest.raises(ValueError):  # noqa: PT011 - any of its refusals
        parse_followup(text)


@pytest.mark.parametrize("text", [ALIASES, MERGES], ids=["aliases", "merges"])
def test_a_text_that_expands_past_the_bound_is_never_constructed(text: str, monkeypatch) -> None:
    import yaml
    from fr.yamlio import load_foreign

    def construct(*_a: Any) -> None:
        pytest.fail("constructed")

    monkeypatch.setattr(yaml.SafeLoader, "construct_document", construct)
    with pytest.raises(yaml.YAMLError, match="expands"):
        load_foreign(text)


def test_the_finished_cursors_a_branch_got_from_the_default_count_for_nothing(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.run.ready import published

    work, wt = _repo_run(tmp_path, monkeypatch)
    done = work / repo_rel("run", "done")
    done.parent.mkdir(parents=True, exist_ok=True)
    done.write_text("#" * (published.BRANCH_BYTES + 1) + "\n")
    for args in (
        ["add", "-f", str(done)],
        ["commit", "-qm", "done"],
        ["push", "-q", "origin", "main"],
    ):
        git(work, *args)
    git(wt, "merge", "-q", "--no-edit", "origin/main")
    git(wt, "push", "-q", "origin", "HEAD:feat/book")
    found = _list(work, got=refresh(work))
    assert not _named(found)
    assert [(row.run, row.elsewhere.ready) for row in found.rows] == [("book", True)]


def _many(
    origin: Path, blob: str, count: int, folder: str = "runs", onto: str | None = None
) -> str:
    """A commit whose docs/fr/<folder> names *blob* *count* times, on the tree of *onto*."""
    index = {"GIT_INDEX_FILE": str(origin / "many.index")}
    env = {**os.environ, **index}
    if onto:
        subprocess.run(["git", "read-tree", onto], cwd=origin, env=env, check=True)
    entries = "".join(
        f"100644 {blob}\t{paths.ARTIFACT_ROOT}/{folder}/r{n}.yaml\n" for n in range(count)
    )
    subprocess.run(
        ["git", "update-index", "--index-info"], cwd=origin, env=env, input=entries, text=True,
        check=True,
    )  # fmt: skip
    tree = subprocess.check_output(["git", "write-tree"], cwd=origin, env=env, text=True).strip()
    parent = ["-p", onto] if onto else []
    return git(origin, "commit-tree", tree, *parent, "-m", "many").strip()


def _blob(origin: Path, text: str) -> str:
    (origin / "one.yaml").write_text(text)
    return git(origin, "hash-object", "-w", "one.yaml").strip()


@pytest.mark.parametrize(
    ("text", "count"), [("a: [" + "1," * 5_000 + "]\n", 150), ("branch: x\n", 201)]
)
def test_a_branch_of_too_many_cursors_is_named_and_none_is_read(
    tmp_path: Path, monkeypatch, text: str, count: int
) -> None:
    from fr.run.ready import published

    work, _ = _repo_run(tmp_path, monkeypatch)
    origin = tmp_path / "origin.git"
    blob = _blob(origin, text)
    git(origin, "branch", "many", _many(origin, blob, count))
    read: list[str] = []
    real = published._texts
    monkeypatch.setattr(
        published, "_texts", lambda r, blobs: (read.extend(blobs), real(r, blobs))[1]
    )
    found = _list(work, got=refresh(work))
    assert list(_named(found)) == ["branch many"] and "cursors" in _named(found)["branch many"]
    assert [row.run for row in found.rows] == ["book"]
    assert read and blob not in read


def test_a_tree_or_a_folder_past_what_is_read_is_named_before_it_is_held(
    tmp_path: Path, monkeypatch
) -> None:
    """Two branches at one folder of names, one that is nested trees, one deep in folders."""
    from fr.artifacts import view
    from fr.run import ticket_source
    from fr.run.ready import published

    work, _ = _repo_run(tmp_path, monkeypatch)
    origin = tmp_path / "origin.git"
    commit = _many(origin, _blob(origin, "branch: x\n"), 300)
    for name in ("many", "many2"):
        git(origin, "branch", name, commit)
    monkeypatch.setattr(published, "_TREE_BYTES", 5_000)
    read: list[str] = []
    real = view._objects
    monkeypatch.setattr(published, "_objects", lambda r, n: (read.extend(n), real(r, n))[1])
    found = _list(work, got=refresh(work))
    assert sorted(_named(found)) == ["branch many", "branch many2"]
    assert git(origin, "rev-parse", f"{commit}:{repo_rels('run')[0]}").strip() not in read
    assert [row.run for row in found.rows] == ["book"]

    top = tmp_path / "copy"
    monkeypatch.setattr(ticket_source, "_LISTED", 1_000)
    monkeypatch.setattr(view, "_objects", lambda *_: pytest.fail("read"))
    with pytest.raises(view.ViewUnreachable, match="is not copied"):
        ticket_source._copy(origin, commit, (paths.ARTIFACT_ROOT,), top)
    monkeypatch.undo()
    deep = _many(origin, _blob(origin, "x\n"), 1, "/".join("d" * 40))
    monkeypatch.setattr(ticket_source, "COPIED_FILES", 40)
    with pytest.raises(view.ViewUnreachable, match="is not copied"):
        ticket_source._copy(origin, deep, (paths.ARTIFACT_ROOT,), top)
    assert not top.exists()


def test_a_file_too_many_folders_deep_makes_its_branch_alone_unreadable(
    tmp_path: Path, monkeypatch
) -> None:
    work, _ = _repo_run(tmp_path, monkeypatch)
    origin = tmp_path / "origin.git"
    cursor = git(origin, "show", f"feat/book:{repo_rel('run', 'book')}") + "\n"
    head = git(origin, "rev-parse", "feat/book").strip()
    text = cursor.replace("run: book", "run: r0").replace("feat/book", "deep")
    head = _many(origin, _blob(origin, text), 1, onto=head)
    deep = _many(origin, _blob(origin, "x\n"), 1, "/".join("d" * 1_500), onto=head)
    git(origin, "branch", "deep", deep)
    found = _list(work, got=refresh(work))
    assert [row.run for row in found.rows] == ["book"]
    assert list(_named(found)) == ["r0"] and "folders deep" in _named(found)["r0"]


def _chain(steps: int) -> str:
    """A workflow whose every step needs the one before it."""
    does = "kind: agent, station: editor, skill: [read]"
    rows = [f"  - {{id: s{n}, {does}, emits: [e{n}], needs: [e{n - 1}]}}" for n in range(1, steps)]
    first = f"  - {{id: edit, {does}}}\n  - {{id: s0, {does}, emits: [e0]}}"
    return "\n".join(["workflow: solo", "schema: 2", "unit: run", "steps:", first, *rows]) + "\n"


@pytest.mark.parametrize(
    ("files", "why"),
    [
        ({"workflows/solo.yaml": _chain(1_500)}, "RecursionError"),
        (
            {
                "workflows/solo.yaml": SHAPE + "verification: v\n",
                "verifications/v.yaml": "a: !!bool nope\n",
            },
            "KeyError",
        ),
    ],
    ids=["workflow", "verification"],
)
def test_a_pushed_file_that_breaks_the_decision_makes_its_run_alone_unreadable(
    tmp_path: Path, monkeypatch, files: dict[str, str], why: str
) -> None:
    work, _ = _repo_run(tmp_path, monkeypatch)
    origin = tmp_path / "origin.git"
    git(origin, "branch", "odd", "feat/book")

    def change(clone: Path) -> None:
        book = clone / repo_rel("run", "book")
        text = book.read_text().replace("run: book", "run: odd").replace("feat/book", "odd")
        (clone / repo_rel("run", "odd")).write_text(text)
        for rel, content in files.items():
            path = clone / ".fr" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    _elsewhere(tmp_path, "origin.git", "odd", change)
    found = _list(work, got=refresh(work))
    assert [row.run for row in found.rows] == ["book"]
    assert list(_named(found)) == ["odd"] and why in _named(found)["odd"], _named(found)


def test_a_branch_that_takes_too_long_to_judge_leaves_the_others_their_turn(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.run import ready

    work, _ = _repo_run(tmp_path, monkeypatch)
    origin = tmp_path / "origin.git"
    cursor = git(origin, "show", f"feat/book:{repo_rel('run', 'book')}") + "\n"
    head = git(origin, "rev-parse", "feat/book").strip()
    for branch in ("feat/book", "zed"):
        text = cursor.replace("run: book", "run: r0").replace("feat/book", branch)
        git(origin, "branch", "-f", branch, _many(origin, _blob(origin, text), 1, onto=head))
    clock = count(0, 100)
    monkeypatch.setattr(ready.time, "monotonic", lambda: next(clock))
    found = _list(work, got=refresh(work))
    rows = [(row.run, row.unit["branch"]) for row in found.rows]
    assert rows == [("book", "feat/book"), ("r0", "zed")]
    assert list(_named(found)) == ["r0"] and "is not judged" in _named(found)["r0"]
    assert found.transient


def test_a_branch_is_copied_once_for_all_its_runs_and_never_past_its_limit(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.run import ticket_source

    work, _ = _repo_run(tmp_path, monkeypatch)
    origin = tmp_path / "origin.git"
    made: list[str] = []
    real = ticket_source._copy
    monkeypatch.setattr(ticket_source, "_copy", lambda *a: (made.append(a[1]), real(*a))[1])
    cursor = git(origin, "show", f"feat/book:{repo_rel('run', 'book')}") + "\n"
    tip = git(origin, "rev-parse", "feat/book").strip()
    head = _many(origin, _blob(origin, cursor.replace("run: book", "run: r0")), 1, onto=tip)
    git(origin, "update-ref", "refs/heads/feat/book", head)
    found = _list(work, got=refresh(work))
    assert [row.run for row in found.rows] == ["book", "r0"]
    assert made.count(head) == 1
    made.clear()
    monkeypatch.setattr(ticket_source, "COPIED_FILES", 1)
    named = _named(_list(work, got=refresh(work)))
    assert set(named) == {"book", "r0"} and "is not copied" in named["r0"]


@pytest.mark.parametrize("tail", ["", ".5"], ids=["int", "float"])
def test_a_long_number_in_base_60_is_refused_and_a_long_text_is_not(tail: str) -> None:
    import yaml
    from fr.yamlio import load_foreign

    number = ":".join(["1"] * 1_000) + tail
    with pytest.raises(yaml.YAMLError, match="a number in it has more than"):
        load_foreign(f"a: {number}")
    assert load_foreign(f"a: '{number}'") == {"a": number}


@pytest.mark.parametrize("text", ["a: [" + "1," * 200_000 + "]", "#" * 1_000_001 + "\na: 1"])
def test_a_text_of_more_nodes_or_characters_than_any_fr_writes_is_refused(text: str) -> None:
    import yaml
    from fr.yamlio import load_foreign

    with pytest.raises(yaml.YAMLError, match="it has more than"):
        load_foreign(text)


def test_a_long_text_repeated_by_aliases_weighs_its_length() -> None:
    import yaml
    from fr.yamlio import load_foreign

    long = "x" * 100_000
    assert load_foreign(f"a: {long}") == {"a": long}
    with pytest.raises(yaml.YAMLError, match="expands"):
        load_foreign(f"a: &a {long}\nb: [{', '.join(['*a'] * 200)}]")


@pytest.mark.parametrize("text", [ALIASES, MERGES], ids=["aliases", "merges"])
def test_a_pushed_feature_file_and_a_pushed_plan_are_held_to_the_same_bound(text: str) -> None:
    from fr.artifacts.feature_kind import problems_of
    from fr.parser import PlanSchemaError, parse_folder

    parsed, problems = problems_of(text)
    assert parsed is None and "expands" in problems[0]
    with pytest.raises(PlanSchemaError, match="_meta.yaml: it expands"):
        parse_folder(Path("plan"), files={"_meta.yaml": text})
    meta = "schema_version: 2\nplan: book\ntarget_repo: a/b\ncreated: 2026-12-01\n"
    with pytest.raises(PlanSchemaError, match="01.yaml: it expands"):
        parse_folder(
            Path("plan"), files={"_meta.yaml": meta, "01.yaml": text}, enforce_fr_version=False
        )


@pytest.mark.parametrize(
    "text", ["a: &a [1, *a]", "a: &a {b: *a}", "a: &a {<<: *a}", "a: &a {b: [&c {d: *a}, *c]}"]
)
def test_a_structure_that_contains_itself_is_refused(text: str) -> None:
    import yaml
    from fr.yamlio import load_foreign

    with pytest.raises(yaml.YAMLError, match="contains itself"):
        load_foreign(text)


def test_an_alias_or_a_merge_of_a_small_text_is_read() -> None:
    import yaml
    from fr.yamlio import load_foreign

    shared = {"x": ["y"]}
    text = yaml.safe_dump({"a": shared, "b": [shared, shared]})
    assert "*id001" in text
    assert load_foreign(text) == {"a": shared, "b": [shared, shared]}
    assert load_foreign("a: &a {x: 1}\nb: {<<: *a, y: 2}") == {"a": {"x": 1}, "b": {"x": 1, "y": 2}}
    assert load_foreign("") is None


@pytest.mark.parametrize("text", HOSTILE[:2], ids=IDS[:2])
def test_a_cursor_that_breaks_the_yaml_loader_is_one_unreadable_run(
    tmp_path: Path, monkeypatch, text: str
) -> None:
    work, _ = _repo_run(tmp_path, monkeypatch)
    _commit_cursor(tmp_path, "feat/book", "odd", text)
    _commit_cursor(tmp_path, "main", "odd", text + " ")  # another text of it has landed
    found = _list(work, got=refresh(work))
    assert _row(found, "book").elsewhere.ready and list(_named(found)) == ["odd"]


@pytest.mark.parametrize("text", HOSTILE[:2], ids=IDS[:2])
def test_outside_repo_a_file_that_breaks_the_yaml_loader_stops_no_other(
    tmp_path: Path, monkeypatch, text: str
) -> None:
    from tests.unit.test_run_ready_edges import _another

    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    _another(tmp_path, work, "a")
    _elsewhere(tmp_path, "origin.git", "fr", lambda clone: _break(clone, "a", text))
    found = _list(work, got=refresh(work))
    assert _row(found, rid).elsewhere.ready and feature_id_of("a") in _named(found)


def _break(clone: Path, name: str, text: str) -> None:
    (own,) = [p.parent for p in clone.rglob("feature.yaml") if p.parent.name == name]
    next(own.rglob("run.yaml")).write_text(text)
    (own / "after-merge").mkdir()
    (own / "after-merge" / "merged.yaml").write_text(text)


def test_a_cursor_that_is_no_sound_state_is_one_unreadable_run(tmp_path: Path, monkeypatch) -> None:
    from fr.run.ready.host import cursor

    work, wt = _repo_run(tmp_path, monkeypatch)
    text = (wt / repo_rel("run", "book")).read_text()
    state = parse_run_state(text)

    def read(state: RunState) -> RunState:
        from fr.run.model import dump_run_state

        return cursor(state.run, dump_run_state(state), lambda _: True)

    assert read(state) == state
    step = state.steps[state.cursor]
    outside = step.model_copy(update={"emitted": {"plan": "../../elsewhere"}})
    rooted = step.model_copy(update={"emitted": {"spec": "/elsewhere/spec.md"}})
    for update, why in (
        ({"cursor": "nowhere"}, "no step"),
        ({"workflow": "../../elsewhere@2"}, "workflow"),
        ({"steps": {**state.steps, state.cursor: outside}}, "outside"),
        ({"steps": {**state.steps, state.cursor: rooted}}, "outside"),
        ({"run": "a\x1b]0;b\x07"}, "run id"),
    ):
        with pytest.raises(RunStateError, match=why):
            read(state.model_copy(update=update))


WRONG: list[dict[str, Any]] = [
    {"agent": date(2026, 12, 1)}, {"tier": b"\xff"}, {"gate": 5}, {"kind": None}, {"step": None},
    {"coordinator": {"station": "planner", 5: "x"}}, {"coordinator": {"reason": ["x"]}},
    {"skills": "x"}, {"requires": [["x"]]}, {"emits": [None]}, {"evidence": [{"x": "y"}]},
    {"prerequisites": {"x": "y"}}, {"station_defaulted": "no"}, {"executor": 1.5},
]  # fmt: skip


def test_a_ticket_fr_did_not_write_is_one_unreadable_run(tmp_path: Path, monkeypatch) -> None:
    import yaml

    from tests.unit.test_run_cli import _invoke, _repo, _walk_grouped_with_plan, _write_shape
    from tests.unit.test_ticket_source import GROUPED

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", GROUPED)
    _walk_grouped_with_plan(root, shipped)
    _env(monkeypatch, tmp_path)
    assert _invoke(root, shipped, ["run", "advance", "r1"]).exit_code == 0
    (root / "code.txt").write_text("moved\n")
    git(root, "add", "code.txt")
    git(root, "commit", "-qm", "code")  # the ticket's terms say whether that concerns it
    path = root / repo_rel("run", "r1")
    good = path.read_text()

    def unread(change: Any) -> str:
        doc = yaml.safe_load(good)
        change(doc["steps"][doc["cursor"]]["units"])
        path.write_text(yaml.safe_dump(doc, sort_keys=False))
        found = _list(root)
        assert not found.rows
        return _named(found)["r1"]

    def terms(units: Any) -> dict[str, Any]:
        (held,) = [a["ticket"] for u in units.values() for a in u.get("attempts", ())]
        return held["terms"]

    for change in (
        lambda units: terms(units).pop("evidence"),
        lambda units: terms(units).update(evidence=5),
        lambda units: terms(units).update(station="driver"),
        *(lambda units, wrong=wrong: terms(units).update(wrong) for wrong in WRONG),
    ):
        assert "no terms fr wrote" in unread(change)

    def huge(field: str) -> str:
        """*field*, a number no JSON can show, in a ticket already returned but still held."""
        doc = yaml.safe_load(good)
        (held,) = [a["ticket"] for u in doc["steps"][doc["cursor"]]["units"].values()
                   for a in u.get("attempts", ())]  # fmt: skip
        held["receipt"] = "r"
        (held if field == "number" else held["terms"])[field] = 424242
        text = yaml.safe_dump(doc, sort_keys=False)
        path.write_text(text.replace("424242", "0x" + "f" * 5000))
        found = _list(root)
        assert not found.rows
        return _named(found)["r1"]

    assert "no terms fr wrote" in huge("tier")
    assert "no number fr gave" in huge("number")


def test_a_unit_of_no_member_of_its_loop_is_refused() -> None:
    from fr.run.steps import phase_member
    from fr.workflow.model import Step

    member = {"id": "write", "kind": "agent"}
    group = Step.model_validate(
        {"id": "build", "kind": "agent", "for_each": "phase", "steps": [member]}
    )
    assert phase_member(group, "phase/1/write")[0] == "phase/1"
    with pytest.raises(RunStateError, match="nobody"):
        phase_member(group, "phase/1/nobody")


def test_a_file_name_that_is_no_text_beside_the_cursors_stops_no_comparison(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    origin = tmp_path / "origin.git"
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=origin, input=b"x",
                          capture_output=True, check=True).stdout.strip()  # fmt: skip
    rows = subprocess.run(["git", "ls-tree", "-z", "fr"], cwd=origin, capture_output=True,
                          check=True).stdout  # fmt: skip
    tree = subprocess.run(["git", "mktree", "-z"], cwd=origin, capture_output=True, check=True,
                          input=rows + b"100644 blob " + blob + b"\tb\xff\0").stdout  # fmt: skip
    tip = git(origin, "commit-tree", tree.decode().strip(), "-p", "fr", "-m", "odd").strip()
    git(origin, "update-ref", "refs/heads/fr", tip)
    row = _row(_list(work, got=refresh(work)), rid)
    assert row.elsewhere.ready and row.here.ready


# --- the terminal ----------------------------------------------------------------------------


def test_a_run_file_name_sends_the_terminal_nothing(tmp_path: Path, monkeypatch) -> None:
    work, _ = _repo_run(tmp_path, monkeypatch)
    name = "a\x1b]0;owned\x07\n  here             yes\u202e"
    _commit_cursor(tmp_path, "feat/book", name, "steps: [\n")
    code, out, _ = _ready(work)
    assert code == 1 and out.splitlines()[0] == "book"
    assert not {"\x1b", "\x07", "\u202e"} & set(out)
    assert len([line for line in out.splitlines() if line.startswith("  here ")]) == 1
    assert "  a]0;owned here yes: " in out


def test_what_a_cursor_says_is_printed_on_its_own_line() -> None:
    from fr.commands.run_ready_cmd import _printed
    from fr.run.ready.model import Answer, Row

    unit = {"step": "edit\x1b[2J", "station": "s\u2028t"}
    row = Row("r\n1", "repo", unit, Answer(False, "it waits: a\nfake  yes\udcff"), Answer(True))
    lines = _printed(Listing((row,), (), ())).split("\n")
    assert len(lines) == 5 and all(line.isprintable() for line in lines)


def test_a_refusal_prints_no_control_character(tmp_path: Path, monkeypatch) -> None:
    from fr.run import ready

    def refuse(*_a: Any, **_k: Any) -> None:
        raise SettingsError("origin/x\x1b]0;owned\x07\nfake")

    work = make_repo(tmp_path)
    monkeypatch.setattr(ready, "listing", refuse)
    code, _, err = _ready(work, "--no-fetch")
    assert code == 2 and err.splitlines()[-1] == "fr run ready: origin/x]0;owned fake"
